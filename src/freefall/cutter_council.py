"""Exact-input, contract-validated cutter proposals from the model council.

Only the existing production cutter validator decides admissibility. Peer
reviews rank candidates that passed; they cannot bless an invalid candidate or
produce an execution authorization. No media is opened, copied or rendered.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import creative_training as ct
from . import cutter_constraints as constraints
from . import editorial_timeline as ed
from . import model_council as mc
from . import specialist_proposal as sp
from .config import Config, ConfigError
from .providers import get_provider
from .providers.base import Provider
from .providers.openai_compatible import OpenAICompatibleProvider
from .redact import redact, redact_value

MAX_INPUT_BYTES = 12_000
MAX_SHOTS = 4  # bounded pilot; the existing production validator allows up to 12
MAX_TOKENS = 750
INSTRUCTION = """Return a single compact JSON object with ONLY the key shots. Choose 2–4 shot objects, each with exactly source_id, start_frame, frames, transition_frames, transition_style, framing, grade, purpose. Work in frames, not seconds. A shot starts at zero or later and start_frame+frames <= that clip's frame count; each shot duration is >= half the FPS and <= 15*FPS. First shot transition_frames=0; use transition_style=cut for zero overlap. Later overlaps must be within half the FPS and at most one third of both neighboring shot durations. Sum of all shot frames minus all transition frames MUST equal target_frames exactly. Choose framing fit or center-crop, use supported grade, explain purpose briefly. Use only the reviewed inventory; no paths, commands or new assets. Check your arithmetic before responding. No surrounding prose. If the output-only Codex tool is required, emit this JSON as a single inert line."""


def _cutter_schema(fps: int, total: int, clips: dict) -> dict:
    def integer(low, high):
        return {"type": "integer", "minimum": low, "maximum": high}

    # Per-source ranges are constrained at decode time where possible. The
    # production validator still checks cross-field arithmetic and overlap.
    branches = []
    for ident, clip in clips.items():
        count = clip["frames"]
        if count < fps // 2:
            continue
        props = {
            "source_id": {"type": "string", "enum": [ident]},
            "start_frame": integer(0, count - fps // 2),
            "frames": integer(fps // 2, min(count, total + fps // 2, 15 * fps)),
            "transition_frames": integer(0, fps // 2),
            "transition_style": {"type": "string", "enum": ["cut", *ed.TRANSITIONS]},
            "framing": {"type": "string", "enum": ["fit", "center-crop"]},
            "grade": {"type": "string", "enum": list(ed.GRADES)},
            "purpose": {"type": "string", "minLength": 1, "maxLength": 100},
        }
        branches.append({"type": "object", "properties": props, "required": list(props), "additionalProperties": False})
    if not branches:
        raise ConfigError("No source clip is long enough for a supported shot")
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "cutter_decision",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "shots": {"type": "array", "minItems": 2, "maxItems": MAX_SHOTS, "items": {"anyOf": branches}}
                },
                "required": ["shots"],
                "additionalProperties": False,
            },
        },
    }


def _required_schema(requirements: dict, clips: dict) -> dict:
    """Constrain individual source ranges; independently check shot order later."""
    branches = []
    for row in requirements["shots"]:
        props = {}
        for field in constraints.FIELDS:
            value = row[field]
            if field == "start_frame" and value is None:
                props[field] = {"type": "integer", "minimum": 0, "maximum": clips[row["source_id"]]["frames"] - row["frames"]}
            else:
                props[field] = {"type": "integer" if type(value) is int else "string", "enum": [value]}
        props["purpose"] = {"type": "string", "minLength": 1, "maxLength": 100}
        branches.append({"type": "object", "properties": props, "required": list(props), "additionalProperties": False})
    count = len(requirements["shots"])
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "required_cutter_decision", "strict": True,
            "schema": {"type": "object", "properties": {
                "shots": {"type": "array", "minItems": count, "maxItems": count, "items": {"anyOf": branches}}
            }, "required": ["shots"], "additionalProperties": False},
        },
    }


async def convene_cutter(
    input_path: Path,
    expected_sha256: str,
    specs: list[str],
    config: Config,
    *,
    hosted: list[str] | None = None,
    metered: list[str] | None = None,
    timeout: float = 90,
    structured_local: bool = True,
    requirements_path: Path | None = None,
    requirements_sha256: str | None = None,
    factory: Callable[[str, Config], Provider] = get_provider,
) -> dict:
    """Generate proposed edit decisions, validate each exact response, rank only valid ones."""
    if not 1 <= timeout <= 180:
        raise ConfigError("council timeout must be between 1 and 180 seconds per call")
    members = mc._members(specs, hosted or [], metered or [], config)
    raw_input, actual = sp._read(input_path)
    if actual != ct._sha(expected_sha256):
        raise ValueError("Selected input changed after review; recapture the request hash")
    if len(raw_input) > MAX_INPUT_BYTES:
        raise ConfigError("Cutter council input exceeds its 12 KB pilot budget")
    request = sp._parse(raw_input)
    if redact_value(request) != request:
        raise ConfigError("Cutter request contains a credential pattern; remove it and review a new hash")
    fps, total, clips = ct.validate_cutter_input(request)
    schema = _cutter_schema(fps, total, clips)
    input_payload = {
        "reviewed_input": request,
        "fps": fps,
        "input_sha256": actual,
        "supported_grades": list(ed.GRADES),
        "supported_transitions": ["cut", *ed.TRANSITIONS],
    }

    if (requirements_path is None) != (requirements_sha256 is None):
        raise ConfigError("Exact requirements path and SHA-256 must be supplied together")
    requirements = None
    raw_requirements = None
    instruction = INSTRUCTION
    if requirements_path is not None:
        raw_requirements, requirements_pin = constraints._exact(requirements_path, requirements_sha256)
        requirements, _, _ = constraints._packet(raw_input, actual, raw_requirements)
        if len(requirements["shots"]) > MAX_SHOTS:
            raise ConfigError("Cutter council constraints exceed the bounded four-shot pilot")
        schema = _required_schema(requirements, clips)
        input_payload["reviewed_constraints"] = requirements
        input_payload["requirements_sha256"] = requirements_pin
        instruction += " The separately reviewed constraints are exact; keep their shot order and all specified fields."

    # A raw input is bound by exact file bytes; the model sees parsed JSON data
    # and the exact hash, never a file path. Recheck before each outbound call.
    def still_current():
        if sp.input_sha256(input_path) != actual:
            raise ValueError("Selected input changed during deliberation; discard all candidates")
        if requirements_path is not None and sp.input_sha256(requirements_path) != requirements_pin:
            raise ValueError("Selected requirements changed during deliberation; discard all candidates")

    providers = {}
    checked, valid, failures, reviews = [], [], [], []
    calls = 0
    for i, member in enumerate(members, 1):
        still_current()
        ident = f"P{i}"
        try:
            provider = mc._create_member_provider(member, config, factory)
            providers[member.spec] = provider
            if member.route == "local" and structured_local and isinstance(provider, OpenAICompatibleProvider):
                provider.response_format = schema
            calls += 1
            raw = await mc._ask_raw(provider, instruction, input_payload, timeout, max_tokens=MAX_TOKENS)
            # U78 gate uses exact unmodified wire bytes (including whitespace).
            receipt = sp.review_bytes("cutter", raw_input, raw.encode(), actual)
            if requirements is not None:
                constraint_review = constraints._outcome(requirements, raw_requirements, raw.encode(), receipt, compiled=False)
                receipt = {**receipt, "constraints_valid": constraint_review["constraints_valid"],
                           "constraint_issues": constraint_review["constraint_issues"],
                           "requirements_sha256": requirements_pin, "constraint_pair_sha256": constraint_review["constraint_pair_sha256"]}
            if receipt["contract_valid"] and receipt.get("constraints_valid", True):
                candidate = sp._parse(raw.encode())
                if redact_value(candidate) != candidate or redact(raw) != raw:
                    raise ValueError("credential pattern in provider output")
                if len(candidate["shots"]) > MAX_SHOTS:
                    raise ValueError("candidate exceeds the bounded council shot budget")
                valid.append(
                    {
                        "id": ident,
                        "member": member.spec,
                        "candidate": candidate,
                        "candidate_json": raw,
                        "pair_sha256": receipt["pair_sha256"],
                        **({"requirements_sha256": requirements_pin, "constraint_pair_sha256": receipt["constraint_pair_sha256"]}
                           if requirements is not None else {}),
                    }
                )
            checked.append({"id": ident, "member": member.spec, **receipt})
        except Exception as exc:
            failures.append({"member": member.spec, "stage": "proposal", "reason": type(exc).__name__})
        still_current()
    selected = None
    status = "no_constraints_valid_candidate" if requirements is not None else "no_contract_valid_candidate"
    if len(valid) == 1:
        selected = valid[0]
        status = "single_contract_valid_needs_review"
    elif len(valid) > 1:
        ids = {row["id"] for row in valid}
        peers = [{"id": row["id"], "plan": row["candidate"]} for row in valid]
        eligible = {row["member"] for row in valid}
        for member in members:
            if member.spec not in eligible:
                continue
            still_current()
            try:
                provider = providers[member.spec]
                payload = {**input_payload, "proposals": peers}
                if member.route == "local" and structured_local and isinstance(provider, OpenAICompatibleProvider):
                    provider.response_format = mc._schema_for("review", payload)
                calls += 1
                opinion = mc._review(await mc._ask(provider, mc.REVIEW, payload, timeout), ids)
                reviews.append({"member": member.spec, **opinion})
            except Exception as exc:
                failures.append({"member": member.spec, "stage": "review", "reason": type(exc).__name__})
            still_current()
        # Reviews are advisory only. No synthesis can quietly rewrite a
        # contract-valid edit. Require at least two reviews and strict majority
        # of all valid proposers before suggesting their exact existing bytes.
        counts = {ident: sum(r["preferred"] == ident for r in reviews) for ident in ids}
        winner = next((ident for ident, count in counts.items() if count * 2 > len(valid) and count >= 2), None)
        if winner is not None:
            selected = next(row for row in valid if row["id"] == winner)
            status = "peer_preferred_contract_valid_needs_review"
        else:
            status = "multiple_contract_valid_needs_review"
    still_current()
    return {
        "schema": "freefall.cutter_council.v1",
        "status": status,
        "input_sha256": actual,
        **({"requirements_sha256": requirements_pin, "constraints_applied": True} if requirements is not None else {}),
        "members": [{"spec": m.spec, "route": m.route} for m in members],
        "calls": calls,
        "max_calls": mc.MAX_MEMBERS * 2,
        "checked": checked,
        "valid_candidates": valid,
        "reviews": reviews,
        "failures": failures,
        "selected_candidate": selected,
        "artifact_verified": False,
        "human_approved": False,
        "execution_authorized": False,
        "executed": False,
        "note": "Contract validation and advisory preferences only; source files, rights, output quality and user approval remain unverified.",
    }

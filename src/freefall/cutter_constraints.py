"""Deterministic exact timing constraints for reviewed Cutter inputs.

An operator supplies explicit shot requirements separately from a free-text
brief; Freefall never infers approval or silently repairs a model's answer.
A null in-point explicitly allows any valid in-point; compilation chooses
zero as a documented neutral default. Actual source files, rights and final
artifact still require the existing U82 handoff and human review.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import creative_training as ct
from . import specialist_proposal as sp
from .redact import redact_value

SCHEMA = "freefall.cutter.constraints.v1"
RECEIPT = "freefall.cutter.constraints.receipt.v1"
MAX_REQUIREMENTS_BYTES = 12_000
FIELDS = ("source_id", "start_frame", "frames", "transition_frames", "transition_style", "framing", "grade")


def _exact(path: Path, expected: str) -> tuple[bytes, str]:
    raw, actual = sp._read(path)
    if actual != ct._sha(expected):
        raise ValueError("Reviewed JSON bytes changed; recapture the exact hash")
    return raw, actual


def _packet(raw_input: bytes, actual_input: str, raw_req: bytes) -> tuple[dict, bytes, dict]:
    """Check explicit requirements themselves before even inspecting a model proposal."""
    if len(raw_req) > MAX_REQUIREMENTS_BYTES:
        raise ValueError("Cutter requirements exceed the 12 KB budget")
    prompt, requirements = sp._parse(raw_input), sp._parse(raw_req)
    if redact_value(requirements) != requirements or redact_value(prompt) != prompt:
        raise ValueError("Reviewed cutter packets contain recognized credentials")
    ct._fields(requirements, "schema input_sha256 shots", "cutter requirements")
    if requirements["schema"] != SCHEMA or ct._sha(requirements["input_sha256"]) != actual_input:
        raise ValueError("Cutter requirements do not bind this exact reviewed input")
    _, _, clips = ct.validate_cutter_input(prompt)
    rows = requirements["shots"]
    if type(rows) is not list or not 2 <= len(rows) <= 12:
        raise ValueError("Provide two to twelve explicit shot requirements")
    candidate = []
    for i, row in enumerate(rows, 1):
        ct._fields(row, " ".join(FIELDS), "required shot")
        ident = ct._id(row["source_id"])
        if ident not in clips:
            raise ValueError("Required shot refers to an unknown source")
        if row["framing"] not in ("fit", "center-crop"):
            raise ValueError("Constraints v1 supports fit or center-crop framing")
        # Null means any valid in-point; zero is the documented deterministic
        # default, not a claim of an artistic optimum. No silent clamping.
        shot = {**row, "start_frame": 0 if row["start_frame"] is None else row["start_frame"],
                "purpose": f"Operator-specified shot {i}: {ident}"}
        candidate.append(shot)
    candidate_raw = (json.dumps({"shots": candidate}, ensure_ascii=False, indent=2) + "\n").encode()
    review = sp.review_bytes("cutter", raw_input, candidate_raw, actual_input)
    if not review["contract_valid"]:
        raise ValueError("The structured requirements violate the reviewed cutter contract: " +
                         "; ".join(review["contract_issues"])[:240])
    return requirements, candidate_raw, review


def _outcome(requirements: dict, raw_req: bytes, raw_candidate: bytes, review: dict, *, compiled: bool) -> dict:
    req_sha = hashlib.sha256(raw_req).hexdigest()
    issues = []
    if review["contract_valid"]:
        candidate = sp._parse(raw_candidate)
        shots = candidate["shots"]
        if len(shots) != len(requirements["shots"]):
            issues.append("shot count differs")
        else:
            for i, (required, actual) in enumerate(zip(requirements["shots"], shots, strict=True), 1):
                for field in FIELDS:
                    expected = required[field]
                    if field == "start_frame" and expected is None:
                        continue
                    if type(actual[field]) is not type(expected) or actual[field] != expected:
                        issues.append(f"shot {i}: {field} differs")
    else:
        issues.append("existing cutter contract rejected candidate")
    matched = review["contract_valid"] and not issues
    return {
        "schema": RECEIPT,
        "status": "constraints_valid_needs_review" if matched else "constraints_rejected",
        "input_sha256": review["input_sha256"],
        "requirements_sha256": req_sha,
        "candidate_sha256": review["candidate_sha256"],
        "pair_sha256": review["pair_sha256"],
        "constraint_pair_sha256": ct.digest({"requirements_sha256": req_sha, "pair_sha256": review["pair_sha256"]}),
        "contract_valid": review["contract_valid"],
        "constraints_valid": matched,
        "constraint_issues": issues,
        "compiled_without_model": compiled,
        "contract_review": review,
        "artifact_verified": False,
        "human_approved": False,
        "execution_authorized": False,
        "executed": False,
        "note": "Exact operator-specified constraints only; not free-text comprehension, source verification, creative quality or human approval.",
    }


def compile_candidate(input_path: Path, requirements_path: Path, output: Path, *, input_sha256: str,
                      requirements_sha256: str) -> dict:
    """Write only a fresh candidate JSON selected by the caller; never render."""
    raw_input, actual_input = _exact(input_path, input_sha256)
    raw_req, actual_req = _exact(requirements_path, requirements_sha256)
    requirements, raw_candidate, review = _packet(raw_input, actual_input, raw_req)
    result = _outcome(requirements, raw_req, raw_candidate, review, compiled=True)
    if not result["constraints_valid"]:
        raise ValueError("Compiled candidate failed its exact requirements")
    output = Path(output).absolute()
    parent = output.parent.resolve(strict=True)
    if parent != output.parent or not parent.is_dir() or output.suffix.lower() != ".json" or output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh local JSON output")
    # Recheck exact input bytes just before writing. Downstream U78/U82
    # independently repeats their own validations before any authorized render.
    _exact(input_path, actual_input)
    _exact(requirements_path, actual_req)
    # Publish with an exclusive same-volume link, like U82. A partial
    # stage file never becomes a visible candidate, and racing creations
    # cannot overwrite the operator's destination.
    stage = None
    try:
        with NamedTemporaryFile(dir=parent, prefix=".cutter-constraints-", suffix=".json", delete=False) as file:
            stage = Path(file.name)
            file.write(raw_candidate)
        os.link(stage, output)
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)
    return result


def check_candidate(input_path: Path, requirements_path: Path, candidate_path: Path, *, input_sha256: str,
                    requirements_sha256: str, candidate_sha256: str) -> dict:
    """Read-only check of exact model/operator candidate against explicit constraints."""
    raw_input, actual_input = _exact(input_path, input_sha256)
    raw_req, actual_req = _exact(requirements_path, requirements_sha256)
    raw_candidate, actual_candidate = _exact(candidate_path, candidate_sha256)
    requirements, _, _ = _packet(raw_input, actual_input, raw_req)
    review = sp.review_bytes("cutter", raw_input, raw_candidate, actual_input)
    result = _outcome(requirements, raw_req, raw_candidate, review, compiled=False)
    _exact(input_path, actual_input)
    _exact(requirements_path, actual_req)
    _exact(candidate_path, actual_candidate)
    return result

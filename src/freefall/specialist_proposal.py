"""Inert review gate for model-generated creative decisions.

Use the actual production specialist contracts, not the experimental planning
exercise format. The result proves only contract validation against one exact
input and candidate, never artifact truth, human approval, or authorization
to render, execute, publish, train or use a hosted service.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from . import creative_specialists as cs, creative_training as ct
from . import youtube_workflow as yt


def _read(path: Path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Select an ordinary local JSON file")
    with path.open("rb") as stream:
        raw = stream.read(ct.MAX_PACKET + 1)
    if not 0 < len(raw) <= ct.MAX_PACKET:
        raise ValueError("JSON packet exceeds the byte budget or is empty")
    return raw, hashlib.sha256(raw).hexdigest()


def input_sha256(path: Path):
    """Capture the exact bytes of a user-selected request before inference."""
    return _read(path)[1]


def _constant(_):
    raise ValueError("Non-finite JSON value")


def _parse(raw):
    parsed = json.loads(raw, object_pairs_hook=yt._unique_pairs, parse_constant=_constant)
    ct._inert(parsed)
    if not isinstance(parsed, dict):
        raise ValueError("Expected one JSON object without surrounding text")
    return parsed


def review(role, input_path: Path, candidate_path: Path, expected_input_sha256: str):
    """Inspect only; do not create, change or invoke a renderer or service."""
    if role not in cs.ROLES:
        raise ValueError("Choose a supported creative role")
    raw_input, actual = _read(input_path)
    if actual != ct._sha(expected_input_sha256):
        raise ValueError("Selected input changed after review; recapture the request hash")
    raw_candidate, _ = _read(candidate_path)
    return review_bytes(role, raw_input, raw_candidate, expected_input_sha256)


def review_bytes(role, raw_input: bytes, raw_candidate: bytes, expected_input_sha256: str):
    """Apply the same exact-byte gate to an in-memory provider response."""
    if role not in cs.ROLES:
        raise ValueError("Choose a supported creative role")
    if any(type(raw) is not bytes or not 0 < len(raw) <= ct.MAX_PACKET for raw in (raw_input, raw_candidate)):
        raise ValueError("JSON packet exceeds the byte budget or is empty")
    expected = ct._sha(expected_input_sha256)
    actual = hashlib.sha256(raw_input).hexdigest()
    if actual != expected:
        raise ValueError("Selected input changed after review; recapture the request hash")
    request = _parse(raw_input)
    candidate_sha = hashlib.sha256(raw_candidate).hexdigest()
    receipt = {
        "schema": 1,
        "role": role,
        "input_sha256": actual,
        "candidate_sha256": candidate_sha,
        "pair_sha256": ct.digest({"role": role, "input_sha256": actual, "candidate_sha256": candidate_sha}),
        "status": "rejected",
        "contract_valid": False,
        "contract_issues": [],
        "source_sha256s": [],
        "artifact_verified": False,
        "human_approved": False,
        "approved_to_execute": False,
        "approved_to_render": False,
        "approved_to_publish": False,
        "approved_for_training": False,
        "note": "Contract validation only; inspect actual sources, artifact, rights and user approval separately.",
    }
    if role == "voice_actor":
        receipt["note"] += " Claimed voice method and sample count are not measurements."
    elif role == "reviewer":
        receipt["note"] += " Model scores and approval labels are not human review."
    elif role == "composer":
        receipt["note"] += " Originality declarations do not establish musical rights."
    try:
        candidate = _parse(raw_candidate)
        issues, source_hashes = cs.validate(role, request, candidate)
        receipt["source_sha256s"] = source_hashes
        if issues:
            receipt["contract_issues"] = issues
        else:
            receipt["status"] = "contract_valid_needs_review"
            receipt["contract_valid"] = True
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError) as exc:
        # Bounded diagnostics; never interpret response contents as commands.
        receipt["contract_issues"] = [str(exc)[:240] or type(exc).__name__]
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--role", required=True, choices=cs.ROLES)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--candidate", required=True, type=Path)
    p.add_argument("--input-sha256", required=True)
    a = p.parse_args()
    try:
        r = review(a.role, a.input, a.candidate, a.input_sha256)
    except (ValueError, OSError, TypeError, KeyError, RecursionError) as exc:
        p.exit(2, f"Proposal review stopped: {exc}\n")
    print(json.dumps(r, indent=2, ensure_ascii=False, allow_nan=False))
    return 0 if r["contract_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())

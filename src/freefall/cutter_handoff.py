"""Prepare a silent, source-bound timeline from an exact cutter review.

This is a local preflight, not an approval or render. Verify the operator's
reviewed asset map, snapshot exact bytes, measure real CFR source frames, and
publish a fresh manifest only when every check passes. No model calls or media
rendering. The existing render/companion approval path must review the result.
"""

from __future__ import annotations

import hashlib
import json
import os
from fractions import Fraction
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

from . import companion_media as cm
from . import creative_training as ct
from . import editorial_timeline as ed
from . import specialist_proposal as sp
from . import youtube_workflow as yt

MAX_SOURCE_SECONDS = 60  # bounded exact decoded-frame inventory


def _read(path: Path) -> tuple[bytes, str]:
    # Reject symlinks and aliases before reading: these are local reviewed files.
    with cm.verified_open(Path(path).absolute()) as stream:
        raw = stream.read(ct.MAX_PACKET + 1)
    if not 0 < len(raw) <= ct.MAX_PACKET:
        raise ValueError("Reviewed JSON exceeds byte budget or is empty")
    return raw, hashlib.sha256(raw).hexdigest()


def _rehash(path: Path, expected_bytes: int) -> str:
    digest = hashlib.sha256()
    total = 0
    with cm.verified_open(path) as stream:
        while block := stream.read(1024 * 1024):
            total += len(block)
            if total > expected_bytes:
                raise ValueError("Reviewed source changed during verification")
            digest.update(block)
    if total != expected_bytes:
        raise ValueError("Reviewed source changed during verification")
    return digest.hexdigest()


def _measure(ffprobe: Path, source: Path, fps: int, width: int, height: int) -> int:
    info = yt.probe(ffprobe, source)
    if info["duration"] > MAX_SOURCE_SECONDS + 0.05:
        raise ValueError("Cutter handoff requires source clips of at most 60 seconds")
    if info["video"].get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
        raise ValueError("Normalize source to square pixels before reviewing")
    if fps == 60:
        return ed._verify_native_hd(ffprobe, source, info, width, height)
    # 30fps renderer can resample arbitrary rates, but a reviewed SOURCE frame
    # index must refer to actual native frames; refuse VFR or other rates here.
    result = json.loads(
        yt._run(
            ffprobe,
            [
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "mov,matroska,webm",
                "-select_streams",
                "v:0",
                "-show_frames",
                "-show_entries",
                "stream=avg_frame_rate,time_base:frame=best_effort_timestamp",
                "-of",
                "json",
                str(source),
            ],
            timeout=120,
        )
    )
    try:
        stream = result["streams"][0]
        rows = result["frames"]
        base = Fraction(stream["time_base"])
        if Fraction(stream["avg_frame_rate"]) != fps or not 0 < base <= Fraction(1, fps):
            raise ValueError("Reviewed source must have the exact native frame rate")
        if not 1 <= len(rows) <= MAX_SOURCE_SECONDS * fps:
            raise ValueError("Invalid bounded source frame inventory")
        pts = [int(row["best_effort_timestamp"]) for row in rows]
    except (KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        raise ValueError("Could not measure exact source frame inventory") from exc
    if any(b <= a for a, b in zip(pts, pts[1:])) or any(
        abs((q - pts[0]) * base - Fraction(j, fps)) > base for j, q in enumerate(pts)
    ):
        raise ValueError("Source timestamps are irregular; normalize and review again")
    return len(pts)


def prepare(
    input_path: Path,
    candidate_path: Path,
    review_path: Path,
    mapping_path: Path,
    output: Path,
    *,
    input_sha256: str,
    pair_sha256: str,
    mapping_sha256: str,
    ffprobe: Path,
) -> dict:
    """Read only reviewed inputs and create a fresh silent timeline, never render."""
    raw_input, actual_input = _read(input_path)
    raw_candidate, candidate_sha = _read(candidate_path)
    raw_review, review_sha = _read(review_path)
    raw_mapping, actual_mapping = _read(mapping_path)
    if actual_input != ct._sha(input_sha256) or actual_mapping != ct._sha(mapping_sha256):
        raise ValueError("Reviewed input or asset map changed; re-review exact bytes")
    current = sp.review_bytes("cutter", raw_input, raw_candidate, actual_input)
    # Do not trust external receipt labels or booleans; recompute the full U78
    # receipt and accept only that exact, inert contract result and caller pin.
    if not current["contract_valid"] or current["pair_sha256"] != ct._sha(pair_sha256):
        raise ValueError("Candidate failed the exact reviewed contract or pair hash")
    if ct.canonical(sp._parse(raw_review)) != ct.canonical(current):
        raise ValueError("Stale or modified specialist review receipt")
    prompt, candidate, mapping = sp._parse(raw_input), sp._parse(raw_candidate), sp._parse(raw_mapping)
    timeline, clips, used = ct.cutter_manifest(prompt, candidate, mapping)
    if timeline["narration"] is not None:
        raise ValueError("This source-bound handoff prepares silent timelines only")
    output = Path(output).absolute()
    root = output.parent.resolve(strict=True)
    if output.parent != root or output.suffix.lower() != ".json" or output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh local .json timeline beside the reviewed sources")
    ffprobe = yt._tool(ffprobe, "ffprobe")
    declarations = {}
    for ident in sorted(used):
        asset = ed._asset(mapping["assets"][ident], root, yt.VIDEO_SUFFIXES)
        if asset["sha256"] != clips[ident]["sha256"]:
            raise ValueError("Mapped asset hash differs from the reviewed clip")
        declarations[ident] = asset
    raw_manifest = ct.canonical(timeline)
    source_checks = []
    # The existing companion snapshot verifies hashes, disallows links and
    # casefold collisions, bounds bytes and produces the same asset-set digest
    # a later independent companion approval would review. No approval issued.
    with TemporaryDirectory(prefix=".cutter-preflight-", dir=root) as directory:
        snapshot = Path(directory)
        hashes, info = cm.snapshot(root, snapshot, raw_manifest, timeline, "timeline")
        if info["frames"] != prompt["target_frames"]:
            raise RuntimeError("Compiled timeline duration mismatch")
        measured = {}
        for ident, asset in declarations.items():
            key = (asset["file"], asset["sha256"])
            if key not in measured:
                measured[key] = _measure(ffprobe, snapshot / asset["file"], info["fps"], info["width"], info["height"])
            frames = measured[key]
            if frames != clips[ident]["frames"]:
                raise ValueError("Decoded source frame count differs from the reviewed inventory")
            source_checks.append({"id": ident, "sha256": asset["sha256"], "frames": frames, "fps": info["fps"]})
        # If a source or reviewed packet changed during probing, discard the
        # whole preflight. A later renderer must independently snapshot again.
        for path, before in [
            (input_path, actual_input),
            (candidate_path, candidate_sha),
            (review_path, review_sha),
            (mapping_path, actual_mapping),
        ]:
            if _read(path)[1] != before:
                raise ValueError("Reviewed JSON changed during source verification")
        for asset in declarations.values():
            if _rehash(asset["path"], (snapshot / asset["file"]).stat().st_size) != asset["sha256"]:
                raise ValueError("Reviewed source changed during verification")
        # Exclusive publication from same-volume stage; no overwritten files,
        # even if another process creates the destination during preflight.
        with NamedTemporaryFile(dir=root, prefix=".cutter-", suffix=".json", delete=False) as f:
            stage = Path(f.name)
            f.write(raw_manifest)
        try:
            os.link(stage, output)
        finally:
            stage.unlink(missing_ok=True)
    return {
        "schema": "freefall.cutter_handoff.v1",
        "status": "source_bound_needs_review",
        "input_sha256": actual_input,
        "candidate_sha256": candidate_sha,
        "pair_sha256": current["pair_sha256"],
        "review_sha256": review_sha,
        "mapping_sha256": actual_mapping,
        "manifest_sha256": hashes[0],
        "asset_set_sha256": hashes[1],
        "frames": info["frames"],
        "fps": info["fps"],
        "source_checks": source_checks,
        "source_bytes_verified": True,
        "rights_declared": True,
        "rights_verified": False,
        "artifact_verified": False,
        "human_approved": False,
        "approved_to_render": False,
        "execution_authorized": False,
        "rendered": False,
        "uploaded": False,
        "note": "Local source/frame verification and timeline preparation only; inspect the exact manifest and independently approve any render.",
    }

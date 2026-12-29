"""Versioned local subprocess contract for authorized companion integrations.

No listener, shell command, arbitrary script execution, credentials, or screen
capture. A caller must arrange authenticated transport separately. Rendering
requires local launch-time approval of a particular job and content hashes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from . import __version__, companion_approval, youtube_workflow
from . import companion_media

PROTOCOL = 1
MAX_REQUEST = 16384
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")
WINDOWS_RESERVED = re.compile(r"(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])\Z", re.I)


class Rejected(ValueError):
    """Invalid request or absent/mismatched local approval."""


def _identifier(value: object) -> str:
    if not isinstance(value, str) or not TOKEN.fullmatch(value) or WINDOWS_RESERVED.fullmatch(value):
        raise Rejected("Invalid identifier")
    return value


def _json(raw: bytes) -> dict:
    try:
        result = json.loads(raw, object_pairs_hook=youtube_workflow._unique_pairs)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise Rejected("Invalid JSON") from exc
    if not isinstance(result, dict):
        raise Rejected("JSON object required")
    return result


def read_request(stream: BinaryIO) -> dict:
    raw = stream.read(MAX_REQUEST + 1)
    if len(raw) > MAX_REQUEST:
        raise Rejected("Request exceeds 16 KiB")
    request = _json(raw)
    if set(request) != {"version", "request_id", "action", "params"}:
        raise Rejected("Unexpected request fields")
    if type(request["version"]) is not int or request["version"] != PROTOCOL:
        raise Rejected("Unsupported protocol version")
    _identifier(request["request_id"])
    if not isinstance(request["action"], str) or not isinstance(request["params"], dict):
        raise Rejected("Invalid action or parameters")
    return request


def _direct_child(parent: Path, name: str) -> Path:
    target = parent / name
    if target.is_symlink() or target.resolve(strict=True) != target:
        raise Rejected("Job files must not be aliases or links")
    return target


def _job_dir(workspace: Path, job_id: str) -> Path:
    workspace = workspace.resolve(strict=True)
    jobs = _direct_child(workspace, "jobs")
    job = _direct_child(jobs, _identifier(job_id))
    if not job.is_dir():
        raise Rejected("Job directory required")
    return job


def _manifest_bytes(job: Path) -> bytes:
    manifest = _direct_child(job, "plan.json")
    if not manifest.is_file():
        raise Rejected("Manifest must be a file")
    with companion_media.verified_open(manifest) as f:
        raw = f.read(65537)
    if len(raw) > 65536:
        raise Rejected("Manifest exceeds 64 KiB")
    return raw


def _snapshot(job: Path, temp: Path) -> tuple[str, str]:
    """Copy bytes before using them; compare the copy, not mutable originals."""
    raw = _manifest_bytes(job)
    data = _json(raw)
    name = data.get("source")
    if (
        not isinstance(name, str)
        or not name
        or Path(name).name != name
        or any(c in name for c in ("/", "\\", ":", "\0"))
        or Path(name).suffix.lower() not in youtube_workflow.VIDEO_SUFFIXES
    ):
        raise Rejected("Invalid local source filename")
    source = _direct_child(job, name)
    if not source.is_file():
        raise Rejected("Source must be a local video")
    hasher = hashlib.sha256()
    total = 0
    with companion_media.verified_open(source) as src, (temp / name).open("xb") as dst:
        while chunk := src.read(1024 * 1024):
            total += len(chunk)
            if total > youtube_workflow.MAX_BYTES:
                raise Rejected("Source exceeds size limit")
            dst.write(chunk)
            hasher.update(chunk)
    background = youtube_workflow.background_spec(data.get("background_audio"), job)
    if background:
        youtube_workflow.copy_background(background, temp / background["path"].name)
    (temp / "plan.json").write_bytes(raw)
    youtube_workflow.read_plan(temp / "plan.json")
    return hashlib.sha256(raw).hexdigest(), hasher.hexdigest()


def _approval(args: argparse.Namespace, job_id: str) -> tuple[str, str]:
    values = (args.approved_manifest_sha256, args.approved_source_sha256)
    if args.approved_job != job_id or not all(isinstance(v, str) and DIGEST.fullmatch(v) for v in values):
        raise Rejected("Render requires local approval of this job and both content hashes")
    return values


def dispatch(request: dict, args: argparse.Namespace) -> dict:
    action = request["action"]
    params = request["params"]
    if action == "capabilities":
        if params:
            raise Rejected("No parameters accepted for capabilities")
        return {
            "worker_version": __version__,
            "protocol": PROTOCOL,
            "actions": [
                "capabilities",
                "review_shorts",
                "render_shorts",
                "review_motion",
                "render_motion",
                "review_timeline",
                "render_timeline",
                "review_editorial",
                "review_narrative",
            ],
            "motion_timeline_profiles": ["vertical", "landscape", "vertical-hd", "landscape-hd"],
            "motion_scene_versions": [1, 2],
            "motion_backdrop_playback": ["frame-for-frame"],
            "editorial_framings": ["fit", "center-crop", "guided-crop"],
            "media_asset_approval": "manifest-and-domain-separated-asset-set-sha256",
            "render_requires_local_approval": True,
            "local_approval_store": "expiring-single-use",
            "request_authentication": "ed25519-paired" if getattr(args, "auth_dir", None) else "trusted-local-only",
            "signed_envelope_version": 1,
            "network_listener": False,
            "screen_capture": False,
            "publishes_content": False,
            "timed_caption_support": ["srt", "optional-burn-in", "offline-whisper-drafts"],
            "background_audio_support": "local-hash-bound",
            "contact_sheet_support": "six-frame-png",
        }
    actions = {
        "review_shorts",
        "render_shorts",
        "review_motion",
        "render_motion",
        "review_timeline",
        "render_timeline",
        "review_editorial",
        "review_narrative",
    }
    if action not in actions or set(params) != {"job_id"}:
        raise Rejected("Unsupported action or unexpected parameters")
    kind = action.split("_", 1)[1]
    is_render = action.startswith("render_")
    if args.workspace is None:
        raise Rejected("Local operator must configure workspace")
    job_id = _identifier(params["job_id"])
    approval_dir = getattr(args, "approval_dir", None)
    expected = _approval(args, job_id) if is_render and approval_dir is None else None
    if approval_dir is not None and any(
        (args.approved_job, args.approved_manifest_sha256, args.approved_source_sha256)
    ):
        raise Rejected("Choose one local approval method")
    if is_render and (args.ffmpeg is None or args.ffprobe is None):
        raise Rejected("Local operator must configure trusted media executables")
    job = _job_dir(args.workspace, job_id)
    if kind == "editorial":
        # Review-only structured report, not an approved render plan. Do
        # not return private draft text, URLs, evidence or full error strings
        # to the companion subprocess's caller.
        from .editorial_review import review_editorial_script

        raw = _manifest_bytes(job)
        data = _json(raw)
        if set(data) != {"profile", "script", "editorial"}:
            raise Rejected("Invalid editorial job fields")
        report = review_editorial_script(data["profile"], data["script"], data["editorial"])
        return {
            "job_id": job_id,
            "job_kind": kind,
            "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "packet_sha256": report["packet_sha256"],
            "editorial_status": report["status"],
            "requires_review": True,
            "facts_verified": False,
            "sources_fetched": False,
            "rendered": False,
            "uploaded": False,
            "linked_claims": report["summary"]["linked_claims"],
            "linked_source_count": len(report["summary"]["linked_source_ids"]),
            "issues": [{k: row[k] for k in ("code", "priority", "beat_index")} for row in report["issues"]],
            "beats": [
                {
                    k: row[k]
                    for k in (
                        "beat_index",
                        "duration_ms",
                        "narration_word_units",
                        "estimated_narration_ms",
                        "peak_overlapping_overlays",
                    )
                }
                for row in report["draft"]["beat_details"]
            ],
        }
    if kind == "narrative":
        from .narrative_review import review_narrative_script

        raw = _manifest_bytes(job)
        data = _json(raw)
        if set(data) != {"profile", "script", "narrative"}:
            raise Rejected("Invalid narrative job fields")
        report = review_narrative_script(data["profile"], data["script"], data["narrative"])
        return {
            "job_id": job_id,
            "job_kind": kind,
            "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "packet_sha256": report["packet_sha256"],
            "narrative_status": report["status"],
            "requires_review": True,
            "facts_verified": False,
            "retention_predicted": False,
            "rendered": False,
            "uploaded": False,
            "summary": report["summary"],
            "issues": [{k: row[k] for k in ("code", "priority", "beat_index")} for row in report["issues"]],
        }
    with TemporaryDirectory(prefix="freefall-worker-") as tmp:
        snapshot = Path(tmp)
        if kind == "shorts":
            hashes = _snapshot(job, snapshot)
            info = {}
        else:
            raw = _manifest_bytes(job)
            hashes, info = companion_media.snapshot(job, snapshot, raw, _json(raw), kind)
        result = {"job_id": job_id, "manifest_sha256": hashes[0], "source_sha256": hashes[1], **info}
        if not is_render:
            return {**result, "ready_for_local_review": True, "rendered": False}
        if approval_dir is not None:
            try:
                companion_approval.consume(args.workspace, approval_dir, job_id, *hashes)
            except companion_approval.ApprovalError as exc:
                raise Rejected(str(exc)) from exc
        elif hashes != expected:
            raise Rejected("Approved content changed; review this job again")
        if kind != "shorts":
            return {**result, **companion_media.render(job, snapshot, kind, hashes, args.ffmpeg, args.ffprobe)}
        report = youtube_workflow.produce(snapshot / "plan.json", job / "output", args.ffmpeg, args.ffprobe)
        if report["source_sha256"] != hashes[1] or report["uploaded"]:
            raise RuntimeError("Unexpected production result")
        return {
            **result,
            "rendered": True,
            "uploaded": False,
            "review_file": "output/review.json",
            "clips": [
                {
                    "file": "output/" + c["file"],
                    "sha256": c["sha256"],
                    "duration": c["duration"],
                    "caption_file": "output/" + c["caption_file"] if c["caption_file"] else None,
                    "caption_sha256": c["caption_sha256"],
                    "captions_burned": c["captions_burned"],
                    "transcript_file": "output/" + c["transcript_file"] if c["transcript_file"] else None,
                    "transcript_sha256": c["transcript_sha256"],
                    "caption_timing": c["caption_timing"],
                    "contact_sheet_file": "output/" + c["contact_sheet_file"] if c["contact_sheet_file"] else None,
                    "contact_sheet_sha256": c["contact_sheet_sha256"],
                }
                for c in report["clips"]
            ],
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path)
    parser.add_argument("--ffmpeg", type=Path)
    parser.add_argument("--ffprobe", type=Path)
    parser.add_argument("--approval-dir", type=Path)
    parser.add_argument("--auth-dir", type=Path, help="Require paired signed requests; no unsigned fallback")
    parser.add_argument("--approved-job")
    parser.add_argument("--approved-manifest-sha256")
    parser.add_argument("--approved-source-sha256")
    args = parser.parse_args(argv)
    request_id = None
    result: dict
    try:
        if args.auth_dir is not None:
            from .companion_auth import AuthError, read_authenticated
            if args.workspace is None or any(
                (args.approved_job, args.approved_manifest_sha256, args.approved_source_sha256)
            ):
                raise Rejected("Paired worker needs a local workspace and no manual approval flags")
            try:
                request = read_authenticated(sys.stdin.buffer, args.workspace, args.auth_dir,
                                             args.approval_dir, read_request)
            except AuthError as exc:
                raise Rejected(str(exc)) from exc
            if request["action"].startswith("render_") and args.approval_dir is None:
                raise Rejected("Paired renders require the separate local approval store")
        else:
            request = read_request(sys.stdin.buffer)
        request_id = request["request_id"]
        result = {"status": "done", "result": dispatch(request, args)}
        code = 0
    except Rejected as exc:
        result = {"status": "rejected", "error": str(exc)}
        code = 2
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, OverflowError):
        # Do not send filesystem paths, credentials, arbitrary exception text
        # or contents to a companion. Diagnose locally with the native menu.
        result = {"status": "failed", "error": "Local job failed; inspect it in Freefall"}
        code = 1
    print(json.dumps({"version": PROTOCOL, "request_id": request_id, **result}, ensure_ascii=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

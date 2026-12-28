"""Private, hash-bound snapshots of declarative motion and editorial jobs.

All file locations are derived from a trusted local job directory, never
from the remote request. The approval digest binds the job kind and the
exact set of reviewed asset bytes, in addition to the raw manifest digest.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path

from . import editorial_timeline as ed
from . import motion_graphics as mg
from . import youtube_workflow as yt
from . import video_backdrop as vb


@contextmanager
def verified_open(path: Path):
    """Refuse link/alias or identity changes before reading bytes."""
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or path.resolve(strict=True) != path:
        raise ValueError("Expected a direct regular job file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as source:
        actual = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(actual.st_mode)
            or (actual.st_dev, actual.st_ino) != (before.st_dev, before.st_ino)
            or path.resolve(strict=True) != path
        ):
            raise ValueError("Job file identity changed")
        yield source


def _copy_verified(asset, destination, limit):
    digest = hashlib.sha256()
    total = 0
    with verified_open(asset["path"]) as source, destination.open("xb") as target:
        while chunk := source.read(1024 * 1024):
            total += len(chunk)
            if total > limit:
                raise ValueError("Media asset exceeded snapshot budget")
            digest.update(chunk)
            target.write(chunk)
    if not total or digest.hexdigest() != asset["sha256"]:
        raise ValueError("Media asset changed; review the job again")
    return total


def _declared_assets(data: dict, kind: str):
    if kind == "motion":
        if data.get("version") == 2:
            backdrop = data.get("backdrop")
            if not isinstance(backdrop, dict):
                raise ValueError("Invalid motion backdrop")
            yield backdrop.get("asset"), yt.VIDEO_SUFFIXES, vb.MAX_VIDEO
        layers = data.get("layers")
        if not isinstance(layers, list) or not 1 <= len(layers) <= mg.MAX_LAYERS:
            raise ValueError("Invalid motion layer count")
        for layer in layers:
            if not isinstance(layer, dict):
                raise ValueError("Invalid motion layer")
            if layer.get("kind") == "image":
                yield layer.get("asset"), {".png", ".jpg", ".jpeg"}, mg.MAX_ASSET
            elif layer.get("kind") in ("text", "counter") and layer.get("font") is not None:
                yield layer["font"], {".ttf", ".otf"}, mg.MAX_ASSET
    elif kind == "timeline":
        shots = data.get("shots")
        if not isinstance(shots, list) or not 2 <= len(shots) <= ed.MAX_SHOTS:
            raise ValueError("Invalid timeline shot count")
        for shot in shots:
            if not isinstance(shot, dict):
                raise ValueError("Invalid timeline shot")
            yield shot.get("asset"), yt.VIDEO_SUFFIXES, yt.MAX_BYTES
        narration = data.get("narration")
        if narration is not None:
            if not isinstance(narration, dict):
                raise ValueError("Invalid timeline narration")
            yield narration.get("asset"), yt.AUDIO_SUFFIXES, yt.MAX_AUDIO_BYTES
    else:
        raise ValueError("Unsupported media job kind")


def snapshot(job: Path, temp: Path, raw: bytes, data: dict, kind: str) -> tuple[tuple[str, str], dict]:
    """Copy exact asset bytes and validate the complete snapshot before approval.

    Caller provides the already bounded manifest bytes and trusted scratch
    directory. Validating a reviewed manifest is not visual/rights certification.
    """
    if not temp.is_dir() or any(temp.iterdir()):
        raise ValueError("Expected empty private snapshot")
    budget = (
        mg.MAX_ASSET_TOTAL + (vb.MAX_VIDEO if data.get("version") == 2 else 0) if kind == "motion" else yt.MAX_BYTES
    )
    seen = {}
    for declaration, suffixes, limit in _declared_assets(data, kind):
        asset = ed._asset(declaration, job, suffixes)
        name = asset["file"]
        folded = name.casefold()
        # Case-insensitive collision prevention even on POSIX, since jobs may
        # be transferred to Windows. Only the exact basename and digest may
        # repeat, and each referenced type/size bound still applies.
        if folded in seen:
            previous = seen[folded]
            if previous["file"] != name or previous["sha256"] != asset["sha256"] or previous["bytes"] > limit:
                raise ValueError("Conflicting media asset declaration")
            continue
        size = _copy_verified(asset, temp / name, min(budget, limit))
        budget -= size
        seen[folded] = {"file": name, "sha256": asset["sha256"], "bytes": size}
    manifest = temp / "plan.json"
    manifest.write_bytes(raw)
    plan = mg.read_scene(manifest) if kind == "motion" else ed.read_timeline(manifest)
    # Domain-separate receipts from shorts and from other media operations;
    # include names as well as hashes, with stable ordering.
    assets = [seen[k] for k in sorted(seen)]
    aggregate = hashlib.sha256(
        json.dumps(
            {"domain": "freefall-companion-media-v1", "kind": kind, "assets": assets},
            ensure_ascii=True,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    from .media_profiles import get_profile

    width, height, fps = get_profile(plan["format"])
    info = dict(
        job_kind=kind,
        asset_count=len(assets),
        asset_bytes=sum(a["bytes"] for a in assets),
        format=plan["format"],
        fps=fps,
        width=width,
        height=height,
        frames=plan["frames"],
        asset_set_sha256=aggregate,
    )
    if kind == "motion":
        info["backdrop"] = plan["backdrop"] is not None
    return (hashlib.sha256(raw).hexdigest(), aggregate), info


def render(job: Path, snapshot_dir: Path, kind: str, hashes: tuple[str, str], ffmpeg: Path, ffprobe: Path) -> dict:
    if kind == "motion":
        report = mg.render(snapshot_dir / "plan.json", job / "output", ffmpeg, ffprobe)
        name = "motion.mp4"
    elif kind == "timeline":
        report = ed.render(snapshot_dir / "plan.json", job / "output", ffmpeg, ffprobe)
        name = "film.mp4"
    else:
        raise ValueError("Unsupported media job kind")
    target = job / "output" / name
    result = job / "output" / "review.json"
    if (
        report["manifest_sha256"] != hashes[0]
        or report["uploaded"]
        or not result.is_file()
        or yt.sha256(target) != report["sha256"]
    ):
        raise RuntimeError("Unexpected media production result")
    contact = job / "output" / "contact.png"
    contact_hash = report.get("contact_sheet_sha256")
    if contact_hash is not None and (not contact.is_file() or yt.sha256(contact) != contact_hash):
        raise RuntimeError("Unexpected media contact sheet")
    return dict(
        rendered=True,
        uploaded=False,
        file="output/" + name,
        sha256=report["sha256"],
        duration=report["duration"],
        frames=report["frames"],
        fps=report["fps"],
        width=report["width"],
        height=report["height"],
        review_file="output/review.json",
        contact_sheet_file="output/contact.png" if contact_hash else None,
        contact_sheet_sha256=contact_hash,
    )

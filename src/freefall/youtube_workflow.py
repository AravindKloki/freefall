"""Local, rights-reviewed Shorts production. No downloader, OAuth or live API."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

MAX_BYTES = 2 * 1024**3
MAX_CLIPS = 20
DIMENSIONS = (720, 1280)
VIDEO_SUFFIXES = {".mp4", ".mov", ".mkv", ".webm"}
RIGHTS = {"owned", "licensed", "public-domain", "permission"}


def youtube_guidance(task: str) -> str:
    if not re.search(r"\byoutube\b|\byoutube shorts\b|\bshorts video\b", task, re.I):
        return ""
    return (
        "YouTube workflow: use the local Shorts production menu (option 8) for trusted, "
        "rights-reviewed video files. Check ownership/licensing for video AND audio; "
        "a URL alone is not permission to download or repost. Select meaningful ranges, "
        "review the vertical framing, captions, audio, and metadata. This build does not "
        "download internet videos or publish; upload manifests are private drafts only. "
        "Never claim publication, bypass authorization, or assume the target channel."
    )


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate manifest field: {key}")
        result[key] = value
    return result


def _string(value, label, maximum):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value.encode("utf-8")) > maximum
        or any(ord(c) < 32 and c not in "\n\t" for c in value)
    ):
        raise ValueError(f"Invalid {label}")
    return value.strip()


def _number(value, label):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f"Invalid {label}")
    return float(value)


def read_plan(manifest: Path) -> dict:
    """Validate metadata and confine source to a trusted local package."""
    manifest = manifest.resolve(strict=True)
    if not manifest.is_file() or manifest.stat().st_size > 65536:
        raise ValueError("Manifest must be a local JSON file, at most 64 KiB")
    with manifest.open("rb") as f:
        raw = f.read(65537)
    if len(raw) > 65536:
        raise ValueError("Manifest exceeds 64 KiB")
    plan = json.loads(raw, object_pairs_hook=_unique_pairs)
    if not isinstance(plan, dict):
        raise ValueError("Manifest must contain a JSON object")
    if (
        not isinstance(plan.get("rights"), str)
        or plan["rights"] not in RIGHTS
        or plan.get("audio_rights_confirmed") is not True
    ):
        raise ValueError("Document rights to the source video and audio explicitly")
    provenance = _string(plan.get("rights_note"), "rights evidence", 2000)
    origin = plan.get("source_url")
    if origin is not None:
        origin = _string(origin, "source URL", 2048)
        url = urlsplit(origin)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            raise ValueError("Source URL is provenance only; use a valid HTTPS URL")
    for field in ("made_for_kids", "contains_synthetic_media"):
        if type(plan.get(field)) is not bool:
            raise ValueError(f"Explicit boolean required for {field}")
    name = _string(plan.get("source"), "source filename", 255)
    if Path(name).name != name or any(c in name for c in ("/", "\\", ":", "\0")):
        raise ValueError("Source must be a simple filename next to the manifest")
    source = (manifest.parent / name).resolve(strict=True)
    if source.parent != manifest.parent or not source.is_file() or source.suffix.lower() not in VIDEO_SUFFIXES:
        raise ValueError("Use a local MP4, MOV, MKV or WebM in the manifest directory")
    if not 0 < source.stat().st_size <= MAX_BYTES:
        raise ValueError("Source is empty or exceeds the 2 GiB prototype cap")
    clips = plan.get("clips")
    auto = plan.get("auto_split")
    if auto is not None:
        if clips is not None or not isinstance(auto, dict):
            raise ValueError("Choose explicit clips or auto_split, not both")
        seconds = _number(auto.get("seconds"), "split duration")
        if not 1 <= seconds <= 179:
            raise ValueError("Automatic clip duration must be 1–179 seconds")
        scene_aware = auto.get("scene_aware", False)
        if type(scene_aware) is not bool:
            raise ValueError("scene_aware must be a boolean")
        auto = dict(
            seconds=seconds,
            scene_aware=scene_aware,
            title=_string(auto.get("title"), "base title", 85),
            description=_string(auto.get("description"), "description", 5000),
        )
        clips = []
    elif not isinstance(clips, list) or not 1 <= len(clips) <= MAX_CLIPS:
        raise ValueError("Provide 1–20 clip ranges")
    normalized = []
    for item in clips:
        if not isinstance(item, dict):
            raise ValueError("Each clip should be an object")
        start = _number(item.get("start"), "start")
        duration = _number(item.get("duration"), "duration")
        if start < 0 or not 1 <= duration <= 180 or start + duration > 86400:
            raise ValueError("Clip must start at or after zero and last 1–180 seconds")
        title = _string(item.get("title"), "title", 100)
        description = _string(item.get("description"), "description", 5000)
        if any(c in title + description for c in "<>") or "\n" in title or "\t" in title:
            raise ValueError("Invalid title or description characters")
        normalized.append(dict(start=start, duration=duration, title=title, description=description))
    return dict(
        source=source,
        source_url=origin,
        rights=plan["rights"],
        rights_note=provenance,
        made_for_kids=plan["made_for_kids"],
        contains_synthetic_media=plan["contains_synthetic_media"],
        clips=normalized,
        auto_split=auto,
    )


def expand_split(auto: dict, duration: float, scene_times: tuple[float, ...] = ()) -> list[dict]:
    # Keep a trailing subsecond fragment with its predecessor rather than drop it.
    if duration < 1:
        raise ValueError("Source must be at least one second")
    count = math.ceil(duration / auto["seconds"])
    if count > 1 and duration - (count - 1) * auto["seconds"] < 1:
        count -= 1
    if count > MAX_CLIPS:
        raise ValueError("Automatic split exceeds 20 clips; choose longer durations or explicit ranges")
    if any(c in auto["title"] + auto["description"] for c in "<>") or any(c in auto["title"] for c in "\n\t"):
        raise ValueError("Invalid title or description characters")
    boundaries = [i * auto["seconds"] for i in range(count)] + [duration]
    # Snap a boundary only to a nearby hard cut and only when both adjacent
    # segments stay within the Shorts duration limits. No scenes are discarded.
    window = min(5, auto["seconds"] / 4)
    for i in range(1, count):
        base = boundaries[i]
        nearby = [
            t
            for t in scene_times
            if math.isfinite(t)
            and abs(t - base) <= window
            and 1 <= t - boundaries[i - 1] <= 180
            and 1 <= boundaries[i + 1] - t <= 180
        ]
        if nearby:
            boundaries[i] = min(nearby, key=lambda t: (abs(t - base), t))
    return [
        dict(
            start=boundaries[i],
            duration=boundaries[i + 1] - boundaries[i],
            title=f"{auto['title']} (Part {i + 1})",
            description=auto["description"],
        )
        for i in range(count)
    ]


def _tool(path: Path, name: str) -> Path:
    path = path.resolve(strict=True)
    if path.name.lower() not in {name, name + ".exe"} or not path.is_file():
        raise ValueError(f"Select a trusted installed {name} executable")
    return path


def _run(exe, args, *, timeout):
    # No shell, filters/arguments from the manifest, network protocol or inherited tokens.
    from .windows_workflow import desktop_app_env

    env = desktop_app_env(dict(os.environ))
    try:
        result = subprocess.run(
            [str(exe), *args],
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{exe.name} timed out; no final package was saved") from exc
    except OSError as exc:
        raise ValueError(f"Could not launch trusted {exe.name}") from exc
    if result.returncode:
        raise ValueError(f"{exe.name} failed (exit {result.returncode}); no final package was saved")
    return result.stdout


def probe(exe: Path, source: Path) -> dict:
    data = json.loads(
        _run(
            exe,
            [
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "mov,matroska,webm",
                "-show_entries",
                "format=duration:stream=codec_type,codec_name,width,height,sample_aspect_ratio",
                "-of",
                "json",
                str(source),
            ],
            timeout=30,
        )
    )
    streams = data.get("streams", [])
    video = next((s for s in streams if s["codec_type"] == "video"), None)
    if not video:
        raise ValueError("No video stream found")
    duration = float(data["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0 or duration > 86400:
        raise ValueError("Unsupported source duration")
    return dict(duration=duration, video=video, audio=any(s["codec_type"] == "audio" for s in streams))


def detect_scenes(exe: Path, source: Path, duration: float) -> tuple[float, ...]:
    """Bounded native hard-cut scan (not semantic highlight recognition)."""
    if duration > 1800:
        raise ValueError("Scene-aware analysis supports up to 30 minutes; use uniform or manual splits")
    raw = _run(
        exe,
        [
            "-nostdin",
            "-v",
            "error",
            "-protocol_whitelist",
            "file",
            "-format_whitelist",
            "mov,matroska,webm",
            "-threads",
            "2",
            "-i",
            str(source),
            "-map",
            "0:v:0",
            "-an",
            "-sn",
            "-dn",
            "-filter_threads",
            "2",
            "-vf",
            "setpts=PTS-STARTPTS,fps=12,scale=320:320:force_original_aspect_ratio=decrease:force_divisible_by=2,"
            "scdet=threshold=10,metadata=mode=print:key=lavfi.scd.time:file=-",
            "-f",
            "null",
            "-",
        ],
        timeout=min(600, max(30, int(duration * 2))),
    )
    cuts = set()
    for match in re.finditer(rb"(?m)^lavfi\.scd\.time=([0-9]+(?:\.[0-9]+)?)\r?$", raw):
        value = float(match.group(1))
        if 0 < value < duration:
            cuts.add(value)
    return tuple(sorted(cuts))


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def produce(manifest: Path, output: Path, ffmpeg: Path, ffprobe: Path) -> dict:
    """Render verified 9:16 clips; a fresh output directory is required."""
    plan = read_plan(manifest)
    ffmpeg, ffprobe = _tool(ffmpeg, "ffmpeg"), _tool(ffprobe, "ffprobe")
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Output directory already exists; choose a new location")
    parent = output.parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("Output parent must be an existing local directory")
    # Reserve an entirely new directory so even a concurrent creator cannot be overwritten.
    output = parent / output.name
    output.mkdir()
    try:
        with TemporaryDirectory(prefix=".processing-", dir=output) as temp:
            work = Path(temp)
            source = work / ("source" + plan["source"].suffix.lower())
            # Cap the actual copied bytes even if the source grows after validation.
            with plan["source"].open("rb") as src, source.open("xb") as dst:
                total = 0
                while chunk := src.read(1024 * 1024):
                    total += len(chunk)
                    if total > MAX_BYTES:
                        raise ValueError("Source grew beyond size cap")
                    dst.write(chunk)
            if not 0 < source.stat().st_size <= MAX_BYTES:
                raise ValueError("Source changed or exceeds cap")
            source_hash = sha256(source)
            info = probe(ffprobe, source)
            if info["video"].get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
                raise ValueError("Anamorphic source requires a square-pixel conversion first")
            scene_times = ()
            if plan["auto_split"]:
                if plan["auto_split"]["scene_aware"]:
                    scene_times = detect_scenes(ffmpeg, source, info["duration"])
                plan["clips"] = expand_split(plan["auto_split"], info["duration"], scene_times)
            for clip in plan["clips"]:
                if clip["start"] + clip["duration"] > info["duration"] + 0.02:
                    raise ValueError("A clip range exceeds the source duration")
            records = []
            for i, clip in enumerate(plan["clips"], 1):
                filename = f"short-{i:02d}.mp4"
                target = work / filename
                # Preserve the source aspect ratio, no distorted faces or cropped action.
                filters = (
                    "scale=720:1280:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                    "pad=720:1280:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps=30"
                )
                _run(
                    ffmpeg,
                    [
                        "-nostdin",
                        "-v",
                        "error",
                        "-n",
                        "-protocol_whitelist",
                        "file",
                        "-format_whitelist",
                        "mov,matroska,webm",
                        "-ss",
                        str(clip["start"]),
                        "-i",
                        str(source),
                        "-t",
                        str(clip["duration"]),
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a:0?",
                        "-sn",
                        "-dn",
                        "-map_metadata",
                        "-1",
                        "-map_chapters",
                        "-1",
                        "-vf",
                        filters,
                        "-filter_threads",
                        "2",
                        "-c:v",
                        "libx264",
                        "-preset",
                        "veryfast",
                        "-crf",
                        "21",
                        "-threads",
                        "2",
                        "-pix_fmt",
                        "yuv420p",
                        "-c:a",
                        "aac",
                        "-b:a",
                        "128k",
                        "-movflags",
                        "+faststart",
                        str(target),
                    ],
                    timeout=max(90, int(clip["duration"] * 8)),
                )
                checked = probe(ffprobe, target)
                v = checked["video"]
                if (
                    (v["width"], v["height"]) != DIMENSIONS
                    or v["codec_name"] != "h264"
                    or v.get("sample_aspect_ratio") != "1:1"
                    or abs(checked["duration"] - clip["duration"]) > 0.15
                    or checked["audio"] != info["audio"]
                ):
                    raise ValueError("Encoded clip did not pass technical verification")
                # Probe metadata isn't proof that every frame is decodable.
                _run(
                    ffmpeg,
                    [
                        "-nostdin",
                        "-v",
                        "error",
                        "-xerror",
                        "-protocol_whitelist",
                        "file",
                        "-format_whitelist",
                        "mov",
                        "-threads",
                        "2",
                        "-i",
                        str(target),
                        "-map",
                        "0:v:0",
                        "-map",
                        "0:a:0?",
                        "-f",
                        "null",
                        "-",
                    ],
                    timeout=max(60, int(clip["duration"] * 3)),
                )
                records.append(
                    dict(
                        file=filename,
                        source_start=clip["start"],
                        source_duration=clip["duration"],
                        sha256=sha256(target),
                        duration=checked["duration"],
                        width=v["width"],
                        height=v["height"],
                        metadata={
                            "snippet": {"title": clip["title"], "description": clip["description"]},
                            "status": {
                                "privacyStatus": "private",
                                "selfDeclaredMadeForKids": plan["made_for_kids"],
                                "containsSyntheticMedia": plan["contains_synthetic_media"],
                            },
                        },
                    )
                )
            report = dict(
                state="local_review_required",
                network_used=False,
                uploaded=False,
                source_sha256=source_hash,
                detected_scene_times=list(scene_times),
                rights=plan["rights"],
                rights_note=plan["rights_note"],
                source_url=plan["source_url"],
                clips=records,
            )
            for record in records:
                (work / record["file"]).replace(output / record["file"])
            (output / "review.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            return report
    except BaseException:
        # This directory was created by this invocation. Preserve unexpected files.
        for i in range(1, MAX_CLIPS + 1):
            (output / f"short-{i:02d}.mp4").unlink(missing_ok=True)
        (output / "review.json").unlink(missing_ok=True)
        try:
            output.rmdir()
        except OSError:
            pass
        raise

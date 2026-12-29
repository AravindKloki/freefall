"""Bounded local edit-decision-list renderer. No downloads or arbitrary filters."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from fractions import Fraction
from math import gcd
from pathlib import Path
from tempfile import TemporaryDirectory

from . import youtube_workflow as yt
from .media_profiles import get_profile

FPS = 30
MAX_FRAMES = 60 * FPS
MAX_SHOTS = 12
GRADES = {
    "neutral": "",
    "studio": ",eq=contrast=1.04:saturation=1.06",
    "cinematic": ",eq=contrast=1.08:saturation=0.92",
}
# Names are a fixed allowlist mapped to FFmpeg's native xfade presets.
TRANSITIONS = {
    "dissolve": "fade",
    "wipe": "wipeleft",
    "slide": "slideleft",
    "aperture": "circleopen",
    "diagonal": "diagtl",
    "dip": "fadeblack",
}
DIRECTIONS = {"neutral", "warm", "energetic", "confident", "calm", "dramatic"}


def _asset(raw: dict, root: Path, suffixes: set[str]) -> dict:
    if not isinstance(raw, dict) or set(raw) != {"file", "sha256", "rights", "rights_note"}:
        raise ValueError("Each asset needs a local file, hash and rights declaration")
    name = yt._string(raw["file"], "asset filename", 255)
    if Path(name).name != name or any(c in name for c in "/\\:\0"):
        raise ValueError("Only direct local asset filenames are allowed")
    path = root / name
    if (
        path.is_symlink()
        or path.resolve(strict=True) != path
        or not path.is_file()
        or path.suffix.lower() not in suffixes
    ):
        raise ValueError("Unsupported or linked local asset")
    if (
        raw["rights"] not in yt.RIGHTS
        or not isinstance(raw["sha256"], str)
        or not re.fullmatch(r"[0-9a-f]{64}", raw["sha256"])
    ):
        raise ValueError("Document rights and SHA-256 for each asset")
    return {**raw, "rights_note": yt._string(raw["rights_note"], "rights evidence", 2000), "path": path}


def _frames(value: object, label: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Invalid {label} in frames")
    return value


def validate_crop_keyframes(framing, keys, frames):
    """Inert shot-relative crop travel, not an untrusted filter expression."""
    if framing not in ("fit", "center-crop", "guided-crop"):
        raise ValueError("Use a supported framing")
    if framing != "guided-crop":
        if keys is not None:
            raise ValueError("Crop keyframes require guided-crop framing")
        return
    if not isinstance(keys, list) or not 2 <= len(keys) <= 12:
        raise ValueError("Guided crop needs two to twelve keyframes")
    previous = -1
    for key in keys:
        if not isinstance(key, dict) or set(key) != {"frame", "x", "y"}:
            raise ValueError("Unexpected crop keyframe fields")
        previous = _frames(key["frame"], "crop keyframe", previous + 1, frames - 1)
        _frames(key["x"], "crop horizontal travel (0 to 1000)", 0, 1000)
        _frames(key["y"], "crop vertical travel (0 to 1000)", 0, 1000)
    if keys[0]["frame"] != 0 or previous != frames - 1:
        raise ValueError("Crop keyframes must include first and last shot frames")



def _check_guided_orientation(ffprobe, source):
    data = json.loads(yt._run(ffprobe, [
        "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm",
        "-select_streams", "v:0", "-show_entries", "stream_side_data=side_data_type", "-of", "json", str(source)
    ], timeout=30))
    if any(side.get("side_data_type") == "Display Matrix"
           for stream in data["streams"] for side in stream.get("side_data_list", [])):
        raise ValueError("Normalize source display orientation before guided crop")


def _guided_crop(video, width, height, fps, keys):
    sw, sh = video["width"], video["height"]
    if any(type(v) is not int or not 2 <= v <= 8192 for v in (sw, sh)) or sw * sh > 16_000_000:
        raise ValueError("Guided crop needs bounded source dimensions")
    # Largest even exact-aspect rectangle; crop before scaling so we never
    # grow landscape footage into a huge intermediate vertical canvas.
    g = gcd(width, height)
    rw, rh = width // g, height // g
    k = min(sw // rw, sh // rh) // 2 * 2
    cw, ch = rw * k, rh * k
    if min(cw, ch) < 2 or (fps == 60 and (cw < width or ch < height)):
        raise ValueError("Guided crop cannot preserve required source resolution")

    def axis(field, travel):
        # FFmpeg crop n starts at zero after our trim. A bounded piecewise
        # linear expression uses validated integers only; no caller syntax.
        expr = str(keys[-1][field])
        for a, b in reversed(list(zip(keys, keys[1:]))):
            start, end = a["frame"], b["frame"]
            delta = b[field] - a[field]
            line = f"{a[field]}+({delta})*(n-{start})/{end-start}"
            expr = f"if(lt(n,{end}),{line},{expr})"
        return f"({travel})*({expr})/1000"

    x, y = axis("x", sw - cw), axis("y", sh - ch)
    return f"crop={cw}:{ch}:'{x}':'{y}',scale={width}:{height}:flags=lanczos", [cw, ch]


def read_timeline(manifest: Path) -> dict:
    manifest = manifest.resolve(strict=True)
    with manifest.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Timeline exceeds 64 KiB")
    plan = json.loads(raw, object_pairs_hook=yt._unique_pairs)
    if not isinstance(plan, dict) or set(plan) != {"version", "format", "shots", "narration"}:
        raise ValueError("Unexpected timeline fields")
    if type(plan["version"]) is not int or plan["version"] != 1:
        raise ValueError("Unsupported timeline format")
    width, height, fps = get_profile(plan["format"])
    if not isinstance(plan["shots"], list) or not 2 <= len(plan["shots"]) <= MAX_SHOTS:
        raise ValueError("Use two to twelve shot ranges")
    shots = []
    total = 0
    for i, shot in enumerate(plan["shots"]):
        if not isinstance(shot, dict) or set(shot) - {"transition_style", "crop_keyframes"} != {
            "asset",
            "start_frame",
            "frames",
            "transition_frames",
            "framing",
            "grade",
            "purpose",
        }:
            raise ValueError("Unexpected shot fields")
        frames = _frames(shot["frames"], "shot duration", fps // 2, 15 * fps)
        start = _frames(shot["start_frame"], "source in-point", 0, 3600 * fps)
        transition = _frames(shot["transition_frames"], "transition", 0, fps // 2)
        if transition > frames // 3 or (i == 0 and transition) or (i and transition > shots[-1]["frames"] // 3):
            raise ValueError("Transition must fit both neighboring shots")
        style = shot.get("transition_style", "dissolve" if transition else "cut")
        if not isinstance(style, str) or (style not in TRANSITIONS if transition else style != "cut"):
            raise ValueError("Choose a supported transition style matching its frame duration")
        if not isinstance(shot["grade"], str) or shot["grade"] not in GRADES:
            raise ValueError("Use a supported grade")
        if "crop_keyframes" in shot and shot["framing"] != "guided-crop":
            raise ValueError("Crop keyframes require guided-crop framing")
        validate_crop_keyframes(shot["framing"], shot.get("crop_keyframes"), frames)
        asset = _asset(shot["asset"], manifest.parent, yt.VIDEO_SUFFIXES)
        purpose = yt._string(shot["purpose"], "editorial purpose", 160)
        shots.append(
            {
                **shot,
                "asset": asset,
                "start_frame": start,
                "frames": frames,
                "purpose": purpose,
                "transition_style": style,
            }
        )
        total += frames - transition
    if not fps <= total <= 60 * fps:
        raise ValueError("Timeline must last one to sixty seconds")
    narration = plan["narration"]
    if narration is not None:
        if not isinstance(narration, dict) or set(narration) != {"asset", "direction", "language"}:
            raise ValueError("Narration requires asset, direction and language")
        if narration["direction"] not in DIRECTIONS:
            raise ValueError("Choose an explicit narration direction")
        narration = {
            **narration,
            "asset": _asset(narration["asset"], manifest.parent, yt.AUDIO_SUFFIXES),
            "language": yt._string(narration["language"], "narration language", 32),
        }
    return {
        "shots": shots,
        "format": plan["format"],
        "frames": total,
        "fps": fps,
        "width": width,
        "height": height,
        "narration": narration,
        "manifest_sha256": hashlib.sha256(raw).hexdigest(),
    }


def _copy(asset: dict, target: Path, maximum: int) -> int:
    total = 0
    digest = hashlib.sha256()
    with asset["path"].open("rb") as src, target.open("xb") as dst:
        while chunk := src.read(1024 * 1024):
            total += len(chunk)
            if total > maximum:
                raise ValueError("Timeline asset byte budget exceeded")
            digest.update(chunk)
            dst.write(chunk)
    if not total or digest.hexdigest() != asset["sha256"]:
        raise ValueError("Timeline asset changed; re-review source")
    return total


def _public_asset(asset: dict) -> dict:
    return {k: v for k, v in asset.items() if k != "path"}


def _verify_native_hd(ffprobe: Path, source: Path, info: dict, width: int, height: int) -> int:
    """Require real full-resolution CFR 60 material; never enlarge/duplicate SD input.

    Timestamp regularity is technical verification, not proof of the original
    camera provenance or that every scene pixel changes.
    """
    video = info["video"]
    if video["width"] < width or video["height"] < height:
        raise ValueError("HD timeline requires source resolution at least the target; no upscaling")
    if info["duration"] > 60.05:
        raise ValueError("HD timeline accepts bounded source clips up to 60 seconds")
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
    stream = result["streams"][0]
    if Fraction(stream["avg_frame_rate"]) != 60:
        raise ValueError("HD timeline requires actual 60 fps source clips; no frame duplication")
    base = Fraction(stream["time_base"])
    rows = result.get("frames", [])
    if not 1 <= len(rows) <= 3600 or not 0 < base <= Fraction(1, 60):
        raise ValueError("Invalid native 60 fps source frame inventory")
    pts = [int(row["best_effort_timestamp"]) for row in rows]
    # Strictly increasing frame times, aligned to a 60 Hz clock within
    # one source timestamp tick (for millisecond-based containers).
    if any(b <= a for a, b in zip(pts, pts[1:])) or any(
        abs((q - pts[0]) * base - Fraction(j, 60)) > base for j, q in enumerate(pts)
    ):
        raise ValueError("HD source has irregular timestamps; no variable-rate duplication")
    return len(pts)


def render(manifest: Path, output: Path, ffmpeg: Path, ffprobe: Path) -> dict:
    plan = read_timeline(manifest)
    ffmpeg, ffprobe = yt._tool(ffmpeg, "ffmpeg"), yt._tool(ffprobe, "ffprobe")
    output = output.absolute()
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a fresh output directory")
    output = output.parent.resolve(strict=True) / output.name
    output.mkdir()
    try:
        with TemporaryDirectory(prefix=".timeline-", dir=output) as tmp:
            work = Path(tmp)
            width, height, fps = get_profile(plan["format"])
            inputs = []
            filters = []
            paths = {}
            checked_hd = {}
            checked_guided = set()
            size_budget = yt.MAX_BYTES
            total_frames = 0
            current = ""
            records = []
            for i, shot in enumerate(plan["shots"]):
                asset = shot["asset"]
                key = (asset["file"], asset["sha256"])
                if key not in paths:
                    dest = work / f"source-{i:02d}{asset['path'].suffix.lower()}"
                    size_budget -= _copy(asset, dest, size_budget)
                    paths[key] = dest
                source = paths[key]
                info = yt.probe(ffprobe, source)
                if info["video"].get("sample_aspect_ratio") not in (None, "N/A", "1:1"):
                    raise ValueError("Convert anamorphic footage to square pixels first")
                if fps == 60:
                    if key not in checked_hd:
                        checked_hd[key] = _verify_native_hd(ffprobe, source, info, width, height)
                    if shot["start_frame"] + shot["frames"] > checked_hd[key]:
                        raise ValueError("Shot exceeds actual native source frames")
                if (shot["start_frame"] + shot["frames"]) / fps > info["duration"] + 0.001:
                    raise ValueError("Shot exceeds source duration")
                inputs += [
                    "-protocol_whitelist",
                    "file",
                    "-format_whitelist",
                    "mov,matroska,webm",
                    "-threads",
                    "2",
                    *(["-noautorotate"] if shot["framing"] == "guided-crop" else []),
                    "-i",
                    str(source),
                ]
                crop_size = None
                if shot["framing"] == "guided-crop":
                    if key not in checked_guided:
                        _check_guided_orientation(ffprobe, source)
                        checked_guided.add(key)
                    framing, crop_size = _guided_crop(info["video"], width, height, fps, shot["crop_keyframes"])
                elif shot["framing"] == "fit":
                    framing = f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2"
                else:
                    framing = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
                filters.append(
                    f"[{i}:v:0]setpts=PTS-STARTPTS,fps={fps},trim=start_frame={shot['start_frame']}:end_frame={shot['start_frame'] + shot['frames']},"
                    f"setpts=PTS-STARTPTS,{framing},setsar=1,format=yuv420p{GRADES[shot['grade']]},fps={fps},settb=1/{fps}[s{i}]"
                )
                transition = shot["transition_frames"]
                if i:
                    if transition:
                        filters.append(
                            f"[{current}][s{i}]xfade=transition={TRANSITIONS[shot['transition_style']]}:duration={transition / fps:.9f}:offset={(total_frames - transition) / fps:.9f},fps={fps},format=yuv420p,settb=1/{fps}[t{i}]"
                        )
                    else:
                        filters.append(f"[{current}][s{i}]concat=n=2:v=1:a=0,fps={fps},settb=1/{fps}[t{i}]")
                    current = f"t{i}"
                else:
                    current = "s0"
                records.append(
                    {**shot, "asset": _public_asset(asset), "timeline_start_frame": total_frames - transition,
                     **({"crop_source_pixels": crop_size} if crop_size is not None else {})}
                )
                total_frames += shot["frames"] - transition
            duration = total_frames / fps
            narration = plan["narration"]
            audio_map = ["-an"]
            if narration:
                asset = narration["asset"]
                voice = work / ("narration" + asset["path"].suffix.lower())
                _copy(asset, voice, min(yt.MAX_AUDIO_BYTES, size_budget))
                audio_info = json.loads(
                    yt._run(
                        ffprobe,
                        [
                            "-v",
                            "error",
                            "-protocol_whitelist",
                            "file",
                            "-format_whitelist",
                            "wav,flac,mp3,mov",
                            "-show_entries",
                            "format=duration:stream=codec_type",
                            "-of",
                            "json",
                            str(voice),
                        ],
                        timeout=30,
                    )
                )
                audio_duration = yt._number(float(audio_info["format"]["duration"]), "narration duration")
                if not 0 < audio_duration <= duration + 0.02 or not any(
                    stream.get("codec_type") == "audio" for stream in audio_info.get("streams", [])
                ):
                    raise ValueError("Narration must fit the complete timeline; never truncate speech")
                # Source sound deliberately omitted: a reviewed voice track only.
                i = len(plan["shots"])
                inputs += ["-protocol_whitelist", "file", "-format_whitelist", "wav,flac,mp3,mov", "-i", str(voice)]
                filters.append(
                    f"[{i}:a:0]aresample=48000,loudnorm=I=-16:LRA=9:TP=-1.5,aresample=48000,apad,atrim=duration={duration:.9f}[voice]"
                )
                audio_map = ["-map", "[voice]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
            target = work / "film.mp4"
            yt._run(
                ffmpeg,
                [
                    "-nostdin",
                    "-v",
                    "error",
                    "-n",
                    *inputs,
                    "-filter_complex_threads",
                    "2",
                    "-filter_complex",
                    ";".join(filters),
                    "-map",
                    f"[{current}]",
                    *audio_map,
                    "-map_metadata",
                    "-1",
                    "-map_chapters",
                    "-1",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "fast",
                    "-crf",
                    "18",
                    "-pix_fmt",
                    "yuv420p",
                    "-r",
                    str(fps),
                    "-threads",
                    "2",
                    "-t",
                    f"{duration:.9f}",
                    "-movflags",
                    "+faststart",
                    str(target),
                ],
                timeout=max(90, int(duration * (18 if fps == 60 else 12))),
            )
            info = yt.probe(ffprobe, target)
            if (
                (info["video"]["width"], info["video"]["height"]) != (width, height)
                or abs(info["duration"] - duration) > 0.08
                or info["audio"] != bool(narration)
            ):
                raise ValueError("Rendered timeline does not match intended stream and duration")
            frames = yt._run(
                ffprobe,
                [
                    "-v",
                    "error",
                    "-protocol_whitelist",
                    "file",
                    "-format_whitelist",
                    "mov",
                    "-select_streams",
                    "v:0",
                    "-count_frames",
                    "-show_entries",
                    "stream=nb_read_frames,avg_frame_rate",
                    "-of",
                    "json",
                    str(target),
                ],
                timeout=90,
            )
            encoded = json.loads(frames)["streams"][0]
            if int(encoded["nb_read_frames"]) != total_frames or Fraction(encoded["avg_frame_rate"]) != fps:
                raise ValueError("Rendered frame count differs from editorial timeline")
            yt._run(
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
                    "-i",
                    str(target),
                    "-f",
                    "null",
                    "-",
                ],
                timeout=90,
            )
            report = {
                "version": 1,
                "manifest_sha256": plan["manifest_sha256"],
                "shots": records,
                "frames": total_frames,
                "duration": duration,
                "fps": fps,
                "width": width,
                "height": height,
                "format": plan["format"],
                "sha256": yt.sha256(target),
                "source_audio": "omitted",
                "narration": {**narration, "asset": _public_asset(narration["asset"])} if narration else None,
                "narration_loudness_target_lufs": -16 if narration else None,
                "uploaded": False,
            }
            if plan["format"] in ("vertical", "vertical-hd", "landscape-hd"):
                sheet = work / "contact.png"
                if fps == 60:
                    yt.make_contact_sheet(
                        ffmpeg,
                        target,
                        duration,
                        sheet,
                        fps=fps,
                        exact_frames=total_frames,
                        vertical=plan["format"] == "vertical-hd",
                    )
                else:
                    yt.make_contact_sheet(ffmpeg, target, duration, sheet)
                report["contact_sheet_sha256"] = yt.sha256(sheet)
                sheet.rename(output / "contact.png")
            target.rename(output / "film.mp4")
            (output / "review.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            return report
    except BaseException:
        shutil.rmtree(output)
        raise

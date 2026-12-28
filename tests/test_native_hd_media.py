"""Actual native full-HD 60fps motion and timeline, with strict source gates."""

import json
import shutil
from pathlib import Path

import pytest

from freefall import editorial_timeline as ed, motion_graphics as mg, youtube_workflow as yt
from freefall.raw_video import encode_frames


def key(frame, x, y, *, opacity=1):
    return dict(frame=frame, x=x, y=y, scale=1, rotation=0, opacity=opacity, ease="smooth")


def scene():
    return dict(
        version=1,
        format="vertical-hd",
        frames=60,
        background="#12202B",
        layers=[
            dict(
                kind="rect",
                width=680,
                height=360,
                radius=30,
                color="#76DCD6",
                keyframes=[key(0, 540, 350), key(59, 540, 1500)],
            ),
            dict(
                kind="text",
                text="Native motion",
                font=None,
                size=76,
                color="#FFFFFF",
                keyframes=[key(0, 540, 200, opacity=0), key(59, 540, 200)],
            ),
            dict(
                kind="counter",
                start=0,
                end=600,
                prefix="",
                suffix=" frames",
                font=None,
                size=60,
                color="#FFFFFF",
                keyframes=[key(0, 540, 950), key(59, 540, 950)],
            ),
        ],
    )


def tools():
    paths = [shutil.which(x) for x in ("ffmpeg", "ffprobe")]
    if not all(paths):
        pytest.skip("Local FFmpeg required")
    return tuple(Path(x) for x in paths)


def test_hd_manifest_and_native_frame_pixels(tmp_path):
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(scene()))
    plan = mg.read_scene(p)
    assert plan["fps"] == 60
    prepared = [mg._prepare(x) for x in plan["layers"]]
    a, b = (mg.compose(plan, prepared, f) for f in [0, 59])
    assert a.size == b.size == (1080, 1920)
    assert a.getpixel((540, 350)) == (118, 220, 214) and b.getpixel((540, 350)) == (18, 32, 43)
    assert a.tobytes() != b.tobytes()


def test_actual_full_hd_60fps_and_native_timeline(tmp_path):
    ffmpeg, ffprobe = tools()
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(scene()))
    out = tmp_path / "motion"
    result = mg.render(p, out, ffmpeg, ffprobe)
    assert result["frames"] == 60 and result["fps"] == 60 and result["duration"] == 1
    assert (result["width"], result["height"]) == (1080, 1920)
    assert result["encoder"] == "streamed-rgb" and result["temporary_frame_bytes"] == 0
    assert result["streamed_frame_bytes"] == 1080 * 1920 * 3 * 60
    clip = tmp_path / "motion.mp4"
    shutil.copyfile(out / "motion.mp4", clip)
    asset = dict(
        file=clip.name, sha256=yt.sha256(clip), rights="owned", rights_note="Synthetic native 60fps motion fixture"
    )
    shots = [
        dict(
            asset=asset,
            frames=40,
            start_frame=0,
            transition_frames=0,
            framing="fit",
            grade="neutral",
            purpose="opening",
        ),
        dict(
            asset=asset,
            frames=40,
            start_frame=20,
            transition_frames=10,
            transition_style="diagonal",
            framing="fit",
            grade="neutral",
            purpose="detail",
        ),
    ]
    f = tmp_path / "timeline.json"
    f.write_text(json.dumps(dict(version=1, format="vertical-hd", shots=shots, narration=None)))
    film = ed.render(f, tmp_path / "film", ffmpeg, ffprobe)
    assert film["frames"] == 70 and film["fps"] == 60
    assert (film["width"], film["height"]) == (1080, 1920)
    assert film["sha256"] == yt.sha256(tmp_path / "film" / "film.mp4")
    assert film["contact_sheet_sha256"] == yt.sha256(tmp_path / "film" / "contact.png")


def test_hd_sources_cannot_be_artificially_upscaled_or_retimed(monkeypatch):
    with pytest.raises(ValueError, match="no upscaling"):
        ed._verify_native_hd(
            Path("ffprobe"), Path("a"), dict(video=dict(width=720, height=1280), duration=1), 1080, 1920
        )
    result = dict(streams=[dict(avg_frame_rate="30/1", time_base="1/15360")], frames=[{"best_effort_timestamp": 0}])
    monkeypatch.setattr(yt, "_run", lambda *a, **k: json.dumps(result).encode())
    info = dict(video=dict(width=1080, height=1920), duration=1)
    with pytest.raises(ValueError, match="no frame duplication"):
        ed._verify_native_hd(Path("ffprobe"), Path("a"), info, 1080, 1920)
    result["streams"][0]["avg_frame_rate"] = "60/1"
    result["frames"] = [{"best_effort_timestamp": 0}, {"best_effort_timestamp": 256}, {"best_effort_timestamp": 1024}]
    with pytest.raises(ValueError, match="irregular timestamps"):
        ed._verify_native_hd(Path("ffprobe"), Path("a"), info, 1080, 1920)


def test_raw_encoder_rejects_wrong_frame_without_hanging(tmp_path):
    ffmpeg, _ = tools()
    with pytest.raises(ValueError, match="Unexpected native RGB frame"):
        encode_frames(ffmpeg, tmp_path / "bad.mp4", 1080, 1920, 60, 60, [b"not-a-frame"], timeout=5)

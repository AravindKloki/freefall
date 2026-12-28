"""Actual cross-cut, dissolve and narration timeline through native FFmpeg."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from freefall import editorial_timeline as ed
from freefall import youtube_workflow as yt


@pytest.fixture
def project(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Local FFmpeg required")
    for name, color in (("a.mp4", "red"), ("b.mp4", "blue")):
        subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color={color}:s=320x180:r=30",
                "-t",
                "2",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                str(tmp_path / name),
            ],
            check=True,
            timeout=30,
        )
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=600:sample_rate=48000",
            "-t",
            "2",
            str(tmp_path / "voice.wav"),
        ],
        check=True,
        timeout=30,
    )

    def asset(name):
        return {
            "file": name,
            "sha256": yt.sha256(tmp_path / name),
            "rights": "owned",
            "rights_note": "Synthetic fixture",
        }

    def shot(name, transition):
        return {
            "asset": asset(name),
            "start_frame": 0,
            "frames": 45,
            "transition_frames": transition,
            "framing": "center-crop",
            "grade": "studio",
            "purpose": "Test cut",
        }

    data = {
        "version": 1,
        "format": "vertical",
        "shots": [shot("a.mp4", 0), shot("b.mp4", 9), shot("a.mp4", 0)],
        "narration": {"asset": asset("voice.wav"), "direction": "confident", "language": "en"},
    }
    return data, tmp_path, Path(ffmpeg), Path(ffprobe)


def save(data, root):
    manifest = root / "timeline.json"
    manifest.write_text(json.dumps(data))
    return manifest


def test_actual_timeline(project):
    data, root, ffmpeg, ffprobe = project
    manifest = save(data, root)
    result = ed.render(manifest, root / "out", ffmpeg, ffprobe)
    assert result["frames"] == 126
    assert result["duration"] == 4.2
    assert result["shots"][1]["timeline_start_frame"] == 36
    assert result["shots"][2]["timeline_start_frame"] == 81
    assert result["narration"]["direction"] == "confident"
    assert result["sha256"] == yt.sha256(root / "out" / "film.mp4")
    assert result["contact_sheet_sha256"] == yt.sha256(root / "out" / "contact.png")
    assert not result["uploaded"]
    assert yt.sha256(root / "a.mp4") == data["shots"][0]["asset"]["sha256"]
    with pytest.raises(ValueError, match="fresh"):
        ed.render(manifest, root / "out", ffmpeg, ffprobe)


@pytest.mark.parametrize(
    "field,value", [("transition_frames", 16), ("frames", True), ("framing", "arbitrary"), ("grade", "shell")]
)
def test_invalid_timeline(project, field, value):
    data, root, _, _ = project
    data["shots"][1][field] = value
    with pytest.raises(ValueError):
        ed.read_timeline(save(data, root))


def test_hash_mismatch_cleanup(project):
    data, root, ffmpeg, ffprobe = project
    data["shots"][0]["asset"]["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="changed"):
        ed.render(save(data, root), root / "out", ffmpeg, ffprobe)
    assert not (root / "out").exists()


def test_no_path_escape(project):
    data, root, _, _ = project
    data["shots"][0]["asset"]["file"] = "../a.mp4"
    with pytest.raises(ValueError, match="direct"):
        ed.read_timeline(save(data, root))


def test_cut_then_dissolve_in_landscape_without_voice(project):
    data, root, ffmpeg, ffprobe = project
    data["format"] = "landscape"
    data["narration"] = None
    data["shots"][1]["transition_frames"] = 0
    data["shots"][2]["transition_frames"] = 6
    data["shots"][0]["framing"] = "fit"
    data["shots"][0]["grade"] = "neutral"
    data["shots"][1]["grade"] = "cinematic"
    result = ed.render(save(data, root), root / "out", ffmpeg, ffprobe)
    assert result["frames"] == 129 and result["narration"] is None
    info = yt.probe(ffprobe, root / "out" / "film.mp4")
    assert not info["audio"] and info["video"]["width"] == 1280


def test_narration_not_truncated(project):
    data, root, ffmpeg, ffprobe = project
    for shot in data["shots"]:
        shot["frames"] = 15
        shot["transition_frames"] = 0
    with pytest.raises(ValueError, match="never truncate"):
        ed.render(save(data, root), root / "out", ffmpeg, ffprobe)
    assert not (root / "out").exists()


def test_menu_cancel_preserves_source(project, monkeypatch, capsys):
    from freefall.windows_workflow import editorial_timeline_menu

    data, root, ffmpeg, ffprobe = project
    answers = iter([str(save(data, root)), str(ffmpeg), str(ffprobe), str(root / "out"), "NO"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    editorial_timeline_menu()
    assert "Cancelled" in capsys.readouterr().out
    assert not (root / "out").exists()


@pytest.mark.parametrize("style", ["custom", "fade;movie=http://ex", "cut"])
def test_reject_untrusted_transition_style(project, style):
    data, root, _, _ = project
    data["shots"][1]["transition_style"] = style
    with pytest.raises(ValueError, match="transition style"):
        ed.read_timeline(save(data, root))

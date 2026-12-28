"""Offline regression coverage for the actual Shorts production entry point."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from freefall import windows_workflow
from freefall import youtube_workflow as yt


def plan():
    return {
        "source": "source.mp4",
        "source_url": "https://example.com/owned-video",
        "rights": "owned",
        "rights_note": "Synthetic color test generated locally.",
        "audio_rights_confirmed": True,
        "made_for_kids": False,
        "contains_synthetic_media": False,
        "clips": [
            {"start": 0, "duration": 1, "title": "First clip", "description": "Synthetic test"},
            {"start": 1, "duration": 1.5, "title": "Second clip", "description": "Second test"},
        ],
    }


def write_plan(directory, data):
    manifest = directory / "plan.json"
    manifest.write_text(json.dumps(data), encoding="utf-8")
    return manifest


@pytest.fixture
def manifest(tmp_path):
    (tmp_path / "source.mp4").write_bytes(b"not actual media")
    return write_plan(tmp_path, plan())


@pytest.mark.parametrize(
    "key,value",
    [
        ("rights", "unknown"),
        ("audio_rights_confirmed", False),
        ("made_for_kids", "false"),
        ("contains_synthetic_media", None),
        ("source", "../source.mp4"),
        ("source", "https://example.com/test.mp4"),
        ("source", "C:\\test.mp4"),
        ("source_url", "http://example.com/test"),
        ("source_url", "https://user:password@example.com/test"),
        ("clips", []),
        ("clips", [{"start": -1, "duration": 3, "title": "a", "description": "b"}]),
        ("clips", [{"start": 0, "duration": 181, "title": "a", "description": "b"}]),
        ("clips", [{"start": True, "duration": 2, "title": "a", "description": "b"}]),
        ("clips", [{"start": 0, "duration": float("nan"), "title": "a", "description": "b"}]),
        ("clips", [{"start": 0, "duration": 3, "title": "<a>", "description": "b"}]),
    ],
)
def test_invalid_plan(manifest, key, value):
    data = plan()
    data[key] = value
    write_plan(manifest.parent, data)
    with pytest.raises((ValueError, FileNotFoundError)):
        yt.read_plan(manifest)


def test_duplicate_fields(manifest):
    manifest.write_text('{"source":"source.mp4","source":"other.mp4"}')
    with pytest.raises(ValueError, match="Duplicate"):
        yt.read_plan(manifest)


def test_oversize(manifest):
    manifest.write_bytes(b" " * 65537)
    with pytest.raises(ValueError, match="64 KiB"):
        yt.read_plan(manifest)


def test_provenance_not_downloaded(manifest):
    assert yt.read_plan(manifest)["source"] == manifest.parent / "source.mp4"


def test_guidance_is_scoped():
    assert "private drafts" in yt.youtube_guidance("Make YouTube Shorts")
    assert not yt.youtube_guidance("Model a car")


def test_menu_cancel(manifest):
    with (
        patch("builtins.input", side_effect=[str(manifest), "ffmpeg.exe", "ffprobe.exe", "out", "no"]),
        patch("freefall.youtube_workflow.produce") as produce,
    ):
        windows_workflow.youtube_menu()
    produce.assert_not_called()


@pytest.fixture
def media(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Trusted system FFmpeg and FFprobe required for native integration")
    source = tmp_path / "source.mp4"
    # Entirely invented moving color pattern and generated silence.
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=48000:cl=stereo",
            "-t",
            "3",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            "-c:a",
            "aac",
            str(source),
        ],
        check=True,
        timeout=30,
    )
    return write_plan(tmp_path, plan()), Path(ffmpeg), Path(ffprobe)


def test_actual_two_clips_and_menu(media, capsys):
    manifest, ffmpeg, ffprobe = media
    output = manifest.parent / "new-output"
    original = yt.sha256(manifest.parent / "source.mp4")
    with patch(
        "builtins.input", side_effect=["8", str(manifest), str(ffmpeg), str(ffprobe), str(output), "CREATE", "q"]
    ):
        assert windows_workflow.menu(Path("unused.exe")) == 0
    assert "Verified 2 local clips" in capsys.readouterr().out
    report = json.loads((output / "review.json").read_text())
    assert not report["uploaded"] and not report["network_used"]
    assert len(report["clips"]) == 2
    assert report["source_sha256"] == original == yt.sha256(manifest.parent / "source.mp4")
    for clip in report["clips"]:
        path = output / clip["file"]
        assert yt.sha256(path) == clip["sha256"]
        assert (clip["width"], clip["height"]) == (720, 1280)
        assert clip["metadata"]["status"]["privacyStatus"] == "private"
        assert yt.probe(ffprobe, path)["audio"]
    with pytest.raises(ValueError, match="already exists"):
        yt.produce(manifest, output, ffmpeg, ffprobe)


def test_range_failure_cleans_outputs(media):
    manifest, ffmpeg, ffprobe = media
    data = plan()
    data["clips"][1]["start"] = 50
    write_plan(manifest.parent, data)
    output = manifest.parent / "invalid"
    with pytest.raises(ValueError, match="exceeds"):
        yt.produce(manifest, output, ffmpeg, ffprobe)
    assert not output.exists()


def test_encode_failure_no_false_success(media):
    manifest, ffmpeg, ffprobe = media
    output = manifest.parent / "failure"
    original = yt._run

    def fail_encode(exe, args, *, timeout):
        if exe.name == "ffmpeg":
            raise ValueError("fixture failure")
        return original(exe, args, timeout=timeout)

    with patch.object(yt, "_run", side_effect=fail_encode), pytest.raises(ValueError, match="fixture failure"):
        yt.produce(manifest, output, ffmpeg, ffprobe)
    assert not output.exists()


def test_automatic_split(media):
    manifest, ffmpeg, ffprobe = media
    data = plan()
    del data["clips"]
    data["auto_split"] = {"seconds": 1.4, "title": "Owned video", "description": "Local synthetic footage"}
    write_plan(manifest.parent, data)
    out = manifest.parent / "automatic"
    report = yt.produce(manifest, out, ffmpeg, ffprobe)
    assert len(report["clips"]) == 2  # do not discard the final 0.2 seconds
    assert report["clips"][0]["metadata"]["snippet"]["title"] == "Owned video (Part 1)"
    assert sum(c["duration"] for c in report["clips"]) == pytest.approx(3, abs=0.15)


def test_automatic_split_budget():
    with pytest.raises(ValueError, match="exceeds 20"):
        yt.expand_split({"seconds": 1, "title": "a", "description": "b"}, 21)


def test_scene_snap_keeps_all_footage():
    params = dict(seconds=30, title="Scenes", description="Test")
    clips = yt.expand_split(params, 90, (28, 31, 58, 62, 89.8))
    assert [c["start"] for c in clips] == [0, 31, 58]
    assert sum(c["duration"] for c in clips) == 90
    assert all(1 <= c["duration"] <= 180 for c in clips)
    large = yt.expand_split(dict(params, seconds=179), 359, (174, 181))
    assert all(1 <= c["duration"] <= 180 for c in large)


def test_scene_aware_native(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Native FFmpeg and FFprobe required")
    source = tmp_path / "source.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x180:r=24:d=2",
            "-f",
            "lavfi",
            "-i",
            "color=c=white:s=320x180:r=24:d=2",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            str(source),
        ],
        timeout=30,
        check=True,
    )
    data = plan()
    del data["clips"]
    data["auto_split"] = {"seconds": 2.5, "scene_aware": True, "title": "Scene", "description": "Synthetic"}
    manifest = write_plan(tmp_path, data)
    report = yt.produce(manifest, tmp_path / "shots", Path(ffmpeg), Path(ffprobe))
    assert report["detected_scene_times"] == pytest.approx([2], abs=0.1)
    assert report["clips"][1]["source_start"] == pytest.approx(2, abs=0.1)
    assert sum(clip["source_duration"] for clip in report["clips"]) == pytest.approx(4)


@pytest.mark.parametrize(
    "cues",
    [
        [{"start_ms": 0, "end_ms": 1001, "text": "Too long"}],
        [{"start_ms": 0, "end_ms": 800, "text": "{\\pos(0,0)}"}],
        [{"start_ms": 0, "end_ms": 800, "text": "<b>markup</b>"}],
        [{"start_ms": 0, "end_ms": 800, "text": "line\nline\nline"}],
        [{"start_ms": 0, "end_ms": 800, "text": "first"}, {"start_ms": 700, "end_ms": 900, "text": "second"}],
        [{"start_ms": True, "end_ms": 800, "text": "invalid"}],
    ],
)
def test_invalid_captions(cues):
    with pytest.raises(ValueError, match="Caption"):
        yt.validate_captions(cues, 1)


def test_srt_unicode_and_timecodes():
    captions = yt.validate_captions([{"start_ms": 123, "end_ms": 1500, "text": "வணக்கம்"}], 2)
    assert yt.caption_srt(captions) == "1\n00:00:00,123 --> 00:00:01,500\nவணக்கம்\n"


def test_actual_burned_caption_and_sidecar(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("Native FFmpeg and FFprobe required")
    filters = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True, check=True)
    if " subtitles " not in filters.stdout:
        pytest.skip("FFmpeg libass subtitles filter not present")
    source = tmp_path / "source.mp4"
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=320x180:r=24:d=2",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            str(source),
        ],
        check=True,
        timeout=30,
    )
    data = plan()
    data["clips"] = [
        {
            "start": 0,
            "duration": 2,
            "title": "Test",
            "description": "Synthetic caption test",
            "captions": [{"start_ms": 400, "end_ms": 1600, "text": "LOCAL SHORTS"}],
            "burn_captions": True,
        }
    ]
    manifest = write_plan(tmp_path, data)
    output = tmp_path / "captioned"
    report = yt.produce(manifest, output, Path(ffmpeg), Path(ffprobe))
    clip = report["clips"][0]
    assert clip["captions_burned"] and clip["caption_count"] == 1
    assert clip["caption_sha256"] == yt.sha256(output / clip["caption_file"])
    assert "00:00:00,400 --> 00:00:01,600" in (output / clip["caption_file"]).read_text()

    def pixels(t):
        return subprocess.run(
            [
                ffmpeg,
                "-v",
                "error",
                "-ss",
                str(t),
                "-i",
                str(output / clip["file"]),
                "-frames:v",
                "1",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "gray",
                "-",
            ],
            capture_output=True,
            check=True,
            timeout=20,
        ).stdout

    # Look at decoded frames, not only metadata: visible whites appear during
    # the cue and are absent before and after.
    assert sum(v > 180 for v in pixels(0.1)) < 50
    assert sum(v > 180 for v in pixels(0.9)) > 100
    assert sum(v > 180 for v in pixels(1.9)) < 50


def test_quick_file_path_through_real_menu(media, capsys):
    manifest, ffmpeg, ffprobe = media
    source = manifest.parent / "source.mp4"
    output = manifest.parent / "quick"
    original = yt.sha256(source)
    with patch(
        "builtins.input",
        side_effect=[
            "9",
            str(source),
            str(output),
            str(ffmpeg),
            str(ffprobe),
            "2",
            "Local demo",
            "Original source",
            "owned",
            "Synthetic fixture",
            "YES",
            "NO",
            "NO",
            "NO",
            "",
            "CREATE",
            "q",
        ],
    ):
        assert windows_workflow.menu(Path("unused.exe")) == 0
    assert "Verified 2 local clips" in capsys.readouterr().out
    assert yt.sha256(source) == original
    report = json.loads((output / "review.json").read_text())
    assert len(report["clips"]) == 2 and report["source_sha256"] == original


def test_quick_path_rejects_nonlocal():
    with pytest.raises(ValueError, match="absolute local"):
        yt.produce_local_file(
            Path("https://example.com/clip.mp4"),
            Path("unused"),
            Path("unused"),
            Path("unused"),
            seconds=30,
            title="test",
            description="test",
            rights="owned",
            rights_note="test",
            audio_rights_confirmed=True,
            made_for_kids=False,
            contains_synthetic_media=False,
        )


def add_background(manifest, ffmpeg):
    bed = manifest.parent / "original-effect.wav"
    subprocess.run(
        [
            str(ffmpeg),
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:sample_rate=48000",
            "-t",
            "0.7",
            str(bed),
        ],
        check=True,
        timeout=30,
    )
    data = json.loads(manifest.read_text())
    data["background_audio"] = {
        "file": bed.name,
        "sha256": yt.sha256(bed),
        "rights": "owned",
        "rights_note": "Synthetic test tone only, created locally.",
        "gain_db": -20,
    }
    write_plan(manifest.parent, data)
    return bed


def test_background_audio_real_mix(media):
    manifest, ffmpeg, ffprobe = media
    bed = add_background(manifest, ffmpeg)
    report = yt.produce(manifest, manifest.parent / "mixed", ffmpeg, ffprobe)
    assert report["background_audio"]["sha256"] == yt.sha256(bed)
    for clip in report["clips"]:
        target = manifest.parent / "mixed" / clip["file"]
        assert yt.probe(ffprobe, target)["audio"]
        raw = subprocess.check_output(
            [str(ffmpeg), "-v", "error", "-i", str(target), "-map", "0:a:0", "-f", "s16le", "-ac", "1", "-"]
        )
        from array import array

        samples = array("h", raw)
        assert max(abs(x) for x in samples) > 50
    assert bed.exists()


def test_background_audio_mutation(media):
    manifest, ffmpeg, ffprobe = media
    bed = add_background(manifest, ffmpeg)
    bed.write_bytes(b"changed")
    output = manifest.parent / "changed"
    with pytest.raises(ValueError, match="SHA-256"):
        yt.produce(manifest, output, ffmpeg, ffprobe)
    assert not output.exists()


@pytest.mark.parametrize(
    "key,value",
    [
        ("file", "../original-effect.wav"),
        ("file", "https://example.com/file.wav"),
        ("rights", "unknown"),
        ("gain_db", 100),
        ("gain_db", True),
        ("sha256", "bad"),
    ],
)
def test_bad_background_spec(manifest, key, value):
    bed = manifest.parent / "original-effect.wav"
    bed.write_bytes(b"placeholder")
    data = plan()
    data["background_audio"] = {
        "file": bed.name,
        "sha256": yt.sha256(bed),
        "rights": "owned",
        "rights_note": "Fixture",
        "gain_db": -22,
    }
    data["background_audio"][key] = value
    write_plan(manifest.parent, data)
    with pytest.raises((ValueError, FileNotFoundError)):
        yt.read_plan(manifest)


def test_contact_sheet_from_real_output(media):
    import struct

    manifest, ffmpeg, ffprobe = media
    data = plan()
    data["contact_sheet"] = True
    write_plan(manifest.parent, data)
    output = manifest.parent / "with-sheets"
    report = yt.produce(manifest, output, ffmpeg, ffprobe)
    for clip in report["clips"]:
        sheet = output / clip["contact_sheet_file"]
        assert yt.sha256(sheet) == clip["contact_sheet_sha256"]
        header = sheet.read_bytes()[:24]
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", header[16:24]) == (540, 640)


def test_contact_sheet_requires_boolean(manifest):
    data = plan()
    data["contact_sheet"] = "yes"
    write_plan(manifest.parent, data)
    with pytest.raises(ValueError, match="boolean"):
        yt.read_plan(manifest)

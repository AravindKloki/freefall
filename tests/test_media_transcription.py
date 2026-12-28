"""Native media extraction with an explicitly synthetic recognizer fixture."""

from __future__ import annotations

import asyncio
import json
import shutil
import struct
import subprocess
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from freefall.audio.languages import LANGUAGES, language_name
from freefall import media_transcription as mt
from freefall import youtube_workflow as yt


def test_broad_language_routing():
    assert len(LANGUAGES) == 100
    assert language_name("ta-IN") == "Tamil" and language_name("ml") == "Malayalam"
    assert language_name("te") == "Telugu" and language_name("kn") == "Kannada"
    assert mt.caption_spec({"model": "whisper:small", "language": "ta-IN"})["language"] == "ta"
    assert mt.caption_spec({"model": "whisper:turbo", "language": "auto"})["language"] == ""
    with pytest.raises(ValueError):
        mt.caption_spec({"model": "whisper:small", "language": "yue"})
    assert mt.caption_spec({"model": "whisper:turbo", "language": "yue"})["language"] == "yue"


@pytest.mark.parametrize("model,lang", [("parakeet:v3", "ta"), ("whisper:small", "zz"), ("cloud:asr", "auto")])
def test_reject_bad_profile(model, lang):
    with pytest.raises(ValueError):
        mt.caption_spec({"model": model, "language": lang})


def test_silence_no_invented_caption():
    adapter = AsyncMock()
    result = asyncio.run(mt.draft_pcm(bytes(32000), {"model": "whisper:small", "language": "ta"}, adapter))
    assert result["requires_review"] and not result["captions"]
    adapter.transcribe.assert_not_called()


def test_chunk_offsets_and_safe_unicode():
    adapter = AsyncMock()
    adapter.transcribe.side_effect = ["வணக்கம் hello", "மீண்டும் வணக்கம்"]
    # Loud invented samples to exercise the pipeline, not a real speech recording.
    pcm = struct.pack("<h", 1000) * (mt.RATE * 6)
    result = asyncio.run(mt.draft_pcm(pcm, {"model": "whisper:small", "language": ""}, adapter))
    assert result["caption_timing"] if "caption_timing" in result else result["timing"]
    assert [c["start_ms"] for c in result["captions"]] == [0, 5000]
    assert [c["end_ms"] for c in result["captions"]] == [5000, 6000]
    assert result["captions"][0]["text"] == "வணக்கம் hello"
    assert result["language_hint"] == "auto" and result["requires_review"]


@pytest.fixture
def media(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg required")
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
            "testsrc2=size=160x90:rate=24",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=16000",
            "-t",
            "2",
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
    data = {
        "source": "source.mp4",
        "rights": "owned",
        "rights_note": "Original synthetic test tone",
        "audio_rights_confirmed": True,
        "made_for_kids": False,
        "contains_synthetic_media": False,
        "clips": [{"start": 0, "duration": 2, "title": "Test", "description": "Native extraction"}],
        "auto_caption": {"model": "whisper:small", "language": "ta"},
    }
    manifest = tmp_path / "plan.json"
    manifest.write_text(json.dumps(data))
    return manifest, Path(ffmpeg), Path(ffprobe)


def test_real_ffmpeg_extraction_creates_review_drafts(media):
    manifest, ffmpeg, ffprobe = media
    adapter = AsyncMock()
    adapter.transcribe.return_value = "வணக்கம்"
    with (
        patch.object(mt.local_speech, "problem", return_value=None),
        patch.object(mt.local_speech, "LocalTranscription", return_value=adapter) as factory,
    ):
        out = manifest.parent / "output"
        report = yt.produce(manifest, out, ffmpeg, ffprobe)
    factory.assert_called_once_with("whisper:small", "ta")
    assert len(adapter.transcribe.call_args.args[0]) > 30000
    clip = report["clips"][0]
    assert clip["caption_timing"] == "estimated_review_required" and not clip["captions_burned"]
    assert yt.sha256(out / clip["transcript_file"]) == clip["transcript_sha256"]
    data = json.loads((out / clip["transcript_file"]).read_text())
    assert data["requires_review"] and "வணக்கம்" in data["transcript_chunks"][0]["text"]
    assert "வணக்கம்" in (out / clip["caption_file"]).read_text()


def test_model_unavailable_fails_closed(media):
    manifest, ffmpeg, ffprobe = media
    out = manifest.parent / "missing"
    with (
        patch.object(mt.local_speech, "problem", return_value="not installed"),
        pytest.raises(ValueError, match="unavailable"),
    ):
        yt.produce(manifest, out, ffmpeg, ffprobe)
    assert not out.exists()


def test_script_readability_warnings():
    result = mt.caption_quality_warnings(
        [
            {"start_ms": 0, "end_ms": 400, "text": "இது ஒரு சிறிய சோதனை வரி"},
            {"start_ms": 1000, "end_ms": 2500, "text": "日本語字幕サンプル"},
        ]
    )
    assert any("reading speed" in x["message"] for x in result)
    assert any("brief" in x["message"] for x in result)

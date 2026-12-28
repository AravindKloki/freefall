import json
import math
import wave
from array import array

import pytest

from freefall import narration_mix as nm
from freefall.youtube_workflow import sha256


def tone(p, n, amp):
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(array("h", (round(amp * math.sin(i / 23)) for i in range(n))).tobytes())
    return {"file": p.name, "sha256": sha256(p), "rights": "owned", "rights_note": "Original synthetic test"}


def plan(tmp_path):
    a = tone(tmp_path / "speech.wav", 16000, 9000)
    b = tone(tmp_path / "bgm.wav", 48000, 2000)
    p = dict(version=1, fps=60, frames=60, language="en", voice_profile="fixture",
             cues=[dict(start_frame=10, end_frame=35, text="Test", direction="excited", asset=a)],
             music=dict(asset=b, gain_db=0, duck_db=-8), effects=None)
    return p


def save(tmp_path, p):
    f = tmp_path / "plan.json"
    f.write_text(json.dumps(p))
    return f


def test_mix_aligns_cue_and_ducks_music(tmp_path):
    p = plan(tmp_path)
    report = nm.mix(save(tmp_path, p), tmp_path / "out")
    assert report["samples"] == 48000 and report["cues"][0]["actual_samples"] == 16000
    assert report["sha256"] == sha256(tmp_path / "out/narration.wav")
    assert report["music_source_sha256"] == p["music"]["asset"]["sha256"]
    assert report["sample_peak"] <= nm.PEAK_LIMIT and not report["voice_generated"]
    with wave.open(str(tmp_path / "out/narration.wav")) as w:
        data = array("h", w.readframes(48000))
    assert max(abs(x) for x in data[:8000]) < 2100
    assert max(abs(x) for x in data[8000:24000]) > 3000
    with pytest.raises(ValueError, match="fresh"):
        nm.mix(save(tmp_path, p), tmp_path / "out")


@pytest.mark.parametrize("case", ["short", "overlap", "changed", "path", "invalid_gain", "bad_direction"])
def test_malformed_or_changed_cue_is_rejected(tmp_path, case):
    p = plan(tmp_path)
    if case == "short":
        p["cues"][0]["end_frame"] = 12
    elif case == "overlap":
        p["cues"].append(p["cues"][0].copy())
    elif case == "changed":
        (tmp_path / "speech.wav").write_bytes(b"changed")
    elif case == "path":
        p["cues"][0]["asset"]["file"] = "../speech.wav"
    elif case == "invalid_gain":
        p["music"]["gain_db"] = 99
    elif case == "bad_direction":
        p["cues"][0]["direction"] = "arbitrary shell"
    with pytest.raises(ValueError):
        nm.mix(save(tmp_path, p), tmp_path / "out")
    assert not (tmp_path / "out").exists()

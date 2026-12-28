"""Bounded original score synthesis, exact MIDI timing and mixer integration."""

import json
import math
import struct
import wave
from array import array

import pytest

from freefall import music_score as ms
from freefall import narration_mix as nm
from freefall import youtube_workflow as yt


def score():
    return dict(
        version=1,
        title="Original test",
        origin="original",
        rights_note="Original synthetic test notes",
        bpm=120,
        fps=60,
        frames=120,
        tracks=[
            dict(
                instrument="soft-keys",
                gain_db=-3,
                notes=[
                    dict(tick=240, duration=480, pitch=60, velocity=80),
                    dict(tick=720, duration=240, pitch=67, velocity=70),
                ],
            ),
            dict(instrument="bass", gain_db=-6, notes=[dict(tick=480, duration=960, pitch=40, velocity=75)]),
        ],
    )


def save(tmp_path, data):
    path = tmp_path / "score.json"
    path.write_text(json.dumps(data))
    return path


def load(path):
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 48000)
        return array("h", w.readframes(w.getnframes()))


def parse_midi(data):
    # Independent minimal parser for the deliberately narrow format 1 output.
    assert data[:4] == b"MThd"
    size, fmt, count, ppq = struct.unpack(">IHHH", data[4:14])
    assert (size, fmt, ppq) == (6, 1, 480)
    result = []
    offset = 14

    def vlq(chunk, pos):
        value = 0
        while True:
            byte = chunk[pos]
            pos += 1
            value = (value << 7) | (byte & 127)
            if not byte & 128:
                return value, pos

    for _ in range(count):
        assert data[offset : offset + 4] == b"MTrk"
        n = struct.unpack(">I", data[offset + 4 : offset + 8])[0]
        chunk = data[offset + 8 : offset + 8 + n]
        offset += 8 + n
        pos = tick = 0
        events = []
        while pos < len(chunk):
            delta, pos = vlq(chunk, pos)
            tick += delta
            status = chunk[pos]
            pos += 1
            if status == 0xFF:
                kind = chunk[pos]
                pos += 1
                size, pos = vlq(chunk, pos)
                events.append((tick, status, kind, chunk[pos : pos + size]))
                pos += size
            else:
                size = 1 if status >> 4 == 0xC else 2
                events.append((tick, status, *chunk[pos : pos + size]))
                pos += size
        assert events[-1][1:3] == (0xFF, 0x2F)
        result.append(events)
    assert offset == len(data)
    return result


def test_score_render_midi_and_mixer(tmp_path):
    path = save(tmp_path, score())
    original = yt.sha256(path)
    plan = ms.read_score(path)
    assert plan["samples"] == 96000
    assert [(n["a"], n["b"]) for n in plan["tracks"][0]["notes"]] == [(12000, 36000), (36000, 48000)]
    out = tmp_path / "music"
    report = ms.render(path, out, expected_sha256=original)
    assert report["manifest_sha256"] == original == yt.sha256(path)
    assert report["samples"] == 96000 and len(report["stems"]) == 2
    assert report["master"]["file"] == "music.wav"
    assert report["master"]["sha256"] == yt.sha256(out / "music.wav")
    assert 0.01 < report["master"]["sample_peak"] <= ms.PEAK
    assert not report["rights_verified"] and not report["uploaded"]
    master = load(out / "music.wav")
    stems = [load(out / s["file"]) for s in report["stems"]]
    assert len(master) == len(stems[0]) == len(stems[1]) == 96000
    assert not any(master[:12000]) and any(master[12000:36000])
    assert not any(master[72000:])
    assert max(abs(a - b - c) for a, b, c in zip(master, *stems)) <= 2
    midi = parse_midi((out / "score.mid").read_bytes())
    assert midi[0][0] == (0, 0xFF, 0x51, b"\x07\xa1\x20")
    assert all(tr[-1][0] == 1920 for tr in midi)
    assert report["midi_end_tick"] == 1920
    assert (240, 0x90, 60, 80) in midi[1] and (720, 0x80, 60, 0) in midi[1]
    assert (480, 0x91, 40, 75) in midi[2] and (1440, 0x81, 40, 0) in midi[2]
    repeated = ms.render(path, tmp_path / "again")
    assert repeated["master"]["sha256"] == report["master"]["sha256"]
    assert repeated["midi_sha256"] == report["midi_sha256"]
    with pytest.raises(ValueError, match="fresh"):
        ms.render(path, out)

    # Feed the actual score WAV into the existing mixer. Synthetic tone is
    # only a signal/ducking fixture, never represented as speech.
    cue = out / "cue.wav"
    with wave.open(str(cue), "wb") as w:
        w.setparams((1, 2, 48000, 12000, "NONE", "not compressed"))
        w.writeframes(array("h", (round(8000 * math.sin(i / 23)) for i in range(12000))).tobytes())

    def asset(file):
        return dict(file=file.name, sha256=yt.sha256(file), rights="owned", rights_note="Original fixture")

    manifest = out / "mix.json"
    manifest.write_text(
        json.dumps(
            dict(
                version=1,
                fps=60,
                frames=120,
                language="en",
                voice_profile="synthetic signal fixture",
                cues=[dict(start_frame=20, end_frame=35, text="Test signal", direction="calm", asset=asset(cue))],
                music=dict(asset=asset(out / "music.wav"), gain_db=-6, duck_db=-9),
                effects=None,
            )
        )
    )
    mixed = nm.mix(manifest, tmp_path / "mixed")
    assert mixed["samples"] == 96000
    assert mixed["music_source_sha256"] == report["master"]["sha256"]
    assert mixed["sample_peak"] <= nm.PEAK_LIMIT


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(origin="reference reconstruction"),
        lambda d: d.update(bpm=0),
        lambda d: d.update(fps=45),
        lambda d: d.update(frames=1),
        lambda d: d.update(rights_note=""),
        lambda d: d["tracks"][0].update(instrument="https://example.test/sample.wav"),
        lambda d: d["tracks"][0].update(gain_db=float("nan")),
        lambda d: d["tracks"][0].update(gain_db=10**1000),
        lambda d: d["tracks"][0]["notes"][0].update(duration=10000),
        lambda d: d["tracks"][0]["notes"][0].update(pitch=True),
        lambda d: d["tracks"][0]["notes"][0].update(velocity=128),
        lambda d: d["tracks"][0]["notes"][0].update(code="exec"),
        lambda d: d["tracks"][0]["notes"][1].update(tick=20),
        lambda d: d["tracks"][0]["notes"][1].update(tick=250, pitch=60),
        lambda d: d["tracks"][0].update(
            notes=[dict(tick=0, duration=480, pitch=40 + i, velocity=80) for i in range(9)]
        ),
    ],
)
def test_invalid_score(tmp_path, change):
    data = score()
    change(data)
    path = save(tmp_path, data)
    with pytest.raises(ValueError):
        ms.render(path, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_score_changed_after_approval_and_cancel(tmp_path, monkeypatch, capsys):
    from freefall.windows_workflow import music_score_menu

    path = save(tmp_path, score())
    original = yt.sha256(path)
    data = score()
    data["bpm"] = 121
    path = save(tmp_path, data)
    with pytest.raises(ValueError, match="changed"):
        ms.render(path, tmp_path / "not-created", expected_sha256=original)
    answers = iter([str(path), str(tmp_path / "no"), "NO"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    music_score_menu()
    assert "Cancelled" in capsys.readouterr().out
    assert not (tmp_path / "no").exists()


def test_noninteger_tempo_no_drift(tmp_path):
    data = score()
    data["bpm"] = 137
    p = ms.read_score(save(tmp_path, data))
    tempo = p["tempo"]
    for tick in (0, 1, 480, 960, 10000):
        assert abs(ms._sample(tick, tempo) - tick * tempo * 48000 / (480 * 1_000_000)) <= 0.5


def test_actual_mcp_inline_score_review():
    import asyncio
    from unittest.mock import AsyncMock

    from mcp.shared.memory import create_connected_server_and_client_session
    from freefall import mcp

    text = json.dumps(score())

    async def run():
        async with create_connected_server_and_client_session(mcp.build(bridge=AsyncMock())) as client:
            r = await client.call_tool("freefall_review_music_score", {"score_json": text})
            payload = r.structuredContent or json.loads(r.content[0].text)
            assert not r.isError and payload["samples"] == 96000
            assert payload["manifest_sha256"] == ms.validate_score(text.encode())["manifest_sha256"]
            assert not payload["audio_rendered"] and not payload["rights_verified"]
            for forbidden in ('{"version":1,"version":2}', '{"file":"C:/private/score.json"}'):
                r = await client.call_tool("freefall_review_music_score", {"score_json": forbidden})
                assert r.isError

    asyncio.run(run())

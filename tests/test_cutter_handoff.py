from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from freefall import cli, cutter_handoff as ch, specialist_proposal as sp
from freefall import editorial_timeline as ed
from test_creative_training import fixture, write


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def setup(tmp_path):
    r = fixture()
    source = tmp_path / "source.mp4"
    source.write_bytes(b"synthetic fixture bytes, not a video")
    r["input"]["clips"][0]["sha256"] = sha(source)
    inp, cand = write(tmp_path / "input.json", r["input"]), write(tmp_path / "candidate.json", r["candidate"])
    review = sp.review("cutter", inp, cand, sha(inp))
    rp = write(tmp_path / "review.json", review)
    mapping = {
        "assets": {
            "a": {
                "file": source.name,
                "sha256": sha(source),
                "rights": "owned",
                "rights_note": "Synthetic test fixture only",
            }
        },
        "narration": None,
    }
    mp = write(tmp_path / "map.json", mapping)
    dest = tmp_path / "timeline.json"
    return (
        (inp, cand, rp, mp, dest),
        {
            "input_sha256": sha(inp),
            "pair_sha256": review["pair_sha256"],
            "mapping_sha256": sha(mp),
            "ffprobe": Path("ffprobe"),
        },
        source,
    )


@pytest.fixture
def fake_probe(monkeypatch):
    monkeypatch.setattr(ch.yt, "_tool", lambda p, name: p)
    monkeypatch.setattr(ch, "_measure", lambda *a: 90)


def test_review_only_source_binding(tmp_path, fake_probe):
    args, kw, source = setup(tmp_path)
    before = sha(source)
    report = ch.prepare(*args, **kw)
    assert report["source_bytes_verified"] and report["source_checks"] == [
        {"id": "a", "sha256": before, "frames": 90, "fps": 30}
    ]
    assert report["frames"] == 60 and report["manifest_sha256"] == sha(args[-1])
    assert report["pair_sha256"] == kw["pair_sha256"] and report["mapping_sha256"] == kw["mapping_sha256"]
    assert all(
        not report[k]
        for k in (
            "rights_verified",
            "artifact_verified",
            "human_approved",
            "approved_to_render",
            "execution_authorized",
            "rendered",
            "uploaded",
        )
    )
    assert ed.read_timeline(args[-1])["frames"] == 60 and sha(source) == before
    assert not list(tmp_path.glob(".cutter-*"))


@pytest.mark.parametrize("kind", ["input", "candidate", "mapping", "receipt", "receipt_approval", "pair"])
def test_stale_or_forged_review_refused(tmp_path, fake_probe, kind):
    args, kw, _ = setup(tmp_path)
    if kind in ("input", "candidate", "mapping"):
        p = args[{"input": 0, "candidate": 1, "mapping": 3}[kind]]
        p.write_text(p.read_text() + "\n")
    elif kind == "pair":
        kw["pair_sha256"] = "a" * 64
    else:
        r = json.loads(args[2].read_text())
        r["approved_to_render" if kind == "receipt_approval" else "candidate_sha256"] = (
            True if kind == "receipt_approval" else "a" * 64
        )
        write(args[2], r)
    with pytest.raises(ValueError):
        ch.prepare(*args, **kw)
    assert not args[-1].exists()


def test_missing_or_different_asset_does_not_create_manifest(tmp_path, fake_probe):
    args, kw, source = setup(tmp_path)
    source.write_bytes(b"changed source")
    with pytest.raises(ValueError, match="changed"):
        ch.prepare(*args, **kw)
    assert not args[-1].exists()


def test_asset_map_hash_cannot_change_clip_identity(tmp_path, fake_probe):
    args, kw, source = setup(tmp_path)
    source.write_bytes(b"different file")
    mapping = json.loads(args[3].read_text())
    mapping["assets"]["a"]["sha256"] = sha(source)
    write(args[3], mapping)
    kw["mapping_sha256"] = sha(args[3])
    with pytest.raises(ValueError, match="differs"):
        ch.prepare(*args, **kw)
    assert not args[-1].exists()


def test_measured_frame_mismatch_refused(tmp_path, fake_probe, monkeypatch):
    args, kw, _ = setup(tmp_path)
    monkeypatch.setattr(ch, "_measure", lambda *a: 89)
    with pytest.raises(ValueError, match="frame count"):
        ch.prepare(*args, **kw)
    assert not args[-1].exists()


def test_json_edit_during_probe_refused(tmp_path, fake_probe, monkeypatch):
    args, kw, _ = setup(tmp_path)

    def mutate(*a):
        args[0].write_text(args[0].read_text() + " ")
        return 90

    monkeypatch.setattr(ch, "_measure", mutate)
    with pytest.raises(ValueError, match="JSON changed during"):
        ch.prepare(*args, **kw)
    assert not args[-1].exists()


def test_source_edit_during_snapshot_probe_refused(tmp_path, fake_probe, monkeypatch):
    args, kw, source = setup(tmp_path)

    def mutate(*a):
        source.write_bytes(b"changed after snapshot")
        return 90

    monkeypatch.setattr(ch, "_measure", mutate)
    with pytest.raises(ValueError, match="source changed during"):
        ch.prepare(*args, **kw)
    assert not args[-1].exists()


def test_extra_narration_refused(tmp_path, fake_probe):
    args, kw, _ = setup(tmp_path)
    m = json.loads(args[3].read_text())
    m["narration"] = {"asset": "extra.wav"}
    write(args[3], m)
    kw["mapping_sha256"] = sha(args[3])
    with pytest.raises(ValueError, match="silent"):
        ch.prepare(*args, **kw)
    assert not args[-1].exists()


def test_existing_destination_never_overwritten(tmp_path, fake_probe):
    args, kw, _ = setup(tmp_path)
    args[-1].write_text("keep")
    with pytest.raises(ValueError, match="fresh"):
        ch.prepare(*args, **kw)
    assert args[-1].read_text() == "keep"


def test_cli_uses_reviewed_hashes_and_returns_inert_receipt(tmp_path, fake_probe, capsys):
    args, kw, _ = setup(tmp_path)
    argv = ["cutter-handoff"]
    for name, path in zip(("input", "candidate", "review", "mapping", "output"), args):
        argv.extend(["--" + name, str(path)])
    for name, value in kw.items():
        argv.extend(["--" + name.replace("_", "-"), str(value)])
    assert cli.main(argv) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["frames"] == 60 and not result["rendered"]


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="native video tools unavailable")
def test_real_cfr_measurement_and_wrong_rate_rejection(tmp_path):
    path = tmp_path / "source.mp4"
    ffmpeg, ffprobe = Path(shutil.which("ffmpeg")), Path(shutil.which("ffprobe"))
    subprocess.run(
        [
            str(ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=c=red:s=64x64:r=30",
            "-frames:v",
            "35",
            "-threads",
            "1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
            str(path),
        ],
        check=True,
    )
    assert ch._measure(ffprobe, path, 30, 1280, 720) == 35
    with pytest.raises(ValueError):
        ch._measure(ffprobe, path, 25, 1280, 720)

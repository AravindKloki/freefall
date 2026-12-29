"""Synthetic reviewed examples verify contracts, not creative quality or training."""
import copy
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from freefall import creative_training as ct, editorial_timeline as ed, windows_workflow as workflow


def h(value):
    return hashlib.sha256(value.encode()).hexdigest()


def fixture(ident="chosen", project="p1", split="train", *, decision="approved", source="one", variant=0):
    clip = {"id": "a", "sha256": h(source), "frames": 90, "description": "Original moving sample",
            "transcript": [{"start_frame": 0, "end_frame": 30, "text": "Example narration"}]}
    prompt = {"brief": "Explain the fixture", "format": "landscape", "target_frames": 60, "clips": [clip],
              "speech_beats": [{"start_frame": 0, "end_frame": 60, "text": "Test speech"}], "beat_frames": [0, 30]}
    def shot(start, purpose):
        return {"source_id": "a", "start_frame": start, "frames": 30, "transition_frames": 0,
                "transition_style": "cut", "framing": "fit", "grade": "neutral", "purpose": purpose}
    rec = {"id": ident, "project_id": project, "split": split, "specialist": "cutter",
           "training_rights": "owned", "rights_note": "Original synthetic test only, not a human training label",
           "input": prompt, "candidate": {"shots": [shot(variant, "Open"), shot(30, "Detail")]},
           "artifact_sha256": h("artifact-" + ident)}
    rec["review"] = {"candidate_sha256": ct.candidate_sha(rec), "decision": decision, "reviewer": "test-fixture",
                     "scores": dict.fromkeys(ct.RUBRICS["cutter"], 5) if decision == "approved" else None,
                     "critical_checks": dict.fromkeys(ct.CRITICAL, True) if decision == "approved" else None,
                     "feedback": "Test-only review explanation"}
    return rec


def bind(rec):
    rec["review"]["candidate_sha256"] = ct.candidate_sha(rec)
    return rec


def corpus(*records):
    return {"schema": 1, "records": list(records)}


def write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_eligible_and_rejected_same_input_only():
    a = fixture()
    b = fixture("bad", decision="rejected", variant=1)
    c = fixture("other", decision="rejected", source="different", variant=2)
    r, g = ct.analyze(corpus(a, b, c))
    assert r["splits"]["train"]["sft"] == 1 and r["splits"]["train"]["preference"] == 1
    assert g["train"]["preference"][0]["rejected_id"] == "bad"
    assert r["review_results"][1]["score"] is None and not r["pilot_dataset_ready"] and not r["trained"]
    assert not r["rights_verified"] and not r["uploads"]


def test_feedback_only_not_fabricated_positive(tmp_path):
    a = fixture("negative", decision="rejected")
    a.update(specialist="full_video", input=None, candidate=None, training_rights="review-only")
    a["review"]["feedback"] = "Voice sounded robotic, editing did not reach benchmark"
    path = write(tmp_path / "review.json", corpus(bind(a)))
    r = ct.inspect(path)
    assert r["feedback_only"] == 1 and r["review_results"][0]["score"] is None
    assert all(x["sft"] == 0 and x["preference"] == 0 for x in r["splits"].values())
    out = tmp_path / "exports"
    ct.export(path, out, r["corpus_sha256"])
    assert all(not p.read_bytes() for p in out.glob("*.jsonl"))
    with pytest.raises(FileExistsError):
        ct.export(path, out, r["corpus_sha256"])
    with pytest.raises(ValueError, match="changed"):
        ct.export(path, tmp_path / "never", "0" * 64)
    assert not (tmp_path / "never").exists()


@pytest.mark.parametrize("change", [
    lambda x: x["candidate"]["shots"][0].update(source_id="../x"),
    lambda x: x["candidate"]["shots"][0].update(frames=100),
    lambda x: x["candidate"]["shots"][1].update(transition_frames=5, transition_style="cut"),
    lambda x: x["candidate"]["shots"][0].update(command="ffmpeg -i arbitrary"),
    lambda x: x["candidate"].update(code="import os"),
    lambda x: x["input"].update(target_frames=61),
    lambda x: x["input"]["clips"][0]["transcript"][0].update(end_frame=99),
    lambda x: x["input"].update(beat_frames=[30, 0]),
    lambda x: x["input"]["clips"].append(copy.deepcopy(x["input"]["clips"][0])),
])
def test_invalid_decision_never_exports(change):
    rec = fixture()
    change(rec)
    with pytest.raises(ValueError):
        ct.analyze(corpus(bind(rec)))


@pytest.mark.parametrize("score,check", [(4, True), (5, False)])
def test_approval_quality_gate(score, check):
    rec = fixture()
    rec["review"]["scores"] = dict.fromkeys(ct.RUBRICS["cutter"], score)
    rec["review"]["critical_checks"]["no_critical_defect"] = check
    with pytest.raises(ValueError, match="Approved training examples"):
        ct.analyze(corpus(rec))


def test_review_bound_artifact_and_rights():
    rec = fixture()
    rec["artifact_sha256"] = h("changed")
    with pytest.raises(ValueError, match="Review does not match"):
        ct.analyze(corpus(rec))
    rec = fixture()
    rec["training_rights"] = "review-only"
    r, _ = ct.analyze(corpus(bind(rec)))
    assert r["splits"]["train"]["sft"] == 0


@pytest.mark.parametrize("other", [
    fixture("b", "P1", "test", source="new"),
    fixture("b", "p2", "test", source="one"),
])
def test_split_leakage(other):
    with pytest.raises(ValueError, match="leakage"):
        ct.analyze(corpus(fixture(), other))


def test_export_no_holdout_ready_even_when_sft_exists(tmp_path):
    a = fixture()
    b = fixture("holdout", "p2", "test", source="new")
    path = write(tmp_path / "corpus.json", corpus(a, b))
    report = ct.inspect(path)
    assert not report["pilot_dataset_ready"]
    root = tmp_path / "dataset"
    cmd = [sys.executable, "-m", "freefall.creative_training", str(path), "--output", str(root),
           "--corpus-sha256", report["corpus_sha256"], "--confirm", "EXPORT"]
    ret = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    assert ret.returncode == 0, ret.stderr
    assert json.loads((root / "train-sft.jsonl").read_text())["id"] == "chosen"
    assert json.loads((root / "test-sft.jsonl").read_text())["id"] == "holdout"
    assert not (root / "validation-sft.jsonl").read_bytes()


def test_menu_cancels_without_export(tmp_path, capsys):
    path = write(tmp_path / "corpus.json", corpus(fixture()))
    out = tmp_path / "not-created"
    with patch("builtins.input", side_effect=["17", str(path), "E", str(out), "NO", "q"]):
        assert workflow.menu(Path("unused")) == 0
    assert not out.exists() and "Cancelled" in capsys.readouterr().out


def test_compiler_real_local_render_and_mutated_asset(tmp_path):
    ff, fp = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ff or not fp:
        pytest.skip("Native FFmpeg required")
    source = tmp_path / "original.mp4"
    subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30", "-t", "3",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source)], check=True, timeout=30)
    raw = source.read_bytes()
    rec = fixture()
    rec["input"]["clips"][0]["sha256"] = hashlib.sha256(raw).hexdigest()
    path = write(tmp_path / "corpus.json", corpus(bind(rec)))
    reviewed = ct.inspect(path)
    asset = {"file": source.name, "sha256": hashlib.sha256(raw).hexdigest(), "rights": "owned", "rights_note": "Original sample"}
    mapping = write(tmp_path / "map.json", {"assets": {"a": asset}, "narration": None})
    out = tmp_path / "timeline.json"
    r = ct.compile_cutter(path, "chosen", mapping, out, reviewed["corpus_sha256"])
    assert r["frames"] == 60 and r["shot_count"] == 2 and not r["approved_to_render"]
    assert ed.read_timeline(out)["frames"] == 60
    # This real local synthetic test is explicitly approved by its fixture author.
    report = ed.render(out, tmp_path / "film", Path(ff), Path(fp))
    assert report["frames"] == 60 and report["fps"] == 30 and not report["uploaded"]
    assert source.read_bytes() == raw
    source.write_bytes(b"tampered")
    with pytest.raises(ValueError, match="changed"):
        ct.compile_cutter(path, "chosen", mapping, tmp_path / "refuse.json", reviewed["corpus_sha256"])
    assert not (tmp_path / "refuse.json").exists()


def test_pilot_gate_counts_distinct_projects_not_just_labels():
    synthetic = []
    for split, count in [("train", 80), ("validation", 10), ("test", 10)]:
        for i in range(count):
            ident = f"{split}-{i}"
            synthetic.append(fixture(ident, f"{split}-project-{i % 2}", split, source=ident))
    r, _ = ct.analyze(corpus(*synthetic))
    assert r["pilot_dataset_ready"] and not r["trained"]
    for rec in synthetic:
        rec["project_id"] = rec["split"] + "-single-project"
        bind(rec)
    r, _ = ct.analyze(corpus(*synthetic))
    assert not r["pilot_dataset_ready"]


def test_duplicate_json_and_wrong_export_hash(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"schema":1,"schema":1,"records":[]}')
    with pytest.raises(ValueError):
        ct.inspect(bad)
    rec = fixture()
    path = write(tmp_path / "corpus.json", corpus(rec))
    reviewed = ct.inspect(path)
    path.write_text(path.read_text() + "\n")
    with pytest.raises(ValueError, match="changed"):
        ct.export(path, tmp_path / "not-created", reviewed["corpus_sha256"])
    assert not (tmp_path / "not-created").exists()


def test_high_average_cannot_hide_bad_voice_or_visuals():
    rec = fixture()
    rec.update(specialist="full_video")
    rec["review"]["scores"] = dict.fromkeys(ct.RUBRICS["full_video"], 5)
    rec["review"]["scores"]["voice"] = 3
    # 90% overall must not accept an audible quality defect.
    with pytest.raises(ValueError, match="key dimensions"):
        ct.analyze(corpus(bind(rec)))

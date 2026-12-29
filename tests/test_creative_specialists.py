"""Synthetic specialist decisions exercise schemas, not real human labels."""
import copy
import json
from pathlib import Path

import pytest

from freefall import creative_specialists as cs, creative_training as ct
from test_creative_training import corpus, fixture, h, bind, write
from test_story_planner import packet


def record(role, prompt, candidate, *, ident=None, decision="approved"):
    rec = fixture(ident or role, project=role, decision=decision)
    rec.update(specialist=role, input=prompt, candidate=candidate, artifact_sha256=h("fixture-" + (ident or role)))
    if decision == "approved":
        rec["review"]["scores"] = dict.fromkeys(ct.RUBRICS[role], 5)
    return bind(rec)


def animator():
    p = dict(brief="Demonstrate original title", format="vertical", frames=30, cue_frames=[0, 15], style_notes="Clear")
    keys = [dict(frame=f, x=360, y=640, scale=1, rotation=0, opacity=o, ease="smooth") for f, o in [(0, 0), (29, 1)]]
    c = dict(version=1, format="vertical", frames=30, background="#101D2F", layers=[
        dict(kind="text", text="Original sample", size=40, color="#FFFFFF", font=None, keyframes=keys)])
    return p, c


def voice(kind="neural", samples=80000):
    p = dict(text="A clear original line", language="en", fps=60, frames=120, intent="Confident and calm")
    c = dict(text=p["text"], language="en", direction="confident", description="Natural pauses", voice_kind=kind,
             sample_rate=48000, samples=samples, pauses=[dict(after_word=1, ms=150)], emphasis=[2])
    return p, c


def composer():
    c = json.loads((Path(__file__).parents[1] / "docs/music-score-example.json").read_text())
    p = dict(brief="Original underscore", mood="Reflective", fps=c["fps"], frames=c["frames"], beat_frames=[0, 60],
             voice_windows=[dict(start_frame=0, end_frame=60, text="Original cue")])
    return p, c


def reviewer():
    p = dict(specialist="cutter", artifact_sha256=h("review-source"), brief="Original fixture",
             observations=["Two clips joined at the declared beat."])
    c = dict(decision="approved", scores=dict.fromkeys(ct.RUBRICS["cutter"], 5),
             critical_checks=dict.fromkeys(ct.CRITICAL, True), feedback="Fixture observation only", revisions=[])
    return p, c


def director():
    p, b, c = packet()
    return dict(profile=p, brief=b), c


def test_all_six_contracts_export_separately(tmp_path):
    records = [fixture()]
    for role, fn in [("director", director), ("animator", animator), ("voice_actor", voice),
                     ("composer", composer), ("reviewer", reviewer)]:
        records.append(record(role, *fn()))
    r, groups = ct.analyze(corpus(*records))
    assert len(groups["train"]["sft"]) == 6
    assert all(r["by_specialist"][role]["train"]["sft"] == 1 for role in cs.ROLES)
    assert not r["all_specialists_pilot_ready"] and not r["trained"]
    f = write(tmp_path / "data.json", corpus(*records))
    checked = ct.inspect(f)
    root = tmp_path / "export"
    ct.export(f, root, checked["corpus_sha256"])
    for role in cs.ROLES:
        row = json.loads((root / role / "train-sft.jsonl").read_text())
        assert row["specialist"] == role and (root / role / "test-sft.jsonl").read_bytes() == b""


def test_voice_negative_pairs_without_faking_naturalness():
    good = record("voice_actor", *voice())
    bad = record("voice_actor", *voice("non-neural"), ident="robotic", decision="rejected")
    r, g = ct.analyze(corpus(good, bad))
    assert r["by_specialist"]["voice_actor"]["train"]["preference"] == 1
    assert g["train"]["preference"][0]["rejected"]["voice_kind"] == "non-neural"
    assert r["review_results"][1]["contract_issues"] == ["professional_voice_requires_neural_or_human_performance"]
    for invalid in [voice("non-neural"), voice(samples=100000)]:
        with pytest.raises(ValueError, match="contract issues"):
            ct.analyze(corpus(record("voice_actor", *invalid)))


@pytest.mark.parametrize("change", [
    lambda p, c: c["layers"][0].update(font="../../outside.ttf"),
    lambda p, c: c["layers"][0].update(kind="image", asset={"file": "../x"}),
    lambda p, c: c.update(frames=60),
    lambda p, c: c.update(code="subprocess.run(...)"),
])
def test_animator_never_executes_or_reads_unreviewed_assets(change):
    p, c = animator()
    change(p, c)
    with pytest.raises(ValueError):
        ct.analyze(corpus(record("animator", p, c)))


def test_director_preserves_reviewed_story_contract():
    p, c = director()
    c["narrative"]["mode"] = "fiction"
    with pytest.raises(ValueError):
        ct.analyze(corpus(record("director", p, c)))


def test_composer_original_material_only_and_exact_timebase():
    p, c = composer()
    new = copy.deepcopy(c)
    new["origin"] = "exact-user-supplied"
    with pytest.raises(ValueError, match="original"):
        ct.analyze(corpus(record("composer", p, new)))
    c["frames"] += 1
    with pytest.raises(ValueError, match="timebase"):
        ct.analyze(corpus(record("composer", p, c)))


def test_reviewer_candidate_cannot_approve_below_quality_gate():
    p, c = reviewer()
    c["scores"]["pacing"] = 0
    with pytest.raises(ValueError, match="contract issues"):
        ct.analyze(corpus(record("reviewer", p, c)))

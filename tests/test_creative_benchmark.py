"""Synthetic score fixtures exercise comparison logic, never label real outputs."""
import pytest

from freefall import creative_benchmark as cb, creative_training as ct
from test_creative_training import bind, corpus, fixture, h


def pair(project="project-a", split="test", baseline_score=3):
    old = fixture(project + "-old", project, split, source=project, decision="rejected", variant=1)
    new = fixture(project + "-new", project, split, source=project)
    old["review"]["scores"] = dict.fromkeys(ct.RUBRICS["cutter"], baseline_score)
    old["review"]["critical_checks"] = dict.fromkeys(ct.CRITICAL, True)
    return old, new


def run(*pairs):
    data = corpus(*(r for pair_rows in pairs for r in pair_rows))
    plan = dict(schema=1, corpus_sha256=h("corpus"), pairs=[
        dict(baseline=a["id"], candidate=b["id"]) for a, b in pairs
    ])
    return cb.compare(data, plan, h("corpus"))


def test_held_out_comparison_and_missing_roles():
    score = run(pair(), pair("project-b"), pair("project-c", "validation"), pair("project-d", "validation"))
    assert score["by_specialist"]["cutter"]["test"]["passed"]
    assert score["by_specialist"]["cutter"]["test"]["average_delta"] == 40
    assert score["by_specialist"]["cutter"]["validation"]["passed"]
    assert score["by_specialist"]["voice_actor"]["test"]["missing_projects"] == 2
    assert not score["all_specialists_passed"] and not score["training_performed"]


def test_reject_training_split_or_unscored_reviews():
    with pytest.raises(ValueError, match="held-out"):
        run(pair(split="train"))
    old, new = pair()
    old["review"]["scores"] = None
    with pytest.raises(ValueError, match="scored reviews"):
        run((old, new))


def test_reject_changed_prompt_and_artifact():
    a, b = pair()
    b["input"]["brief"] = "Different original brief"
    with pytest.raises(ValueError, match="exact brief"):
        run((a, bind(b)))
    a, b = pair()
    b["artifact_sha256"] = a["artifact_sha256"]
    with pytest.raises(ValueError, match="distinct artifacts"):
        run((a, bind(b)))


def test_regression_cannot_pass_average():
    a, b = pair(baseline_score=4)
    a["review"]["scores"]["pacing"] = 5
    b["review"]["scores"]["pacing"] = 4
    score = run((a, b), pair("project-b"))
    assert score["by_specialist"]["cutter"]["test"]["average_delta"] > 0
    assert not score["pairs"][0]["accepted"]
    assert not score["by_specialist"]["cutter"]["test"]["passed"]


def test_exact_corpus_and_no_reuse():
    a, b = pair()
    data = corpus(a, b)
    p = dict(schema=1, corpus_sha256=h("wrong"), pairs=[dict(baseline=a["id"], candidate=b["id"])])
    with pytest.raises(ValueError, match="exact reviewed corpus"):
        cb.compare(data, p, h("corpus"))
    p["corpus_sha256"] = h("corpus")
    p["pairs"] *= 2
    with pytest.raises(ValueError, match="reuse"):
        cb.compare(data, p, h("corpus"))

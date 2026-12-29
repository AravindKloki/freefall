"""Actual production schema review gate; no model-generated action execution."""

import json
import subprocess
import sys

import pytest

from freefall import specialist_proposal as sp
from test_creative_training import fixture, write
from test_creative_specialists import reviewer, voice


def pair(tmp_path, role="cutter", mutate=None):
    if role == "reviewer":
        p, c = reviewer()
    elif role == "voice_actor":
        p, c = voice()
    else:
        r = fixture()
        p, c = r["input"], r["candidate"]
    if mutate:
        mutate(p, c)
    return write(tmp_path / "input.json", p), write(tmp_path / "candidate.json", c)


def test_valid_cutter_pair_is_inert_and_bound(tmp_path):
    p, c = pair(tmp_path)
    before = {f: f.read_bytes() for f in (p, c)}
    r = sp.review("cutter", p, c, sp.input_sha256(p))
    assert r["status"] == "contract_valid_needs_review"
    assert r["contract_valid"] and len(r["source_sha256s"]) == 1
    assert all(
        not r[k]
        for k in (
            "artifact_verified",
            "human_approved",
            "approved_to_execute",
            "approved_to_render",
            "approved_to_publish",
            "approved_for_training",
        )
    )
    assert before == {f: f.read_bytes() for f in (p, c)}
    c.write_text(c.read_text() + "\n")
    later = sp.review("cutter", p, c, sp.input_sha256(p))
    assert r["pair_sha256"] != later["pair_sha256"] and later["contract_valid"]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p, c: c["shots"][0].update(frames=0),
        lambda p, c: c["shots"][0].update(source_id="not_available"),
        lambda p, c: c["shots"][0].update(start_frame=70),
        lambda p, c: c["shots"][1].update(frames=29),
        lambda p, c: c["shots"][0].update(transition_frames=1),
    ],
)
def test_cutter_semantic_failures_not_approved(tmp_path, mutate):
    p, c = pair(tmp_path, mutate=mutate)
    r = sp.review("cutter", p, c, sp.input_sha256(p))
    assert r["status"] == "rejected" and r["contract_issues"]
    assert not r["contract_valid"] and not r["approved_to_execute"]


def test_stale_exact_input_refused(tmp_path):
    p, c = pair(tmp_path)
    pin = sp.input_sha256(p)
    p.write_text(p.read_text() + "\n")
    with pytest.raises(ValueError, match="changed"):
        sp.review("cutter", p, c, pin)


@pytest.mark.parametrize(
    "raw",
    [
        '{"shots":[],"shots":[]}',
        '{"shots":NaN}',
        'prefix {"shots":[]}',
        "[]",
        '{"shots":[]} suffix',
    ],
)
def test_malformed_response_is_not_repaired(tmp_path, raw):
    p, c = pair(tmp_path)
    c.write_text(raw)
    r = sp.review("cutter", p, c, sp.input_sha256(p))
    assert not r["contract_valid"] and r["contract_issues"]


def test_fake_human_review_and_voice_claims_are_not_evidence(tmp_path):
    for role in ("reviewer", "voice_actor"):
        p, c = pair(tmp_path, role=role)
        r = sp.review(role, p, c, sp.input_sha256(p))
        assert r["contract_valid"]
        assert not r["artifact_verified"] and not r["human_approved"] and not r["approved_for_training"]
    p, c = pair(tmp_path, role="voice_actor", mutate=lambda p, c: c.update(text="Wrong words"))
    assert not sp.review("voice_actor", p, c, sp.input_sha256(p))["contract_valid"]


def test_cli_exit_and_hash_bound_pair(tmp_path):
    p, c = pair(tmp_path)
    cmd = [
        sys.executable,
        "-m",
        "freefall.specialist_proposal",
        "--role",
        "cutter",
        "--input",
        str(p),
        "--candidate",
        str(c),
        "--input-sha256",
        sp.input_sha256(p),
    ]
    r = subprocess.run(cmd, capture_output=True, check=True, text=True, timeout=10)
    assert json.loads(r.stdout)["contract_valid"]
    obj = json.loads(c.read_text())
    obj["shots"][0]["frames"] = 0
    c.write_text(json.dumps(obj))
    r = subprocess.run(cmd, capture_output=True, check=False, text=True, timeout=10)
    assert r.returncode == 2 and not json.loads(r.stdout)["contract_valid"]


def test_menu_cancel(tmp_path, monkeypatch, capsys):
    from freefall.windows_workflow import specialist_proposal_menu

    p, c = pair(tmp_path)
    answers = iter(("cutter", str(p), sp.input_sha256(p), str(c), "NO"))
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(sp, "review", lambda *a: pytest.fail("review should not run after cancel"))
    specialist_proposal_menu()
    assert "Cancelled" in capsys.readouterr().out

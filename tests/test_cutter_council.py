import asyncio
import copy
import hashlib
import json

import pytest

from freefall import cli, cutter_council as cc, specialist_proposal as sp
from freefall.config import Config, ConfigError
from freefall.providers.base import ProviderError, StreamTiming
from test_creative_training import fixture, write


class Model:
    def __init__(self, name, replies, calls):
        self.name = name
        self.replies = iter(replies)
        self.calls = calls
        self.timing = StreamTiming()

    async def stream(self, messages, *, images, tools, max_tokens):
        assert not images and not tools
        self.calls.append((self.name, json.loads(messages[-1].content)))
        reply = next(self.replies)
        if callable(reply):
            reply = reply()
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        yield text[:10]
        yield text[10:]


def test_candidate_gate_exact_bytes_and_semantic_failure(tmp_path):
    r = fixture()
    req = write(tmp_path / "request.json", r["input"])
    good = json.dumps(r["candidate"]) + "\n"
    bad = copy.deepcopy(r["candidate"])
    bad["shots"][1]["start_frame"] = 75
    calls = []
    scripts = {"ollama:bad": [bad], "ollama:good": [good]}
    result = asyncio.run(
        cc.convene_cutter(
            req, sp.input_sha256(req), list(scripts), Config(), factory=lambda s, c: Model(s, scripts[s], calls)
        )
    )
    assert result["status"] == "single_contract_valid_needs_review"
    assert result["calls"] == len(calls) == 2 and not result["reviews"]
    assert not result["checked"][0]["contract_valid"]
    assert "exceeds" in result["checked"][0]["contract_issues"][0]
    assert result["checked"][1]["candidate_sha256"] == hashlib.sha256(good.encode()).hexdigest()
    assert result["selected_candidate"]["candidate_json"] == good
    assert result["selected_candidate"]["pair_sha256"] == result["checked"][1]["pair_sha256"]
    assert not result["execution_authorized"] and not result["human_approved"]


@pytest.mark.parametrize(
    "winner,status",
    [("P2", "peer_preferred_contract_valid_needs_review"), ("split", "multiple_contract_valid_needs_review")],
)
def test_ranking_only_exact_valid_candidates(tmp_path, winner, status):
    a, b = fixture(), fixture(variant=1)
    p = write(tmp_path / "p.json", a["input"])
    one, two = (
        {"preferred": "P1" if winner == "split" else winner, "critique": ["Check timing"]},
        {"preferred": "P2", "critique": ["Better cut"]},
    )
    scripts = {"ollama:a": [a["candidate"], one], "ollama:b": [b["candidate"], two], "ollama:c": ["invalid"]}
    calls = []
    result = asyncio.run(
        cc.convene_cutter(
            p, sp.input_sha256(p), list(scripts), Config(), factory=lambda s, c: Model(s, scripts[s], calls)
        )
    )
    assert result["status"] == status and len(calls) == 5
    assert [x["id"] for x in calls[-1][1]["proposals"]] == ["P1", "P2"]
    assert not any("member" in x for x in calls[-1][1]["proposals"])
    if winner == "split":
        assert result["selected_candidate"] is None
    else:
        assert result["selected_candidate"]["id"] == winner
        assert result["selected_candidate"]["candidate"] == b["candidate"]


def test_no_valid_candidate_no_review_or_execution(tmp_path):
    p = write(tmp_path / "p.json", fixture()["input"])
    calls = []
    scripts = {"ollama:a": [ProviderError("unavailable")], "ollama:b": ['{"shots":[],"shots":[]}']}
    r = asyncio.run(
        cc.convene_cutter(
            p, sp.input_sha256(p), list(scripts), Config(), factory=lambda s, c: Model(s, scripts[s], calls)
        )
    )
    assert r["calls"] == 2 and not r["valid_candidates"] and not r["execution_authorized"]
    assert not r["reviews"] and r["selected_candidate"] is None
    assert not r["checked"][0]["contract_valid"]


def test_stale_hash_or_invalid_inventory_prevents_any_call(tmp_path):
    p = write(tmp_path / "p.json", fixture()["input"])
    pin = sp.input_sha256(p)
    p.write_text(p.read_text() + "\n")
    with pytest.raises(ValueError, match="changed"):
        asyncio.run(cc.convene_cutter(p, pin, ["ollama:a"], Config(), factory=lambda *_: pytest.fail("contacted")))
    r = fixture()["input"]
    r["clips"][0]["frames"] = 0
    p = write(p, r)
    with pytest.raises(ValueError):
        asyncio.run(
            cc.convene_cutter(
                p, sp.input_sha256(p), ["ollama:a"], Config(), factory=lambda *_: pytest.fail("contacted")
            )
        )


def test_input_change_during_inference_destroys_selection(tmp_path):
    r = fixture()
    p = write(tmp_path / "p.json", r["input"])
    pin = sp.input_sha256(p)

    def mutate():
        p.write_text(p.read_text() + " ")
        return r["candidate"]

    calls = []
    with pytest.raises(ValueError, match="changed during deliberation"):
        asyncio.run(
            cc.convene_cutter(
                p, pin, ["ollama:a", "ollama:b"], Config(), factory=lambda s, c: Model(s, [mutate], calls)
            )
        )
    assert len(calls) == 1


def test_unapproved_hosted_and_secret_input_refused(tmp_path, monkeypatch):
    r = fixture()["input"]
    p = write(tmp_path / "p.json", r)
    with pytest.raises(ConfigError):
        asyncio.run(
            cc.convene_cutter(
                p, sp.input_sha256(p), ["gemini:flash"], Config(), factory=lambda *_: pytest.fail("contacted")
            )
        )
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-sensitive-token-0123456789")
    r["brief"] = "fixture-sensitive-token-0123456789"
    write(p, r)
    with pytest.raises(ConfigError, match="credential pattern"):
        asyncio.run(
            cc.convene_cutter(
                p, sp.input_sha256(p), ["ollama:a"], Config(), factory=lambda *_: pytest.fail("contacted")
            )
        )


def test_auth_flags_and_schema_wire_request(tmp_path, monkeypatch):
    import httpx
    from freefall.providers import _http

    r = fixture()
    p = write(tmp_path / "p.json", r["input"])
    seen = []

    def handler(request):
        data = json.loads(request.content)
        seen.append(data)
        event = {"choices": [{"delta": {"content": json.dumps(r["candidate"])}}]}
        return httpx.Response(200, text=f"data: {json.dumps(event)}\n\ndata: [DONE]\n\n")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as transport:
            monkeypatch.setattr(_http, "client", lambda _: transport)
            return await cc.convene_cutter(p, sp.input_sha256(p), ["ollama:a"], Config())

    out = asyncio.run(go())
    assert len(seen) == 1 and out["status"] == "single_contract_valid_needs_review"
    branch = seen[0]["response_format"]["json_schema"]["schema"]["properties"]["shots"]["items"]["anyOf"][0]
    assert branch["properties"]["source_id"]["enum"] == ["a"]
    assert branch["properties"]["frames"]["minimum"] == 15
    assert "tools" not in seen[0]


def test_cli_exact_input_path_and_inert_output(tmp_path, monkeypatch, capsys):
    r = fixture()
    p = write(tmp_path / "p.json", r["input"])
    calls = []
    original = cc.convene_cutter

    async def stub(*args, **kwargs):
        return await original(*args, **kwargs, factory=lambda s, c: Model(s, [r["candidate"]], calls))

    monkeypatch.setattr(cc, "convene_cutter", stub)
    assert cli.main(["cutter-council", "--input", str(p), "--input-sha256", sp.input_sha256(p)]) == 0
    receipt = json.loads(capsys.readouterr().out)
    assert receipt["input_sha256"] == sp.input_sha256(p) and not receipt["executed"]

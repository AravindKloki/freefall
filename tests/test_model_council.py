from __future__ import annotations

import asyncio
import json

import pytest

from freefall import cli, model_council
from freefall.config import Config, ConfigError
from freefall.providers.base import Delta, ProviderError, StreamTiming

BASE_PLAN = {
    "summary": "Use a copy",
    "steps": ["Create a scratch copy", "Apply the change"],
    "checks": ["Reopen the copy"],
    "risks": ["Original must not change"],
}
REVIEW = {"preferred": "P1", "critique": ["Hash the source before editing"]}
SYNTHESIS = {**BASE_PLAN, "checks": ["Compare source hash and reopen copy"]}


class Scripted:
    def __init__(self, spec, responses, calls):
        self.name = spec
        self.responses = iter(responses)
        self.calls = calls
        self.timing = StreamTiming()

    async def stream(self, messages, *, images, tools, max_tokens):
        assert images == tools == ()
        assert max_tokens == model_council.MAX_TOKENS
        self.calls.append((self.name, json.loads(messages[-1].content)))
        reply = next(self.responses)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, list):
            for chunk in reply:
                yield chunk
        else:
            text = reply if isinstance(reply, str) else json.dumps(reply)
            yield text[:10]
            yield text[10:]


def factory(scripts, calls):
    return lambda spec, config: Scripted(spec, scripts[spec], calls)


def run(specs, scripts, *, hosted=None, metered=None, config=None, task="Edit a copy"):
    calls = []
    result = asyncio.run(
        model_council.convene(
            task, specs, config or Config(), hosted=hosted, metered=metered, factory=factory(scripts, calls)
        )
    )
    return result, calls


def test_single_default_and_no_execution():
    r, calls = run(["ollama:qwen3:4b"], {"ollama:qwen3:4b": [BASE_PLAN]})
    assert r["status"] == "single_member_unreviewed"
    assert r["recommended_plan"] == BASE_PLAN
    assert r["calls"] == len(calls) == 1
    assert not r["execution_authorized"] and not r["executed"]


def test_full_council_and_peer_critique():
    names = ["ollama:a", "lmstudio:b", "gemini:flash", "deepseek:flash"]
    scripts = {n: [BASE_PLAN, REVIEW] for n in names}
    scripts[names[0]].append(SYNTHESIS)
    r, calls = run(names, scripts, hosted=names[2:], metered=names[2:])
    assert len(r["proposals"]) == len(r["reviews"]) == 4
    assert r["calls"] == len(calls) == 9
    assert r["status"] == "deliberated_recommendation"
    assert r["recommended_plan"] == SYNTHESIS
    assert all(set(body) == {"task"} for _, body in calls[:4])
    assert all(set(body) == {"task", "proposals"} for _, body in calls[4:8])
    assert all("member" not in p for p in calls[-1][1]["proposals"])
    assert calls[-1][0] == names[0]  # local moderator
    assert not r["executed"]


def test_partial_failure_no_paid_fallback():
    names = ["ollama:a", "chatgpt:"]
    r, calls = run(
        names, {names[0]: [BASE_PLAN], names[1]: [ProviderError("quota exceeded", status=429)]}, hosted=[names[1]]
    )
    assert r["status"] == "single_member_unreviewed"
    assert r["recommended_plan"] == BASE_PLAN
    assert len(calls) == 2
    assert r["failures"] == [{"member": names[1], "stage": "proposal", "reason": "ProviderError"}]


def test_failed_reviews_dont_claim_synthesis():
    names = ["ollama:a", "ollama:b"]
    r, calls = run(
        names, {names[0]: [BASE_PLAN, REVIEW], names[1]: [BASE_PLAN, {"preferred": "P99", "critique": ["bad"]}]}
    )
    assert r["recommended_plan"] is None
    assert r["status"] == "review_required"
    assert len(calls) == 4


@pytest.mark.parametrize(
    "spec,hosted,metered",
    [
        ("chatgpt:", [], []),
        ("anthropic:claude", ["anthropic:claude"], []),
        ("gemini:flash", [], ["gemini:flash"]),
        ("deepseek:flash", [], []),
        ("ollama:qwen3:cloud", [], []),
        ("ollama:gpt-oss-cloud", [], []),
        ("gemini-live:flash", ["gemini-live:flash"], ["gemini-live:flash"]),
        ("fake:demo", [], []),
    ],
)
def test_no_unapproved_or_unsupported_egress(spec, hosted, metered):
    with pytest.raises(ConfigError):
        run([spec], {}, hosted=hosted, metered=metered)


def test_alias_duplicate_rejected():
    with pytest.raises(ConfigError, match="duplicate"):
        run(["codex:", "chatgpt:"], {})


def test_remote_ollama_endpoint_refused(monkeypatch):
    monkeypatch.setenv("FREEFALL_OLLAMA_BASE_URL", "https://example.org/v1")
    with pytest.raises(ConfigError, match="loopback"):
        run(["ollama:a"], {})


def test_nonofficial_cloud_endpoint_refused(monkeypatch):
    monkeypatch.setenv("FREEFALL_DEEPSEEK_BASE_URL", "https://example.org/v1")
    with pytest.raises(ConfigError, match="official"):
        run(["deepseek:a"], {}, hosted=["deepseek:a"], metered=["deepseek:a"])


@pytest.mark.parametrize(
    "bad",
    [
        "click 5 5",
        "{}",
        '{"summary":"x","summary":"y"}',
        json.dumps(BASE_PLAN) + " trailing",
        "x" * 2000,
        {**BASE_PLAN, "commands": ["delete"]},
        {**BASE_PLAN, "checks": []},
        {**BASE_PLAN, "risks": ["\n"]},
    ],
)
def test_invalid_reply_inert(bad):
    r, calls = run(["ollama:a"], {"ollama:a": [bad]})
    assert r["recommended_plan"] is None
    assert r["status"] == "no_valid_proposal"
    assert len(calls) == 1


def test_duplicate_stream_deltas_and_reordering():
    raw = json.dumps(BASE_PLAN)
    r, _ = run(["ollama:a"], {"ollama:a": [[Delta(raw[10:], 10), Delta(raw[:10], 0), Delta(raw[:10], 0)]]})
    assert r["recommended_plan"] == BASE_PLAN


def test_conflicting_stream_deltas_are_refused():
    raw = json.dumps(BASE_PLAN)
    r, _ = run(["ollama:a"], {"ollama:a": [[Delta(raw[:10], 0), Delta("wrong", 0), Delta(raw[10:], 10)]]})
    assert r["recommended_plan"] is None


def test_redact_secrets_prior_to_peer_sharing(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "fake-sensitive-council-key-123456")
    value = "fake-sensitive-council-key-123456"
    p = {**BASE_PLAN, "risks": [value]}
    r, calls = run(
        ["ollama:a", "ollama:b"], {"ollama:a": [p, REVIEW, SYNTHESIS], "ollama:b": [BASE_PLAN, REVIEW]}, task=value
    )
    assert value not in json.dumps(calls)
    assert value not in json.dumps(r)
    assert r["task_sha256"] != r["shared_task_sha256"]


def test_cli_entry_point(monkeypatch, capsys):
    original = model_council.convene
    seen = []

    async def stub(task, specs, cfg, **kwargs):
        return await original(task, specs, cfg, factory=factory({"ollama:qwen3:4b": [BASE_PLAN]}, seen), **kwargs)

    monkeypatch.setattr(model_council, "convene", stub)
    assert cli.main(["council", "--text", "Test the copy"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "single_member_unreviewed"
    assert seen[0][0] == "ollama:qwen3:4b"


def test_real_chatgpt_adapter_plan_only_rejects_api_account(monkeypatch, tmp_path):
    from freefall.providers import chatgpt

    class Account:
        account = {"type": "apiKey"}

    async def existing(*args):
        return Account()

    monkeypatch.setattr(chatgpt, "shared_client", existing)
    p = chatgpt.ChatGPTProvider(argv=["stub"], workdir=str(tmp_path), require_chatgpt_account=True)
    with pytest.raises(ProviderError, match="API-key fallback is disabled"):
        asyncio.run(p._client())


def test_real_provider_adapters_transport_fixture(monkeypatch):
    import httpx
    from freefall.providers import _http

    names = ["ollama:local", "anthropic:claude-test", "gemini:gemini-test", "deepseek:deepseek-test"]
    for vendor in ("ANTHROPIC", "GEMINI", "DEEPSEEK"):
        monkeypatch.setenv(vendor + "_API_KEY", "fixture-not-a-real-key-" + vendor)
    seen = []

    def handler(request):
        body = json.loads(request.content)
        host = request.url.host
        seen.append((host, body))
        n = len(seen)
        reply = json.dumps(BASE_PLAN if n <= 4 else REVIEW if n <= 8 else SYNTHESIS)
        assert "tools" not in body and "image_url" not in str(body) and "inline_data" not in str(body)
        if host == "api.anthropic.com":
            events = [
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": reply}},
                {"type": "message_stop"},
            ]
        elif host == "generativelanguage.googleapis.com":
            events = [{"candidates": [{"content": {"parts": [{"text": reply}]}, "finishReason": "STOP"}]}]
        else:
            events = [{"choices": [{"delta": {"content": reply}, "finish_reason": "stop"}]}]
        return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n")

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            monkeypatch.setattr(_http, "client", lambda base_url="": c)
            return await model_council.convene(
                "Edit a scratch copy", names, Config(), hosted=names[1:], metered=names[1:]
            )

    r = asyncio.run(go())
    assert r["recommended_plan"] == SYNTHESIS
    assert len(seen) == 9
    assert {host for host, _ in seen} == {
        "localhost",
        "api.anthropic.com",
        "generativelanguage.googleapis.com",
        "api.deepseek.com",
    }


def test_free_router_price_guard_and_no_paid_substitute(monkeypatch):
    import httpx
    from freefall.providers import _http

    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture-free-only-key")
    spec = "openrouter:some/model:free"
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(429, json={"error": {"message": "Free quota exhausted"}})

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            monkeypatch.setattr(_http, "client", lambda base_url="": c)
            return await model_council.convene("Test", [spec], Config(), hosted=[spec])

    r = asyncio.run(go())
    assert r["members"][0]["route"] == "free-router"
    assert r["status"] == "no_valid_proposal" and len(seen) == 1
    payload = seen[0]
    assert payload["model"] == "some/model:free" and "models" not in payload
    assert payload["provider"] == {"max_price": {"prompt": 0, "completion": 0, "request": 0}, "allow_fallbacks": False}


def test_local_schema_opt_in_wire_schema_matches_stage(monkeypatch):
    import httpx
    from freefall.providers import _http

    seen = []

    def handler(request):
        payload = json.loads(request.content)
        seen.append(payload)
        stage = payload["response_format"]["json_schema"]["name"]
        reply = json.dumps(REVIEW if stage == "council_review" else BASE_PLAN)
        return httpx.Response(
            200, text=f"data: {json.dumps({'choices': [{'delta': {'content': reply}}]})}\n\ndata: [DONE]\n\n"
        )

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            monkeypatch.setattr(_http, "client", lambda base_url="": c)
            return await model_council.convene("Test", ["ollama:a", "ollama:b"], Config())

    receipt = asyncio.run(go())
    assert receipt["status"] == "deliberated_recommendation" and len(seen) == 5
    assert [x["response_format"]["json_schema"]["name"] for x in seen] == [
        "council_proposal",
        "council_proposal",
        "council_review",
        "council_review",
        "council_synthesis",
    ]
    review_schema = seen[2]["response_format"]["json_schema"]["schema"]
    assert review_schema["properties"]["preferred"]["enum"] == ["P1", "P2"]
    assert all(x["temperature"] == 0 for x in seen)


def test_plain_local_removes_schema_without_removing_validation(monkeypatch):
    import httpx
    from freefall.providers import _http

    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"bad json"}}]}\n\ndata: [DONE]\n\n')

    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            monkeypatch.setattr(_http, "client", lambda base_url="": c)
            return await model_council.convene("Test", ["ollama:a"], Config(), structured_local=False)

    r = asyncio.run(go())
    assert "response_format" not in seen[0] and len(seen) == 1
    assert r["recommended_plan"] is None

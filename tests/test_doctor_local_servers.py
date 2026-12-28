import asyncio

import httpx

from freefall.cli import _local_servers
from freefall.config import Config


def test_local_servers_requires_200_openai_json_and_skips_loopback_proxy(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")

    def handler(request: httpx.Request) -> httpx.Response:
        port = request.url.port
        if port == 11434:
            return httpx.Response(200, json={"object": "list", "data": [{"id": "llama3"}]})
        if port == 1234:
            return httpx.Response(403, text="proxy denied")
        if port == 8000:
            return httpx.Response(200, text="<html>not an openai server</html>")
        raise AssertionError(f"unexpected port {port}")

    cfg = Config()
    status = dict(asyncio.run(_local_servers(cfg, transport=httpx.MockTransport(handler))))
    assert status["ollama"] == f"reachable at {cfg.base_url('ollama')} (1 models)"
    assert status["lmstudio"] == f"HTTP 403 ({cfg.base_url('lmstudio')})"
    assert status["vllm"] == f"unexpected response ({cfg.base_url('vllm')})"


def test_local_servers_loopback_does_not_hit_proxy(monkeypatch):
    seen_trust_env = []
    real_client = httpx.AsyncClient

    class SpyClient(real_client):
        def __init__(self, *args, **kwargs):
            seen_trust_env.append(kwargs.get("trust_env", True))
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", SpyClient)
    status = dict(
        asyncio.run(
            _local_servers(
                Config(), transport=httpx.MockTransport(lambda request: httpx.Response(503, text="Service Unavailable"))
            )
        )
    )
    assert seen_trust_env == [False]  # no remote proxy client needed for loopback-only probes
    assert all(not msg.startswith("reachable") for msg in status.values())


def test_local_servers_sends_bearer_auth_when_ollama_api_key_is_set(monkeypatch):
    # public #1276, #1283: Ollama's key goes to Ollama's address only.
    token = "-".join(["synthetic", "ollama", "doctor"])
    monkeypatch.delenv("OLLAMA_API_KEY", raising=False)
    seen_headers: dict[int, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        port = request.url.port
        seen_headers[port] = request.headers.get("authorization")
        if port == 11434:
            if request.headers.get("authorization") != f"Bearer {token}":
                return httpx.Response(401, json={"error": "API key required"})
            return httpx.Response(200, json={"object": "list", "data": [{"id": "qwen"}]})
        return httpx.Response(503, text="down")

    cfg = Config()
    status_no_key = dict(asyncio.run(_local_servers(cfg, transport=httpx.MockTransport(handler))))
    assert seen_headers[11434] is None
    assert status_no_key["ollama"] == f"HTTP 401 ({cfg.base_url('ollama')})"

    monkeypatch.setenv("OLLAMA_API_KEY", token)
    seen_headers.clear()
    status_with_key = dict(asyncio.run(_local_servers(cfg, transport=httpx.MockTransport(handler))))
    assert seen_headers[11434] == f"Bearer {token}"
    assert seen_headers[1234] is None and seen_headers[8000] is None
    assert status_with_key["ollama"] == f"reachable at {cfg.base_url('ollama')} (1 models)"


def test_missing_optional_socks_support_does_not_abort_loopback_checks(monkeypatch):
    real_client = httpx.AsyncClient

    class MissingSocksClient(real_client):
        def __init__(self, *args, **kwargs):
            if kwargs.get("trust_env", True):
                raise ImportError("SOCKS transport absent")
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", MissingSocksClient)
    cfg = Config()
    cfg.base_urls["lmstudio"] = "https://example.invalid/v1"
    status = dict(
        asyncio.run(
            _local_servers(
                cfg,
                transport=httpx.MockTransport(
                    lambda request: httpx.Response(200, json={"data": [{"id": "local-model"}]})
                ),
            )
        )
    )
    assert status["ollama"].startswith("reachable")
    assert "proxy transport unavailable" in status["lmstudio"]
    assert status["vllm"].startswith("reachable")


def test_unsupported_platform_does_not_report_macos_permission_problem(monkeypatch):
    from freefall import cli

    monkeypatch.setattr(cli.sys, "platform", "linux")
    rows = cli._perm_checks()
    assert rows[0][:2] == ("Desktop CLI", "UNSUPPORTED")
    fixes = cli.terminal_permission_fixes(rows, "terminal")
    assert len(fixes) == 1 and "native client" in fixes[0]
    assert "System Settings" not in fixes[0]

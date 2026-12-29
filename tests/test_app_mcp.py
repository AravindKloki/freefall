"""Direct app-server handshake and explicit Music Studio MCP profile."""

import asyncio
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest

from freefall import app_mcp
from freefall import mcp


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1:3001/mcp",
        "http://localhost:3001/mcp",
        "http://127.0.0.1:3001/admin",
        "http://127.0.0.1:3001/mcp?x=1",
        "http://127.0.0.1:3001/mcp#secret",
        "http://user@127.0.0.1:3001/mcp",
        "http://169.254.169.254:3001/mcp",
        "http://127.0.0.1/mcp",
        "http://127.0.0.1:0/mcp",
    ],
)
def test_nonlocal_or_unexpected_endpoint(url):
    with pytest.raises(ValueError, match="127.0.0.1"):
        app_mcp.loopback_url(url)


def test_inventory_pins_identity_and_schema_no_tool_call():
    session = AsyncMock()
    session.initialize.return_value = NS(serverInfo=NS(name="Verified", version="1"), protocolVersion="2025-11-25")
    schema = {"type": "object", "properties": {}}
    session.list_tools.return_value = NS(tools=[NS(name="inspect", inputSchema=schema)], nextCursor=None)
    result = asyncio.run(app_mcp.inspect_session(session, name="Verified", version="1"))
    assert result["tools"] == [{"name": "inspect", "input_schema_sha256": app_mcp.schema_sha256(schema)}]
    assert result["tool_calls"] == 0
    session.call_tool.assert_not_called()
    with pytest.raises(app_mcp.AppMCPError, match="identity"):
        asyncio.run(app_mcp.inspect_session(session, name="Other", version="1"))


def test_loopback_actual_sdk_protocol_through_mock_http():
    calls = []

    def handler(req):
        assert req.url.host == "127.0.0.1" and req.headers["authorization"] == "Bearer token"
        data = json.loads(req.content) if req.content else {}
        calls.append(data.get("method"))
        if data.get("method") == "initialize":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": data["id"],
                    "result": {
                        "protocolVersion": "2025-11-25",
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "Custom", "version": "1"},
                    },
                },
            )
        if data.get("method") == "notifications/initialized":
            return httpx.Response(202)
        if data.get("method") == "tools/list":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": data["id"],
                    "result": {"tools": [{"name": "read_state", "inputSchema": {"type": "object", "properties": {}}}]},
                },
            )
        raise AssertionError("Unexpected action")

    r = asyncio.run(
        app_mcp.inspect_loopback(
            "http://127.0.0.1:3001/mcp",
            name="Custom",
            version="1",
            approved=True,
            token="token",
            transport=httpx.MockTransport(handler),
        )
    )
    assert r["server"] == "Custom" and r["tools"][0]["name"] == "read_state"
    assert calls == ["initialize", "notifications/initialized", "tools/list"]


def test_loopback_no_redirect_or_unapproved():
    seen = []

    def handler(req):
        seen.append(req.url.host)
        return httpx.Response(307, headers={"Location": "https://evil.example/mcp"})

    async def run():
        with pytest.raises(app_mcp.AppMCPError, match="authorization"):
            await app_mcp.inspect_loopback("http://127.0.0.1:3001/mcp", name="Custom", version="1", approved=False)
        with pytest.raises(app_mcp.AppMCPError, match="connection failed"):
            await app_mcp.inspect_loopback(
                "http://127.0.0.1:3001/mcp",
                name="Custom",
                version="1",
                approved=True,
                token="token",
                transport=httpx.MockTransport(handler),
            )

    asyncio.run(run())
    assert seen == ["127.0.0.1"]


def test_music_provenance_and_no_directive():
    abc = "X:1\nM:4/4\nL:1/4\nQ:1/4=104\nK:Dm\nD A F E |"
    assert app_mcp.abc_input(abc, "original") == {"abcNotation": abc}
    for kind in ("downloaded", "copyrighted_song"):
        with pytest.raises(ValueError):
            app_mcp.abc_input(abc, kind)
    with pytest.raises(ValueError):
        app_mcp.abc_input(abc + "\n%%include file", "original")


def test_music_release_hash_and_disabled(monkeypatch, tmp_path):
    node = tmp_path / ("node.exe" if os.name == "nt" else "node")
    node.touch()
    pkg = tmp_path / "package"
    pkg.mkdir()
    (pkg / "package.json").write_bytes(b"modified")
    monkeypatch.setattr(app_mcp, "MUSIC_FILE_SHA", {"package.json": hashlib.sha256(b"expected").hexdigest()})
    with pytest.raises(app_mcp.AppMCPError, match="hash changed"):
        app_mcp.MusicStudio(node, pkg)
    monkeypatch.delenv("FREEFALL_MUSIC_STUDIO_ENABLED", raising=False)
    with pytest.raises(app_mcp.AppMCPError, match="Configure"):
        app_mcp.MusicStudio.configured()


def test_actual_music_studio_connection_and_freefall_mcp(monkeypatch):
    node = os.environ.get("FREEFALL_TEST_MUSIC_NODE")
    package = os.environ.get("FREEFALL_TEST_MUSIC_PACKAGE")
    if not node or not package:
        pytest.skip("Opt-in verified separate Music Studio release")
    monkeypatch.setenv("FREEFALL_MUSIC_STUDIO_ENABLED", "1")
    monkeypatch.setenv("FREEFALL_MUSIC_NODE", node)
    monkeypatch.setenv("FREEFALL_MUSIC_STUDIO_DIR", package)
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run():
        studio = app_mcp.MusicStudio(Path(node), Path(package))
        inventory = await studio.inspect(approved=True)
        assert inventory["version"] == "0.17.0" and len(inventory["tools"]) == 10
        assert inventory["approved_tools"] == ["analyze-harmony", "convert-abc-to-strudel"]
        with pytest.raises(app_mcp.AppMCPError, match="Unreviewed"):
            await studio._request("create-share-link", {}, approved=True)
        async with create_connected_server_and_client_session(mcp.build(bridge=AsyncMock())) as client:
            r = await client.call_tool("freefall_music_studio_harmony", {"notes": ["C4", "Eb4", "G4"]})
            payload = r.structuredContent or json.loads(r.content[0].text)
            assert not r.isError and "C minor" in payload["text"][0]
            r = await client.call_tool(
                "freefall_music_studio_convert",
                {
                    "abc": "X:1\nT:Original test phrase\nM:4/4\nL:1/4\nQ:1/4=104\nK:Dm\nD A F E | G B, C A, |",
                    "origin": "original",
                },
            )
            payload = r.structuredContent or json.loads(r.content[0].text)
            assert not r.isError and "setcps" in payload["text"][0]
            assert not payload["played"] and not payload["uploaded"]

    asyncio.run(run())

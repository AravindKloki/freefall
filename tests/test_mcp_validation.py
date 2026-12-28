"""Unit tests for MCP point instruction and HTTP listen address validation."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from freefall import mcp


@pytest.mark.parametrize(
    "instruction",
    [
        "",
        "   ",
        "click OK\nkey Return",
        "click\rOK",
        "click\x00OK",
    ],
)
def test_point_rejects_multiline_or_non_printable(instruction):
    bridge = AsyncMock()
    server = mcp.build(bridge=bridge)
    tool = server._tool_manager.get_tool("freefall_point")

    with pytest.raises(ValueError, match="point instruction"):
        asyncio.run(tool.fn(instruction))
    bridge.call.assert_not_called()


@pytest.mark.parametrize(
    "bad_http",
    [
        "8766",
        "127.0.0.1:notaport",
        "127.0.0.1:0",
        "127.0.0.1:70000",
    ],
)
def test_run_rejects_invalid_http_listen_spec(monkeypatch, bad_http):
    _never_serve(monkeypatch)
    with pytest.raises(ValueError, match="MCP HTTP"):
        mcp.run(bad_http)


@pytest.mark.parametrize("host", ["0.0.0.0", "localhost", "::", "[::1]", "192.168.1.2", ""])
def test_run_still_listens_on_loopback_only(monkeypatch, host):
    _never_serve(monkeypatch)
    with pytest.raises(ValueError, match="MCP HTTP requires 127.0.0.1"):
        mcp.run(f"{host}:8766")


def test_run_serves_a_valid_loopback_spec(monkeypatch):
    seen = {}

    class _Server:
        async def run_streamable_http_async(self):
            pass

    class _Bridge:
        async def close(self):
            pass

    def fake_build(bridge, host, port, *, http):
        seen.update(host=host, port=port, http=http)
        return _Server()

    monkeypatch.setattr(mcp, "Bridge", _Bridge)
    monkeypatch.setattr(mcp, "build", fake_build)
    mcp.run("127.0.0.1:8766")
    assert seen == {"host": "127.0.0.1", "port": 8766, "http": True}


def _never_serve(monkeypatch):
    # A spec that slips past validation must fail here, not start a server.
    def refuse():
        raise AssertionError("run() reached serving with an invalid listen spec")

    monkeypatch.setattr(mcp, "Bridge", refuse)


def test_caption_mcp_does_not_access_bridge_or_files():
    bridge = AsyncMock()
    server = mcp.build(bridge=bridge)
    tool = server._tool_manager.get_tool("freefall_validate_short_captions")
    result = asyncio.run(tool.fn(2, [{"start_ms": 0, "end_ms": 1400, "text": "வணக்கம்"}]))
    assert result["cue_count"] == 1 and "வணக்கம்" in result["srt"]
    with pytest.raises(ValueError):
        asyncio.run(tool.fn(1, [{"start_ms": 0, "end_ms": 1400, "text": "Too long"}]))
    bridge.call.assert_not_called()


def test_caption_mcp_in_memory_protocol():
    import json

    from mcp.shared.memory import create_connected_server_and_client_session

    async def call():
        bridge = AsyncMock()
        async with create_connected_server_and_client_session(mcp.build(bridge=bridge)) as client:
            result = await client.call_tool(
                "freefall_validate_short_captions",
                {
                    "duration_seconds": 2,
                    "cues": [{"start_ms": 100, "end_ms": 1800, "text": "வணக்கம்"}],
                },
            )
            assert not result.isError
            payload = result.structuredContent or json.loads(result.content[0].text)
            assert payload["cue_count"] == 1
            assert "வணக்கம்" in payload["srt"]
            failure = await client.call_tool(
                "freefall_validate_short_captions",
                {
                    "duration_seconds": 1,
                    "cues": [{"start_ms": 100, "end_ms": 1800, "text": "Too long"}],
                },
            )
            assert failure.isError
        bridge.call.assert_not_called()

    asyncio.run(call())

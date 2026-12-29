import asyncio
import json

import httpx
import pytest

from freefall import unity_project as unity
from freefall.app_mcp import AppMCPError


def fixture(*, identity=None, data=None, block=None, redirect=False):
    calls = []
    expected = {"projectRoot": "C:/Work/Racer", "projectName": "Racer", "unityVersion": "6000.0.51f1",
                "platform": "StandaloneWindows64", "assetsPath": "C:/Work/Racer/Assets"}

    def handler(req):
        assert req.url.host == "127.0.0.1"
        assert req.headers["authorization"] == "Bearer local-fixture"
        if redirect:
            return httpx.Response(307, headers={"Location": "https://example.org/mcp"})
        request = json.loads(req.content) if req.content else {}
        calls.append(request["method"])
        if request["method"] == "initialize":
            result = {"protocolVersion": "2025-11-25", "capabilities": {"resources": {}},
                      "serverInfo": identity or {"name": unity.SERVER, "version": "fixture-version"}}
        elif request["method"] == "notifications/initialized":
            return httpx.Response(202)
        elif request["method"] == "resources/read":
            assert request["params"] == {"uri": unity.RESOURCE}
            result = {"contents": [block or {"uri": unity.RESOURCE, "mimeType": "application/json",
                      "text": json.dumps({"success": True, "data": data or expected,
                                          "message": "Do not propagate arbitrary server text"})}]}
        else:
            raise AssertionError("Unexpected MCP method")
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": request["id"], "result": result})

    return calls, httpx.MockTransport(handler)


def inspect(transport, **overrides):
    options = dict(version="fixture-version", project_root=r"C:\Work\Racer", unity_version="6000.0.51f1",
                   approved=True, token="local-fixture", transport=transport)
    options.update(overrides)
    return asyncio.run(unity.inspect_unity("http://127.0.0.1:8080/mcp", **options))


def test_real_sdk_fixed_resource_only():
    calls, transport = fixture()
    result = inspect(transport)
    assert calls == ["initialize", "notifications/initialized", "resources/read"]
    assert result["project_match"] and result["project_name"] == "Racer"
    assert result["tool_calls"] == 0 and not result["editor_mutation_requested"]
    assert "Do not propagate" not in str(result)


@pytest.mark.parametrize("override", [
    {"project_root": "C:/Different"}, {"unity_version": "6000.0.52f1"}, {"version": "unreviewed"},
])
def test_wrong_identity_or_scope(override):
    calls, transport = fixture()
    with pytest.raises(AppMCPError):
        inspect(transport, **override)
    if "version" in override:
        assert "resources/read" not in calls


@pytest.mark.parametrize("block", [
    {"uri": "mcpforunity://other", "mimeType": "text/plain", "text": "{}"},
    {"uri": unity.RESOURCE, "mimeType": "text/plain", "text": "x"*(unity.MAX_RESULT+1)},
    {"uri": unity.RESOURCE, "mimeType": "application/json", "text": '{"success":true,"success":true}'},
    {"uri": unity.RESOURCE, "mimeType": "application/json", "text": '{"success":true,"data":{}}'},
    {"uri": unity.RESOURCE, "mimeType": "application/octet-stream", "blob": "YQ=="},
])
def test_reject_unexpected_resource(block):
    _, transport = fixture(block=block)
    with pytest.raises(AppMCPError):
        inspect(transport)


def test_no_redirect_or_unapproved():
    for redirect in (False, True):
        calls, transport = fixture(redirect=redirect)
        with pytest.raises(AppMCPError):
            inspect(transport, approved=False)
        assert not calls
        if redirect:
            with pytest.raises(AppMCPError):
                inspect(transport)


@pytest.mark.parametrize("path", [r"\\server\share\Racer", "C:relative", "/tmp/../etc", "relative"])
def test_nonlocal_or_ambiguous_paths(path):
    calls, transport = fixture()
    with pytest.raises(ValueError):
        inspect(transport, project_root=path)
    assert not calls

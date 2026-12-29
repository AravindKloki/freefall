"""One fixed read-only Unity MCP resource, bound to reviewed local identity.

The reviewed upstream scene tool can refresh assets even on nominally
read-only paths; it is deliberately not invoked. No editor tool calls.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import timedelta
from pathlib import PurePosixPath, PureWindowsPath

import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import AnyUrl

from .app_mcp import AppMCPError, TIMEOUT, _identity, loopback_url

SERVER = "mcp-for-unity-server"
RESOURCE = "mcpforunity://project/info"
MAX_RESULT = 16 * 1024
VERSION = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")


def _path(value, *, windows):
    if not isinstance(value, str) or not 1 <= len(value) <= 1024 or any(not c.isprintable() for c in value):
        raise ValueError("Use an explicit local project path")
    if windows:
        p = PureWindowsPath(value)
        if not p.is_absolute() or not re.fullmatch(r"[A-Za-z]:", p.drive):
            raise ValueError("Use a local drive, not a UNC or device path")
        if any(":" in part or part.endswith((" ", ".")) for part in p.parts[1:]):
            raise ValueError("Unsupported local project path")
    else:
        p = PurePosixPath(value)
        if not p.is_absolute() or p.anchor != "/" or "\\" in value:
            raise ValueError("Use an absolute local project path")
    if ".." in p.parts or len(p.parts) < 2:
        raise ValueError("Use a direct project directory path")
    return p


def _pairs(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("Duplicate response key")
        result[k] = v
    return result


async def _read(session, *, version, project_root, unity_version):
    windows = bool(re.match(r"^[A-Za-z]:[\\/]", project_root))
    root = _path(project_root, windows=windows)
    init = await session.initialize()
    if (init.serverInfo.name, init.serverInfo.version) != (SERVER, version):
        raise AppMCPError("Unity MCP server identity changed; re-review local installation")
    result = await session.read_resource(AnyUrl(RESOURCE))
    if len(result.contents) != 1:
        raise AppMCPError("Unexpected Unity project-info response")
    block = result.contents[0]
    if (str(block.uri) != RESOURCE or not isinstance(getattr(block, "text", None), str)
            or block.mimeType not in (None, "text/plain", "application/json")
            or len(block.text.encode("utf-8")) > MAX_RESULT):
        raise AppMCPError("Unexpected Unity project-info response")
    payload = json.loads(block.text, object_pairs_hook=_pairs)
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise AppMCPError("Unity project-info resource not available")
    data = payload.get("data")
    if not isinstance(data, dict) or not {"projectRoot", "projectName", "unityVersion", "platform", "assetsPath"} <= data.keys():
        raise AppMCPError("Unity resource schema not recognized")
    if (_path(data["projectRoot"], windows=windows) != root
            or _path(data["assetsPath"], windows=windows) != root / "Assets"
            or data["unityVersion"] != unity_version
            or data["projectName"] != root.name):
        raise AppMCPError("Unexpected active Unity project or editor version; stop")
    platform = data["platform"]
    if not isinstance(platform, str) or not VERSION.fullmatch(platform):
        raise AppMCPError("Unexpected Unity target platform")
    # Return only the fixed validated fields, no raw instructions or private
    # paths from another editor. This is a server declaration, not attestation.
    return {"server": SERVER, "server_reported_version": version, "resource": RESOURCE,
            "project_name": root.name, "unity_version": unity_version, "platform": platform,
            "project_match": True, "identity_is_server_declared": True,
            "resource_reads": 1, "tool_calls": 0, "editor_mutation_requested": False,
            "scene_or_asset_inventory": False}


async def inspect_unity(url, *, version, project_root, unity_version, approved, token=None, transport=None):
    if approved is not True:
        raise AppMCPError("Explicit local authorization required for Unity MCP")
    url = loopback_url(url)
    _identity(SERVER, version)
    if not isinstance(unity_version, str) or not VERSION.fullmatch(unity_version):
        raise ValueError("Specify the exact reviewed Unity editor version")
    if not isinstance(project_root, str):
        raise ValueError("Specify the exact local project directory")
    _path(project_root, windows=bool(re.match(r"^[A-Za-z]:[\\/]", project_root)))
    if token is not None and (
        not isinstance(token, str) or not 1 <= len(token) <= 2048
        or any(ord(c) < 33 or ord(c) > 126 for c in token)
    ):
        raise ValueError("Invalid locally configured app-server token")
    headers = {"Authorization": "Bearer " + token} if token else {}
    try:
        async with asyncio.timeout(TIMEOUT):
            async with httpx.AsyncClient(trust_env=False, follow_redirects=False, headers=headers, timeout=10,
                                         transport=transport) as client:
                async with streamable_http_client(url, http_client=client) as (read, write, _):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as session:
                        return await _read(session, version=version, project_root=project_root, unity_version=unity_version)
    except AppMCPError:
        raise
    except Exception:
        raise AppMCPError("Unity project-info request failed; check reviewed local server") from None

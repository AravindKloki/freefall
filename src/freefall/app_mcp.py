"""Direct, explicitly configured local MCP app-server calls.

Generic loopback connections are inventory-only. Operational calls use
reviewed profiles with fixed identities, tool names and input-schema hashes;
never execute remote tool instructions or auto-register arbitrary servers.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from urllib.parse import urlsplit

import httpx
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.client.streamable_http import streamable_http_client

MAX_TOOLS = 512
MAX_SCHEMA = 64 * 1024
TIMEOUT = 20


class AppMCPError(RuntimeError):
    pass


def schema_sha256(schema):
    data = json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    if len(data) > MAX_SCHEMA:
        raise AppMCPError("Tool schema exceeds review budget")
    return hashlib.sha256(data).hexdigest()


def _identity(name, version):
    if not all(isinstance(x, str) and 1 <= len(x) <= 128 and not any(ord(c) < 32 for c in x) for x in (name, version)):
        raise ValueError("Supply exact reviewed MCP server name and version")


async def inspect_session(session, *, name, version):
    _identity(name, version)
    init = await session.initialize()
    if (init.serverInfo.name, init.serverInfo.version) != (name, version):
        raise AppMCPError("Unexpected app-server identity or version; stop and review")
    tools = {}
    cursor = None
    seen = set()
    for _ in range(8):
        result = await session.list_tools(cursor=cursor)
        for tool in result.tools:
            if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", tool.name) or tool.name in tools:
                raise AppMCPError("Unexpected or duplicate MCP tool name")
            tools[tool.name] = schema_sha256(tool.inputSchema)
            if len(tools) > MAX_TOOLS:
                raise AppMCPError("App-server tool count exceeds review budget")
        cursor = result.nextCursor
        if cursor is None:
            return {
                "server": name,
                "version": version,
                "protocol": init.protocolVersion,
                "tools": [{"name": key, "input_schema_sha256": tools[key]} for key in sorted(tools)],
                "identity_is_server_declared": True,
                "tool_calls": 0,
            }
        if not isinstance(cursor, str) or len(cursor) > 512 or cursor in seen:
            raise AppMCPError("Unexpected tool inventory pagination")
        seen.add(cursor)
    raise AppMCPError("App-server inventory exceeded page budget")


def loopback_url(url):
    """No DNS lookup, remote host, userinfo, query, proxy or arbitrary path."""
    if not isinstance(url, str) or len(url) > 128:
        raise ValueError("Use an explicit local MCP endpoint")
    try:
        u = urlsplit(url)
        if (
            u.scheme != "http"
            or u.hostname != "127.0.0.1"
            or u.port is None
            or not 1 <= u.port <= 65535
            or u.username is not None
            or u.password is not None
            or u.query
            or u.fragment
            or u.path not in ("/mcp", "/mcp/")
            or u.netloc != f"127.0.0.1:{u.port}"
        ):
            raise ValueError
    except ValueError:
        raise ValueError("Use http://127.0.0.1:PORT/mcp or /mcp/ only") from None
    return url


async def inspect_loopback(url, *, name, version, approved, token=None, transport=None):
    if approved is not True:
        raise AppMCPError("Explicit local authorization required to inspect app server")
    url = loopback_url(url)
    _identity(name, version)
    if token is not None and (
        not isinstance(token, str) or not 1 <= len(token) <= 2048 or any(ord(c) < 33 or ord(c) > 126 for c in token)
    ):
        raise ValueError("Invalid locally configured app-server token")
    headers = {"Authorization": "Bearer " + token} if token else {}
    try:
        async with asyncio.timeout(TIMEOUT):
            async with httpx.AsyncClient(
                trust_env=False, follow_redirects=False, headers=headers, timeout=10, transport=transport
            ) as client:
                async with streamable_http_client(url, http_client=client) as (read, write, _):
                    async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as session:
                        return await inspect_session(session, name=name, version=version)
    except AppMCPError:
        raise
    except Exception:
        raise AppMCPError("Local MCP inventory connection failed; check the selected server") from None


# Published unmodified npm 0.17.0, registry integrity verified in development.
# This separately installed AGPL program is not copied or bundled in Freefall.
MUSIC_IDENTITY = ("Music Studio", "0.17.0")
MUSIC_FILE_SHA = {
    "package.json": "72a80f72d183ddbb79b79a5dafffd9adb7de4e5459bb5edd0ee2afa52dddc303",
    "dist/index.js": "dee8d4c13a7c70fb400ed3e4fa5d75444b177ceb0ea1f96fef6bed94992cd1b9",
    "dist/server.js": "ac58cddf36b23f66e42a4c2a647c47dd52e62906d3915315c2984c823268bca9",
    "dist/sealed.txt": "8efdaa68e85c84bc3d1872ea5ce446578b05456816beb95219f7af8c130d360a",
    "dist/quickjs.wasm": "105c3bed22d457e43e3d1c3c1c6959fda62a8fe06f0fc8a985303c3a2be72232",
    "dist/strudel-validate-child.js": "0b4637b27fe2f09cec11712a47be45a6203975a3ccb02a4dff2407ec86b4b36e",
}
MUSIC_TOOLS = {
    "analyze-harmony": "214d9f17d9948ab6e09249f299fe1215c2f2fb1feec9414c72ee0457726baded",
    "convert-abc-to-strudel": "073dadfd33e52081e71ae8c8bb56c3edf36154a1585f134c10b6fd158e24839f",
}
NOTE = re.compile(r"[A-Ga-g](?:#|b)?[0-8]?")


def abc_input(abc, origin):
    if origin not in ("original", "user_provided_exact_notes"):
        raise ValueError("Use only original or exact user-provided note material")
    if not isinstance(abc, str) or not 1 <= len(abc) <= 4096:
        raise ValueError("Supply a short bounded ABC score")
    if (
        any(ord(c) < 32 and c not in "\n\t\r" for c in abc)
        or "%" in abc
        or re.search(r"(?m)^\s*(?:I|F|U|m):|\[(?:I|F|U|m):", abc)
        or re.search(r"(?i)https?://|file:", abc)
    ):
        raise ValueError("ABC directives, macros and external locations are not accepted")
    if not re.search(r"(?m)^K:[^\n]+", abc):
        raise ValueError("Supply ABC notation with an explicit key header")
    return {"abcNotation": abc}


class MusicStudio:
    def __init__(self, node: Path, package: Path):
        if not node.is_absolute() or not package.is_absolute():
            raise ValueError("Select explicit trusted installed Node and Music Studio paths")
        self.node, self.package = node.resolve(strict=True), package.resolve(strict=True)
        if self.node.name.lower() not in ("node", "node.exe") or not self.node.is_file():
            raise ValueError("Select the actual installed Node executable")
        for name, digest in MUSIC_FILE_SHA.items():
            p = self.package / name
            if p.is_symlink() or p.resolve(strict=True) != p or not p.is_file() or p.stat().st_size > 8 * 1024**2:
                raise AppMCPError("Invalid Music Studio release file")
            with p.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise AppMCPError("Music Studio package hash changed; re-review release")

    @classmethod
    def configured(cls):
        node, package = os.environ.get("FREEFALL_MUSIC_NODE"), os.environ.get("FREEFALL_MUSIC_STUDIO_DIR")
        if os.environ.get("FREEFALL_MUSIC_STUDIO_ENABLED") != "1" or not node or not package:
            raise AppMCPError("Configure the reviewed local Music Studio package and Node first")
        return cls(Path(node), Path(package))

    async def _request(self, tool=None, arguments=None, *, approved):
        if approved is not True:
            raise AppMCPError("Explicit local authorization required for Music Studio")
        if tool is not None and tool not in MUSIC_TOOLS:
            raise AppMCPError("Unreviewed Music Studio tool; execution refused")
        try:
            with TemporaryDirectory(prefix="freefall-app-mcp-") as tmp, TemporaryFile(mode="w+") as log:
                params = StdioServerParameters(
                    command=str(self.node),
                    args=[str(self.package / "dist/index.js"), "--stdio"],
                    cwd=tmp,
                    env={
                        "NODE_ENV": "production",
                        "HOME": tmp,
                        "USERPROFILE": tmp,
                        "TEMP": tmp,
                        "TMP": tmp,
                        "TMPDIR": tmp,
                    },
                )
                async with asyncio.timeout(TIMEOUT):
                    async with stdio_client(params, errlog=log) as (read, write):
                        async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as s:
                            info = await inspect_session(s, name=MUSIC_IDENTITY[0], version=MUSIC_IDENTITY[1])
                            inventory = {t["name"]: t["input_schema_sha256"] for t in info["tools"]}
                            if any(inventory.get(k) != v for k, v in MUSIC_TOOLS.items()):
                                raise AppMCPError("Music Studio tool schema changed; re-review release")
                            info["approved_tools"] = sorted(MUSIC_TOOLS)
                            if tool is None:
                                return info
                            result = await s.call_tool(tool, arguments=arguments)
                            if result.isError:
                                raise AppMCPError("Music Studio refused the reviewed request")
                            blocks = []
                            for block in result.content:
                                if block.type != "text":
                                    raise AppMCPError("Unexpected app response type; no execution or link opening")
                                blocks.append(block.text)
                            if sum(len(b.encode()) for b in blocks) > 16384:
                                raise AppMCPError("App response exceeds result budget")
                            return {
                                "server": MUSIC_IDENTITY[0],
                                "version": MUSIC_IDENTITY[1],
                                "tool": tool,
                                "text": blocks,
                                "tool_calls": 1,
                                "untrusted_response": True,
                                "played": False,
                                "uploaded": False,
                            }
        except AppMCPError:
            raise
        except Exception:
            raise AppMCPError("Music Studio local MCP connection failed") from None

    async def inspect(self, *, approved):
        return await self._request(approved=approved)

    async def harmony(self, notes, *, approved):
        if (
            not isinstance(notes, list)
            or not 2 <= len(notes) <= 8
            or any(not isinstance(n, str) or not NOTE.fullmatch(n) for n in notes)
        ):
            raise ValueError("Provide two to eight isolated note names")
        return await self._request("analyze-harmony", {"task": "detect-chord", "notes": notes}, approved=approved)

    async def convert(self, abc, origin, *, approved):
        return await self._request("convert-abc-to-strudel", abc_input(abc, origin), approved=approved)


def main():
    import argparse

    p = argparse.ArgumentParser(description="Inspect a local app MCP or call the reviewed Music Studio profile")
    p.add_argument("operation", choices=["inventory", "unity-project", "music-inventory", "music-harmony", "music-convert"])
    p.add_argument("--url")
    p.add_argument("--server-name")
    p.add_argument("--server-version")
    p.add_argument("--project-root")
    p.add_argument("--unity-version")
    p.add_argument("--bearer", action="store_true", help="Use FREEFALL_APP_MCP_TOKEN for this local endpoint")
    p.add_argument("--node", type=Path)
    p.add_argument("--music-studio-dir", type=Path)
    p.add_argument("--notes", nargs="+")
    p.add_argument("--abc-file", type=Path)
    p.add_argument("--origin", choices=["original", "user_provided_exact_notes"])
    p.add_argument("--confirm", choices=["CONNECT"])
    args = p.parse_args()
    if args.confirm != "CONNECT":
        p.error("Explicit local --confirm CONNECT required")
    if args.operation == "inventory":
        if not all((args.url, args.server_name, args.server_version)):
            p.error("Select local app endpoint and exact identity")
        token = os.environ.get("FREEFALL_APP_MCP_TOKEN") if args.bearer else None
        if args.bearer and not token:
            p.error("Configured local app MCP token missing")
        result = asyncio.run(
            inspect_loopback(args.url, name=args.server_name, version=args.server_version, approved=True, token=token)
        )
    elif args.operation == "unity-project":
        from .unity_project import inspect_unity
        if not all((args.url, args.server_version, args.project_root, args.unity_version)):
            p.error("Select reviewed local Unity server and exact project directory/editor version")
        token = os.environ.get("FREEFALL_APP_MCP_TOKEN") if args.bearer else None
        if args.bearer and not token:
            p.error("Configured local app MCP token missing")
        result = asyncio.run(inspect_unity(args.url, version=args.server_version,
                                         project_root=args.project_root, unity_version=args.unity_version,
                                         approved=True, token=token))
    else:
        if not args.node or not args.music_studio_dir:
            p.error("Select trusted Node and pinned Music Studio package")
        studio = MusicStudio(args.node, args.music_studio_dir)
        if args.operation == "music-inventory":
            result = asyncio.run(studio.inspect(approved=True))
        elif args.operation == "music-harmony":
            result = asyncio.run(studio.harmony(args.notes, approved=True))
        else:
            if not args.abc_file or not args.origin or args.abc_file.stat().st_size > 16384:
                p.error("Supply a bounded original or user-provided local ABC score")
            result = asyncio.run(studio.convert(args.abc_file.read_text(encoding="utf-8"), args.origin, approved=True))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""Freefall MCP tools. The app is the only live input backend."""

import asyncio
import hmac
import json
import os
import sys
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import Settings
from mcp.types import ImageContent, TextContent
from starlette.responses import Response
from pydantic import BaseModel, Field

from ..config import load_config
from ..server import Session, bearer_token, read_control_token, socket_path

Mode = Literal["dry-run", "background", "drive", "guide"]


class LocalHTTP(FastMCP):
    def streamable_http_app(self):
        token = bearer_token()  # the same check serve --allow-remote uses
        expected = ("Bearer " + token).encode()
        app = super().streamable_http_app()

        def authenticate(next_app):
            async def handle(scope, receive, send):
                if scope["type"] == "http":
                    values = [v for k, v in scope["headers"] if k.lower() == b"authorization"]
                    if len(values) != 1 or not hmac.compare_digest(values[0], expected):
                        return await Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})(
                            scope, receive, send
                        )
                await next_app(scope, receive, send)

            return handle

        app.add_middleware(authenticate)
        return app


class Decision(BaseModel):
    name: str
    kind: Literal["predicate", "choice", "score"]
    instructions: str
    options: list[str] | None = None
    levels: int | None = Field(None, ge=2, le=10)


QUERY_TIMEOUT = 10.0


class Bridge:
    def __init__(self):
        self.local = None

    async def close(self):
        if self.local:
            await self.local.close()
            self.local = None

    @staticmethod
    async def _open_windows(path):
        """(reader, writer, token) for the brain's loopback control port, or
        None when no brain is running (missing, stale or malformed endpoint)."""
        try:
            endpoint = json.loads(Path(path).read_text(encoding="utf-8"))
            port, token = int(endpoint["port"]), endpoint["token"]
            if not isinstance(token, str):
                return None
            async with asyncio.timeout(5):
                reader, writer = await asyncio.open_connection("127.0.0.1", port, limit=16 << 20)
        except (OSError, ValueError, KeyError, TypeError, TimeoutError):
            return None
        return reader, writer, token

    @staticmethod
    async def _open_unix(path):
        """(reader, writer, token) for the brain's unix control socket, or
        None when no brain is running or its token file cannot be read."""
        token = read_control_token(path)
        if token is None:
            return None
        try:
            reader, writer = await asyncio.open_unix_connection(path, limit=16 << 20)
        except (FileNotFoundError, ConnectionRefusedError):
            return None
        return reader, writer, token

    async def call(self, op, **args):
        path = socket_path(int(os.getenv("FREEFALL_PORT", "8765")))
        if sys.platform == "win32":
            conn = await self._open_windows(path)
        else:
            conn = await self._open_unix(path)
        if conn is not None:
            reader, writer, token = conn
            request = dict(op=op, **args)
            request["token"] = token
            # A mutating request may wait for the user. Bound only read-only queries.
            deadline = asyncio.timeout(QUERY_TIMEOUT if op in {"observe", "tasks", "task_status"} else None)
            try:
                async with deadline:
                    writer.write(json.dumps(request).encode() + b"\n")
                    await writer.drain()
                    raw = await reader.readline()
            except TimeoutError as exc:
                if deadline.expired():
                    raise TimeoutError("Brain control query timed out") from exc
                raise
            finally:
                writer.close()
            if not raw:
                raise ValueError("brain closed control connection without a response")
            try:
                response = json.loads(raw)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError(f"invalid response from brain: {type(exc).__name__}") from None
            if not isinstance(response, dict):
                raise ValueError("invalid response from brain: expected a JSON object")
            if response.get("error") == "unauthorized":
                response = {}  # token file from an older run: use the local session
            if "error" in response:
                raise ValueError(response["error"])
            if "value" in response:
                await self.close()
                return response["value"]
        if not self.local:
            self.local = Session(load_config())
        return await self.local.call(op, **args)


def build(bridge=None, host="127.0.0.1", port=8766, *, http=False):
    bridge = bridge or Bridge()

    @asynccontextmanager
    async def lifespan(server):
        try:
            yield {}
        finally:
            await bridge.close()

    # Resolve the SDK lifespan forward reference before settings validation.
    Settings.model_rebuild()
    server = LocalHTTP if http else FastMCP
    m = server(
        "freefall",
        host=host,
        port=port,
        stateless_http=http,
        lifespan=None if http else lifespan,
    )

    @m.tool()
    async def freefall_validate_short_captions(duration_seconds: float, cues: list[dict]) -> dict:
        """Validate clip-relative plain-text captions and return SRT text only.
        No filesystem, model, screen or publishing access. Use reviewed transcripts;
        timestamps are milliseconds and must fit the supplied 1–180-second clip.
        """
        import math

        from ..youtube_workflow import caption_srt, validate_captions

        if not math.isfinite(duration_seconds) or not 1 <= duration_seconds <= 180:
            raise ValueError("Clip duration must be 1–180 seconds")
        captions = validate_captions(cues, duration_seconds)
        return {"status": "validated", "cue_count": len(captions), "srt": caption_srt(captions)}

    @m.tool()
    async def freefall_review_youtube_package(package: dict) -> dict:
        """Validate an inline Shorts/long-form publishing draft and rights declarations.
        No network, files, account or publishing access; rights are self-declared.
        """
        from ..channel_review import review_package

        return review_package(package)

    @m.tool()
    async def freefall_review_content_script(profile: dict, script: dict) -> dict:
        """Stage a profile-specific script and timed shot list. Each factual beat
        must reference declared evidence. No generation, persistence, fetching,
        account access or publication; check claims and actual narration duration.
        """
        from ..content_brief import review_script

        return review_script(profile, script)

    @m.tool()
    async def freefall_review_editorial_script(profile: dict, script: dict, editorial: dict) -> dict:
        """Review a supplied source-declared script for factual-claim anchors,
        evidence excerpts, recency declarations, speaking pace, overlay timing,
        density and explicit style preferences. Deterministic review only:
        no source fetching, fact certification, render, or publication.
        """
        from ..editorial_review import review_editorial_script

        return review_editorial_script(profile, script, editorial)

    @m.tool()
    async def freefall_review_narrative_script(profile: dict, script: dict, narrative: dict) -> dict:
        """Review narrative continuity, opening/payoff anchors, question closure,
        scene progression and declared emotional/visual variety. Structural
        diagnostics only: no retrieval, generation, retention prediction or publication.
        """
        from ..narrative_review import review_narrative_script

        return review_narrative_script(profile, script, narrative)

    @m.tool()
    async def freefall_prepare_voice_cue(text: str, language: str, profile_id: str,
                                         direction: str, aliases: list[dict] | None = None) -> dict:
        """Prepare a bounded Tamil, English or mixed-script spoken cue with explicit
        pronunciation aliases. Preserve the source transcript separately. No generation,
        voice cloning, file access, automatic transliteration or paid service.
        """
        from ..voice_cue_tools import prepare_voice_cue

        return prepare_voice_cue(text, language, profile_id, direction, aliases)

    @m.tool()
    async def freefall_review_voice_evidence(expected_text: str, asr_text: str, evidence: dict) -> dict:
        """Compare an expected spoken cue to an actual caller-supplied ASR transcript
        and hash-bound measured PCM evidence. Flag mismatch, clipping and loudness;
        no file access, speech generation, inferred emotion or training approval.
        """
        from ..voice_cue_tools import review_voice_evidence

        return review_voice_evidence(expected_text, asr_text, evidence)

    @m.tool()
    async def freefall_motion_template_catalog() -> dict:
        """List the ten original editable local motion templates and selection roles."""
        from ..motion_templates import CATALOG, CONTENT_TEMPLATES, SCENE_PREFERENCES

        return {"templates": CATALOG, "content_types": CONTENT_TEMPLATES, "scene_roles": SCENE_PREFERENCES,
                "external_calls": False}

    @m.tool()
    async def freefall_choose_motion_template(content_type: str, scene_role: str, previous: str | None = None) -> dict:
        """Recommend a compatible native template without repeating the previous scene.
        No rendering, file access or network request.
        """
        from ..motion_templates import select_template

        return select_template(content_type, scene_role, previous=previous)

    @m.tool()
    async def freefall_review_camera_previs(plan: dict) -> dict:
        """Review an original camera-first shot plan and return bounded Blender
        camera-transform manifests. Never execute code or modify a project.
        """
        from ..cinematic_previs import review

        return review(plan)

    @m.tool()
    async def freefall_prepare_reference_video_handoff(plan: dict, reference: dict) -> dict:
        """Prepare an authorized reference-video generation intent for review.
        No upload, hosted inference, charge, credential or account access.
        """
        from ..cinematic_previs import reference_handoff

        return reference_handoff(plan, reference)

    @m.tool()
    async def freefall_review_music_score(score_json: str) -> dict:
        """Validate inline declarative original or exact user-supplied note data.
        No protected-work reconstruction, file access, music rendering, downloads,
        rights certification or publication. Return a hash and timing summary."""
        from ..music_score import review_score

        return review_score(score_json)

    @m.tool()
    async def freefall_music_studio_harmony(notes: list[str]) -> dict:
        """Call the explicitly enabled, pinned local Music Studio MCP server
        for isolated chord analysis. No music playback, sharing or downloads."""
        from ..app_mcp import MusicStudio

        return await MusicStudio.configured().harmony(notes, approved=True)

    @m.tool()
    async def freefall_music_studio_convert(abc: str, origin: str) -> dict:
        """Convert original or exact user-provided ABC notes via the reviewed
        local Music Studio tool. Returned Strudel text is data, never executed.
        No protected work reconstruction, playback, external share or upload."""
        from ..app_mcp import MusicStudio

        return await MusicStudio.configured().convert(abc, origin, approved=True)

    public_searches = deque()

    @m.tool()
    async def freefall_discover_youtube_metadata(
        query: str,
        region: str = "IN",
        language: str = "en",
        days: int = 7,
        limit: int = 10,
        category: str | None = None,
        order: str = "date",
    ) -> dict:
        """Public YouTube metadata discovery through the official API, only
        when the operator explicitly enables it and configures a restricted key.
        Do not send private information in a search. No download, captions,
        account access, factual proof, or publication. Up to six searches/hour
        per hour and 30/day per running MCP instance; no paging or retries."""
        from ..youtube_discovery import YouTubeDiscovery

        if os.environ.get("FREEFALL_YOUTUBE_DISCOVERY_ENABLED") != "1":
            raise ValueError("Enable public YouTube discovery locally before using it")
        key = os.environ.get("YOUTUBE_API_KEY")
        if not key:
            raise ValueError("Configure a restricted YouTube Data API key locally")
        now = time.monotonic()
        while public_searches and public_searches[0] <= now - 86400:
            public_searches.popleft()
        if len(public_searches) >= 30 or sum(x > now - 3600 for x in public_searches) >= 6:
            raise ValueError("Public YouTube search budget reached; no automatic retry")
        public_searches.append(now)
        return await YouTubeDiscovery(key).discover(
            query,
            region=region,
            language=language,
            days=days,
            limit=limit,
            category=category,
            order=order,
            approved=True,
        )

    public_news_scans = deque()

    @m.tool()
    async def freefall_discover_public_news(profile: str = "all", days: int = 7, limit: int = 12) -> dict:
        """Fetch only a fixed reviewed set of public RSS/Atom headlines.
        Local opt-in required. No credentials, arbitrary URLs, article text,
        media, measured popularity, facts certification or publication.
        Up to four discovery scans per hour per running MCP instance."""
        from ..news_discovery import discover_news

        if os.environ.get("FREEFALL_PUBLIC_NEWS_ENABLED") != "1":
            raise ValueError("Enable public news discovery locally before using it")
        now = time.monotonic()
        while public_news_scans and public_news_scans[0] <= now - 3600:
            public_news_scans.popleft()
        if len(public_news_scans) >= 4:
            raise ValueError("Public news discovery budget reached")
        public_news_scans.append(now)
        report = await discover_news(profile=profile, days=days, limit=limit, approved=True)
        return {k: v for k, v in report.items() if k != "candidates"} | {"candidate_count": len(report["candidates"])}

    @m.tool()
    async def freefall_search_local_video_evidence(transcripts: list[dict], query: str, limit: int = 5) -> dict:
        """Locate timed evidence in supplied, authorized transcripts (Tamil or
        other Unicode text). No scraping, download, external embedding or fact proof."""
        from ..video_evidence import search_video_evidence

        return search_video_evidence(transcripts, query, limit=limit)

    @m.tool()
    async def freefall_review_youtube_reply(comment: str, draft: str, language: str) -> dict:
        """Stage one proposed reply to a supplied comment. Does not post or read accounts."""
        from ..channel_review import review_reply

        return review_reply(comment, draft, language)

    @m.tool()
    async def freefall_observe():
        """Return the latest JPEG, frame sequence, mode, label and task states."""
        data = await bridge.call("observe")
        jpeg = data.pop("jpeg")
        return [
            TextContent(type="text", text=json.dumps(data)),
            ImageContent(type="image", data=jpeg, mimeType="image/jpeg"),
        ]

    @m.tool()
    async def freefall_run_task(
        text: str,
        mode: Mode | None = None,
        provider: str | None = None,
        decider: str | None = None,
    ) -> dict:
        """Start a task in `mode`, or in the app's current mode (Background by default; dry-run
        without the app). Poll freefall_task_status with task_id. Drive needs explicit app consent.
        A task list: `text` with one numbered or bulleted line per task (two or more) runs them
        one after another, each checked and confirmed on its own; `list` holds every task_id.
        A failed task stops the list unless a line says "keep going if one fails"; the tasks
        that did not start end "stopped" with a note. While a task runs this refuses as busy."""
        return await bridge.call("run_task", text=text, mode=mode, provider=provider, decider=decider)

    @m.tool()
    async def freefall_task_status(id: int) -> dict:
        """Look up one task by the numeric task_id freefall_run_task returned, as `id`: its state,
        notes and outcome ("needs_input" when it ended on a question for the user,
        "completed", "stopped", or null while running). Treat the id as an opaque number. After a reconnect, a brain restart
        or an upgrade an earlier id may be unknown; then its outcome is unavailable, so check
        what actually happened before submitting the task again. An unknown id never answers
        for another task."""
        return await bridge.call("task_status", id=id)

    @m.tool()
    async def freefall_tasks() -> list[dict]:
        """List this session's active, queued, done and stopped tasks. Each has `outcome`:
        "needs_input" (done on a question for the user: bring it back to them), "completed",
        "stopped", or null while active or queued."""
        return await bridge.call("tasks")

    @m.tool()
    async def freefall_act(lines: list[str]) -> list[str]:
        """Run validated command lines in order through safety in the current mode. Coordinates are
        JPEG pixels. At most 12 lines per call (the shared act cap); a longer batch is refused
        whole and no line runs."""
        return await bridge.call("act", lines=lines)

    @m.tool()
    async def freefall_point(instruction: str) -> list[str]:
        """Hand one short mouse step, e.g. 'Click the "Apply" button', to the pointer lane (Dexter).
        Its clicks, moves and scrolls run through safety in the current mode. Needs FREEFALL_POINTER
        and a client capturing one target app."""
        if not isinstance(instruction, str) or not instruction.strip() or not instruction.isprintable():
            # Otherwise the line reaches the command parser and comes back as
            # "invalid command batch", which names neither the tool nor the argument.
            raise ValueError("point instruction must be a single printable line, e.g. 'Click the \"Apply\" button'")
        instruction = instruction.strip()
        quoted = instruction.replace("\\", "\\\\").replace('"', '\\"')
        return await bridge.call("act", lines=[f'point "{quoted}"'])

    @m.tool()
    async def freefall_decide(questions: list[Decision]) -> list[dict]:
        """Ask predicate, choice (options) or score (levels) questions about the screen without acting."""
        return await bridge.call("decide", questions=[q.model_dump() for q in questions])

    @m.tool()
    async def freefall_stop() -> dict:
        """Cancel the current task and pending commands. A fresh frame is required to resume."""
        return await bridge.call("stop")

    @m.tool()
    async def freefall_set_mode(mode: Mode) -> dict:
        """Select a supported input mode while idle. Only the app can grant drive consent."""
        return await bridge.call("set_mode", mode=mode)

    return m


def run(http):
    if not http:
        return build().run()
    if ":" not in http:
        raise ValueError("MCP HTTP listen address must be 127.0.0.1:PORT")
    host, port_str = http.rsplit(":", 1)
    if host != "127.0.0.1":
        raise ValueError("MCP HTTP requires 127.0.0.1")
    try:
        port = int(port_str)
    except ValueError:
        raise ValueError(f"invalid MCP HTTP port: {port_str!r}") from None
    if not 1 <= port <= 65535:
        raise ValueError(f"invalid MCP HTTP port: {port}")

    async def serve_http():
        # A shared local brain must survive individual stateless HTTP requests.
        bridge = Bridge()
        try:
            await build(bridge, host, port, http=True).run_streamable_http_async()
        finally:
            await bridge.close()

    asyncio.run(serve_http())

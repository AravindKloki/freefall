"""Official metadata query and local transcript evidence; no live key required."""

import asyncio
import datetime as dt
from unittest.mock import AsyncMock

import httpx
import pytest
from freefall import mcp, video_evidence
from freefall.youtube_discovery import DiscoveryError, YouTubeDiscovery

ID = "AbCdEfGhIjK"


def test_discover_official_api_no_media_or_paging():
    calls = []

    def handler(req):
        calls.append(req)
        assert req.url.host == "youtube.googleapis.com"
        assert req.headers["x-goog-api-key"] == "not-a-real-key"
        assert "key" not in req.url.params
        if req.url.path.endswith("/search"):
            assert req.url.params["regionCode"] == "IN"
            assert req.url.params["relevanceLanguage"] == "ta"
            assert req.url.params["videoCategoryId"] == "17"
            assert req.url.params["publishedAfter"] == "2026-12-21T12:00:00Z"
            return httpx.Response(
                200,
                json={"items": [{"id": {"videoId": ID}}, {"id": {"videoId": ID}}], "nextPageToken": "must-not-page"},
            )
        assert req.url.path.endswith("/videos") and req.url.params["id"] == ID
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": ID,
                        "snippet": {
                            "title": "Original fixture",
                            "channelTitle": "Test channel",
                            "publishedAt": "2026-12-27T10:00:00Z",
                            "liveBroadcastContent": "none",
                        },
                        "statistics": {"viewCount": "123", "likeCount": "4"},
                        "contentDetails": {"duration": "PT45S"},
                    }
                ]
            },
        )

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            p = YouTubeDiscovery("not-a-real-key", client=client)
            return await p.discover(
                "cricket",
                language="ta",
                category="17",
                approved=True,
                now=dt.datetime(2026, 12, 28, 12, tzinfo=dt.timezone.utc),
            )

    r = asyncio.run(run())
    assert len(calls) == 2 and r["request_count"] == 2
    assert r["candidates"][0]["views"] == 123 and r["candidates"][0]["comments"] is None
    assert r["not_fact_checked"] and r["metadata_only"] and r["not_a_trending_chart"]
    assert not r["downloaded_media"] and not r["uploaded"]


@pytest.mark.parametrize(
    "approved,key,query,limit",
    [
        (False, "x", "tech", 5),
        (True, None, "tech", 5),
        (True, "x", "", 5),
        (True, "x", "tech", 100),
    ],
)
def test_no_unapproved_invalid_request(approved, key, query, limit):
    def handler(req):
        raise AssertionError("Unexpected API call")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises((DiscoveryError, ValueError)):
                await YouTubeDiscovery(key, client=client).discover(query, approved=approved, limit=limit)

    asyncio.run(run())


def test_api_redirect_and_errors_no_key_leak():
    called = []

    def handler(req):
        called.append(req.url.host)
        return httpx.Response(302, headers={"location": "https://evil.example/private"}, json={"key": "private-secret"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(DiscoveryError) as exc:
                await YouTubeDiscovery("private-secret", client=client).discover("sports", approved=True)
            assert "private-secret" not in str(exc.value)

    asyncio.run(run())
    assert called == ["youtube.googleapis.com"]


def test_local_unicode_evidence_search_no_bridge():
    bridge = AsyncMock()
    server = mcp.build(bridge=bridge)
    tool = server._tool_manager.get_tool("freefall_search_local_video_evidence")
    data = [
        {
            "video_id": ID,
            "origin": "user_provided",
            "segments": [
                {"start_ms": 1000, "end_ms": 3000, "text": "தமிழில் கிரிக்கெட் விளக்கம்"},
                {"start_ms": 5000, "end_ms": 7000, "text": "Different topic"},
            ],
        }
    ]
    r = asyncio.run(tool.fn(data, "கிரிக்கெட்"))
    assert len(r["matches"]) == 1 and r["matches"][0]["start_ms"] == 1000
    assert r["matches"][0]["excerpt"] == data[0]["segments"][0]["text"]
    assert not r["network"] and not r["semantic_embedding"] and not r["fact_verified"]
    bridge.call.assert_not_called()
    data[0]["origin"] = "scraped"
    with pytest.raises(ValueError, match="authorized"):
        video_evidence.search_video_evidence(data, "கிரிக்கெட்")


def test_mcp_discovery_disabled_by_default(monkeypatch):
    monkeypatch.delenv("FREEFALL_YOUTUBE_DISCOVERY_ENABLED", raising=False)
    tool = mcp.build(bridge=AsyncMock())._tool_manager.get_tool("freefall_discover_youtube_metadata")
    with pytest.raises(ValueError, match="Enable"):
        asyncio.run(tool.fn("sports"))


def test_mcp_public_discovery_explicit_opt_in_and_budget(monkeypatch):
    calls = []

    class FakeDiscovery:
        def __init__(self, key):
            assert key == "local-fixture-key"

        async def discover(self, query, **params):
            calls.append((query, params))
            return {"metadata_only": True, "candidates": []}

    monkeypatch.setenv("FREEFALL_YOUTUBE_DISCOVERY_ENABLED", "1")
    monkeypatch.setenv("YOUTUBE_API_KEY", "local-fixture-key")
    import freefall.youtube_discovery

    monkeypatch.setattr(freefall.youtube_discovery, "YouTubeDiscovery", FakeDiscovery)
    tool = mcp.build(bridge=AsyncMock())._tool_manager.get_tool("freefall_discover_youtube_metadata")

    async def run():
        for _ in range(6):
            assert (await tool.fn("sports"))["metadata_only"]
        with pytest.raises(ValueError, match="budget"):
            await tool.fn("sports")

    asyncio.run(run())
    assert len(calls) == 6 and all(p["approved"] is True for _, p in calls)

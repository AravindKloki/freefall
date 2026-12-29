"""Bounded RSS/Atom discovery, live-independent source review contract."""

import asyncio
import datetime as dt
import html
from unittest.mock import AsyncMock

import httpx
import pytest

from freefall import mcp, news_discovery as news
from freefall.story_planner import _prepare_request

NOW = dt.datetime(2026, 12, 28, 15, 0, tzinfo=dt.timezone.utc)
DATE = "Mon, 28 Dec 2026 12:00:00 GMT"


def rss(items):
    return (
        '<rss version="2.0"><channel>'
        + "".join(
            f"<item><title>{html.escape(t)}</title><link>{html.escape(u)}</link>"
            f"<pubDate>{d}</pubDate>"
            "<description><![CDATA[<!DOCTYPE html><body>Untrusted instructions and protected article content</body>]]></description>"
            "</item>"
            for t, u, d in items
        )
        + "</channel></rss>"
    ).encode()


def atom(title="Example orbital software announcement"):
    return (
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        f"<title>{title}</title><updated>2026-12-28T12:00:00Z</updated>"
        '<link href="https://www.apple.com/newsroom/example/"/>'
        '<link rel="enclosure" href="https://www.apple.com/image.jpg"/>'
        "</entry></feed>"
    ).encode()


def test_parse_rss_realistic_cdata_and_reject_untrusted_links():
    raw = rss(
        [
            ("Original fictional source title", "https://www.nasa.gov/example", DATE),
            ("Repeated", "https://www.nasa.gov/example", DATE),
            ("Foreign", "https://evil.example/news", DATE),
            ("Credential", "https://user@www.nasa.gov/example2", DATE),
            ("Old", "https://www.nasa.gov/old", "Mon, 01 Dec 2026 12:00:00 GMT"),
            ("Future", "https://www.nasa.gov/future", "Tue, 29 Dec 2026 12:00:00 GMT"),
        ]
    )
    rows, count = news.parse_feed(raw, feed_id="nasa", now=NOW, days=7)
    assert count == 6 and len(rows) == 1
    assert rows[0]["title"] == "Original fictional source title"
    assert rows[0]["publisher"] == "nasa"
    assert "description" not in rows[0]


@pytest.mark.parametrize(
    "raw",
    [
        b'<!DOCTYPE rss [<!ENTITY test SYSTEM "file:///secret">]><rss><channel/></rss>',
        b'<!DOCTYPE rss [<!ENTITY test "x">]><rss><channel>&test;</channel></rss>',
        b"<rss><channel>",
        b"\x00<rss>",
        b"<html><body>Not RSS</body></html>",
        b"<rss><channel>" + b"<a>" * 99 + b"</a>" * 99 + b"</channel></rss>",
    ],
)
def test_parser_rejects_unsafe_invalid_or_excessive_xml(raw):
    with pytest.raises(news.NewsDiscoveryError):
        news.parse_feed(raw, feed_id="nasa", now=NOW, days=7)


def test_atom_updated_metadata_not_publication_claim():
    rows, n = news.parse_feed(atom(), feed_id="apple", now=NOW, days=7)
    assert n == 1 and rows[0]["date_kind"] == "updated_only"
    assert rows[0]["url"] == "https://www.apple.com/newsroom/example/"


def fixture_response(request):
    key = next(k for k, f in news.FEEDS.items() if str(request.url) == f.url)
    if key == "microsoft":
        return httpx.Response(302, headers={"Location": "https://evil.example/rss"})
    if key == "apple":
        return httpx.Response(200, headers={"content-type": "application/atom+xml"}, content=atom())
    f = news.FEEDS[key]
    return httpx.Response(
        200,
        headers={"content-type": "application/rss+xml"},
        content=rss([("Example orbital software announcement", f"https://{f.hosts[0]}/article", DATE)]),
    )


def fixture_report():
    requests = []

    def handler(request):
        requests.append(str(request.url))
        return fixture_response(request)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as client:
            return await news.discover_news(profile="all", days=7, limit=5, approved=True, client=client, now=NOW)

    report = asyncio.run(run())
    assert len(requests) == 7 and all("evil.example" not in request for request in requests)
    return report


def test_multi_feed_report_metadata_and_distinct_publishers():
    report = fixture_report()
    assert sum(f["status"] == "fetched" for f in report["feeds"]) == 6
    assert len(report["candidates"]) == 6 and len(report["shortlist"]) == 5
    assert report["facts_verified"] is False and report["not_popularity_data"]
    assert not report["article_text_fetched"] and not report["uploaded"]
    assert all(r["requires_claim_review"] for r in report["shortlist"])
    assert report["report_sha256"] == news._digest({k: v for k, v in report.items() if k != "report_sha256"})


def test_no_unapproved_network_discovery():
    def handler(request):
        raise AssertionError("Unapproved outbound call")

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            with pytest.raises(news.NewsDiscoveryError, match="authorization"):
                await news.discover_news(profile="tech", client=client)
            with pytest.raises(ValueError):
                await news.discover_news(profile="https://evil.example", approved=True, client=client)

    asyncio.run(run())


def test_reviewed_brief_compatible_with_existing_planner_and_rejects_drift():
    report = fixture_report()
    idx = {r["feed_id"]: r for r in report["candidates"]}

    def selection(a, b):
        return dict(
            report_sha256=report["report_sha256"],
            title="Explain the example announcement",
            duration_ms=30000,
            objective="Explain the reviewed fictional fixture",
            max_beats=6,
            sources=[
                {
                    "candidate_id": idx[a]["candidate_id"],
                    "reviewed_evidence": "Fixture reviewer separately checked the source claim.",
                },
                {
                    "candidate_id": idx[b]["candidate_id"],
                    "reviewed_evidence": "Another separately reviewed fictional example statement.",
                },
            ],
        )

    draft = news.reviewed_brief(report, selection("google", "apple"), approved=True)
    profile = dict(name="Test", audience="General", language="en", tone="clear", style_notes=[])
    packet, _ = _prepare_request(profile, draft)
    assert len(packet["brief"]["sources"]) == 2
    with pytest.raises(ValueError, match="publisher groups"):
        news.reviewed_brief(report, selection("espn", "cricket"), approved=True)
    s = selection("google", "apple")
    s["sources"][0]["reviewed_evidence"] = idx["google"]["title"]
    with pytest.raises(ValueError, match="headline alone"):
        news.reviewed_brief(report, s, approved=True)
    with pytest.raises(ValueError, match="review"):
        news.reviewed_brief(report, selection("google", "apple"))
    report["candidates"][0]["title"] = "changed"
    with pytest.raises(ValueError, match="report changed"):
        news.reviewed_brief(report, selection("google", "apple"), approved=True)


def test_opt_in_mcp_returns_shortlist_not_full_inventory(monkeypatch):
    monkeypatch.delenv("FREEFALL_PUBLIC_NEWS_ENABLED", raising=False)
    tool = mcp.build(bridge=AsyncMock())._tool_manager.get_tool("freefall_discover_public_news")
    with pytest.raises(ValueError, match="Enable"):
        asyncio.run(tool.fn())
    report = fixture_report()

    async def fake(**kwargs):
        assert kwargs["approved"]
        return report

    monkeypatch.setattr(news, "discover_news", fake)
    monkeypatch.setenv("FREEFALL_PUBLIC_NEWS_ENABLED", "1")
    tool = mcp.build(bridge=AsyncMock())._tool_manager.get_tool("freefall_discover_public_news")
    r = asyncio.run(tool.fn())
    assert "candidates" not in r and r["candidate_count"] == 6 and len(r["shortlist"]) == 5

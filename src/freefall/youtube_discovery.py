"""Bounded public-video discovery via the official YouTube Data API.

Titles and statistics are platform metadata, not verified news or permission
to download, reproduce, or publish third-party content. No OAuth, account
mutation, unofficial transcript scraping, media fetching or automatic paging.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import re

import httpx

BASE = "https://youtube.googleapis.com/youtube/v3"
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
MAX_RESPONSE = 1024 * 1024


class DiscoveryError(RuntimeError):
    pass


def _params(query, region, language, days, limit, category, order, now):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 160 or any(ord(c) < 32 for c in query):
        raise ValueError("Use a short explicit public-video search query")
    if not isinstance(region, str) or not re.fullmatch(r"[A-Z]{2}", region):
        raise ValueError("Use an ISO alpha-2 region code")
    if not isinstance(language, str) or not re.fullmatch(r"[a-z]{2,3}(?:-[A-Z]{2})?", language):
        raise ValueError("Use a language preference such as ta or en")
    if type(days) is not int or not 1 <= days <= 30 or type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Search at most 20 results and the past 1–30 days")
    if order not in ("date", "relevance", "viewCount") or category not in (None, "17", "28", "25", "20"):
        raise ValueError("Choose supported search order or news/sports/tech/gaming category")
    after = (now - dt.timedelta(days=days)).isoformat(timespec="seconds").replace("+00:00", "Z")
    p = {
        "part": "snippet",
        "type": "video",
        "q": query.strip(),
        "regionCode": region,
        "relevanceLanguage": language,
        "publishedAfter": after,
        "order": order,
        "maxResults": limit,
        "safeSearch": "strict",
        "fields": "items(id(videoId))",
    }
    if category:
        p["videoCategoryId"] = category
    return p


def _text(x, max_len):
    if not isinstance(x, str) or not x.strip():
        return None
    return " ".join(x.split())[:max_len]


def _count(stats, key):
    value = stats.get(key)
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,18}", value):
        return int(value)
    return None


def _timestamp(x):
    if not isinstance(x, str) or len(x) > 40:
        return None
    try:
        value = dt.datetime.fromisoformat(x.replace("Z", "+00:00"))
        return value.astimezone(dt.timezone.utc).isoformat() if value.tzinfo else None
    except ValueError:
        return None


def _record(item, wanted):
    if not isinstance(item, dict) or not isinstance(item.get("id"), str) or item["id"] not in wanted:
        return None
    snippet, stats, detail = item.get("snippet"), item.get("statistics", {}), item.get("contentDetails", {})
    if not isinstance(snippet, dict) or not isinstance(stats, dict) or not isinstance(detail, dict):
        return None
    title = _text(snippet.get("title"), 200)
    if title is None:
        return None
    v = item["id"]
    duration = detail.get("duration")
    if not isinstance(duration, str) or not re.fullmatch(
        r"P(?:\d{1,3}D)?T?(?:\d{1,5}H)?(?:\d{1,5}M)?(?:\d{1,5}S)?", duration
    ):
        duration = None
    return {
        "video_id": v,
        "url": f"https://www.youtube.com/watch?v={v}",
        "title": title,
        "channel_title": _text(snippet.get("channelTitle"), 160),
        "published_at": _timestamp(snippet.get("publishedAt")),
        "duration_iso8601": duration,
        "views": _count(stats, "viewCount"),
        "likes": _count(stats, "likeCount"),
        "comments": _count(stats, "commentCount"),
        "live_status": snippet.get("liveBroadcastContent")
        if snippet.get("liveBroadcastContent") in ("live", "upcoming", "none")
        else None,
    }


class YouTubeDiscovery:
    def __init__(self, api_key: str | None, *, client=None):
        self.key, self.client = api_key, client

    def readiness(self):
        return {
            "configured": bool(self.key),
            "live_verified": False,
            "reason": "Configure a YouTube Data API key locally"
            if not self.key
            else "Key configured; use explicitly authorized search to verify quota and connectivity",
        }

    async def _get(self, cli, path, params):
        if path not in ("search", "videos"):
            raise ValueError("Unsupported discovery endpoint")
        try:
            async with cli.stream(
                "GET",
                BASE + "/" + path,
                params=params,
                headers={"X-Goog-Api-Key": self.key},
                follow_redirects=False,
                timeout=15,
            ) as response:
                if response.status_code != 200:
                    raise DiscoveryError(f"YouTube Data API returned HTTP {response.status_code}; no automatic retry")
                buf = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(buf) + len(chunk) > MAX_RESPONSE:
                        raise DiscoveryError("YouTube metadata response exceeded byte budget")
                    buf.extend(chunk)
                data = json.loads(buf)
                if not isinstance(data, dict) or not isinstance(data.get("items"), list) or len(data["items"]) > 50:
                    raise DiscoveryError("Unexpected YouTube metadata response")
                return data["items"]
        except (httpx.HTTPError, ValueError):
            raise DiscoveryError("YouTube discovery request failed or returned invalid data") from None

    async def discover(
        self,
        query,
        *,
        region="IN",
        language="en",
        days=7,
        limit=10,
        category=None,
        order="date",
        approved=False,
        now=None,
    ):
        if approved is not True:
            raise DiscoveryError("Explicit local authorization required for a YouTube search")
        if not self.key:
            raise DiscoveryError("YOUTUBE_API_KEY is not configured")
        now = now or dt.datetime.now(dt.timezone.utc)
        if now.tzinfo is None:
            raise ValueError("Use a timezone-aware discovery clock")
        now = now.astimezone(dt.timezone.utc)
        params = _params(query, region, language, days, limit, category, order, now)
        import os

        proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
        if proxy and not proxy.startswith(("http://", "https://")):
            proxy = None
        # Fixed Google origin; never follow redirects or accept arbitrary URLs.
        async with httpx.AsyncClient(trust_env=False, proxy=proxy) as owned:
            cli = self.client or owned
            async with asyncio.timeout(35):
                found = await self._get(cli, "search", params)
                ids = []
                for result in found:
                    raw = result.get("id") if isinstance(result, dict) else None
                    vid = raw.get("videoId") if isinstance(raw, dict) else None
                    if isinstance(vid, str) and VIDEO_ID.fullmatch(vid) and vid not in ids:
                        ids.append(vid)
                    if len(ids) >= limit:
                        break
                rows = []
                calls = 1
                if ids:
                    response = await self._get(
                        cli,
                        "videos",
                        {
                            "part": "snippet,statistics,contentDetails",
                            "id": ",".join(ids),
                            "fields": "items(id,snippet(title,channelTitle,publishedAt,liveBroadcastContent),"
                            "statistics(viewCount,likeCount,commentCount),contentDetails(duration))",
                        },
                    )
                    calls += 1
                    by_id = {}
                    for item in response:
                        row = _record(item, ids)
                        if row:
                            by_id.setdefault(row["video_id"], row)
                    rows = [by_id[i] for i in ids if i in by_id]
        return {
            "source": "official YouTube Data API v3",
            "observed_at": now.isoformat(),
            "region": region,
            "language_preference": language,
            "published_after": params["publishedAfter"],
            "order": order,
            "request_count": calls,
            "candidates": rows,
            "not_fact_checked": True,
            "not_a_trending_chart": True,
            "metadata_only": True,
            "downloaded_media": False,
            "uploaded": False,
        }


def main():
    import argparse

    p = argparse.ArgumentParser(description="Public YouTube candidate discovery; no download or publication")
    p.add_argument("--doctor", action="store_true")
    p.add_argument("--query")
    p.add_argument("--region", default="IN")
    p.add_argument("--language", default="en")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--category", choices=["17", "28", "25", "20"])
    p.add_argument("--order", choices=["date", "relevance", "viewCount"], default="date")
    p.add_argument("--confirm", choices=["SEARCH"])
    args = p.parse_args()
    provider = YouTubeDiscovery(os.environ.get("YOUTUBE_API_KEY"))
    if args.doctor:
        print(json.dumps(provider.readiness()))
        return
    if not args.query or args.confirm != "SEARCH":
        p.error("Provide an explicit public query and --confirm SEARCH")
    print(
        json.dumps(
            asyncio.run(
                provider.discover(
                    args.query,
                    region=args.region,
                    language=args.language,
                    days=args.days,
                    limit=args.limit,
                    category=args.category,
                    order=args.order,
                    approved=True,
                )
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

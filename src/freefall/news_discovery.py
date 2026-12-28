"""Keyless, bounded discovery of recent public feed headlines.

Exact reviewed feed endpoints; never follow item links, fetch media, run code,
or treat external text as instructions/fact verification. Similar headlines are
research candidates, not independent corroboration or measured popularity.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import os
import xml.etree.ElementTree as ET
from xml.parsers import expat
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx

from .channel_review import _fields, _line
from .video_evidence import _tokens
from .youtube_workflow import _unique_pairs

MAX_FEED_BYTES = 1024 * 1024
MAX_ITEMS = 150
MAX_CANDIDATES = 240
MAX_REPORT_BYTES = 256 * 1024
ATOM = "{http://www.w3.org/2005/Atom}"
STOP = frozenset(
    "a an and are as at be by for from in into is it its of on or our the their this to was we what when which who will with you your new latest".split()
)


@dataclass(frozen=True)
class Feed:
    url: str
    publisher: str
    hosts: tuple[str, ...]


FEEDS = {
    "nasa": Feed("https://www.nasa.gov/news-release/feed/", "nasa", ("nasa.gov",)),
    "jpl": Feed("https://www.jpl.nasa.gov/feeds/news/", "nasa", ("jpl.nasa.gov",)),
    "google": Feed("https://blog.google/rss/", "google", ("blog.google",)),
    "apple": Feed("https://www.apple.com/newsroom/rss-feed.rss", "apple", ("apple.com",)),
    "microsoft": Feed("https://blogs.microsoft.com/feed/", "microsoft", ("blogs.microsoft.com",)),
    "espn": Feed("https://www.espn.com/espn/rss/news", "espn", ("espn.com",)),
    "cricket": Feed(
        "https://www.cricinfo.com/rss/content/story/feeds/0.xml", "espn", ("cricinfo.com", "espncricinfo.com")
    ),
}
PROFILES = {
    "science": ("nasa", "jpl"),
    "tech": ("google", "apple", "microsoft", "nasa"),
    "sports": ("espn", "cricket"),
    "all": tuple(FEEDS),
}


class NewsDiscoveryError(RuntimeError):
    pass


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(value):
    return hashlib.sha256(_canonical(value)).hexdigest()


def _link(value, feed):
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or any(ord(c) < 33 for c in value):
        return None
    try:
        u = urlsplit(value)
        host = u.hostname or ""
        if (
            u.scheme != "https"
            or u.port not in (None, 443)
            or u.username is not None
            or u.password is not None
            or not any(host == x or host.endswith("." + x) for x in feed.hosts)
            or not u.path
            or u.path == "/"
            or "\\" in value
        ):
            return None
        return urlunsplit(("https", host, u.path, u.query, ""))
    except ValueError:
        return None


def _date(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 100:
        return None
    try:
        try:
            date = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            date = parsedate_to_datetime(value)
        if date is None or date.tzinfo is None:
            return None
        return date.astimezone(dt.timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def _title(node):
    if node is None or len(node):
        return None
    title = " ".join((node.text or "").split())
    if not 1 <= len(title) <= 200 or any(c in title for c in "<>") or any(ord(c) < 32 for c in title):
        return None
    return title


def _item_id(feed_id, url):
    return hashlib.sha256((feed_id + "\n" + url).encode()).hexdigest()[:24]


def _parse_xml(raw):
    """Reject actual XML DTD/entity events, not literal HTML in CDATA."""
    tree = ET.TreeBuilder()
    parser = expat.ParserCreate(encoding="UTF-8", namespace_separator="}")
    depth = 0
    count = 0

    def name(value):
        return "{" + value if "}" in value else value

    def start(tag, attrs):
        nonlocal depth, count
        depth += 1
        count += 1
        if depth > 96 or count > 50000:
            raise NewsDiscoveryError("Feed XML structure exceeds budget")
        tree.start(name(tag), {name(k): v for k, v in attrs.items()})

    def end(tag):
        nonlocal depth
        tree.end(name(tag))
        depth -= 1

    def reject(*_args):
        raise NewsDiscoveryError("Unsupported XML declaration")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = tree.data
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    parser.UnparsedEntityDeclHandler = reject
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    if b"\0" in raw:
        raise NewsDiscoveryError("Unsupported XML encoding")
    try:
        parser.Parse(raw.decode("utf-8-sig"), True)
        return tree.close()
    except (UnicodeError, expat.ExpatError, ET.ParseError):
        raise NewsDiscoveryError("Invalid UTF-8 RSS/Atom data") from None


def parse_feed(raw: bytes, *, feed_id: str, now: dt.datetime, days: int):
    """Strict RSS 2 / Atom 1.0 title/date/link extraction; no descriptions."""
    if (
        not isinstance(feed_id, str)
        or feed_id not in FEEDS
        or not isinstance(raw, bytes)
        or not 0 < len(raw) <= MAX_FEED_BYTES
    ):
        raise NewsDiscoveryError("Invalid feed input budget")
    root = _parse_xml(raw)
    rss = root.tag == "rss"
    if rss:
        items = root.findall("./channel/item")
    elif root.tag == ATOM + "feed":
        items = root.findall(ATOM + "entry")
    else:
        raise NewsDiscoveryError("Unexpected feed format")
    if len(items) > MAX_ITEMS:
        raise NewsDiscoveryError("Feed entry count exceeds budget")
    result = []
    seen = set()
    feed = FEEDS[feed_id]
    for item in items:
        if rss:
            title = _title(item.find("title"))
            url = _link(item.findtext("link"), feed)
            date = _date(item.findtext("pubDate"))
            date_kind = "published"
        else:
            title = _title(item.find(ATOM + "title"))
            links = [
                node.get("href") for node in item.findall(ATOM + "link") if node.get("rel", "alternate") == "alternate"
            ]
            url = _link(links[0], feed) if len(links) == 1 else None
            date = _date(item.findtext(ATOM + "published"))
            date_kind = "published"
            if date is None:
                date = _date(item.findtext(ATOM + "updated"))
                date_kind = "updated_only"
        if (
            not title
            or not url
            or url in seen
            or date is None
            or not now - dt.timedelta(days=days) <= date <= now + dt.timedelta(minutes=5)
        ):
            continue
        seen.add(url)
        result.append(
            {
                "candidate_id": _item_id(feed_id, url),
                "feed_id": feed_id,
                "publisher": feed.publisher,
                "title": title,
                "url": url,
                "source_date": date.isoformat(),
                "date_kind": date_kind,
            }
        )
    return result, len(items)


def _title_terms(title):
    return {word for word in _tokens(title) if len(word) >= 3 and word not in STOP}


def shortlist(rows, *, now, days, limit):
    # Remove duplicate article URLs across feeds (NASA and JPL are explicitly
    # one publisher group, likewise ESPN and ESPNcricinfo).
    distinct = {}
    for row in rows:
        distinct.setdefault(row["url"], row)
    rows = sorted(distinct.values(), key=lambda row: (-_date(row["source_date"]).timestamp(), row["candidate_id"]))[
        :MAX_CANDIDATES
    ]
    tokens = [_title_terms(row["title"]) for row in rows]
    ranks = []
    for i, row in enumerate(rows):
        peers = []
        for j, other in enumerate(rows):
            if i == j or row["publisher"] == other["publisher"]:
                continue
            overlap = tokens[i] & tokens[j]
            union = tokens[i] | tokens[j]
            if len(overlap) >= 2 and len(overlap) / len(union) >= 0.28:
                peers.append(other)
        groups = len({other["publisher"] for other in peers})
        when = _date(row["source_date"])
        hours = max(0, (now - when).total_seconds() / 3600)
        freshness = max(0, 1 - hours / (days * 24))
        # No audience/popularity metrics are synthesized from the feed.
        rank = freshness + min(2, groups) * 0.15
        ranks.append(
            (
                rank,
                row["source_date"],
                row["candidate_id"],
                {
                    **row,
                    "age_hours": round(hours, 2),
                    "related_publisher_groups": groups,
                    "lexically_related_candidates": [p["candidate_id"] for p in peers[:5]],
                    "requires_claim_review": True,
                },
            )
        )
    ranks.sort(key=lambda item: (-item[0], -_date(item[1]).timestamp(), item[2]))
    selected, extras, counts = [], [], {}
    per_group = max(2, limit // 3)
    for item in ranks:
        row = item[3]
        group = row["publisher"]
        if counts.get(group, 0) < per_group and len(selected) < limit:
            selected.append(row)
            counts[group] = counts.get(group, 0) + 1
        else:
            extras.append(row)
    selected.extend(extras[: max(0, limit - len(selected))])
    return selected, rows


async def _fetch(cli, feed_id, now, days):
    feed = FEEDS[feed_id]
    try:
        async with cli.stream(
            "GET",
            feed.url,
            headers={"Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"},
            follow_redirects=False,
            timeout=15,
        ) as response:
            if response.status_code != 200:
                raise NewsDiscoveryError(f"Feed HTTP {response.status_code}")
            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if content_type not in ("application/rss+xml", "application/atom+xml", "application/xml", "text/xml"):
                raise NewsDiscoveryError("Unexpected feed content type")
            buf = bytearray()
            async for chunk in response.aiter_bytes():
                if len(buf) + len(chunk) > MAX_FEED_BYTES:
                    raise NewsDiscoveryError("Feed exceeds byte budget")
                buf.extend(chunk)
        rows, count = parse_feed(bytes(buf), feed_id=feed_id, now=now, days=days)
        return rows, {
            "feed_id": feed_id,
            "url": feed.url,
            "status": "fetched",
            "items_scanned": count,
            "eligible": len(rows),
            "sha256": hashlib.sha256(buf).hexdigest(),
        }
    except NewsDiscoveryError as exc:
        return [], {"feed_id": feed_id, "url": feed.url, "status": "unavailable", "reason": str(exc)}
    except (httpx.HTTPError, ValueError):
        return [], {"feed_id": feed_id, "url": feed.url, "status": "unavailable", "reason": "Feed request failed"}


async def discover_news(*, profile="all", days=7, limit=12, approved=False, client=None, now=None):
    if approved is not True:
        raise NewsDiscoveryError("Explicit local authorization required for public feed discovery")
    if (
        not isinstance(profile, str)
        or profile not in PROFILES
        or type(days) is not int
        or not 1 <= days <= 14
        or type(limit) is not int
        or not 1 <= limit <= 20
    ):
        raise ValueError("Choose a known feed profile, 1–14 days and 1–20 shortlist entries")
    now = now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Use a timezone-aware clock")
    now = now.astimezone(dt.timezone.utc)
    proxy = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
    proxy = proxy if proxy and proxy.startswith(("http://", "https://")) else None
    async with httpx.AsyncClient(proxy=proxy, trust_env=bool(proxy), follow_redirects=False) as owned:
        try:
            async with asyncio.timeout(25):
                results = await asyncio.gather(*(_fetch(client or owned, f, now, days) for f in PROFILES[profile]))
        except TimeoutError:
            raise NewsDiscoveryError(
                "Public feed discovery timed out; retry only with explicit authorization"
            ) from None
    all_rows = [row for rows, _ in results for row in rows]
    ranked, candidates = shortlist(all_rows, now=now, days=days, limit=limit)
    # No full feed content, artwork, article summaries or protected recordings.
    report = {
        "version": 1,
        "profile": profile,
        "observed_at": now.isoformat(),
        "lookback_days": days,
        "feeds": [status for _, status in results],
        "candidates": candidates,
        "candidate_rows_omitted": len({row["url"] for row in all_rows}) - len(candidates),
        "shortlist": ranked,
        "not_popularity_data": True,
        "facts_verified": False,
        "article_text_fetched": False,
        "uploaded": False,
    }
    report["report_sha256"] = _digest(report)
    if len(json.dumps(report, ensure_ascii=False, indent=2).encode()) > MAX_REPORT_BYTES:
        raise NewsDiscoveryError("Discovery report exceeds byte budget; narrow source profile")
    return report


def reviewed_brief(report, selection, *, approved=False):
    """Prepare existing story planner contract only from separately reviewed evidence."""
    if approved is not True:
        raise ValueError("Explicit review of source evidence required")
    if not isinstance(report, dict) or len(_canonical(report)) > MAX_REPORT_BYTES:
        raise ValueError("Invalid discovery report")
    raw = {k: v for k, v in report.items() if k != "report_sha256"}
    digest = _digest(raw)
    if report.get("report_sha256") != digest or report.get("version") != 1:
        raise ValueError("Discovery report changed")
    _fields(selection, "report_sha256 title duration_ms objective max_beats sources", "news selection")
    if selection["report_sha256"] != digest:
        raise ValueError("Source review references a different discovery run")
    sources = selection["sources"]
    if not isinstance(sources, list) or not 2 <= len(sources) <= 8:
        raise ValueError("Supply at least two separately reviewed source declarations")
    if not isinstance(report.get("candidates"), list) or len(report["candidates"]) > MAX_CANDIDATES:
        raise ValueError("Invalid candidate inventory")
    index = {}
    for row in report["candidates"]:
        _fields(row, "candidate_id feed_id publisher title url source_date date_kind", "candidate")
        feed = FEEDS.get(row["feed_id"]) if isinstance(row["feed_id"], str) else None
        if (
            feed is None
            or row["publisher"] != feed.publisher
            or _link(row["url"], feed) != row["url"]
            or row["candidate_id"] != _item_id(row["feed_id"], row["url"])
            or row["candidate_id"] in index
        ):
            raise ValueError("Invalid report candidate identity")
        index[row["candidate_id"]] = row
    seen = set()
    publishers = set()
    declared = []
    for i, source in enumerate(sources):
        _fields(source, "candidate_id reviewed_evidence", "reviewed source")
        cid = source["candidate_id"]
        if not isinstance(cid, str) or cid not in index or cid in seen:
            raise ValueError("Select unique source IDs from the discovery report")
        seen.add(cid)
        row = index[cid]
        evidence = _line(source["reviewed_evidence"], "reviewed evidence paraphrase", 1000)
        if len(evidence) < 20 or evidence.casefold() == row["title"].casefold():
            raise ValueError("A headline alone is not reviewed evidence")
        publishers.add(row["publisher"])
        declared.append(
            {
                "id": f"source{i + 1}",
                "title": _line(row["title"], "source title", 200),
                "reference": row["url"],
                "evidence": evidence,
            }
        )
    if len(publishers) < 2:
        raise ValueError("News review needs two distinct publisher groups, not duplicate outlets")
    duration, beats = selection["duration_ms"], selection["max_beats"]
    if type(duration) is not int or not 3000 <= duration <= 120000 or type(beats) is not int or not 2 <= beats <= 12:
        raise ValueError("Invalid story duration or beat count")
    # Compatibility with story_planner: only the typed brief is returned.
    # Evidence is an operator attestation, not automated fact verification.
    return {
        "title": _line(selection["title"], "title", 100),
        "duration_ms": duration,
        "mode": "news",
        "objective": _line(selection["objective"], "objective", 240),
        "max_beats": beats,
        "sources": declared,
    }


def main():
    import argparse

    p = argparse.ArgumentParser(description="Public feed discovery and explicit evidence handoff")
    sub = p.add_subparsers(dest="action", required=True)
    d = sub.add_parser("discover")
    d.add_argument("--profile", choices=PROFILES, default="all")
    d.add_argument("--days", type=int, default=7)
    d.add_argument("--limit", type=int, default=12)
    d.add_argument("--output", type=Path, required=True)
    d.add_argument("--confirm", choices=["DISCOVER"], required=True)
    b = sub.add_parser("brief")
    b.add_argument("--report", type=Path, required=True)
    b.add_argument("--selection", type=Path, required=True)
    b.add_argument("--output", type=Path, required=True)
    b.add_argument("--confirm", choices=["REVIEW"], required=True)
    args = p.parse_args()
    if args.output.exists() or args.output.is_symlink():
        p.error("Choose a fresh output file")
    if args.action == "discover":
        result = asyncio.run(discover_news(profile=args.profile, days=args.days, limit=args.limit, approved=True))
        summary = {
            "feeds_fetched": sum(f["status"] == "fetched" for f in result["feeds"]),
            "candidates": len(result["candidates"]),
            "shortlist": len(result["shortlist"]),
            "facts_verified": False,
            "report_sha256": result["report_sha256"],
        }
    else:

        def load(path):
            with path.open("rb") as stream:
                raw = stream.read(MAX_REPORT_BYTES + 1)
            if len(raw) > MAX_REPORT_BYTES:
                raise ValueError("Discovery input exceeds byte budget")
            return json.loads(raw, object_pairs_hook=_unique_pairs)

        result = reviewed_brief(load(args.report), load(args.selection), approved=True)
        summary = {"sources": len(result["sources"]), "facts_verified": False, "requires_review": True}
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(result, out, ensure_ascii=False, indent=2)
    print(json.dumps(summary))


if __name__ == "__main__":
    main()

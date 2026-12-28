"""Deterministic copy/script review, not a factual verifier or content generator.

All evidence notes, dates, source types, and style preferences are supplied
data. No retrieval, account access, persistence, publication or execution.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from datetime import date
from urllib.parse import urlsplit

from .channel_review import _fields, _line
from .content_brief import review_script
from .youtube_workflow import _string

PURPOSES = {"news", "explainer", "product", "tutorial"}
SOURCE_KINDS = {"primary", "independent", "context", "local"}
CLAIM_KINDS = {"fact", "reported", "estimate"}
ABSOLUTES = re.compile(r"\b(?:guaranteed|best ever|risk[- ]free|you won['’]t believe|always works|never fails)\b", re.I)
NUMERAL = re.compile(r"\d+(?:[,.]\d+)*")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")


def _date(value, label, optional=True):
    if value is None and optional:
        return None
    if not isinstance(value, str) or not DATE.fullmatch(value):
        raise ValueError(f"Invalid {label}; use YYYY-MM-DD or null")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid {label}") from exc


def _rate(value, low, high, label):
    if type(value) not in (int, float) or not low <= value <= high or not math.isfinite(value):
        raise ValueError(f"Invalid {label}")
    return float(value)


def word_units(text: str) -> int:
    """Approximate word-like Unicode runs; not a multilingual tokenizer."""
    count = 0
    active = False
    for c in unicodedata.normalize("NFC", text):
        category = unicodedata.category(c)
        if category[0] in "LN":
            if not active:
                count += 1
            active = True
        elif category[0] == "M" or c in ("'", "’", "-"):
            # Tamil and other combining marks stay with the preceding base.
            # Punctuation alone must not start a token.
            continue
        else:
            active = False
    return count


def visible_units(text: str) -> int:
    """A conservative code-point estimate excluding combining marks."""
    return sum(unicodedata.category(c)[0] != "M" and unicodedata.category(c) != "Cf" for c in text)


def _numerals(text: str) -> set[str]:
    numbers = set()
    for match in NUMERAL.findall(text):
        # Compare numeric strings, not inferred units or converted quantities.
        # Remove grouping commas only for plain integer grouping.
        normalized = "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in match)
        if re.fullmatch(r"\d{1,3}(?:,\d{3})+", normalized):
            normalized = normalized.replace(",", "")
        numbers.add(normalized)
    return numbers


def _host(reference: str) -> str | None:
    if not reference.startswith("https://"):
        return None
    host = urlsplit(reference).hostname
    return host.casefold().rstrip(".").removeprefix("www.") if host else None


def review_editorial_script(profile: dict, script: dict, editorial: dict) -> dict:
    """Review a bounded, source-declared draft against practical copy/timing checks.

    Hard validation rejects malformed links, not merely weak writing. The
    returned issues are specific review prompts; even a clean review is never
    proof of truth, originality, visual fit, or actual recorded duration.
    """
    base = review_script(profile, script)
    _fields(
        editorial,
        "purpose objective as_of_date narration_wpm overlay_cps avoid_phrases source_metadata beat_details",
        "editorial review",
    )
    purpose = editorial["purpose"]
    if not isinstance(purpose, str) or purpose not in PURPOSES:
        raise ValueError("Unsupported editorial purpose")
    objective = _line(editorial["objective"], "objective", 240)
    as_of = _date(editorial["as_of_date"], "as-of date", optional=purpose != "news")
    wpm = _rate(editorial["narration_wpm"], 60, 240, "narration WPM")
    cps = _rate(editorial["overlay_cps"], 5, 30, "overlay characters per second")
    avoids = editorial["avoid_phrases"]
    if not isinstance(avoids, list) or len(avoids) > 12:
        raise ValueError("Provide at most 12 explicit avoid phrases")
    avoids = [_line(value, "avoid phrase", 80) for value in avoids]
    if len({value.casefold() for value in avoids}) != len(avoids):
        raise ValueError("Duplicate avoid phrases")

    declared = {s["id"]: s for s in base["declared_sources"]}
    raw_metadata = editorial["source_metadata"]
    if not isinstance(raw_metadata, list) or len(raw_metadata) != len(declared):
        raise ValueError("Provide exactly one metadata record per declared source")
    metadata = {}
    for item in raw_metadata:
        _fields(item, "source_id kind published_on accessed_on", "source metadata")
        sid, kind = item["source_id"], item["kind"]
        if not isinstance(sid, str) or sid not in declared or sid in metadata:
            raise ValueError("Unknown or duplicate source metadata")
        if not isinstance(kind, str) or kind not in SOURCE_KINDS:
            raise ValueError("Unsupported source kind")
        pub = _date(item["published_on"], "publication date")
        access = _date(item["accessed_on"], "access date")
        if pub and access and pub > access:
            raise ValueError("Source publication date is after the access date")
        metadata[sid] = {
            "source_id": sid,
            "kind": kind,
            "published_on": pub.isoformat() if pub else None,
            "accessed_on": access.isoformat() if access else None,
            "host": _host(declared[sid]["reference"]),
        }

    issues = []

    def flag(code, message, *, beat=None, source=None, priority="review"):
        issues.append({"code": code, "priority": priority, "beat_index": beat, "source_id": source, "message": message})

    details = editorial["beat_details"]
    if not isinstance(details, list) or len(details) != len(base["shot_list"]):
        raise ValueError("Provide exactly one detail record for each ordered beat")
    metrics = []
    used_sources = set()
    previous_narration = None
    total_words = 0
    for index, (beat, detail) in enumerate(zip(base["shot_list"], details)):
        _fields(detail, "beat_index claims overlays", "beat detail")
        if type(detail["beat_index"]) is not int or detail["beat_index"] != index:
            raise ValueError("Beat detail indices must match the script order")
        start, end = beat["start_ms"], beat["end_ms"]
        duration = end - start
        narration = beat["narration"]
        words = word_units(narration)
        total_words += words
        estimated = math.ceil(words * 60000 / wpm)
        if estimated > duration:
            flag(
                "narration_budget",
                "Estimated narration exceeds the beat; shorten or measure an actual voice take.",
                beat=index,
            )
        if index == 0 and duration > 5000:
            flag(
                "long_hook",
                "The opening takes more than five seconds; consider reaching the point sooner.",
                beat=index,
                priority="suggestion",
            )
        normalized = " ".join(narration.casefold().split())
        if previous_narration == normalized:
            flag(
                "repeated_narration",
                "This repeats the previous beat verbatim; check whether repetition serves the story.",
                beat=index,
                priority="suggestion",
            )
        previous_narration = normalized

        raw_overlays = detail["overlays"]
        if not isinstance(raw_overlays, list) or len(raw_overlays) > 4:
            raise ValueError("Provide at most four overlay text items per beat")
        overlays = []
        events = []
        for overlay_index, overlay in enumerate(raw_overlays):
            _fields(overlay, "text start_ms end_ms", "overlay")
            a, b = overlay["start_ms"], overlay["end_ms"]
            if type(a) is not int or type(b) is not int or not start <= a < b <= end:
                raise ValueError("Overlay interval must fit within its beat")
            line = _line(overlay["text"], "overlay text", 160)
            units = visible_units(line)
            rate = units * 1000 / (b - a)
            overlays.append({"text": line, "start_ms": a, "end_ms": b, "estimated_chars_per_second": round(rate, 2)})
            events.extend(((a, 1), (b, -1)))
            if rate > cps:
                flag(
                    "overlay_reading_budget",
                    f"Overlay {overlay_index + 1} exceeds the configured reading rate; reduce text or hold it longer.",
                    beat=index,
                )
        active = peak = 0
        for _, delta in sorted(events):
            active += delta
            peak = max(peak, active)
        if peak > 2:
            flag(
                "overlay_density",
                "More than two overlay text items overlap; inspect visual hierarchy and reading comfort.",
                beat=index,
            )
        texts = [narration, *(x["text"] for x in overlays)]
        for phrase in avoids:
            if any(phrase.casefold() in text.casefold() for text in texts):
                flag("explicit_style_conflict", f"Draft contains a user-specified avoid phrase: {phrase}", beat=index)
        if any(ABSOLUTES.search(text) for text in texts):
            flag(
                "absolute_promise",
                "Review absolute promises or sensational wording for specific, supportable meaning.",
                beat=index,
            )

        raw_claims = detail["claims"]
        if not isinstance(raw_claims, list) or len(raw_claims) > 8:
            raise ValueError("Provide at most eight linked claims per beat")
        claims = []
        claim_numerals = set()
        seen_texts = set()
        for raw_claim in raw_claims:
            _fields(raw_claim, "text kind evidence", "claim")
            text = _line(raw_claim["text"], "claim anchor", 240)
            if text in seen_texts or not any(text in value for value in texts):
                raise ValueError("Each claim anchor must be distinct and appear exactly in narration or overlay text")
            seen_texts.add(text)
            kind = raw_claim["kind"]
            if not isinstance(kind, str) or kind not in CLAIM_KINDS:
                raise ValueError("Unsupported claim type")
            references = raw_claim["evidence"]
            if not isinstance(references, list) or not 1 <= len(references) <= 4:
                raise ValueError("Link each claim to one to four declared evidence excerpts")
            linked = []
            seen_refs = set()
            evidence_numerals = set()
            for link in references:
                _fields(link, "source_id excerpt", "claim evidence")
                sid = link["source_id"]
                if not isinstance(sid, str) or sid not in beat["source_ids"] or sid in seen_refs:
                    raise ValueError("Claim source must be uniquely declared for the same beat")
                seen_refs.add(sid)
                quote = _string(link["excerpt"], "evidence excerpt", 400)
                if quote not in declared[sid]["evidence"]:
                    raise ValueError("Evidence excerpt must match the supplied source note exactly")
                linked.append({"source_id": sid, "excerpt": quote})
                evidence_numerals |= _numerals(quote)
                used_sources.add(sid)
            numbers = _numerals(text)
            claim_numerals |= numbers
            if numbers - evidence_numerals:
                flag(
                    "numeric_evidence_gap",
                    "A claim contains a numeral absent from its linked evidence excerpts; check the value and units independently.",
                    beat=index,
                )
            if kind in ("reported", "estimate"):
                flag(
                    "attribution_check",
                    "Keep the source attribution or uncertainty clear in the spoken and visible wording.",
                    beat=index,
                    priority="suggestion",
                )
            claims.append({"text": text, "kind": kind, "evidence": linked})

        if beat["factual"] and not claims:
            flag(
                "missing_claim_anchor",
                "A factual beat lacks explicit claim-to-evidence links.",
                beat=index,
                priority="blocking",
            )
        if claims and not beat["factual"]:
            flag(
                "factual_label_conflict",
                "Linked factual claims appear in a beat marked creative; correct the label.",
                beat=index,
            )
        visible_numbers = set().union(*(_numerals(text) for text in texts))
        if visible_numbers - claim_numerals:
            flag(
                "unlinked_numeral",
                "A visible or spoken numeral is not represented in a linked claim anchor; check it even in creative beats.",
                beat=index,
            )
        metrics.append(
            {
                "beat_index": index,
                "role": beat["role"],
                "duration_ms": duration,
                "narration_word_units": words,
                "estimated_narration_ms": estimated,
                "peak_overlapping_overlays": peak,
                "claims": claims,
                "overlays": overlays,
            }
        )

    for sid in sorted(used_sources):
        meta = metadata[sid]
        if meta["host"] is None and meta["kind"] != "local":
            flag(
                "source_type_mismatch",
                "A local reference was declared as a non-local source; confirm its provenance.",
                source=sid,
            )
        if meta["host"] is not None and meta["kind"] == "local":
            flag("source_type_mismatch", "An HTTPS reference was declared local; confirm its type.", source=sid)
        if as_of:
            published = _date(meta["published_on"], "publication date")
            accessed = _date(meta["accessed_on"], "access date")
            if any(d and d > as_of for d in (published, accessed)):
                flag(
                    "future_source_date",
                    "A referenced date is later than the supplied as-of date.",
                    source=sid,
                    priority="blocking",
                )
            if purpose == "news":
                if published is None or accessed is None:
                    flag(
                        "missing_source_date",
                        "Current-news evidence lacks publication or access date; establish recency.",
                        source=sid,
                    )
                elif (as_of - published).days > 7:
                    flag(
                        "older_news_source",
                        "The publication date is over seven days before the supplied as-of date; determine whether it is context or current evidence.",
                        source=sid,
                        priority="suggestion",
                    )

    hosts = sorted({metadata[sid]["host"] for sid in used_sources if metadata[sid]["host"]})
    if purpose == "news":
        if len(hosts) < 2:
            flag(
                "news_source_diversity",
                "Current-news claims need linked references from at least two distinct HTTPS hosts; independence still requires human verification.",
                priority="blocking",
            )
        if not any(metadata[sid]["kind"] == "primary" and metadata[sid]["host"] for sid in used_sources):
            flag(
                "news_primary_source",
                "Link relevant primary evidence for current-news claims or explicitly explain its absence.",
                priority="blocking",
            )

    canonical = {
        "profile": base["profile"],
        "title": base["title"],
        "duration_ms": base["duration_ms"],
        "declared_sources": base["declared_sources"],
        "shot_list": base["shot_list"],
        "purpose": purpose,
        "objective": objective,
        "as_of_date": as_of.isoformat() if as_of else None,
        "narration_wpm": wpm,
        "overlay_cps": cps,
        "avoid_phrases": avoids,
        "source_metadata": list(metadata.values()),
        "beat_details": metrics,
    }
    packet_hash = hashlib.sha256(
        json.dumps(canonical, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()
    return {
        "status": "needs_editorial_revision"
        if any(issue["priority"] == "blocking" for issue in issues)
        else "draft_for_editorial_review",
        "requires_review": True,
        "facts_verified": False,
        "sources_fetched": False,
        "published": False,
        "packet_sha256": packet_hash,
        "draft": canonical,
        "issues": issues,
        "summary": {
            "total_narration_word_units": total_words,
            "linked_claims": sum(len(b["claims"]) for b in metrics),
            "linked_source_ids": sorted(used_sources),
            "distinct_linked_https_hosts": hosts,
            "blocking_issue_count": sum(issue["priority"] == "blocking" for issue in issues),
        },
        "limitations": [
            "Only supplied evidence text and declared metadata were checked; no source content, timestamp, independence or truth was verified.",
            "Word and visible-character units are approximate across languages. Measure spoken duration and inspect the rendered visual layout.",
            "Claims and numbers can be missed by deterministic checks; even a clean result requires independent editorial and rights review.",
        ],
    }

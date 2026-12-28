"""Offline script production packet. User-supplied profiles and sources are data."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from .channel_review import _fields, _line
from .youtube_workflow import _string


def review_script(profile: dict, script: dict) -> dict:
    """Return a bounded, reviewable narration and shot list, never publish or fetch."""
    _fields(profile, "name audience language tone style_notes", "creator profile")
    normalized = {
        field: _line(profile[field], field, maximum)
        for field, maximum in (("name", 80), ("audience", 160), ("language", 60), ("tone", 120))
    }
    notes = profile["style_notes"]
    if not isinstance(notes, list) or len(notes) > 12:
        raise ValueError("Provide at most 12 style notes")
    normalized["style_notes"] = [_line(note, "style note", 240) for note in notes]

    _fields(script, "title duration_ms sources beats", "script")
    title = _line(script["title"], "title", 100)
    duration = script["duration_ms"]
    if type(duration) is not int or not 1000 <= duration <= 180000:
        raise ValueError("Duration must be 1–180 seconds in milliseconds")

    sources = script["sources"]
    if not isinstance(sources, list) or len(sources) > 20:
        raise ValueError("Provide at most 20 source declarations")
    declared = {}
    for source in sources:
        _fields(source, "id title reference evidence", "source")
        sid = source["id"]
        if not isinstance(sid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", sid) or sid in declared:
            raise ValueError("Each source requires a unique short ID")
        reference = _line(source["reference"], "source reference", 2048)
        if reference.startswith("https://"):
            try:
                url = urlsplit(reference)
                valid = bool(url.hostname) and not url.username and not url.password
            except ValueError:
                valid = False
            if not valid:
                raise ValueError("Invalid HTTPS source reference")
        elif not reference.startswith("local:") or len(reference) == 6:
            raise ValueError("Source references are HTTPS or local: labels; never fetched")
        declared[sid] = {
            "id": sid,
            "title": _line(source["title"], "source title", 200),
            "reference": reference,
            "evidence": _string(source["evidence"], "evidence note", 2000),
        }

    beats = script["beats"]
    if not isinstance(beats, list) or not 2 <= len(beats) <= 30:
        raise ValueError("Provide 2–30 ordered script beats")
    previous = 0
    shots = []
    has_payoff = False
    for index, beat in enumerate(beats):
        _fields(beat, "start_ms end_ms role narration visual factual source_ids", "beat")
        start, end, role = beat["start_ms"], beat["end_ms"], beat["role"]
        if type(start) is not int or type(end) is not int or start != previous or not start < end <= duration:
            raise ValueError("Beats must cover the timeline without gaps or overlaps")
        if role not in ("hook", "context", "detail", "payoff", "cta"):
            raise ValueError("Invalid beat role")
        if (index == 0) != (role == "hook") or (role == "cta" and index != len(beats) - 1):
            raise ValueError("Begin with one hook; optional CTA must be last")
        has_payoff |= role == "payoff"
        factual, refs = beat["factual"], beat["source_ids"]
        if type(factual) is not bool or not isinstance(refs, list) or len(refs) > 10:
            raise ValueError("Specify factual status and source IDs")
        if any(not isinstance(ref, str) or ref not in declared for ref in refs) or len(set(refs)) != len(refs):
            raise ValueError("Unknown or duplicate source ID")
        if factual and not refs:
            raise ValueError("Factual beats require source references")
        shots.append(
            {
                "start_ms": start,
                "end_ms": end,
                "role": role,
                "narration": _string(beat["narration"], "narration", 1200),
                "visual": _string(beat["visual"], "visual direction", 1200),
                "factual": factual,
                "source_ids": list(refs),
            }
        )
        previous = end
    if previous != duration or not has_payoff:
        raise ValueError("Complete the timeline and include a payoff")
    return {
        "status": "draft_for_review",
        "requires_review": True,
        "uploaded": False,
        "profile": normalized,
        "title": title,
        "duration_ms": duration,
        "voiceover_text": "\n".join(shot["narration"] for shot in shots),
        "shot_list": shots,
        "declared_sources": list(declared.values()),
        "warnings": [
            "Profile and references are supplied data; no rules have been learned or persisted.",
            "Source declarations are not verified; independently fact-check every claim, including creative beats.",
            "Measure actual spoken duration and review visual rights before rendering or publication.",
        ],
    }

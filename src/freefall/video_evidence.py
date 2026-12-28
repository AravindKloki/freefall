"""Local search of authorized user-supplied transcript excerpts.

A Unicode-aware lexical index for timed evidence, not a transcript scraper,
external embedding service, or semantic/factual certification.
"""

from __future__ import annotations

import hashlib
import json
import unicodedata

from .youtube_discovery import VIDEO_ID

MAX_SEGMENTS = 1000
MAX_TEXT_BYTES = 256 * 1024


def _tokens(value):
    parts, word = [], []
    for char in unicodedata.normalize("NFC", value).casefold():
        if unicodedata.category(char)[0] in ("L", "M", "N"):
            word.append(char)
        elif word:
            parts.append("".join(word))
            word = []
    if word:
        parts.append("".join(word))
    return set(parts)


def search_video_evidence(transcripts, query, *, limit=5):
    if not isinstance(query, str) or not 1 <= len(query.strip()) <= 160 or not 1 <= len(_tokens(query)) <= 20:
        raise ValueError("Provide a bounded evidence query containing words")
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Return at most twenty matching excerpts")
    if not isinstance(transcripts, list) or not 1 <= len(transcripts) <= 12:
        raise ValueError("Supply one to twelve authorized local transcripts")
    terms = _tokens(query)
    hits = []
    total = 0
    size = 0
    seen = set()
    for video in transcripts:
        if not isinstance(video, dict) or set(video) != {"video_id", "origin", "segments"}:
            raise ValueError("Declare video ID, origin and timed text segments")
        vid = video["video_id"]
        if not isinstance(vid, str) or not VIDEO_ID.fullmatch(vid) or vid in seen:
            raise ValueError("Use unique valid YouTube video IDs")
        seen.add(vid)
        if video["origin"] not in ("user_provided", "owned", "licensed"):
            raise ValueError("Use only locally supplied authorized transcript material")
        if not isinstance(video["segments"], list) or not video["segments"]:
            raise ValueError("Supply actual timed transcript segments")
        end = 0
        for seg in video["segments"]:
            total += 1
            if total > MAX_SEGMENTS or not isinstance(seg, dict) or set(seg) != {"start_ms", "end_ms", "text"}:
                raise ValueError("Transcript segment count or fields invalid")
            a, b, text = seg["start_ms"], seg["end_ms"], seg["text"]
            if (
                type(a) is not int
                or type(b) is not int
                or not end <= a < b <= 3_600_000 * 12
                or not isinstance(text, str)
                or not 1 <= len(text.strip()) <= 600
                or any(ord(c) < 32 and c not in "\n\t\r" for c in text)
            ):
                raise ValueError("Invalid timed transcript segment")
            size += len(text.encode("utf-8"))
            if size > MAX_TEXT_BYTES:
                raise ValueError("Transcript text exceeds review budget")
            end = b
            words = _tokens(text)
            matched = terms & words
            if matched:
                # Exact word coverage first, then specificity; not embeddings.
                score = (len(matched), len(matched) / max(1, len(words)))
                digest = hashlib.sha256(
                    json.dumps({"video_id": vid, **seg}, sort_keys=True, ensure_ascii=False).encode()
                ).hexdigest()
                hits.append(
                    (
                        score,
                        vid,
                        a,
                        {
                            "video_id": vid,
                            "start_ms": a,
                            "end_ms": b,
                            "url": f"https://www.youtube.com/watch?v={vid}&t={a // 1000}s",
                            "excerpt": text,
                            "matched_terms": sorted(matched),
                            "source_sha256": digest,
                        },
                    )
                )
    hits.sort(key=lambda h: (-h[0][0], -h[0][1], h[1], h[2]))
    return {
        "method": "local Unicode lexical match",
        "segments_reviewed": total,
        "matches": [h[3] for h in hits[:limit]],
        "source_material_supplied": True,
        "semantic_embedding": False,
        "fact_verified": False,
        "network": False,
    }

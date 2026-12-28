"""Offline publishing and community review. Inputs are data, never instructions."""

from __future__ import annotations

import re

from .youtube_workflow import RIGHTS, _number, _string

COMMANDS = (
    "channel-setup",
    "ideate",
    "script",
    "edit",
    "publish",
    "reply",
    "maintain",
    "repurpose",
    "copyright-check",
)


def channel_command(task: str) -> str:
    match = re.match(r"^/([a-z-]+)(?:\s|$)", task.lstrip(), re.I)
    return match[1].lower() if match and match[1].lower() in COMMANDS else ""


def _line(value, name, limit):
    value = _string(value, name, limit * 4)
    if len(value) > limit or any(c in value for c in "\r\n\t<>"):
        raise ValueError(f"Invalid {name}")
    return value


def _fields(data, expected, label):
    if not isinstance(data, dict) or set(data) != set(expected.split()):
        raise ValueError(f"Invalid {label} fields")


def review_package(package: dict) -> dict:
    """Validate a creator's draft, without making legal or publication claims."""
    _fields(
        package,
        "format duration_seconds title description tags chapters assets made_for_kids contains_synthetic_media",
        "package",
    )
    try:
        duration = _number(package["duration_seconds"], "duration")
    except OverflowError:
        raise ValueError("Invalid duration") from None
    mode = package["format"]
    if mode not in ("short", "long") or not 1 <= duration <= (180 if mode == "short" else 86400):
        raise ValueError("Invalid format or duration")
    title = _line(package["title"], "title", 100)
    description = _string(package["description"], "description", 5000)
    if any(c in description for c in "<>"):
        raise ValueError("Invalid description characters")
    tags = package["tags"]
    if not isinstance(tags, list) or len(tags) > 50:
        raise ValueError("Invalid tags")
    tags = [_line(tag, "tag", 100) for tag in tags]
    if len({tag.casefold() for tag in tags}) != len(tags):
        raise ValueError("Duplicate tags")
    if sum(len(tag) + (2 if " " in tag else 0) for tag in tags) + max(0, len(tags) - 1) > 500:
        raise ValueError("Tags exceed 500 characters")
    chapters = package["chapters"]
    if not isinstance(chapters, list) or len(chapters) > 100:
        raise ValueError("Invalid chapters")
    chapter_text = []
    last = None
    for chapter in chapters:
        _fields(chapter, "timestamp label", "chapter")
        ts = chapter["timestamp"]
        if not isinstance(ts, str) or not re.fullmatch(r"(?:[0-9]{1,2}:)?[0-9]{2}:[0-5][0-9]", ts):
            raise ValueError("Chapter timestamp must use MM:SS or H:MM:SS")
        parts = [int(p) for p in ts.split(":")]
        if len(parts) == 3 and parts[-2] >= 60:
            raise ValueError("Invalid chapter minutes")
        seconds = sum(p * 60**i for i, p in enumerate(reversed(parts)))
        if (last is None and ts != "00:00") or (last is not None and seconds - last < 10):
            raise ValueError("Chapters must start at 00:00 and be spaced by at least 10 seconds")
        last = seconds
        chapter_text.append(ts + " " + _line(chapter["label"], "chapter label", 120))
    if chapters and (len(chapters) < 3 or duration - last < 10):
        raise ValueError("Use at least three chapters, each at least 10 seconds")
    for field in ("made_for_kids", "contains_synthetic_media"):
        if type(package[field]) is not bool:
            raise ValueError(f"Explicit boolean required for {field}")
    assets = package["assets"]
    if not isinstance(assets, list) or not 1 <= len(assets) <= 100:
        raise ValueError("List the actual source and additional assets")
    audited = []
    for asset in assets:
        _fields(asset, "name kind rights evidence attribution", "asset")
        if asset["kind"] not in ("video", "image", "audio", "font", "other"):
            raise ValueError("Invalid asset kind")
        if not isinstance(asset["rights"], str) or asset["rights"] not in RIGHTS:
            raise ValueError("Each asset requires documented rights")
        attribution = asset["attribution"]
        if not isinstance(attribution, str) or len(attribution.encode("utf-8")) > 2000:
            raise ValueError("Invalid attribution")
        audited.append(
            {
                "name": _line(asset["name"], "asset name", 200),
                "kind": asset["kind"],
                "rights": asset["rights"],
                "evidence": _string(asset["evidence"], "rights evidence", 2000),
                "attribution": attribution,
            }
        )
    if not any(asset["kind"] == "video" for asset in audited):
        raise ValueError("Include the source video in the asset list")
    warnings = [
        "Review each rights declaration and any required attribution; no license has been independently verified.",
        "Review title promise, actual footage, captions, audio, thumbnail and disclosure before publishing.",
    ]
    if len(title) > 60:
        warnings.append("Consider a shorter title for small screens.")
    if any(line not in description.splitlines() for line in chapter_text):
        warnings.append("Insert the proposed chapter lines into the description before final review.")
    return {
        "status": "draft_validated",
        "uploaded": False,
        "requires_review": True,
        "metadata": {
            "snippet": {"title": title, "description": description, "tags": tags},
            "status": {
                "privacyStatus": "private",
                "selfDeclaredMadeForKids": package["made_for_kids"],
                "containsSyntheticMedia": package["contains_synthetic_media"],
            },
        },
        "proposed_chapter_lines": chapter_text,
        "declared_assets": audited,
        "warnings": warnings,
    }


def review_reply(comment: str, draft: str, language: str) -> dict:
    """Keep the source comment and proposed reply separate; never post."""
    comment = _string(comment, "comment", 8000)
    draft = _string(draft, "reply", 2000)
    language = _line(language, "language or script", 60)
    return {
        "status": "draft_for_review",
        "posted": False,
        "language": language,
        "comment": comment,
        "reply": draft,
        "review": "Check accuracy, context, tone, and whether a reply is useful; avoid repetitive or misleading engagement.",
    }

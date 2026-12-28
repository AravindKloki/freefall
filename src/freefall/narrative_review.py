"""Structural storytelling review of an authored, source-declared video draft.

This checks explicit continuity, questions and payoff, not semantic truth,
creative merit, viewer retention or an actual rendered performance. No model,
network, account, publication or media operations occur here.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter

from .channel_review import _fields, _line
from .content_brief import review_script

MODES = {"news", "explainer", "tutorial", "product", "fiction"}
FUNCTIONS = {
    "hook": {"hook"},
    "context": {"setup", "stakes"},
    "detail": {"development", "evidence", "demonstration", "turn", "escalation"},
    "payoff": {"resolution", "payoff"},
    "cta": {"cta"},
}
TRANSITIONS = {
    "opening",
    "chronology",
    "cause",
    "contrast",
    "evidence",
    "example",
    "escalation",
    "callback",
    "resolution",
    "sequence",
    "cutaway",
}
EMOTIONS = {
    "neutral",
    "curiosity",
    "urgency",
    "excitement",
    "tension",
    "wonder",
    "confidence",
    "relief",
    "satisfaction",
    "empathy",
    "triumph",
}
VISUAL_MODES = {"footage", "graphic", "diagram", "text", "character_animation", "demonstration", "data"}
MOVEMENT = {"static", "camera", "layered", "reveal", "counter", "subject_action", "transition", "cut"}
ID = re.compile(r"[A-Za-z0-9_-]{1,32}\Z")


def _choice(value, choices, label):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"Unsupported {label}")
    return value


def _anchor(value, beat, label):
    value = _line(value, label, 240)
    if value not in beat["narration"] and value not in beat["visual"]:
        raise ValueError(f"{label} must be an exact substring of the supplied beat")
    return value


def _id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("Question requires a short unique identifier")
    return value


def review_narrative_script(profile: dict, script: dict, narrative: dict) -> dict:
    """Review a declarative story arc and exact links, without rewriting it."""
    base = review_script(profile, script)
    _fields(narrative, "mode premise opening_anchor payoff_anchor annotations", "narrative")
    mode = _choice(narrative["mode"], MODES, "narrative mode")
    premise = _line(narrative["premise"], "premise", 240)
    beats = base["shot_list"]
    opening_anchor = _anchor(narrative["opening_anchor"], beats[0], "opening anchor")
    payoff_indices = [i for i, b in enumerate(beats) if b["role"] == "payoff"]
    payoff_index = payoff_indices[-1]
    payoff_anchor = _anchor(narrative["payoff_anchor"], beats[payoff_index], "payoff anchor")
    annotations = narrative["annotations"]
    if not isinstance(annotations, list) or len(annotations) != len(beats):
        raise ValueError("Provide exactly one annotation for every script beat")

    issues = []

    def issue(code, beat_index, message, priority="suggestion"):
        issues.append(dict(code=code, beat_index=beat_index, priority=priority, message=message))

    normalized = []
    question_open = {}
    question_closed = set()
    visual_counts = Counter()
    emotions = set()
    static_run = 0
    static_mode = None
    static_duration = 0
    for i, (row, beat) in enumerate(zip(annotations, beats)):
        _fields(
            row,
            "beat_index function transition link emotion visual_mode movement visual_focus opens resolves",
            "narrative annotation",
        )
        if type(row["beat_index"]) is not int or row["beat_index"] != i:
            raise ValueError("Narrative annotations must match the exact beat order")
        function = _choice(row["function"], FUNCTIONS[beat["role"]], "function for this beat role")
        transition = _choice(row["transition"], TRANSITIONS, "transition")
        emotion = _choice(row["emotion"], EMOTIONS, "emotion direction")
        visual_mode = _choice(row["visual_mode"], VISUAL_MODES, "visual mode")
        movement = _choice(row["movement"], MOVEMENT, "movement")
        visual_focus = _line(row["visual_focus"], "visual focus", 240)
        if visual_focus not in beat["visual"]:
            raise ValueError("Visual focus must be an exact substring of supplied visual direction")

        link = row["link"]
        if i == 0:
            if transition != "opening" or link is not None:
                raise ValueError("The first beat must open the narrative without a previous link")
        elif transition == "opening":
            raise ValueError("Only the first beat can use an opening transition")
        elif link is None:
            issue(
                "missing_continuity_link", i, "Declare what this beat carries forward from an earlier beat.", "review"
            )
        else:
            _fields(link, "from_index from_anchor current_anchor", "continuity link")
            j = link["from_index"]
            if type(j) is not int or not 0 <= j < i:
                raise ValueError("Continuity links can only refer to earlier beats")
            before = _anchor(link["from_anchor"], beats[j], "previous anchor")
            after = _anchor(link["current_anchor"], beat, "current anchor")
            link = {"from_index": j, "from_anchor": before, "current_anchor": after}
            if j != i - 1 and transition != "callback":
                issue(
                    "skipped_immediate_beat",
                    i,
                    "Check the jump over the immediately previous beat or label a callback.",
                )

        opens = row["opens"]
        resolves = row["resolves"]
        if not isinstance(opens, list) or len(opens) > 4 or not isinstance(resolves, list) or len(resolves) > 8:
            raise ValueError("Provide bounded open and resolved question records")
        if beat["role"] in {"payoff", "cta"} and opens:
            issue("new_question_at_close", i, "Avoid opening a new unanswered question during the ending.", "review")
        opened = []
        for q in opens:
            _fields(q, "id prompt_anchor", "open question")
            qid = _id(q["id"])
            qa = _anchor(q["prompt_anchor"], beat, "question anchor")
            if qid in question_open:
                raise ValueError("Question identifiers must be unique in the narrative")
            question_open[qid] = i
            opened.append({"id": qid, "prompt_anchor": qa})
        closed = []
        for q in resolves:
            _fields(q, "id answer_anchor", "resolved question")
            qid = _id(q["id"])
            ans = _anchor(q["answer_anchor"], beat, "answer anchor")
            if qid not in question_open or question_open[qid] >= i or qid in question_closed:
                raise ValueError("Resolve each earlier open question at most once")
            question_closed.add(qid)
            closed.append({"id": qid, "answer_anchor": ans})
        if (
            mode in {"news", "explainer", "tutorial"}
            and function in {"stakes", "evidence", "demonstration", "turn", "resolution", "payoff"}
            and not beat["factual"]
        ):
            issue(
                "fact_status_review",
                i,
                "Check whether this story beat asserts facts needing source references.",
                "review",
            )

        duration = beat["end_ms"] - beat["start_ms"]
        if movement == "static":
            static_run = static_run + 1 if visual_mode == static_mode else 1
            static_duration = static_duration + duration if static_run > 1 else duration
            static_mode = visual_mode
            if static_run == 3 or static_duration - duration < 9000 <= static_duration:
                issue(
                    "repeated_static_composition",
                    i,
                    "Review visual progression; sustained identical static mode may need a meaningful change.",
                )
        else:
            static_run, static_mode, static_duration = 0, None, 0
        visual_counts[visual_mode] += 1
        emotions.add(emotion)
        normalized.append(
            {
                "beat_index": i,
                "function": function,
                "transition": transition,
                "link": link,
                "emotion": emotion,
                "visual_mode": visual_mode,
                "movement": movement,
                "visual_focus": visual_focus,
                "opens": opened,
                "resolves": closed,
                "duration_ms": duration,
            }
        )

    for qid, index in question_open.items():
        if qid not in question_closed:
            issue("unresolved_question", index, "The declared question has no later answer anchor.", "review")
    if not normalized[0]["opens"]:
        issue("hook_question_not_declared", 0, "Identify the precise curiosity or promise the ending addresses.")
    if len(beats) >= 3 and not any(
        a["function"] in {"turn", "escalation", "evidence", "demonstration"} for a in normalized
    ):
        issue(
            "flat_progression",
            None,
            "Review the middle: identify a concrete advance, evidence, demonstration or meaningful turn.",
        )
    if len(beats) >= 4 and len(emotions) == 1:
        issue("uniform_emotion_direction", None, "Review whether a deliberate change in delivery serves the story.")
    substantive_last = len(beats) - 1 if beats[-1]["role"] != "cta" else len(beats) - 2
    if payoff_index != substantive_last:
        issue(
            "detail_after_payoff",
            payoff_index,
            "Move or explain substantive beats that follow the declared payoff.",
            "review",
        )
    hook_ms = beats[0]["end_ms"] - beats[0]["start_ms"]
    if hook_ms > 5000 and hook_ms / base["duration_ms"] > 0.22:
        issue(
            "long_opening",
            0,
            "Consider reaching the actual premise sooner; this is a heuristic, not a retention score.",
        )
    last_payoff_ms = beats[payoff_index]["end_ms"] - beats[payoff_index]["start_ms"]
    if base["duration_ms"] >= 10000 and last_payoff_ms < 1000:
        issue("brief_payoff", payoff_index, "Check that the final answer has time to be understood.")

    packet = {
        "profile": base["profile"],
        "script": {
            "title": base["title"],
            "duration_ms": base["duration_ms"],
            "sources": base["declared_sources"],
            "beats": beats,
        },
        "narrative": {
            "mode": mode,
            "premise": premise,
            "opening_anchor": opening_anchor,
            "payoff_anchor": payoff_anchor,
            "annotations": normalized,
        },
    }
    checksum = hashlib.sha256(
        json.dumps(packet, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "status": "needs_narrative_revision"
        if any(x["priority"] == "review" for x in issues)
        else "draft_for_narrative_review",
        "requires_review": True,
        "facts_verified": False,
        "retention_predicted": False,
        "generated": False,
        "uploaded": False,
        "packet_sha256": checksum,
        "issues": issues,
        "summary": {
            "beats": len(beats),
            "duration_ms": base["duration_ms"],
            "questions_opened": len(question_open),
            "questions_resolved": len(question_closed),
            "payoff_beat_index": payoff_index,
            "visual_modes": dict(sorted(visual_counts.items())),
            "emotion_direction_count": len(emotions),
        },
        "draft": packet,
        "warnings": [
            "Explicit anchor references validate structure, not semantic continuity or audience response.",
            "News, tutorial and product claims still need independent factual, rights, narration and visual review.",
        ],
    }

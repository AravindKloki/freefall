"""Reviewable decision-model contracts for creative specialists.

No model weights, arbitrary executable code, audio downloads, or app calls.
Validators reuse the actual Freefall story, motion, and original score schema.
"""
from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from .creative_training import (
    CRITICAL, RUBRICS, STRONG_DIMENSIONS, _fields, _int, _segments, _sha, _text, canonical, validate_cutter,
)
from .media_profiles import get_profile
from . import music_score, motion_graphics, narrative_review, story_planner, narration_mix

ROLES = ("director", "cutter", "animator", "voice_actor", "composer", "reviewer")


def _ordered_markers(value, frames, limit=240):
    if not isinstance(value, list) or len(value) > limit:
        raise ValueError("Invalid timeline markers")
    previous = -1
    for n in value:
        previous = _int(n, previous + 1, frames - 1, "timeline marker")


def _timebase(prompt):
    fps = prompt["fps"]
    if type(fps) is not int or fps not in (30, 60):
        raise ValueError("Use a supported 30/60 fps timebase")
    return fps, _int(prompt["frames"], 1, 120 * fps, "timeline duration")


def _director(prompt, out):
    _fields(prompt, "profile brief", "Director input")
    _fields(out, "beats narrative", "Director output")
    packet, _ = story_planner._prepare_request(prompt["profile"], prompt["brief"])
    brief = packet["brief"]
    if (not isinstance(out["beats"], list) or not 2 <= len(out["beats"]) <= brief["max_beats"]
            or not isinstance(out["narrative"], dict) or out["narrative"].get("mode") != brief["mode"]):
        raise ValueError("Director decision differs from reviewed mode or beat budget")
    script = {"title": brief["title"], "duration_ms": brief["duration_ms"], "sources": brief["sources"],
              "beats": out["beats"]}
    result = narrative_review.review_narrative_script(packet["profile"], script, out["narrative"])
    return [x["code"] for x in result["issues"]]


def _animator(prompt, out):
    _fields(prompt, "brief format frames cue_frames style_notes", "Animator input")
    _text(prompt["brief"], 2500, "animation brief")
    _text(prompt["style_notes"], 1200, "style notes")
    _, _, fps = get_profile(prompt["format"])
    frames = _int(prompt["frames"], fps, fps * 12, "scene frames")
    _ordered_markers(prompt["cue_frames"], frames)
    _fields(out, "version format frames background layers", "Animator output")
    if out["format"] != prompt["format"] or out["frames"] != frames or type(out["version"]) is not int or out["version"] != 1:
        raise ValueError("Animation must fit the reviewed scene exactly")
    # Only asset-free original vector data in this contract; no model-supplied
    # image, font, executable code or file path. Renderer validator does the rest.
    if not isinstance(out["layers"], list):
        raise ValueError("Animation layers required")
    for layer in out["layers"]:
        if not isinstance(layer, dict) or layer.get("kind") not in ("rect", "ellipse", "gradient", "gear", "text", "counter", "bar-chart"):
            raise ValueError("Only bounded asset-free original motion layers export")
        if layer.get("font") is not None or "asset" in layer:
            raise ValueError("Animator cannot choose any local or remote asset")
    with TemporaryDirectory(prefix="freefall-training-scene-") as temp:
        path = Path(temp) / "scene.json"
        path.write_bytes(canonical(out))
        motion_graphics.read_scene(path)
    return []


def _voice(prompt, out):
    _fields(prompt, "text language fps frames intent", "Voice Actor input")
    text = _text(prompt["text"], 1200, "spoken cue")
    lang = _text(prompt["language"], 30, "language")
    _text(prompt["intent"], 600, "performance intent")
    fps, frames = _timebase(prompt)
    _fields(out, "text language direction description voice_kind sample_rate samples pauses emphasis", "voice performance")
    if out["text"] != text or out["language"] != lang:
        raise ValueError("Voice decisions must preserve the requested script and language")
    if not isinstance(out["direction"], str) or out["direction"] not in narration_mix.DIRECTIONS:
        raise ValueError("Invalid voice direction")
    _text(out["description"], 1000, "performance direction")
    if out["voice_kind"] not in ("neural", "human", "non-neural"):
        raise ValueError("Declare actual voice method without fallback fiction")
    if out["sample_rate"] != 48000 or type(out["sample_rate"]) is not int:
        raise ValueError("Review normalized 48 kHz takes")
    count = _int(out["samples"], 1, 120 * 48000, "actual take samples")
    words = text.split()
    if not words:
        raise ValueError("Speech text is empty")
    _ordered_markers(out["emphasis"], len(words), 30)
    pauses = out["pauses"]
    if not isinstance(pauses, list) or len(pauses) > 30:
        raise ValueError("Too many deliberate pauses")
    previous = -1
    for row in pauses:
        _fields(row, "after_word ms", "voice pause")
        previous = _int(row["after_word"], previous + 1, len(words) - 1, "pause word index")
        _int(row["ms"], 80, 2000, "pause duration")
    issues = []
    if count > frames * (48000 // fps):
        issues.append("take_exceeds_cue")
    if out["voice_kind"] == "non-neural":
        issues.append("professional_voice_requires_neural_or_human_performance")
    return issues


def _composer(prompt, out):
    _fields(prompt, "brief fps frames mood beat_frames voice_windows", "Composer input")
    _text(prompt["brief"], 1400, "score brief")
    _text(prompt["mood"], 240, "mood")
    fps, frames = _timebase(prompt)
    _ordered_markers(prompt["beat_frames"], frames)
    _segments(prompt["voice_windows"], frames, 30)
    # Corpus targets are explicitly original score declarations only. This
    # validator does not compose, reconstruct, download, or authenticate music.
    if not isinstance(out, dict) or out.get("origin") != "original":
        raise ValueError("Composer training requires original score declarations, not reused songs")
    music_score.validate_score(canonical(out))
    if out["frames"] != frames or out["fps"] != fps:
        raise ValueError("Original score must fit the exact approved timebase")
    return []


def _reviewer(prompt, out):
    _fields(prompt, "specialist artifact_sha256 brief observations", "Reviewer input")
    role = prompt["specialist"]
    if not isinstance(role, str) or role not in RUBRICS:
        raise ValueError("Unknown reviewed role")
    _sha(prompt["artifact_sha256"])
    _text(prompt["brief"], 2500, "review brief")
    if not isinstance(prompt["observations"], list) or not 1 <= len(prompt["observations"]) <= 30:
        raise ValueError("Provide observed artifact evidence, not an imagined review")
    for item in prompt["observations"]:
        _text(item, 1200, "artifact observation")
    _fields(out, "decision scores critical_checks feedback revisions", "Reviewer decision")
    if out["decision"] not in ("approved", "rejected"):
        raise ValueError("Review decision must be accepted or rejected")
    scores, checks, weights = out["scores"], out["critical_checks"], RUBRICS[role]
    if not isinstance(scores, dict) or set(scores) != set(weights):
        raise ValueError("Reviewer must score exact rubric dimensions")
    score = sum(_int(scores[k], 0, 5, "review score") * w for k, w in weights.items()) / 5
    if not isinstance(checks, dict) or set(checks) != CRITICAL or any(type(v) is not bool for v in checks.values()):
        raise ValueError("Reviewer must assess exact critical checks")
    _text(out["feedback"], 2500, "reviewer feedback")
    if not isinstance(out["revisions"], list) or len(out["revisions"]) > 12:
        raise ValueError("Bounded revision suggestions required")
    for item in out["revisions"]:
        _text(item, 600, "revision suggestion")
    good = score >= 85 and min(scores.values()) >= 3 and all(checks.values()) and all(
        scores[k] >= 4 for k in STRONG_DIMENSIONS[role])
    if out["decision"] == "approved" and not good:
        return ["review_decision_inconsistent_with_quality_gate"]
    if out["decision"] == "rejected" and not out["revisions"]:
        return ["rejection_needs_actionable_revision"]
    return []


def validate(role, prompt, candidate):
    """Return substantive contract issues and source identities for split checks."""
    if role == "cutter":
        clips = validate_cutter(prompt, candidate)
        return [], [row["sha256"] for row in clips.values()]
    validators = {"director": _director, "animator": _animator, "voice_actor": _voice,
                  "composer": _composer, "reviewer": _reviewer}
    if not isinstance(role, str) or role not in validators:
        raise ValueError("Unsupported specialist training contract")
    issues = validators[role](prompt, candidate)
    hashes = [prompt["artifact_sha256"]] if role == "reviewer" else []
    # json parsing only; no data is sent to any model. Both the voice and
    # composer outputs are supervision for decision models; their acoustic
    # model training would require a separate licensed audio dataset.
    return issues, hashes

"""Local human-reviewed creative examples and safe Cutter decision supervision.

Nothing in a corpus can execute, render, upload, or authorize a model call.
Validated specialist decisions can export for future model training.
Feedback-only records never become fake training rows.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import editorial_timeline as ed, youtube_workflow as yt
from .media_profiles import get_profile

MAX_CORPUS = 8 * 1024 * 1024
MAX_RECORDS = 1000
MAX_PACKET = 65536
ID = re.compile(r"[a-zA-Z0-9_-]{1,64}\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
SPLITS = ("train", "validation", "test")
RIGHTS = {"owned", "licensed-for-training", "review-only"}
RUBRICS = {
    "full_video": {"voice": 25, "story": 20, "visuals": 20, "footage": 15, "pacing": 10, "mix": 10},
    "director": {"accuracy": 25, "hook": 25, "structure": 25, "clarity": 25},
    "cutter": {"relevance": 25, "pacing": 25, "continuity": 20, "beat_sync": 15, "readability": 15},
    "animator": {"readability": 25, "composition": 25, "motion": 25, "sync": 15, "technical": 10},
    "voice_actor": {"naturalness": 35, "pronunciation": 25, "emotion": 20, "pacing": 10, "clarity": 10},
    "composer": {"fit": 30, "originality": 25, "timing": 20, "clarity": 15, "mix": 10},
    "reviewer": {"accuracy": 30, "artifact_fidelity": 25, "actionable_feedback": 25, "prioritization": 20},
}
CRITICAL = {"rights_reviewed", "factual_reviewed", "output_verified", "no_critical_defect"}
STRONG_DIMENSIONS = {"full_video": ("voice", "visuals"), "voice_actor": ("naturalness", "pronunciation"),
                     "animator": ("composition", "motion"), "cutter": ("relevance", "pacing"),
                     "director": ("accuracy", "clarity"), "composer": ("fit", "originality"),
                     "reviewer": ("accuracy", "artifact_fidelity")}


def _fields(obj, fields, label):
    if not isinstance(obj, dict) or set(obj) != set(fields.split()):
        raise ValueError(f"Unexpected {label} fields")


def _text(value, size, label):
    if (not isinstance(value, str) or not value.strip() or len(value) > size
            or any(ord(c) < 32 and c not in "\t\r\n" for c in value)):
        raise ValueError(f"Invalid {label}")
    return value


def _id(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise ValueError("Use a bounded non-path identifier")
    return value


def _sha(value):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError("Provide an exact SHA-256")
    return value


def _int(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"Invalid {label}")
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _inert(value, depth=0):
    # Prevent deeply nested or enormous arbitrary JSON from making review/export
    # unbounded. Text is never treated as instructions, paths or executable code.
    if depth > 12:
        raise ValueError("Example nesting exceeds the corpus budget")
    if isinstance(value, dict):
        if len(value) > 128 or any(not isinstance(k, str) or len(k) > 128 for k in value):
            raise ValueError("Example object exceeds the corpus budget")
        for x in value.values():
            _inert(x, depth + 1)
    elif isinstance(value, list):
        if len(value) > 512:
            raise ValueError("Example list exceeds the corpus budget")
        for x in value:
            _inert(x, depth + 1)
    elif isinstance(value, str):
        if len(value) > 12000 or "\0" in value:
            raise ValueError("Example text exceeds the corpus budget")
    elif value is not None and type(value) not in (bool, int, float):
        raise ValueError("Example must be inert JSON")
    if depth == 0 and len(canonical(value)) > MAX_PACKET:
        raise ValueError("Example exceeds the corpus byte budget")


def validate_cutter_input(prompt):
    """Validate the reviewed inventory and timing before any model call."""
    _fields(prompt, "brief format target_frames clips speech_beats beat_frames", "Cutter input")
    _text(prompt["brief"], 2500, "brief")
    _, _, fps = get_profile(prompt["format"])
    total = _int(prompt["target_frames"], fps, 60 * fps, "target duration")
    if not isinstance(prompt["clips"], list) or not 1 <= len(prompt["clips"]) <= 24:
        raise ValueError("Supply one to 24 source clip descriptions")
    clips = {}
    for clip in prompt["clips"]:
        _fields(clip, "id sha256 frames description transcript", "clip")
        ident = _id(clip["id"])
        if ident in clips:
            raise ValueError("Duplicate clip identifier")
        _sha(clip["sha256"])
        frames = _int(clip["frames"], 1, 3600 * fps, "source clip duration")
        _text(clip["description"], 1200, "scene description")
        _segments(clip["transcript"], frames, 100)
        clips[ident] = clip
    _segments(prompt["speech_beats"], total, 30)
    markers = prompt["beat_frames"]
    if not isinstance(markers, list) or len(markers) > 240:
        raise ValueError("Use bounded ordered beat markers")
    previous = -1
    for frame in markers:
        previous = _int(frame, previous + 1, total - 1, "beat marker")
    return fps, total, clips


def validate_cutter(prompt, candidate):
    """A bounded multimodal decision format, not generated FFmpeg or scripts."""
    fps, total, clips = validate_cutter_input(prompt)
    _fields(candidate, "shots", "Cutter decision")
    shots = candidate["shots"]
    if not isinstance(shots, list) or not 2 <= len(shots) <= ed.MAX_SHOTS:
        raise ValueError("Choose two to twelve shot ranges")
    actual, last = 0, 0
    for i, shot in enumerate(shots):
        fields = "source_id start_frame frames transition_frames transition_style framing grade purpose"
        if isinstance(shot, dict) and shot.get("framing") == "guided-crop":
            fields += " crop_keyframes"
        _fields(shot, fields, "shot")
        ident = _id(shot["source_id"])
        if ident not in clips:
            raise ValueError("Unknown source clip")
        n = _int(shot["frames"], fps // 2, 15 * fps, "shot duration")
        start = _int(shot["start_frame"], 0, clips[ident]["frames"] - 1, "shot in-point")
        if start + n > clips[ident]["frames"]:
            raise ValueError("Shot range exceeds its reviewed source")
        overlap = _int(shot["transition_frames"], 0, fps // 2, "transition")
        if overlap > n // 3 or (i == 0 and overlap) or (i and overlap > last // 3):
            raise ValueError("Transition must fit both neighboring shots")
        style = shot["transition_style"]
        if not isinstance(style, str) or (style not in ed.TRANSITIONS if overlap else style != "cut"):
            raise ValueError("Unsupported transition style")
        if not isinstance(shot["grade"], str) or shot["grade"] not in ed.GRADES:
            raise ValueError("Unsupported treatment")
        ed.validate_crop_keyframes(shot["framing"], shot.get("crop_keyframes"), n)
        _text(shot["purpose"], 160, "shot purpose")
        actual += n - overlap
        last = n
    if actual != total:
        raise ValueError("Cutter decision duration does not match the requested timeline")
    return clips


def _segments(rows, frames, limit):
    if not isinstance(rows, list) or len(rows) > limit:
        raise ValueError("Too many transcript or speech segments")
    previous = 0
    for row in rows:
        _fields(row, "start_frame end_frame text", "timed segment")
        start = _int(row["start_frame"], previous, frames - 1, "segment start")
        previous = _int(row["end_frame"], start + 1, frames, "segment end")
        _text(row["text"], 1200, "segment text")


def candidate_sha(record):
    """Review binds exact content, split, rights declaration and output identity."""
    return digest({k: v for k, v in record.items() if k != "review"})


def _review(record):
    review = record["review"]
    _fields(review, "candidate_sha256 decision reviewer scores critical_checks feedback", "human review")
    if _sha(review["candidate_sha256"]) != candidate_sha(record):
        raise ValueError("Review does not match exact candidate and artifact")
    if review["decision"] not in ("approved", "rejected", "pending"):
        raise ValueError("Unsupported review decision")
    _text(review["reviewer"], 80, "reviewer label")
    _text(review["feedback"], 2500, "review feedback")
    scores, checks = review["scores"], review["critical_checks"]
    score = None
    if scores is not None:
        weights = RUBRICS[record["specialist"]]
        if not isinstance(scores, dict) or set(scores) != set(weights):
            raise ValueError("Provide rubric dimensions for this specialist")
        score = sum(_int(scores[k], 0, 5, "review score") * w for k, w in weights.items()) / 5
    if checks is not None and (not isinstance(checks, dict) or set(checks) != CRITICAL
                               or any(type(x) is not bool for x in checks.values())):
        raise ValueError("Provide exact critical check decisions")
    good = (score is not None and score >= 85 and min(scores.values()) >= 3
            and all(scores[k] >= 4 for k in STRONG_DIMENSIONS[record["specialist"]])
            and checks is not None and all(checks.values()))
    # Human acceptance is a statement, not a score guessed from technical QA.
    if review["decision"] == "approved" and (not good or record["candidate"] is None):
        raise ValueError("Approved training examples need human rubric scores >=85, every dimension >=3, key dimensions >=4, and passed critical checks")
    return score, good


def read_corpus(path: Path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_CORPUS + 1)
    if len(raw) > MAX_CORPUS:
        raise ValueError("Corpus exceeds byte budget")
    return json.loads(raw, object_pairs_hook=yt._unique_pairs), hashlib.sha256(raw).hexdigest()


def analyze(corpus):
    from .creative_specialists import ROLES, validate

    _fields(corpus, "schema records", "corpus")
    if type(corpus["schema"]) is not int or corpus["schema"] != 1:
        raise ValueError("Unsupported corpus schema")
    records = corpus["records"]
    if not isinstance(records, list) or not 1 <= len(records) <= MAX_RECORDS:
        raise ValueError("Provide one to 1000 reviewed examples")
    splits, ids, input_splits, asset_splits, examples = {}, set(), {}, {}, set()
    groups = {s: {"sft": [], "preference": []} for s in SPLITS}
    eligible, rejected, scores, feedback_only, projects = {}, [], [], 0, {s: set() for s in SPLITS}
    role_projects = {role: {s: set() for s in SPLITS} for role in ROLES}
    def bind(mapping, key, split):
        if key in mapping and mapping[key] != split:
            raise ValueError("Detected project, input or media leakage between splits")
        mapping[key] = split
    for rec in records:
        _fields(rec, "id project_id split specialist training_rights rights_note input candidate artifact_sha256 review", "record")
        ident, project = _id(rec["id"]), _id(rec["project_id"])
        if ident.casefold() in ids:
            raise ValueError("Duplicate record identifier")
        ids.add(ident.casefold())
        split, role = rec["split"], rec["specialist"]
        if not isinstance(split, str) or split not in SPLITS or not isinstance(role, str) or role not in RUBRICS:
            raise ValueError("Unsupported split or specialist")
        if not isinstance(rec["training_rights"], str) or rec["training_rights"] not in RIGHTS:
            raise ValueError("Declare explicit training-data rights or review-only")
        _text(rec["rights_note"], 1200, "rights note")
        _sha(rec["artifact_sha256"])
        bind(splits, project.casefold(), split)
        bind(asset_splits, rec["artifact_sha256"], split)
        _inert(rec["input"])
        _inert(rec["candidate"])
        if rec["input"] is not None:
            bind(input_splits, digest({"role": role, "input": rec["input"]}), split)
        key = digest({"project": project.casefold(), "role": role, "input": rec["input"], "candidate": rec["candidate"],
                      "feedback_artifact": rec["artifact_sha256"] if role != "cutter" or rec["candidate"] is None else None})
        if key in examples:
            raise ValueError("Duplicate candidate for the same project and input")
        examples.add(key)
        score, good = _review(rec)
        decision = rec["review"]["decision"]
        scores.append({"id": ident, "specialist": role, "decision": decision, "score": score})
        # A rejection may record only feedback about a rendered artifact. It is
        # never turned into invented labels, synthetic preference data or SFT.
        if role not in ROLES or rec["input"] is None or rec["candidate"] is None:
            feedback_only += 1
            continue
        issues, hashes = validate(role, rec["input"], rec["candidate"])
        for source_sha in hashes:
            bind(asset_splits, source_sha, split)
        scores[-1]["contract_issues"] = issues
        if issues and decision == "approved":
            raise ValueError("Approved specialist candidate has substantive contract issues: " + ", ".join(issues))
        if rec["training_rights"] == "review-only":
            feedback_only += 1
            continue
        group = (split, project.casefold(), role, digest(rec["input"]))
        if decision == "approved" and good:
            row = {"id": ident, "project_id": project, "specialist": role, "input": rec["input"],
                   "output": rec["candidate"], "artifact_sha256": rec["artifact_sha256"],
                   "training_rights": rec["training_rights"], "rights_note": rec["rights_note"]}
            groups[split]["sft"].append(row)
            projects[split].add(project.casefold())
            role_projects[role][split].add(project.casefold())
            eligible.setdefault(group, []).append((score, row))
        elif decision == "rejected":
            rejected.append((group, rec))
        else:
            feedback_only += 1
    for (split, _, role, _), rec in rejected:
        group = (split, rec["project_id"].casefold(), role, digest(rec["input"]))
        chosen = sorted(eligible.get(group, []), key=lambda x: (-x[0], x[1]["id"]))
        if chosen:
            winner = chosen[0][1]
            groups[split]["preference"].append({"input": rec["input"], "chosen": winner["output"],
                                              "rejected": rec["candidate"], "chosen_id": winner["id"],
                                              "rejected_id": rec["id"], "project_id": rec["project_id"], "specialist": role,
                                              "chosen_artifact_sha256": winner["artifact_sha256"],
                                              "rejected_artifact_sha256": rec["artifact_sha256"],
                                              "rejected_feedback": rec["review"]["feedback"],
                                              "rejected_training_rights": rec["training_rights"],
                                              "rejected_rights_note": rec["rights_note"]})
    counts = {s: {kind: len(rows) for kind, rows in group.items()} | {"approved_projects": len(projects[s])}
              for s, group in groups.items()}
    by_role = {role: {split: {kind: sum(row["specialist"] == role for row in rows)
                                      for kind, rows in groups[split].items()} |
                                 {"approved_projects": len(role_projects[role][split])}
                      for split in SPLITS} for role in ROLES}
    role_ready = {role: all(by_role[role][s]["sft"] >= minimum and by_role[role][s]["approved_projects"] >= 2
                           for s, minimum in zip(SPLITS, (80, 10, 10))) for role in ROLES}
    report = {"schema": 1, "records": len(records), "splits": counts, "review_results": scores,
              "feedback_only": feedback_only,
              "rejected_cutter_candidates": sum(rec["specialist"] == "cutter" for _, rec in rejected),
              "rejected_specialist_candidates": len(rejected), "by_specialist": by_role,
              "pilot_dataset_ready": role_ready["cutter"], "pilot_dataset_ready_by_specialist": role_ready,
              "all_specialists_pilot_ready": all(role_ready.values()),
              "pilot_thresholds": {"train": 80, "validation": 10, "test": 10, "approved_projects_per_split": 2},
              "trained": False, "model_evaluated": False, "rights_verified": False, "uploads": False,
              "note": "Reviewed typed decisions export by specialist. Cutter pilot flag is retained for compatibility; thresholds are not model quality guarantees."}
    return report, groups


def inspect(corpus_path):
    corpus, raw_sha = read_corpus(corpus_path)
    report, _ = analyze(corpus)
    return {**report, "corpus_sha256": raw_sha}


def export(corpus_path, output, expected_sha):
    corpus, raw_sha = read_corpus(corpus_path)
    if _sha(expected_sha) != raw_sha:
        raise ValueError("Corpus changed after review")
    report, groups = analyze(corpus)
    output = Path(output).absolute()
    output.mkdir(exist_ok=False)
    try:
        for split, group in groups.items():
            for kind, rows in group.items():
                (output / f"{split}-{kind}.jsonl").write_bytes(b"".join(canonical(row) + b"\n" for row in rows))
        for role in report["by_specialist"]:
            d = output / role
            d.mkdir()
            for split, group in groups.items():
                for kind, rows in group.items():
                    (d / f"{split}-{kind}.jsonl").write_bytes(b"".join(canonical(row) + b"\n" for row in rows if row["specialist"] == role))
        report = {**report, "corpus_sha256": raw_sha}
        (output / "review.json").write_bytes(canonical(report) + b"\n")
    except BaseException:
        shutil.rmtree(output)
        raise
    return report



def cutter_manifest(prompt, candidate, mapping):
    """Pure translation: model clip IDs become operator-declared local assets."""
    clips = validate_cutter(prompt, candidate)
    _fields(mapping, "assets narration", "local asset map")
    used = {s["source_id"] for s in candidate["shots"]}
    if not isinstance(mapping["assets"], dict) or set(mapping["assets"]) != used:
        raise ValueError("Map exactly the selected clip identifiers")
    shots = [{**{k: v for k, v in shot.items() if k != "source_id"},
              "asset": mapping["assets"][shot["source_id"]]} for shot in candidate["shots"]]
    return {"version": 1, "format": prompt["format"], "shots": shots, "narration": mapping["narration"]}, clips, used


def compile_cutter(corpus_path, record_id, mapping_path, output, expected_sha):
    """Translate inert, reviewed-source cut decisions into a local timeline.

    This is not a render approval. Only the operator supplies filenames, exact
    hashes and asset declarations; a model never chooses paths or commands.
    """
    corpus, raw_sha = read_corpus(corpus_path)
    if _sha(expected_sha) != raw_sha:
        raise ValueError("Corpus changed after review")
    analyze(corpus)
    ident = _id(record_id)
    record = next((r for r in corpus["records"] if r["id"] == ident), None)
    if record is None or record["specialist"] != "cutter" or record["candidate"] is None:
        raise ValueError("Select an existing Cutter decision")
    prompt, candidate = record["input"], record["candidate"]
    with Path(mapping_path).open("rb") as f:
        raw = f.read(MAX_PACKET + 1)
    if len(raw) > MAX_PACKET:
        raise ValueError("Asset map exceeds byte budget")
    mapping = json.loads(raw, object_pairs_hook=yt._unique_pairs)
    timeline, clips, used = cutter_manifest(prompt, candidate, mapping)
    output = Path(output).absolute()
    root = output.parent.resolve(strict=True)
    if output.exists() or output.is_symlink() or output.suffix.lower() != ".json":
        raise ValueError("Choose a fresh local .json timeline destination")
    budget = yt.MAX_BYTES
    for ident in sorted(used):
        item = ed._asset(mapping["assets"][ident], root, yt.VIDEO_SUFFIXES)
        size = item["path"].stat().st_size
        budget -= size
        if not 0 < size or budget < 0 or item["sha256"] != clips[ident]["sha256"]:
            raise ValueError("Mapped asset differs from the reviewed source or exceeds byte budget")
        if yt.sha256(item["path"]) != item["sha256"]:
            raise ValueError("Mapped asset bytes changed")
    narration = mapping["narration"]
    if narration is not None:
        _fields(narration, "asset direction language", "local narration map")
        voice = ed._asset(narration["asset"], root, yt.AUDIO_SUFFIXES)
        size = voice["path"].stat().st_size
        if not 0 < size <= min(yt.MAX_AUDIO_BYTES, budget) or yt.sha256(voice["path"]) != voice["sha256"]:
            raise ValueError("Narration changed or exceeds byte budget")
    with NamedTemporaryFile(dir=root, prefix=".cutter-", suffix=".json", delete=False) as f:
        stage = Path(f.name)
        f.write(canonical(timeline))
    try:
        checked = ed.read_timeline(stage)
        if checked["frames"] != prompt["target_frames"]:
            raise RuntimeError("Compiled timeline duration mismatch")
        os.link(stage, output)
    finally:
        stage.unlink(missing_ok=True)
    return {"timeline_sha256": yt.sha256(output), "record_id": record_id, "frames": checked["frames"],
            "fps": checked["fps"], "shot_count": len(timeline["shots"]), "rendered": False, "approved_to_render": False,
            "uploaded": False, "trained": False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("corpus", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--corpus-sha256")
    p.add_argument("--confirm", choices=["EXPORT", "COMPILE"])
    p.add_argument("--compile-record")
    p.add_argument("--asset-map", type=Path)
    args = p.parse_args(argv)
    try:
        if args.compile_record or args.asset_map or args.confirm == "COMPILE":
            if not (args.compile_record and args.asset_map and args.output and args.corpus_sha256 and args.confirm == "COMPILE"):
                raise ValueError("Compile needs a record, asset map, output, reviewed corpus digest and COMPILE")
            result = compile_cutter(args.corpus, args.compile_record, args.asset_map, args.output, args.corpus_sha256)
        elif args.output is None:
            result = inspect(args.corpus)
        elif args.confirm == "EXPORT" and args.corpus_sha256:
            result = export(args.corpus, args.output, args.corpus_sha256)
        else:
            raise ValueError("Review first; bind corpus SHA-256 and confirm EXPORT")
    except (ValueError, OSError, TypeError, RecursionError, KeyError) as exc:
        p.exit(2, f"Training-data review stopped: {exc}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

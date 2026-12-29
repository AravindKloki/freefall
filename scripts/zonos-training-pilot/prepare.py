"""Prepare review-only candidates from two pinned SLR65 Tamil parquet shards.

No network or model download, consent claims, training, or automatic approval.
Run from a clean checkout with pyarrow and numpy installed; PYTHONPATH=src.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import tempfile
import unicodedata
import wave
from collections import Counter, defaultdict
from pathlib import Path

from freefall.speech_training import preflight

SOURCE = "https://huggingface.co/datasets/ylacombe/google-tamil/tree/ebc2d745a2a2331b2c1458cce00dd0482eb82bbf"
SHARDS = {
    "female": ("female/train-00000-of-00003-250f70c5a3b5ca05.parquet",
               "4e5ab82511a20a12eee65486ab322e3b4807263ce5d342fe83499a9b6a098446"),
    "male": ("male/train-00000-of-00003-13dffea321b8d904.parquet",
             "b88a870bf6b7801ebe4a7038f19d472702b4866117214e001167d1772a3018ed"),
}
LICENSE = "CC-BY-SA-4.0: https://www.openslr.org/65/"
LIMITS = {"train": 72, "validation": 12, "test": 12}  # per source group
DIMENSIONS = ("dryness", "naturalness", "pronunciation", "transcript_accuracy", "expressive_fit")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_digest(p: Path) -> str:
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def transcript_key(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFC", text).casefold()
                   if unicodedata.category(c)[0] in "LMN")


def assign_speakers(speakers: set[int]) -> dict[int, str]:
    """Disjoint deterministic speaker partitions; every partition has a group."""
    ordered = sorted(speakers, key=lambda s: digest(f"slr65-speaker-v1:{s}".encode()))
    if len(ordered) < 5:
        raise ValueError("Need at least five source speakers per group")
    holdout = max(1, len(ordered) // 5)
    return {s: "test" if i < holdout else "validation" if i < 2 * holdout else "train"
            for i, s in enumerate(ordered)}


def technical_check(raw: bytes) -> dict:
    """Fast deterministic prefilter, not a substitute for human listening."""
    import numpy as np

    if not 0 < len(raw) <= 3 * 1024 * 1024:
        raise ValueError("size")
    with wave.open(io.BytesIO(raw), "rb") as w:
        sr, n = w.getframerate(), w.getnframes()
        if (w.getnchannels(), w.getsampwidth(), w.getcomptype()) != (1, 2, "NONE"):
            raise ValueError("format")
        if sr not in (24000, 48000) or not 2 * sr <= n <= 12 * sr:
            raise ValueError("duration")
        pcm = w.readframes(n)
        if len(pcm) != 2 * n:
            raise ValueError("truncated")
    y = np.frombuffer(pcm, dtype="<i2").astype(np.float64)
    peak = float(np.max(np.abs(y)))
    rms = float(np.sqrt(np.mean(y ** 2)))
    if not peak or not rms:
        raise ValueError("silence")
    if peak >= 32760 or 20 * math.log10(peak / 32768) > -0.1:
        raise ValueError("peak")
    rms_db = 20 * math.log10(rms / 32768)
    if not -42 <= rms_db <= -8:
        raise ValueError("rms")
    return {"duration": n / sr, "rate": sr, "peak_dbfs": 20 * math.log10(peak / 32768),
            "rms_dbfs": rms_db}


def collect(paths: dict[str, Path], out: Path):
    import pyarrow.parquet as pq

    if out.exists():
        raise FileExistsError("Refuse existing output")
    for group, path in paths.items():
        if path.is_symlink() or not path.is_file() or file_digest(path) != SHARDS[group][1]:
            raise ValueError(f"Pinned source hash mismatch: {group}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".slr65-", dir=out.parent) as work:
        root = Path(work) / "review"
        root.mkdir()
        (root / "clips").mkdir()
        chosen, audio_map, rejected, counts = [], {}, Counter(), Counter()
        text_keys, audio_hashes = set(), set()
        # Iteration is deterministic over the exact shard bytes, and speaker
        # groups are isolated. Limit per source group; no raw filename trust.
        for group, path in paths.items():
            q = pq.ParquetFile(path)
            speakers = set(s for batch in q.iter_batches(columns=["speaker_id"])
                           for s in batch.column(0).to_pylist() if type(s) is int)
            split = assign_speakers(speakers)
            seen_speakers = Counter()
            for batch in q.iter_batches(batch_size=8, columns=["audio", "text", "speaker_id"]):
                for row in batch.to_pylist():
                    counts["source_rows"] += 1
                    speaker = row["speaker_id"]
                    if speaker not in split or not isinstance(row["text"], str) or not isinstance(row["audio"], dict) or not isinstance(row["audio"].get("bytes"), bytes):
                        rejected["missing_metadata"] += 1
                        continue
                    partition = split[speaker]
                    count_key = (group, partition)
                    if counts[count_key] >= LIMITS[partition] or seen_speakers[speaker] >= 12:
                        rejected["quota"] += 1
                        continue
                    text = unicodedata.normalize("NFC", row["text"]).strip()
                    key = transcript_key(text)
                    if not 1 <= len(text) <= 600 or not key or key in text_keys:
                        rejected["duplicate_or_invalid_text"] += 1
                        continue
                    raw = row["audio"]["bytes"]
                    sha = digest(raw)
                    if sha in audio_hashes:
                        rejected["duplicate_audio"] += 1
                        continue
                    try:
                        m = technical_check(raw)
                    except (ValueError, wave.Error, EOFError) as exc:
                        rejected[str(exc)] += 1
                        continue
                    ident = f"slr65-{group}-{sha[:20]}"
                    p = root / "clips" / f"{ident}.wav"
                    p.write_bytes(raw)
                    audio_map[sha] = p
                    item = {
                        "id": ident, "sha256": sha, "speaker": f"slr65-{speaker}",
                        "session": f"slr65-{speaker}", "split": partition,
                        "language": "ta", "style": "neutral", "text": text,
                        "rights": "review-only", "consent_evidence": LICENSE,
                        "review": {
                            "reviewer": "pending-review", "audio_sha256": sha,
                            "accepted": False, "speaker_consent_verified": False,
                            "training_rights_verified": False,
                            "scores": {d: 1 for d in DIMENSIONS},
                            "note": "Placeholder scores, not human ratings. Review required before training.",
                        },
                    }
                    chosen.append((item, m))
                    text_keys.add(key)
                    audio_hashes.add(sha)
                    counts[count_key] += 1
                    seen_speakers[speaker] += 1
        # Ensure no speaker overlaps *even across source groups*. The generic
        # preflight independently validates hashes, WAVs and review-only state.
        partitions = defaultdict(set)
        for item, _ in chosen:
            partitions[item["split"]].add(item["speaker"])
        if any(partitions[a] & partitions[b] for a, b in
               (("train", "validation"), ("train", "test"), ("validation", "test"))):
            raise ValueError("Speaker split leakage")
        records = [r for r, _ in chosen]
        result = preflight(records, audio_map)
        if any(r["eligible"] for r in result["records"]) or result["ready_for_pilot"]:
            raise RuntimeError("Unexpected eligibility")
        if any(counts[g, s] < LIMITS[s] for g in paths for s in LIMITS):
            raise ValueError(f"Insufficient reviewed candidate coverage: {counts}")
        report = {
            "source": SOURCE, "license": LICENSE, "source_sha256": {g: SHARDS[g][1] for g in paths},
            "source_rows": counts["source_rows"], "rejected": dict(rejected),
            "splits": {s: {"candidates": sum(r["split"] == s for r in records),
                           "speakers": len(partitions[s]),
                           "seconds": round(sum(m["duration"] for r, m in chosen if r["split"] == s), 3)}
                       for s in LIMITS},
            "approved": 0, "training_performed": False, "ready_for_pilot": False,
            "limitations": "Neutral read speech only. No listening, transcript, emotion or dryness confirmation.",
        }
        (root / "review-candidates.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "candidate-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        root.rename(out)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for group in SHARDS:
        parser.add_argument("--" + group, type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(collect({g: getattr(args, g).absolute() for g in SHARDS},
                             args.output.absolute()), indent=2))


if __name__ == "__main__":
    main()

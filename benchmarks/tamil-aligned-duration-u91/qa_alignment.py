"""U91 research corpus selection. No raw audio/text/identity is published."""

import argparse
import collections
import hashlib
import io
import json
import unicodedata
import wave
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq

p = argparse.ArgumentParser()
p.add_argument("--data", type=Path, required=True)
p.add_argument("--config", type=Path, required=True)
p.add_argument("--output", type=Path, required=True)
args = p.parse_args()
root = args.data.resolve()
out = args.output.resolve()
out.mkdir(exist_ok=False)
manifest = json.loads((root / "hf-mirror.json").read_text())
assert (
    manifest["sha"] == "ebc2d745a2a2331b2c1458cce00dd0482eb82bbf" and manifest["cardData"]["license"] == "cc-by-sa-4.0"
)
files = []
for entry in manifest["siblings"]:
    if not entry["rfilename"].startswith("female/train-"):
        continue
    path = root / Path(entry["rfilename"]).name
    assert path.stat().st_size == entry["size"]
    with path.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == entry["lfs"]["sha256"]
    files.append((path, entry["lfs"]["sha256"]))
files.sort()
assert len(files) == 3
official = {}
for line in (root / "line_index_female.tsv").read_text(encoding="utf-8").splitlines():
    if "\t" in line:
        k, v = line.split("\t", 1)
        official[k] = v
cfg = json.loads(args.config.read_text())
vocab = set(cfg["characters"]["characters"]) | set(cfg["characters"]["punctuations"])


def norm(t):
    return " ".join(unicodedata.normalize("NFC", t).split())


# Preregistered deterministic cohort; no previous per-speaker score or identity used.
speaker_ids = set()
for path, _ in files:
    speaker_ids.update(
        int(s) for s in pq.read_table(path, columns=["speaker_id"])["speaker_id"].to_pylist() if isinstance(s, int)
    )
assert len(speaker_ids) == 25
ordered = sorted(speaker_ids, key=lambda s: hashlib.sha256(("u91-20261230-split-v1:" + str(s)).encode()).hexdigest())
splits = {"test": ordered[:5], "validation": ordered[5:10], "train": ordered[10:]}
split_for = {s: k for k, v in splits.items() for s in v}
# We inspect all metadata, select test only from previously unused third shard.
# Training and validation only first two, with disjoint groups. Prior U90 aggregate
# results are known and some speakers were seen there; new test utterances were not.
rows_by_speaker = collections.defaultdict(list)
reasons = collections.Counter()
seen = set()
# prioritize test transcript to remove duplicates from train/validation
for idx in (2, 0, 1):
    path, sha = files[idx]
    for batch in pq.ParquetFile(path).iter_batches(batch_size=25):
        for r in batch.to_pylist():
            sid = r.get("speaker_id")
            split = split_for.get(sid)
            if not split or (idx == 2) != (split == "test"):
                continue
            if not isinstance(r.get("text"), str) or not isinstance(r.get("audio"), dict):
                reasons["missing"] += 1
                continue
            a = r["audio"]
            if not isinstance(a.get("path"), str) or not isinstance(a.get("bytes"), bytes):
                reasons["missing"] += 1
                continue
            text = norm(r["text"])
            name = Path(a["path"]).stem
            if name not in official or norm(official[name]) != text or int(name.split("_")[1]) != sid:
                reasons["source_mismatch"] += 1
                continue
            if (
                not 12 <= len(text) <= 130
                or not any("\u0b80" <= c <= "\u0bff" for c in text)
                or any(c not in vocab or c in ";:-()<>\u200b\u200c" or (c.isascii() and c.isalpha()) for c in text)
            ):
                reasons["vocabulary"] += 1
                continue
            b = a["bytes"]
            try:
                with wave.open(io.BytesIO(b), "rb") as w:
                    sr = w.getframerate()
                    n = w.getnframes()
                    if (w.getnchannels(), w.getsampwidth(), sr) != (1, 2, 48000) or not sr * 1.5 <= n <= sr * 14:
                        reasons["format_length"] += 1
                        continue
                    pcm = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.int32)
            except (wave.Error, EOFError):
                reasons["wav_parse"] += 1
                continue
            if np.any(np.abs(pcm) >= 32760):
                reasons["clipped"] += 1
                continue
            x = pcm.astype(np.float32) / 32768
            frame = 960
            energy = np.sqrt(np.mean(x[: len(x) // frame * frame].reshape(-1, frame) ** 2, axis=1))
            active = np.where(energy >= max(10 ** (-45 / 20), float(energy.max()) * 0.04))[0]
            if not len(active):
                reasons["silent"] += 1
                continue
            start = max(0, int(active[0]) * frame - 4800)
            end = min(len(x), (int(active[-1]) + 1) * frame + 4800)
            duration = (end - start) / sr
            rms = 20 * np.log10(max(float(np.sqrt(np.mean(x[start:end] ** 2))), 1e-12))
            if not 1.5 <= duration <= 12 or not -40 <= rms <= -8:
                reasons["duration_rms"] += 1
                continue
            if text in seen:
                reasons["duplicate"] += 1
                continue
            seen.add(text)
            priority = hashlib.sha256(("u91-pick:" + name).encode()).hexdigest()
            rows_by_speaker[sid].append(
                (
                    priority,
                    dict(
                        id=name,
                        speaker_id=sid,
                        split=split,
                        shard=idx,
                        text=text,
                        audio_sha256=hashlib.sha256(b).hexdigest(),
                        trim_start=start,
                        trim_end=end,
                        duration_s=duration,
                        rms_dbfs=round(rms, 3),
                    ),
                    b,
                )
            )
            if len(rows_by_speaker[sid]) > 12:
                rows_by_speaker[sid].sort(key=lambda row: row[0])
                rows_by_speaker[sid].pop()
# Fixed maximum per speaker; use all available if fewer. No training set expansion
# conditioned on test results.
quota = {"train": 10, "validation": 8, "test": 8}
rows = []
clips = out / "clips"
clips.mkdir()
for split, sids in splits.items():
    for sid in sids:
        for _, row, b in sorted(rows_by_speaker[sid], key=lambda r: r[0])[: quota[split]]:
            (clips / (row["id"] + ".wav")).write_bytes(b)
            rows.append(row)
assert len({r["text"] for r in rows}) == len(rows)
counts = {k: sum(r["split"] == k for r in rows) for k in splits}
group_counts = {k: len({r["speaker_id"] for r in rows if r["split"] == k}) for k in splits}
assert counts["train"] >= 100 and counts["validation"] >= 25 and counts["test"] >= 25
report = dict(
    schema="u91-alignment-qa.v1",
    source="OpenSLR SLR65 CC BY-SA 4.0",
    mirror_revision=manifest["sha"],
    parquet_sha256=[h for _, h in files],
    original_tsv_sha256=hashlib.sha256((root / "line_index_female.tsv").read_bytes()).hexdigest(),
    speaker_count=25,
    split_seed="u91-20261230-split-v1",
    counts=counts,
    group_counts=group_counts,
    split_speakers=splits,
    source_publisher_consent_and_qc=True,
    new_human_listening_review=False,
    all_selected_exact_official_tsv=True,
    third_shard_untouched_by_previous_pilots=True,
    rejection_reasons=dict(reasons),
    rows=rows,
)
(out / "qa-private.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps({k: v for k, v in report.items() if k not in ["split_speakers", "rows"]}, indent=2))

"""Research-only metadata and objective PCM QA. Publisher human QC, no new listening review."""

from pathlib import Path
import hashlib
import json
import unicodedata
import collections
import io
import wave
import numpy as np
import pyarrow.parquet as pq

root = Path(__file__).resolve().parent
parquet = root / "train-00000-of-00003-250f70c5a3b5ca05.parquet"
j = json.loads((root / "hf-mirror.json").read_text())
entry = next(x for x in j["siblings"] if x["rfilename"].endswith(parquet.name))
with parquet.open("rb") as f:
    assert hashlib.file_digest(f, "sha256").hexdigest() == entry["lfs"]["sha256"]
official = dict(
    x.split("\t", 1) for x in (root / "line_index_female.tsv").read_text(encoding="utf-8").splitlines() if "\t" in x
)


def norm(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


# Exact vocabulary of independently verified Rasa source config.
cfg = json.loads((root.parent / "rasa-u89/tamil/config.json").read_text())
vocab = set(cfg["characters"]["characters"]) | set(cfg["characters"]["punctuations"])
out = root / "selected"
out.mkdir(exist_ok=True)
groups = collections.defaultdict(list)
reasons = collections.Counter()
f = pq.ParquetFile(parquet)
seen = set()
for batch in f.iter_batches(batch_size=20):
    for r in batch.to_pylist():
        if (
            not isinstance(r.get("text"), str)
            or not isinstance(r.get("audio"), dict)
            or not isinstance(r["audio"].get("path"), str)
            or not isinstance(r["audio"].get("bytes"), bytes)
            or not isinstance(r.get("speaker_id"), int)
        ):
            reasons["missing metadata"] += 1
            continue
        text = norm(r["text"])
        a = r["audio"]
        name = Path(a["path"]).stem
        sid = r["speaker_id"]
        if name not in official or norm(official[name]) != text or int(name.split("_")[1]) != sid:
            reasons["official transcript/id mismatch"] += 1
            continue
        if (
            not 10 <= len(text) <= 130
            or not any("\u0b80" <= c <= "\u0bff" for c in text)
            or any(c not in vocab or (c.isascii() and c.isalpha()) or c in ";:-()<>\u200b\u200c" for c in text)
        ):
            reasons["vocabulary or punctuation unsupported"] += 1
            continue
        # Dataset release uses PCM16 mono. Ignore all other formats.
        b = a["bytes"]
        try:
            with wave.open(io.BytesIO(b), "rb") as w:
                sr = w.getframerate()
                n = w.getnframes()
                if (w.getnchannels(), w.getsampwidth(), sr) != (1, 2, 48000) or not sr * 1.5 <= n <= sr * 14:
                    reasons["format or length"] += 1
                    continue
                pcm = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.int32)
        except (wave.Error, EOFError):
            reasons["wav parse"] += 1
            continue
        if np.any(np.abs(pcm) >= 32760):
            reasons["clipped"] += 1
            continue
        x = pcm.astype(np.float32) / 32768
        frame = 960
        chunks = x[: len(x) // frame * frame].reshape(-1, frame)
        energy = np.sqrt(np.mean(chunks**2, axis=1))
        active = np.where(energy >= max(10 ** (-45 / 20), float(energy.max()) * 0.04))[0]
        if not len(active):
            reasons["silent"] += 1
            continue
        start = max(0, int(active[0]) * frame - 4800)
        end = min(len(x), (int(active[-1]) + 1) * frame + 4800)
        duration = (end - start) / sr
        rms = 20 * np.log10(max(float(np.sqrt(np.mean(x[start:end] ** 2))), 1e-12))
        if not 1.5 <= duration <= 12 or not -40 <= rms <= -8:
            reasons["duration or rms"] += 1
            continue
        # Ensure unique text across ALL splits, even if multiple speakers share transcript.
        if text in seen:
            reasons["duplicate transcript"] += 1
            continue
        seen.add(text)
        # Keep objective data + deterministic hash priority; no speaker identity inference.
        priority = hashlib.sha256(("u90-20261230:" + name).encode()).hexdigest()
        groups[sid].append(
            (
                priority,
                dict(
                    id=name,
                    speaker_id=sid,
                    text=text,
                    audio_sha256=hashlib.sha256(b).hexdigest(),
                    duration_s=duration,
                    original_duration_s=len(x) / sr,
                    target_frames=duration * 22050 / 256,
                    rms_dbfs=round(rms, 3),
                    edge_trim_start_samples=start,
                    edge_trim_end_samples=end,
                    clipped_samples=0,
                ),
                b,
            )
        )
eligible = [s for s, v in groups.items() if len(v) >= 4]
eligible.sort(key=lambda s: hashlib.sha256(("u90-split:" + str(s)).encode()).hexdigest())
assert len(eligible) >= 20, len(eligible)
splits = {"test": eligible[:5], "validation": eligible[5:10], "train": eligible[10:]}
rows = []
for split, sids in splits.items():
    for sid in sids:
        for _, r, b in sorted(groups[sid], key=lambda z: z[0])[:4]:
            r["split"] = split
            # Retain only data necessary for research validation (private scratch).
            path = out / (r["id"] + ".wav")
            path.write_bytes(b)
            rows.append(r)
assert len({r["text"] for r in rows}) == len(rows)
manifest = dict(
    schema="freefall.slr65.research-duration-qa.v1",
    source="OpenSLR SLR65 Tamil volunteer TTS corpus",
    paper="https://aclanthology.org/2020.lrec-1.800.pdf",
    publisher_license="CC BY-SA 4.0",
    mirror="ylacombe/google-tamil",
    mirror_revision=j["sha"],
    parquet_sha256=entry["lfs"]["sha256"],
    publisher_signed_release_and_native_qc=True,
    new_human_listening_review=False,
    all_selected_transcripts_matched_original_index=True,
    eligible_speaker_count=len(eligible),
    speaker_split=splits,
    counts={k: sum(r["split"] == k for r in rows) for k in splits},
    rejection_reasons=dict(reasons),
    rows=rows,
)
(root / "qa-private.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
print(
    json.dumps({k: v for k, v in manifest.items() if k not in ["rows", "speaker_split"]}, indent=2, ensure_ascii=False)
)

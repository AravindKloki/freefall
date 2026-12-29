"""Predefined second-shard evaluation for the original five heldout volunteers."""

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
base = json.loads((root / "qa-private.json").read_text())
j = json.loads((root / "hf-mirror.json").read_text())
entry = next(x for x in j["siblings"] if x["rfilename"].startswith("female/train-00001"))
parquet = root / Path(entry["rfilename"]).name
with parquet.open("rb") as f:
    assert hashlib.file_digest(f, "sha256").hexdigest() == entry["lfs"]["sha256"]
official = dict(x.split("\t", 1) for x in (root / "line_index_female.tsv").read_text().splitlines() if "\t" in x)


def norm(t):
    return " ".join(unicodedata.normalize("NFC", t).split())


cfg = json.loads((root.parent / "rasa-u89/tamil/config.json").read_text())
vocab = set(cfg["characters"]["characters"]) | set(cfg["characters"]["punctuations"])
held = set(base["speaker_split"]["test"])
seen = {r["text"] for r in base["rows"]}
groups = collections.defaultdict(list)
for batch in pq.ParquetFile(parquet).iter_batches(batch_size=20):
    for r in batch.to_pylist():
        if r.get("speaker_id") not in held or not isinstance(r.get("text"), str) or not r.get("audio"):
            continue
        a = r["audio"]
        name = Path(a["path"]).stem
        sid = r["speaker_id"]
        text = norm(r["text"])
        if name not in official or norm(official[name]) != text or int(name.split("_")[1]) != sid or text in seen:
            continue
        if (
            not 10 <= len(text) <= 130
            or not any("\u0b80" <= c <= "\u0bff" for c in text)
            or any(c not in vocab or (c.isascii() and c.isalpha()) or c in ";:-()<>\u200b\u200c" for c in text)
        ):
            continue
        b = a["bytes"]
        try:
            with wave.open(io.BytesIO(b), "rb") as w:
                sr = w.getframerate()
                n = w.getnframes()
                if (w.getnchannels(), w.getsampwidth(), sr) != (1, 2, 48000) or not sr * 1.5 <= n <= sr * 14:
                    continue
                pcm = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.int32)
        except (wave.Error, EOFError):
            continue
        if np.any(np.abs(pcm) >= 32760):
            continue
        x = pcm.astype(np.float32) / 32768
        frame = 960
        energy = np.sqrt(np.mean(x[: len(x) // frame * frame].reshape(-1, frame) ** 2, axis=1))
        active = np.where(energy >= max(10 ** (-45 / 20), float(energy.max()) * 0.04))[0]
        if not len(active):
            continue
        start = max(0, int(active[0]) * frame - 4800)
        end = min(len(x), (int(active[-1]) + 1) * frame + 4800)
        duration = (end - start) / sr
        rms = 20 * np.log10(max(float(np.sqrt(np.mean(x[start:end] ** 2))), 1e-12))
        if not 1.5 <= duration <= 12 or not -40 <= rms <= -8:
            continue
        seen.add(text)
        priority = hashlib.sha256(("u90-fresh-test:" + name).encode()).hexdigest()
        groups[sid].append(
            (
                priority,
                dict(
                    id=name,
                    speaker_id=sid,
                    text=text,
                    audio_sha256=hashlib.sha256(b).hexdigest(),
                    duration_s=duration,
                    target_frames=duration * 22050 / 256,
                    split="new_test",
                ),
                b,
            )
        )
assert all(len(groups[s]) >= 4 for s in held), {str(s): len(groups[s]) for s in held}
out = root / "new-heldout"
out.mkdir(exist_ok=True)
rows = []
for sid in sorted(held):
    for _, r, b in sorted(groups[sid], key=lambda z: z[0])[:4]:
        (out / (r["id"] + ".wav")).write_bytes(b)
        rows.append(r)
assert len(rows) == 20 and not ({r["text"] for r in rows} & {r["text"] for r in base["rows"]})
(root / "new-heldout-private.json").write_text(
    json.dumps(
        dict(
            schema="u90-fresh-heldout.v1",
            parquet_sha256=entry["lfs"]["sha256"],
            count=20,
            distinct_speakers=5,
            same_speaker_group_as_original_test=True,
            all_new_transcripts=True,
            rows=rows,
        ),
        ensure_ascii=False,
        indent=2,
    )
)
print("prepared 20 new utterances across original five heldout speakers, no text overlap")

# ruff: noqa: E402 -- install the offline audit hook before third-party imports
"""Stratified independent recognition proxy on 12 QA clips, not human ratings."""

from pathlib import Path
import json
import hashlib
import sys
import unicodedata

root = Path(__file__).resolve().parent
from freefall.rasa_speech import _deny_network

sys.addaudithook(_deny_network)
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from faster_whisper import WhisperModel

model = WhisperModel(
    str((root.parent / "rasa-u89/asr").resolve()),
    device="cpu",
    compute_type="int8",
    cpu_threads=2,
    num_workers=1,
    local_files_only=True,
)
manifest = json.loads((root / "qa-private.json").read_text())


def normalize(s):
    return "".join(c for c in unicodedata.normalize("NFC", s).casefold() if unicodedata.category(c)[0] in "LMN")


def dist(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


out = []
for split in ["train", "validation", "test"]:
    rows = [x for x in manifest["rows"] if x["split"] == split]
    # four different anonymous volunteers per split, deterministic; not inspect identity.
    seen = set()
    for r in rows:
        if r["speaker_id"] in seen:
            continue
        seen.add(r["speaker_id"])
        path = root / "selected" / (r["id"] + ".wav")
        assert hashlib.sha256(path.read_bytes()).hexdigest() == r["audio_sha256"]
        pcm, rate = sf.read(path, dtype="float32")
        assert rate == 48000 and pcm.ndim == 1
        audio = resample_poly(pcm, 1, 3).astype(np.float32)
        segs, info = model.transcribe(
            audio, language="ta", beam_size=5, temperature=0.0, condition_on_previous_text=False, vad_filter=False
        )
        hyp = " ".join(s.text.strip() for s in segs)
        ref = normalize(r["text"])
        rec = normalize(hyp)
        out.append(dict(split=split, character_edits=dist(ref, rec), reference_characters=len(ref), exact=ref == rec))
        print(out[-1], flush=True)
        if len(seen) == 4:
            break
(root / "qa-asr-aggregate.json").write_text(
    json.dumps(
        dict(
            count=len(out),
            character_edits=sum(x["character_edits"] for x in out),
            reference_characters=sum(x["reference_characters"] for x in out),
            exact=sum(x["exact"] for x in out),
            rows=out,
            note="Stratified objective ASR proxy; no fresh listening assessment. Does not alter corpus selection or model selection.",
        ),
        indent=2,
    )
)

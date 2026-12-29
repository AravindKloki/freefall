# ruff: noqa: E402 -- offline guard before model imports
"""Speech recognition proxy; no inference outside the local pinned model."""

import os
import sys
import json
import hashlib
import unicodedata
import math
import time
from pathlib import Path

root = Path(__file__).resolve().parent
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")


def deny(event, args):
    if event.startswith("socket.") and event != "socket.__new__":
        raise RuntimeError("network denied")


sys.addaudithook(deny)
from faster_whisper import WhisperModel
import soundfile as sf
import numpy as np
from scipy.signal import resample_poly

p = json.loads((root / "asr/verified.json").read_text())
for row in p["files"]:
    f = root / "asr" / row["name"]
    with f.open("rb") as b:
        assert hashlib.file_digest(b, "sha256").hexdigest() == row["sha256"]
model = WhisperModel(
    str(root / "asr"), device="cpu", compute_type="int8", cpu_threads=4, num_workers=1, local_files_only=True
)


def norm(t):
    t = unicodedata.normalize("NFC", t).casefold()
    return " ".join("".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in t).split())


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + int(x != y)))
        row = new
    return row[-1]


results = []
for x in json.loads((root / "auditions/proof.json").read_text())["rows"]:
    wav = root / "auditions" / (x["case"] + ".wav")
    assert hashlib.sha256(wav.read_bytes()).hexdigest() == x["sha256"]
    pcm, sr = sf.read(wav, dtype="float32")
    gcd = math.gcd(sr, 16000)
    a = resample_poly(pcm, 16000 // gcd, sr // gcd).astype(np.float32)
    t = time.monotonic()
    segs, _ = model.transcribe(
        a, language="en", beam_size=5, temperature=0.0, condition_on_previous_text=False, vad_filter=False
    )
    hypothesis = " ".join(s.text.strip() for s in segs)
    ref = norm(x["text"].replace("[chuckle]", "").replace("[happy]", "").replace("[angry]", ""))
    hyp = norm(hypothesis)
    r = dict(
        case=x["case"],
        reference=ref,
        hypothesis=hyp,
        exact=ref == hyp,
        word_edits=distance(ref.split(), hyp.split()),
        reference_words=len(ref.split()),
        character_edits=distance(ref.replace(" ", ""), hyp.replace(" ", "")),
        reference_characters=len(ref.replace(" ", "")),
        asr_seconds=round(time.monotonic() - t, 3),
        audio_sha256=x["sha256"],
    )
    results.append(r)
    print(r, flush=True)
(root / "auditions/asr.json").write_text(
    json.dumps({"model_revision": p["revision"], "rows": results}, indent=2) + "\n"
)

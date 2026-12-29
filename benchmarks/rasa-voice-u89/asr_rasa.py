# ruff: noqa: E402 -- install the offline audit hook before third-party imports
"""Independent local ASR recognition proxy; not an emotion or listening score."""

import argparse
import hashlib
import json
import os
import sys
import time
import unicodedata
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("--model", required=True, type=Path)
p.add_argument("--takes", required=True, type=Path)
a = p.parse_args()
assert os.environ.get("HF_HUB_OFFLINE") == "1"
from freefall.rasa_speech import _deny_network

sys.addaudithook(_deny_network)
from faster_whisper import WhisperModel
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

model = WhisperModel(
    str(a.model.resolve(strict=True)),
    device="cpu",
    compute_type="int8",
    cpu_threads=4,
    num_workers=1,
    local_files_only=True,
)


def normalized(t):
    t = unicodedata.normalize("NFC", t).casefold()
    return " ".join("".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in t).split())


def dist(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        new = [i]
        for j, y in enumerate(b, 1):
            new.append(min(new[-1] + 1, row[j] + 1, row[j - 1] + (x != y)))
        row = new
    return row[-1]


rows = []
for row in json.loads((a.takes / "results.json").read_text())["rows"]:
    wav = a.takes / f"{row['case']}-{row['emotion']}.wav"
    assert hashlib.sha256(wav.read_bytes()).hexdigest() == row["wav_sha256"]
    pcm, rate = sf.read(wav, dtype="float32")
    assert rate == 22050 and pcm.ndim == 1
    audio = resample_poly(pcm, 320, 441).astype(np.float32)
    t = time.monotonic()
    segs, info = model.transcribe(
        audio, language="ta", beam_size=5, temperature=0.0, condition_on_previous_text=False, vad_filter=False
    )
    hyp = " ".join(s.text.strip() for s in segs)
    ref = normalized(row["text"])
    rec = normalized(hyp)
    rw, hw = ref.split(), rec.split()
    rc, hc = ref.replace(" ", ""), rec.replace(" ", "")
    result = dict(
        case=row["case"],
        emotion=row["emotion"],
        reference=row["text"],
        hypothesis=hyp,
        normalized_ref=ref,
        normalized_hyp=rec,
        word_edits=dist(rw, hw),
        reference_words=len(rw),
        character_edits=dist(rc, hc),
        reference_characters=len(rc),
        exact=ref == rec,
        asr_seconds=round(time.monotonic() - t, 4),
        audio_sha256=row["wav_sha256"],
    )
    rows.append(result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    (a.takes / "asr-results.json").write_text(
        json.dumps(
            dict(
                asr_model="Systran/faster-whisper-small@536b0662742c02347bc0e980a01041f333bce120",
                note="Whisper recognition proxy; Tamil spelling segmentation and recognition errors; no human pronunciation, emotion or MOS rating.",
                rows=rows,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )

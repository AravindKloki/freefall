# ruff: noqa: E402 -- install the offline audit hook before model imports
"""Local multilingual Whisper recognition proxy; not listener or quality score."""

import hashlib
import json
import sys
import os
import time
import unicodedata
from pathlib import Path

root = Path(__file__).resolve().parent
assert os.environ.get("HF_HUB_OFFLINE") == "1"


def no_network(event, args):
    if event in (
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "urllib.Request",
    ):
        raise RuntimeError("Network denied")


sys.addaudithook(no_network)
from faster_whisper import WhisperModel
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

model = WhisperModel(
    str(root / "asr"), device="cpu", compute_type="int8", cpu_threads=4, num_workers=1, local_files_only=True
)
cases = {x["id"]: x for x in json.loads((root / "cases.json").read_text())}
rows = []


def normalized(t):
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


for mode in ("edge", "flash"):
    result = json.loads((root / f"{mode}-results.json").read_text())
    for row in result["rows"]:
        if row["status"] != "ok":
            continue
        case = cases[row["case"]]
        path = root / "output" / f"{mode}-{row['voice']}-{row['case']}.wav"
        assert hashlib.sha256(path.read_bytes()).hexdigest() == row["wav_sha256"]
        t = time.monotonic()
        pcm, rate = sf.read(path, dtype="float32")
        assert rate == 24000 and pcm.ndim == 1
        waveform = resample_poly(pcm, 2, 3).astype(np.float32)
        segs, info = model.transcribe(
            waveform,
            language=row["lang"],
            beam_size=5,
            temperature=0.0,
            condition_on_previous_text=False,
            vad_filter=False,
        )
        hypothesis = " ".join(s.text.strip() for s in segs)
        ref = normalized(case["reference"])
        hyp = normalized(hypothesis)
        rw, hw = ref.split(), hyp.split()
        rc, hc = ref.replace(" ", ""), hyp.replace(" ", "")
        data = dict(
            model=mode,
            voice=row["voice"],
            case=row["case"],
            lang=row["lang"],
            reference=case["reference"],
            hypothesis=hypothesis,
            normalized_ref=ref,
            normalized_hyp=hyp,
            word_edits=distance(rw, hw),
            reference_words=len(rw),
            character_edits=distance(rc, hc),
            reference_characters=len(rc),
            exact=ref == hyp,
            asr_seconds=round(time.monotonic() - t, 3),
            audio_sha256=row["wav_sha256"],
        )
        rows.append(data)
        print(json.dumps(data, ensure_ascii=False), flush=True)
        (root / "asr-results.json").write_text(
            json.dumps(
                {
                    "asr_model": "Systran/faster-whisper-small",
                    "revision": "536b0662742c02347bc0e980a01041f333bce120",
                    "note": "Recognition proxy; mixed-script transliteration is not normalized; Tamil recognition may err. No human MOS or emotion claim.",
                    "rows": rows,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n"
        )

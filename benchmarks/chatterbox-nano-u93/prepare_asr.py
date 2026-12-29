"""Explicit benchmark preparation: fetch only the pinned public Whisper assets."""

import concurrent.futures
import hashlib
import json
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent
d = root / "asr"
d.mkdir(exist_ok=False)
proof = json.loads((root / "asr-assets.json").read_text())
rev = proof["revision"]


def download(x):
    n = x["name"]
    p = d / n
    sha = hashlib.sha256()
    url = f"https://huggingface.co/Systran/faster-whisper-small/resolve/{rev}/{n}"
    with urllib.request.urlopen(url, timeout=120) as r, p.open("xb") as w:
        while c := r.read(1024**2):
            w.write(c)
            sha.update(c)
    if p.stat().st_size != x["size"] or sha.hexdigest() != x["sha256"]:
        raise ValueError("Whisper asset digest/size mismatch")
    print("verified", n, flush=True)


with concurrent.futures.ThreadPoolExecutor(4) as e:
    list(e.map(download, proof["files"]))
(d / "verified.json").write_text(json.dumps(proof, indent=2))

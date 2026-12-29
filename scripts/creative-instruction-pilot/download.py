import json
import hashlib
import subprocess
import concurrent.futures
from pathlib import Path

m = json.load(open("model-meta.json"))
if not (
    m["sha"] == "12fd25f77366fa6b3b4b768ec3050bf629380bac"
    and m["gated"] is False
    and m["cardData"]["license"] == "apache-2.0"
):
    raise ValueError("Expected pinned ungated Apache-2.0 checkpoint metadata")
files = {
    "README.md",
    "config.json",
    "generation_config.json",
    "merges.txt",
    "model.safetensors",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
}


def get(x):
    name = x["rfilename"]
    p = Path("model") / name
    subprocess.run(
        [
            "curl",
            "-fLsS",
            "--retry",
            "2",
            "--max-time",
            "300",
            f"https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/resolve/{m['sha']}/{name}",
            "-o",
            str(p),
        ],
        check=True,
    )
    assert p.stat().st_size == x["size"]
    if x.get("lfs"):
        with p.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == x["lfs"]["sha256"]
    elif x.get("blobId"):
        data = p.read_bytes()
        assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == x["blobId"]
    print(name, p.stat().st_size, flush=True)


with concurrent.futures.ThreadPoolExecutor(max_workers=6) as e:
    list(e.map(get, [x for x in m["siblings"] if x["rfilename"] in files]))
print("ALL PINS VERIFIED", flush=True)

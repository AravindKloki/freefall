import concurrent.futures
import hashlib
import json
import os
import urllib.request
import tarfile
from pathlib import Path

root = Path(__file__).resolve().parent
(root / "model").mkdir(exist_ok=False)
rev = "71ccd1d0081b430592cea481f4307e764e07bc64"
metaurl = f"https://huggingface.co/api/models/ResembleAI/chatterbox-nano/revision/{rev}?blobs=true"
with urllib.request.urlopen(metaurl, timeout=30) as r:
    meta = json.load(r)
assert meta["sha"] == rev and meta["gated"] is False and meta["private"] is False
(root / "model-meta.json").write_text(json.dumps(meta))
names = {
    "added_tokens.json",
    "conds.pt",
    "merges.txt",
    "s3gen_meanflow.safetensors",
    "special_tokens_map.json",
    "t3_nano_v1.safetensors",
    "t3_nano_v1.yaml",
    "tokenizer_config.json",
    "ve.safetensors",
    "vocab.json",
}
known = {
    "t3_nano_v1.safetensors": "72b110185087d945dbdf54dee4e333848e1811bdd5fd6cb16ceb8da50006f0c9",
    "s3gen_meanflow.safetensors": "d65cb687a2ed581ee6cc297e919ffefa63386944f42364ae13b78a594945514f",
    "ve.safetensors": "f0921cab452fa278bc25cd23ffd59d36f816d7dc5181dd1bef9751a7fb61f63c",
    "conds.pt": "b1852099306fd6a7814eb9d0bd10186caba7249596cc23868f78a0eefbfa5033",
}
rows = [x for x in meta["siblings"] if x["rfilename"] in names]
assert len(rows) == len(names)


def fetch(x):
    name = x["rfilename"]
    size = x["size"]
    out = root / "model" / name
    tmp = out.with_suffix(out.suffix + ".part")
    sha = hashlib.sha256()
    blob = hashlib.sha1(b"blob " + str(size).encode() + b"\0")
    with (
        urllib.request.urlopen(
            f"https://huggingface.co/ResembleAI/chatterbox-nano/resolve/{rev}/{name}", timeout=120
        ) as r,
        tmp.open("wb") as w,
    ):
        while part := r.read(1024**2):
            w.write(part)
            sha.update(part)
            blob.update(part)
    assert tmp.stat().st_size == size
    if x.get("lfs"):
        assert sha.hexdigest() == x["lfs"]["sha256"] == known[name]
    else:
        assert blob.hexdigest() == x["blobId"]
    os.replace(tmp, out)
    print(name, size, sha.hexdigest(), flush=True)
    return {
        "name": name,
        "size": size,
        "sha256": sha.hexdigest(),
        "git_blob": x.get("blobId"),
        "lfs": bool(x.get("lfs")),
    }


def source(entry):
    name, url, digest = entry
    path = root / (name + ".tar.gz")
    with urllib.request.urlopen(url, timeout=60) as r:
        path.write_bytes(r.read(70 * 1024**2))
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    with tarfile.open(path) as t:
        t.extractall(root, filter="data")
    print(name, "verified", flush=True)


sources = [
    (
        "source",
        "https://codeload.github.com/resemble-ai/chatterbox/tar.gz/cc812d31d4a9b05452a1b906b086f5417a4cbd4a",
        "e6538ec58a623c9cc951944c9794555b9d2e33e4f26992822388ec17b0c2eee1",
    ),
    (
        "perth",
        "https://codeload.github.com/resemble-ai/Perth/tar.gz/ff1c8ac55a976971245cdd53c18d6131ca00d993",
        "00e89ff833f7efc1a0ae0ca3c5420ae108b9adbed9c0fb7b03750b854d30f149",
    ),
]
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
    sf = [pool.submit(source, e) for e in sources]
    result = list(pool.map(fetch, rows))
    [f.result() for f in sf]
(root / "model-proof.json").write_text(json.dumps({"revision": rev, "assets": result}, indent=2) + "\n")

import hashlib
import json
import urllib.request
import concurrent.futures
from pathlib import Path

root = Path(__file__).resolve().parent
repo = "HuggingFaceTB/SmolLM2-135M-Instruct"
pinned = "12fd25f77366fa6b3b4b768ec3050bf629380bac"
(root / "model").mkdir(exist_ok=False)
with urllib.request.urlopen(
    "https://huggingface.co/api/models/" + repo + "/revision/" + pinned + "?blobs=true", timeout=30
) as r:
    info = json.load(r)
assert info["sha"] == pinned
assert (
    info.get("private") is False
    and info.get("gated") is False
    and info.get("cardData", {}).get("license") == "apache-2.0"
)
rev = info["sha"]
print("pinned revision:", rev, flush=True)
names = {
    "config.json",
    "generation_config.json",
    "model.safetensors",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "vocab.json",
    "merges.txt",
    "added_tokens.json",
    "chat_template.jinja",
    "README.md",
}
rows = [i for i in info["siblings"] if i["rfilename"] in names]
assert {"config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json"} <= set(
    x["rfilename"] for x in rows
)


def f(x):
    n = x["rfilename"]
    p = root / "model" / n
    sha = hashlib.sha256()
    blob = hashlib.sha1(b"blob " + str(x["size"]).encode() + b"\0")
    with (
        urllib.request.urlopen(f"https://huggingface.co/{repo}/resolve/{rev}/{n}", timeout=120) as r,
        p.open("xb") as w,
    ):
        while c := r.read(1024**2):
            w.write(c)
            sha.update(c)
            blob.update(c)
    assert p.stat().st_size == x["size"]
    if "lfs" in x:
        assert sha.hexdigest() == x["lfs"]["sha256"]
    else:
        assert blob.hexdigest() == x["blobId"]
    print(n, p.stat().st_size, sha.hexdigest(), flush=True)
    return dict(name=n, size=x["size"], sha256=sha.hexdigest(), git_blob=x["blobId"])


with concurrent.futures.ThreadPoolExecutor(6) as e:
    proof = list(e.map(f, rows))
(root / "model-proof.json").write_text(
    json.dumps({"repo": repo, "revision": rev, "license": "Apache-2.0", "assets": proof}, indent=2)
)

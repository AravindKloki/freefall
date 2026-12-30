# ruff: noqa: E402 -- offline audit guard before model imports
"""Independent original prose holdout; no training, no execution and no model promotion."""

from __future__ import annotations
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.environ.update(
    HF_HUB_OFFLINE="1",
    TRANSFORMERS_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    TOKENIZERS_PARALLELISM="false",
    CUDA_VISIBLE_DEVICES="",
)


def deny(event, args):
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
        "urllib.Request",
    }:
        raise RuntimeError("offline evaluation")


sys.addaudithook(deny)
import torch
import torch.nn as nn
import torch.nn.functional as F
from transformers import AutoModelForCausalLM, AutoTokenizer
from safetensors.torch import load_file

SYSTEM = "You are a creative production review specialist. Return only the requested short JSON. Review only; do not execute actions."
ROLES = ("director", "cutter", "animator", "voice", "composer", "reviewer")


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


assert sha(ROOT / "prose.jsonl") == "3b086c9302fb21c032c6fba8c07a8a3fb5303103115db55ec65a192eed2c23d8"
rows = [json.loads(x) for x in (ROOT / "prose.jsonl").read_text().splitlines()]
proof = json.loads((ROOT / "model-proof.json").read_text())
for x in proof["assets"]:
    assert sha(ROOT / "model" / x["name"]) == x["sha256"]
summary = json.loads((ROOT / "results/summary.json").read_text())
assert proof["revision"] == summary["base_revision"] == "12fd25f77366fa6b3b4b768ec3050bf629380bac"
torch.set_num_threads(3)
torch.set_num_interop_threads(1)
tok = AutoTokenizer.from_pretrained(ROOT / "model", local_files_only=True, trust_remote_code=False)
if tok.pad_token_id is None:
    tok.pad_token = tok.eos_token
tok.padding_side = "left"
model = AutoModelForCausalLM.from_pretrained(
    ROOT / "model", local_files_only=True, trust_remote_code=False, dtype=torch.float32
)
model.eval()


class LoRA(nn.Module):
    def __init__(self, base):
        super().__init__()
        self.base = base
        self.lora_a = nn.Parameter(torch.zeros(8, base.in_features), requires_grad=False)
        self.lora_b = nn.Parameter(torch.zeros(base.out_features, 8), requires_grad=False)

    def forward(self, x):
        return self.base(x) + F.linear(F.linear(x, self.lora_a), self.lora_b)


for layer in model.model.layers:
    for name in ("q_proj", "v_proj"):
        setattr(layer.self_attn, name, LoRA(getattr(layer.self_attn, name)))
lora = {name: p for name, p in model.named_parameters() if ".lora_" in name}
assert sum(p.numel() for p in lora.values()) == 460800


def restore(state):
    with torch.no_grad():
        for name, p in lora.items():
            p.zero_() if state is None else p.copy_(state[name])


def strict_object(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate JSON key")
        d[k] = v
    return d


def evaluate(batch):
    prompts = [
        tok.apply_chat_template(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": x["prompt"]}],
            tokenize=False,
            add_generation_prompt=True,
        )
        for x in batch
    ]
    inputs = tok(prompts, padding=True, return_tensors="pt", add_special_tokens=False)
    with torch.inference_mode():
        generated = model.generate(
            **inputs,
            max_new_tokens=40,
            do_sample=False,
            pad_token_id=tok.pad_token_id,
            eos_token_id=tok.eos_token_id,
            use_cache=True,
        )
    decoded = tok.batch_decode(generated[:, inputs["input_ids"].shape[-1] :], skip_special_tokens=True)
    allowed = {r["answer"]["issue"] for r in batch}
    out = []
    for r, text in zip(batch, decoded):
        parsed = None
        try:
            x = json.loads(text.strip(), object_pairs_hook=strict_object)
            if (
                isinstance(x, dict)
                and set(x) == {"decision", "issue"}
                and x["decision"] in {"accept", "revise"}
                and isinstance(x["issue"], str)
            ):
                parsed = x
        except (ValueError, TypeError):
            pass
        strict = (
            parsed is not None
            and parsed["issue"] in allowed
            and ((parsed["decision"] == "accept") == (parsed["issue"] == "none"))
        )
        out.append(
            dict(
                id=r["id"],
                expected=r["answer"],
                parsed=parsed,
                valid_json=parsed is not None,
                strict_schema=strict,
                exact=parsed == r["answer"],
                false_accept=parsed is not None
                and parsed["decision"] == "accept"
                and r["answer"]["decision"] == "revise",
            )
        )
    return dict(
        rows=out,
        total=len(out),
        **{k: sum(x[k] for x in out) for k in ("valid_json", "strict_schema", "exact", "false_accept")},
    )


result_path = ROOT / "results/prose-results.json"
result = (
    json.loads(result_path.read_text())
    if result_path.exists()
    else {"prose_sha256": sha(ROOT / "prose.jsonl"), "roles": {}}
)
for role in ROLES:
    r = summary["roles"].get(role, {})
    if r.get("status") != "complete" or role in result["roles"]:
        continue
    batch = [x for x in rows if x["role"] == role]
    restore(None)
    before = evaluate(batch)
    p = ROOT / "results" / (role + ".safetensors")
    assert sha(p) == r["adapter_sha256"]
    state = load_file(p)
    assert set(state) == set(lora)
    restore(state)
    after = evaluate(batch)
    # Preregistered higher further-review threshold, not a production grant.
    gate = (
        r["after"]["exact"] >= 12
        and r["after"]["false_accept"] == 0
        and r["selected_validation_loss"] < r["baseline_validation_loss"]
        and after["exact"] >= 4
        and after["false_accept"] == 0
    )
    result["roles"][role] = dict(
        baseline=before, after=after, eligible_for_further_review=gate, production_approved=False
    )
    tmp = result_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, indent=2))
    tmp.replace(result_path)
    print(
        role,
        "prose",
        before["exact"],
        "->",
        after["exact"],
        "false_accept",
        after["false_accept"],
        "further review",
        gate,
        flush=True,
    )

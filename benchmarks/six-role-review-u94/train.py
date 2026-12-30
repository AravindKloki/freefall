# ruff: noqa: E402, B023 -- offline guard; checkpoint callback is called synchronously within its role loop
"""Actual CPU LoRA pilot for six narrow creative review roles.
Frozen common SmolLM2-135M base; one independent rank-8 adapter per role.
No provider calls, user data, external material, action dispatch, or human acceptance.
"""

from __future__ import annotations
import hashlib
import json
import math
import os
import random
import sys
import time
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
        raise RuntimeError("offline training")


sys.addaudithook(deny)

import torch
import torch.nn as nn
import torch.nn.functional as F
from safetensors.torch import save_file
from transformers import AutoModelForCausalLM, AutoTokenizer

ROLES = ("director", "cutter", "animator", "voice", "composer", "reviewer")
RANK = 8
EPOCHS = 2
BATCH = 4
LR = 1e-3
THREADS = 4
SYSTEM = "You are a creative production review specialist. Return only the requested short JSON. Review only; do not execute actions."
start = time.monotonic()


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


proof = json.loads((ROOT / "model-proof.json").read_text())
assert proof["revision"] == "12fd25f77366fa6b3b4b768ec3050bf629380bac"
for row in proof["assets"]:
    p = ROOT / "model" / row["name"]
    assert p.stat().st_size == row["size"] and sha(p) == row["sha256"]
ds = json.loads((ROOT / "dataset-proof.json").read_text())
assert sha(ROOT / "dataset.jsonl") == ds["sha256"] and ds["unique_semantic_cases"] == 780
records = [json.loads(line) for line in (ROOT / "dataset.jsonl").read_text().splitlines()]
assert len(records) == 780

torch.set_num_threads(THREADS)
torch.set_num_interop_threads(1)
torch.manual_seed(333)
tokenizer = AutoTokenizer.from_pretrained(ROOT / "model", local_files_only=True, trust_remote_code=False)
if tokenizer.pad_token_id is None:
    tokenizer.pad_token = tokenizer.eos_token
model = AutoModelForCausalLM.from_pretrained(
    ROOT / "model", local_files_only=True, trust_remote_code=False, dtype=torch.float32
)
model.eval()
for p in model.parameters():
    p.requires_grad_(False)


class LoRA(nn.Module):
    def __init__(self, base):
        super().__init__()
        self.base = base
        self.lora_a = nn.Parameter(torch.empty(RANK, base.in_features))
        self.lora_b = nn.Parameter(torch.zeros(base.out_features, RANK))
        self.reset()

    def reset(self):
        with torch.no_grad():
            nn.init.kaiming_uniform_(self.lora_a, a=math.sqrt(5))
            self.lora_b.zero_()

    def forward(self, x):
        return self.base(x) + F.linear(F.linear(x, self.lora_a), self.lora_b)


for layer in model.model.layers:
    for name in ("q_proj", "v_proj"):
        setattr(layer.self_attn, name, LoRA(getattr(layer.self_attn, name)))
trainable = {name: p for name, p in model.named_parameters() if p.requires_grad}
params = sum(x.numel() for x in trainable.values())
assert len(trainable) == 120 and params == 460800, (len(trainable), params)


def prompt(rec):
    return tokenizer.apply_chat_template(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": rec["prompt"]},
        ],
        tokenize=False,
        add_generation_prompt=True,
    )


def encode(rec):
    a = tokenizer.encode(prompt(rec), add_special_tokens=False)
    b = tokenizer.encode(json.dumps(rec["answer"], separators=(",", ":")), add_special_tokens=False) + [
        tokenizer.eos_token_id
    ]
    assert len(a) + len(b) <= 250, (rec["id"], len(a), len(b))
    return a + b, [-100] * len(a) + b


encoded = {x["id"]: encode(x) for x in records}


def tensors(rows):
    batch = [encoded[x["id"]] for x in rows]
    width = max(len(a) for a, _ in batch)
    ids = torch.full((len(batch), width), tokenizer.pad_token_id, dtype=torch.long)
    mask = torch.zeros_like(ids)
    labels = torch.full_like(ids, -100)
    for i, (a, b) in enumerate(batch):
        ids[i, : len(a)] = torch.tensor(a)
        mask[i, : len(a)] = 1
        labels[i, : len(a)] = torch.tensor(b)
    return ids, mask, labels


def loss_batch(rows):
    ids, mask, labels = tensors(rows)
    hidden = model.model(input_ids=ids, attention_mask=mask, use_cache=False).last_hidden_state
    target = labels[:, 1:]
    keep = target != -100
    logits = model.lm_head(hidden[:, :-1, :][keep])
    return F.cross_entropy(logits, target[keep])


def validation(rows):
    with torch.no_grad():
        return sum(
            float(loss_batch(rows[i : i + BATCH])) * len(rows[i : i + BATCH]) for i in range(0, len(rows), BATCH)
        ) / len(rows)


def evaluate(rows):
    results = []
    tokenizer.padding_side = "left"
    for i in range(0, len(rows), 5):
        batch = rows[i : i + 5]
        inputs = tokenizer(
            [prompt(x) for x in batch],
            padding=True,
            return_tensors="pt",
            add_special_tokens=False,
        )
        with torch.inference_mode():
            generated = model.generate(
                **inputs,
                max_new_tokens=40,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id,
                eos_token_id=tokenizer.eos_token_id,
                use_cache=True,
            )
        out = tokenizer.batch_decode(generated[:, inputs["input_ids"].shape[1] :], skip_special_tokens=True)
        for rec, answer in zip(batch, out):
            parse = None
            try:
                obj = json.loads(answer.strip())
                if (
                    isinstance(obj, dict)
                    and set(obj) == {"decision", "issue"}
                    and obj["decision"] in {"accept", "revise"}
                    and isinstance(obj["issue"], str)
                ):
                    parse = obj
            except (ValueError, TypeError):
                pass
            target = rec["answer"]
            results.append(
                dict(
                    id=rec["id"],
                    expected=target,
                    parsed=parse,
                    valid_json=parse is not None,
                    exact=parse == target,
                    decision_correct=parse is not None and parse["decision"] == target["decision"],
                    false_accept=parse is not None and parse["decision"] == "accept" and target["decision"] == "revise",
                )
            )
    return dict(
        rows=results,
        exact=sum(x["exact"] for x in results),
        valid_json=sum(x["valid_json"] for x in results),
        decision_correct=sum(x["decision_correct"] for x in results),
        false_accept=sum(x["false_accept"] for x in results),
        total=len(results),
    )


def snapshot():
    return {k: v.detach().cpu().clone().contiguous() for k, v in trainable.items()}


def restore(state):
    with torch.no_grad():
        for k, v in state.items():
            trainable[k].copy_(v)


def reset(seed):
    torch.manual_seed(seed)
    for m in model.modules():
        if isinstance(m, LoRA):
            m.reset()


out = ROOT / "results"
resume = sys.argv[1:] == ["--resume"]
if sys.argv[1:] not in ([], ["--resume"]):
    raise ValueError("Only --resume is supported")
out.mkdir(exist_ok=resume)
summary = {
    "schema": "freefall.six-role-review-lora-pilot.v1",
    "status": "running",
    "base_revision": proof["revision"],
    "model_sha256": next(x["sha256"] for x in proof["assets"] if x["name"] == "model.safetensors"),
    "dataset_sha256": ds["sha256"],
    "role_order": list(ROLES),
    "rank": RANK,
    "trainable_per_adapter": params,
    "epochs": EPOCHS,
    "batch": BATCH,
    "learning_rate": LR,
    "threads": THREADS,
    "torch": torch.__version__,
    "mode": "CPU research-only review adapters, not execution or full specialist models",
    "roles": {},
}
resume_baselines = {}
resume_progress = {}
if resume:
    saved = json.loads((out / "summary.json").read_text())
    for key in (
        "schema",
        "base_revision",
        "model_sha256",
        "dataset_sha256",
        "rank",
        "epochs",
        "batch",
        "learning_rate",
        "trainable_per_adapter",
        "role_order",
    ):
        assert saved[key] == summary[key], key
    summary = saved
    for role, row in list(summary["roles"].items()):
        if row["status"] == "complete":
            assert sha(out / (role + ".safetensors")) == row["adapter_sha256"]
        else:
            # Restart weights only, from the original seed. The baseline is
            # the unchanged base (zero B) and does not depend on training.
            # An already observed baseline for the exact same frozen model and
            # held-out records can be reused without retuning or re-testing it.
            previous = row.get("baseline")
            expected = {x["id"]: x["answer"] for x in records if x["role"] == role and x["split"] == "test"}
            if isinstance(previous, dict) and row.get("after") is None:
                prior_rows = previous.get("rows", [])
                if len(prior_rows) == len(expected) and {x["id"]: x["expected"] for x in prior_rows} == expected:
                    loss = row.get("baseline_validation_loss")
                    if isinstance(loss, (float, int)) and math.isfinite(loss):
                        resume_baselines[role] = (previous, loss)
            progress = out / (role + ".training.pt")
            if progress.exists() and role in resume_baselines:
                # Only locally generated, protocol-bound tensors and primitives.
                state = torch.load(progress, map_location="cpu", weights_only=True)
                identity = {
                    "role": role,
                    "base_revision": summary["base_revision"],
                    "model_sha256": summary["model_sha256"],
                    "dataset_sha256": summary["dataset_sha256"],
                    "rank": RANK,
                    "epochs": EPOCHS,
                    "batch": BATCH,
                    "learning_rate": LR,
                    "seed": 9001 + ROLES.index(role),
                }
                assert state["identity"] == identity, "training checkpoint identity mismatch"
                assert (
                    1 <= state["epoch"] <= EPOCHS + 1 and 0 <= state["next_k"] <= 100 and state["next_k"] % BATCH == 0
                )
                assert len(state["losses"]) == state["next_k"] // BATCH
                assert len(state["epoch_history"]) == state["epoch"] - 1
                resume_progress[role] = state
            (out / (role + ".safetensors")).unlink(missing_ok=True)
            # Keep the observed baseline durable until the resumed role updates it.
    summary["status"] = "running"
prior_elapsed = float(summary.get("elapsed_seconds", 0)) if resume else 0


def write():
    summary["elapsed_seconds"] = round(prior_elapsed + time.monotonic() - start, 3)
    tmp = out / "summary.tmp"
    tmp.write_text(json.dumps(summary, indent=2) + "\n")
    tmp.replace(out / "summary.json")


write()
print("loaded", time.monotonic() - start, "parameters", params, flush=True)
for index, role in enumerate(ROLES):
    if summary["roles"].get(role, {}).get("status") == "complete":
        print("resume skip completed", role, flush=True)
        continue
    t = time.monotonic()
    train = [x for x in records if x["role"] == role and x["split"] == "train"]
    val = [x for x in records if x["role"] == role and x["split"] == "validation"]
    test = [x for x in records if x["role"] == role and x["split"] == "test"]
    assert len(train) == 100 and len(val) == len(test) == 15
    reset(9001 + index)
    initial = snapshot()
    reused = role in resume_baselines
    before, baseline_val = resume_baselines[role] if reused else (evaluate(test), validation(val))
    print(
        role,
        "baseline",
        before["exact"],
        before["valid_json"],
        "val-loss",
        baseline_val,
        flush=True,
    )
    summary["roles"][role] = {
        "status": "training",
        "baseline": before,
        "baseline_validation_loss": baseline_val,
        "baseline_reused_from_interruption": reused,
    }
    write()
    opt = torch.optim.AdamW(list(trainable.values()), lr=LR, weight_decay=0.01)
    best = None
    best_loss = float("inf")
    epochs = []
    identity = {
        "role": role,
        "base_revision": summary["base_revision"],
        "model_sha256": summary["model_sha256"],
        "dataset_sha256": summary["dataset_sha256"],
        "rank": RANK,
        "epochs": EPOCHS,
        "batch": BATCH,
        "learning_rate": LR,
        "seed": 9001 + index,
    }
    progress = out / (role + ".training.pt")
    epoch_start = 1
    next_k = 0
    prior_losses = []
    if role in resume_progress:
        state = resume_progress.pop(role)
        restore(state["weights"])
        opt.load_state_dict(state["optimizer"])
        torch.set_rng_state(state["rng"])
        best = state["best"]
        best_loss = state["best_loss"]
        best_epoch = state["best_epoch"]
        epochs = state["epoch_history"]
        epoch_start = state["epoch"]
        next_k = state["next_k"]
        prior_losses = state["losses"]
        print(role, "exact training resume", epoch_start, next_k, flush=True)
    else:
        best_epoch = 0

    def save_progress(epoch, k, losses):
        tmp = progress.with_suffix(".tmp")
        torch.save(
            {
                "identity": identity,
                "epoch": epoch,
                "next_k": k,
                "losses": losses,
                "epoch_history": epochs,
                "weights": snapshot(),
                "optimizer": opt.state_dict(),
                "rng": torch.get_rng_state(),
                "best": best,
                "best_loss": best_loss,
                "best_epoch": best_epoch,
            },
            tmp,
        )
        tmp.replace(progress)

    for epoch in range(epoch_start, EPOCHS + 1):
        order = train.copy()
        random.Random(1900 + index * 100 + epoch).shuffle(order)
        losses = prior_losses.copy() if epoch == epoch_start else []
        for k in range(next_k if epoch == epoch_start else 0, len(order), BATCH):
            batch = order[k : k + BATCH]
            opt.zero_grad(set_to_none=True)
            loss = loss_batch(batch)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(list(trainable.values()), 1.0)
            opt.step()
            losses.append(float(loss.detach()))
            save_progress(epoch, k + BATCH, losses)
            if k % 20 == 0:
                print(
                    role,
                    epoch,
                    k,
                    "loss",
                    losses[-1],
                    "elapsed",
                    round(time.monotonic() - start, 2),
                    flush=True,
                )
        v = validation(val)
        epochs.append(
            {
                "epoch": epoch,
                "training_loss_mean": sum(losses) / len(losses),
                "validation_loss": v,
            }
        )
        if v < best_loss:
            best_loss = v
            best = snapshot()
            best_epoch = epoch
        save_progress(epoch + 1, 0, [])
        summary["roles"][role]["epochs"] = epochs
        write()
        print(role, "epoch", epoch, "val", v, flush=True)
    restore(best)
    file = out / (role + ".safetensors")
    save_file(
        best,
        str(file),
        metadata={
            "role": role,
            "base_revision": proof["revision"],
            "dataset_sha256": ds["sha256"],
            "rank": str(RANK),
            "status": "research-not-promoted",
        },
    )
    l2 = math.sqrt(sum(float((best[k] - initial[k]).square().sum()) for k in best))
    assert l2 > 0 and all(torch.isfinite(v).all() for v in best.values())
    after = evaluate(test)
    accepted = (
        after["exact"] > before["exact"]
        and after["false_accept"] <= before["false_accept"]
        and best_loss < baseline_val
    )
    summary["roles"][role].update(
        status="complete",
        selected_epoch=best_epoch,
        selected_validation_loss=best_loss,
        weight_l2_change=l2,
        adapter_sha256=sha(file),
        adapter_bytes=file.stat().st_size,
        after=after,
        paired_objective_improvement=accepted,
        production_approved=False,
        elapsed_seconds=round(time.monotonic() - t, 3),
    )
    write()
    progress.unlink(missing_ok=True)
    print(
        role,
        "DONE",
        before["exact"],
        "->",
        after["exact"],
        "false_accept",
        before["false_accept"],
        "->",
        after["false_accept"],
        "s",
        round(time.monotonic() - t, 2),
        flush=True,
    )
summary["status"] = "complete"
summary["base_asset_unchanged"] = sha(ROOT / "model" / "model.safetensors") == summary["model_sha256"]
summary["aggregate"] = {
    phase: {
        key: sum(v[phase][key] for v in summary["roles"].values())
        for key in ("exact", "valid_json", "decision_correct", "false_accept", "total")
    }
    for phase in ("baseline", "after")
}
write()
print("COMPLETE", summary["aggregate"], flush=True)

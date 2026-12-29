"""Experimental CPU LoRA format/visual-first instruction pilot. Not production specialist tuning."""

import json
import time
import hashlib
import random
from pathlib import Path
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
from peft import LoraConfig, get_peft_model

root = Path(__file__).resolve().parent
torch.manual_seed(43)
random.seed(43)
torch.set_num_threads(6)
torch.set_num_interop_threads(1)
rows = [json.loads(x) for x in (root / "train.jsonl").read_text().splitlines()]
assert len(rows) == 72 and all(x["split"] == "train" and not x["production_eligible"] for x in rows)
# Freeze validation/test artifacts; never read their prompts or outputs in this trainer.
base = root / "model"
st = time.monotonic()
tok = AutoTokenizer.from_pretrained(base, local_files_only=True, trust_remote_code=False)
model = AutoModelForCausalLM.from_pretrained(base, local_files_only=True, trust_remote_code=False, dtype=torch.float32)
model.config.use_cache = False
cfg = LoraConfig(
    r=8, lora_alpha=16, lora_dropout=0.03, bias="none", target_modules=["q_proj", "v_proj"], task_type="CAUSAL_LM"
)
model = get_peft_model(model, cfg)


def hash_trainable():
    h = hashlib.sha256()
    for n, p in model.named_parameters():
        if p.requires_grad:
            h.update(n.encode())
            h.update(p.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()


initial_hash = hash_trainable()
n_train = sum(p.numel() for p in model.parameters() if p.requires_grad)
n_total = sum(p.numel() for p in model.parameters())
print(
    json.dumps(
        dict(
            status="loaded",
            seconds=round(time.monotonic() - st, 2),
            trainable=n_train,
            total=n_total,
            adapter_before=initial_hash,
            torch=torch.__version__,
            cuda=torch.cuda.is_available(),
        )
    ),
    flush=True,
)
system = "You are FRIDAY's experimental visual-first production planner. Read the original project brief. Respond with concise valid JSON only. Preserve the stated facts and narration. No invented measurements, unauthorized materials, or claims of human acceptance."
examples = []
for row in rows:
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(row["input"], ensure_ascii=False, separators=(",", ":"))},
    ]
    prompt = tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
    target = json.dumps(row["output"], ensure_ascii=False, separators=(",", ":"))
    answer = tok.encode(target, add_special_tokens=False) + [tok.eos_token_id]
    assert len(prompt) + len(answer) <= 512, (row["id"], len(prompt), len(answer))
    examples.append((prompt + answer, [-100] * len(prompt) + answer))
pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id


def pack(items):
    width = max(len(a) for a, b in items)
    ids = []
    labels = []
    masks = []
    for x, y in items:
        n = width - len(x)
        ids.append(x + [pad] * n)
        labels.append(y + [-100] * n)
        masks.append([1] * len(x) + [0] * n)
    return dict(input_ids=torch.tensor(ids), labels=torch.tensor(labels), attention_mask=torch.tensor(masks))


print("TRAINING", len(examples), "max_sequence", max(len(x) for x, _ in examples), flush=True)
model.train()
optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=3e-4, weight_decay=0.01)
order = list(range(len(examples)))
history = []
start = time.monotonic()
steps = 0
out = root / "adapter"
out.mkdir(exist_ok=False)
for epoch in range(2):
    random.shuffle(order)
    s = 0
    count = 0
    for i in range(0, len(order), 2):
        batch = pack([examples[idx] for idx in order[i : i + 2]])
        optimizer.zero_grad(set_to_none=True)
        loss = model(**batch).loss
        if not torch.isfinite(loss):
            raise RuntimeError("non-finite loss")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        steps += 1
        count += 1
        s += loss.item()
        if steps == 1 or steps % 6 == 0:
            point = dict(
                epoch=epoch + 1,
                step=steps,
                loss=round(loss.item(), 6),
                epoch_mean=round(s / count, 6),
                elapsed_sec=round(time.monotonic() - start, 2),
            )
            history.append(point)
            print(json.dumps(point), flush=True)
        if steps % 18 == 0:
            path = out / f"checkpoint-{steps}"
            model.save_pretrained(path, safe_serialization=True)
            (out / "progress.json").write_text(
                json.dumps(dict(steps=steps, history=history, adapter_hash=hash_trainable()), indent=2)
            )
    print("EPOCH", epoch + 1, "mean loss", round(s / count, 6), flush=True)
final = out / "final"
model.save_pretrained(final, safe_serialization=True)
final_hash = hash_trainable()
assert final_hash != initial_hash
report = {
    "status": "experimental instruction adapter trained, not validated or deployed",
    "base": "HuggingFaceTB/SmolLM2-135M-Instruct",
    "revision": "12fd25f77366fa6b3b4b768ec3050bf629380bac",
    "base_weights_sha256": "5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c",
    "train_corpus_sha256": hashlib.sha256((root / "train.jsonl").read_bytes()).hexdigest(),
    "original_instruction_examples": len(rows),
    "projects": len({r["project"] for r in rows}),
    "roles": sorted({r["role"] for r in rows}),
    "seed": 43,
    "trainable_params": n_train,
    "total_params": n_total,
    "steps": steps,
    "epochs": 2,
    "before_trainable_sha256": initial_hash,
    "after_trainable_sha256": final_hash,
    "final_adapter_file_sha256": hashlib.sha256((final / "adapter_model.safetensors").read_bytes()).hexdigest(),
    "training_seconds": round(time.monotonic() - start, 3),
    "history": history,
    "evaluation_performed": False,
    "base_weights_changed": False,
    "actual_acoustic_training": False,
    "approved_production_creative_training_examples": 0,
}
(out / "training-report.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report), flush=True)

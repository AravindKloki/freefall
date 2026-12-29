"""Offline frozen holdout comparison: base vs the completed stage-2 adapter.

This measures adherence to original schematic decision exercises, not creative
quality, autonomous editing, rendering, acoustic training, or human approval.
"""

import argparse
import hashlib
import json
import math
import time
from pathlib import Path

BASE_SHA = "5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c"
ADAPTER_SHA = "eb6a4c8f0be709878c3a30bc97a9bc311d44d5b2c0d32af5903bc4211c44667e"
TEST_SHA = "8d5e0ce7ef24c7190e1aff170974bcb7831245a3092a0d38beef491256d6ba5e"
TRAIN_SHAS = (
    "edb8309ee5db883bc257a705f89fd96ed749c793fef62318becc5a3d5b7bc77c",
    "d3c962fd28965018cb6aacf583fe8c53d6f6d4e9839e3791f2d1570dd3032115",
)
SYSTEM = (
    "You are FRIDAY's experimental visual-first production planner. Read the original project brief. "
    "Respond with concise valid JSON only. Preserve the stated facts and narration. "
    "No invented measurements, unauthorized materials, or claims of human acceptance."
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def load_rows(path, expected):
    if digest(path) != expected:
        raise ValueError(f"Frozen corpus mismatch: {path.name}")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def unique_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError("Duplicate key")
        out[k] = v
    return out


def reject_constant(_):
    raise ValueError("Non-finite JSON constant")


def schema_match(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(b, dict):
        return a.keys() == b.keys() and all(schema_match(a[k], b[k]) for k in b)
    if isinstance(b, list):
        return len(a) == len(b) and all(schema_match(x, y) for x, y in zip(a, b))
    return True


def assess(raw, row):
    expected = row["output"]
    result = {
        "valid_json": False,
        "schema_match": False,
        "exact_output": False,
        "exact_top_level_fields": 0,
        "reference_fields": len(expected),
        "core_check": False,
    }
    try:
        got = json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=reject_constant)
    except (ValueError, TypeError, RecursionError):
        return result
    if not isinstance(got, dict):
        return result
    result["valid_json"] = True
    result["schema_match"] = schema_match(got, expected)
    result["exact_top_level_fields"] = sum(
        key in got and schema_match(got[key], value) and got[key] == value for key, value in expected.items()
    )
    result["exact_output"] = result["schema_match"] and got == expected
    # A narrow, explicitly specified reference-based constraint for each role.
    project = row["input"]["project"]
    role = row["role"]
    if role == "cutter":
        timeline = got.get("timeline")
        if isinstance(timeline, list) and timeline and len(timeline) <= len(project["asset_descriptions"]):
            valid = all(
                isinstance(t, dict)
                and type(t.get("asset")) is int
                and 0 <= t["asset"] < len(project["asset_descriptions"])
                and type(t.get("seconds")) in (int, float)
                and math.isfinite(t["seconds"])
                and 0 < t["seconds"] <= project["duration_seconds"]
                for t in timeline
            )
            result["core_check"] = valid and math.isclose(
                sum(t["seconds"] for t in timeline), project["duration_seconds"], abs_tol=1e-6
            )
    elif role == "director":
        result["core_check"] = got.get("beats") == project["asset_descriptions"] and got.get("hook") == expected["hook"]
    elif role == "animator":
        result["core_check"] = got.get("hero") == expected["hero"]
    elif role == "voice_actor":
        result["core_check"] = (
            got.get("read_exactly") == project["script"] and got.get("language") == project["language"]
        )
    elif role == "composer":
        result["core_check"] = (
            got.get("originality") == expected["originality"]
            and type(got.get("narration_duck_db")) is int
            and got["narration_duck_db"] == expected["narration_duck_db"]
        )
    elif role == "reviewer":
        result["core_check"] = (
            got.get("decision") == expected["decision"] and got.get("observed_defect") == expected["observed_defect"]
        )
    return result


def summarize(rows):
    return {
        "cases": len(rows),
        "valid_json": sum(r["valid_json"] for r in rows),
        "schema_match": sum(r["schema_match"] for r in rows),
        "exact_output": sum(r["exact_output"] for r in rows),
        "core_check": sum(r["core_check"] for r in rows),
        "exact_top_level_fields": sum(r["exact_top_level_fields"] for r in rows),
        "reference_fields": sum(r["reference_fields"] for r in rows),
        "target_token_mean_nll": sum(r["nll"] * r["target_tokens"] for r in rows)
        / sum(r["target_tokens"] for r in rows),
        "generation_seconds": sum(r["generation_seconds"] for r in rows),
        "generation_capped": sum(r["generation_capped"] for r in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workdir", type=Path, help="Pinned local model, adapter and original JSONL inputs")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    root = args.workdir.resolve(strict=True)
    if args.output.exists() or args.output.is_symlink():
        raise ValueError("Choose a new output report")
    if (
        digest(root / "model/model.safetensors") != BASE_SHA
        or digest(root / "adapter/adapter_model.safetensors") != ADAPTER_SHA
    ):
        raise ValueError("Pinned model or adapter mismatch")
    tests = load_rows(root / "test.jsonl", TEST_SHA)
    train = load_rows(root / "train.jsonl", TRAIN_SHAS[0]) + load_rows(root / "train-v2.jsonl", TRAIN_SHAS[1])
    if (
        len(tests) != 18
        or len(train) != 144
        or not all(r["split"] == "test" and not r["production_eligible"] for r in tests)
    ):
        raise ValueError("Not the frozen original test split")
    if {r["project"].casefold() for r in tests} & {r["project"].casefold() for r in train}:
        raise ValueError("Project leakage")
    # No remote code, downloads or training during comparison.
    print("Verified corpus and weight pins; loading CPU libraries", flush=True)
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    print("CPU libraries loaded", flush=True)
    torch.set_num_threads(6)
    torch.set_num_interop_threads(1)
    torch.manual_seed(63)
    tokenizer = AutoTokenizer.from_pretrained(root / "model", local_files_only=True, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(
        root / "model", local_files_only=True, trust_remote_code=False, dtype=torch.float32
    ).eval()
    print("Base model loaded", flush=True)
    report = {
        "test_sha256": TEST_SHA,
        "base_sha256": BASE_SHA,
        "adapter_sha256": ADAPTER_SHA,
        "training_examples": 144,
        "frozen_test_projects": sorted({r["project"] for r in tests}),
        "device": "cpu",
        "max_new_tokens": 192,
        "generation_batch_size": 6,
        "generation_seconds_note": "amortized batch wall time, not single-request latency",
        "evaluation": "schematic text-only; not professional quality",
        "models": {},
    }
    for name in ("base", "stage2"):
        if name == "stage2":
            model = PeftModel.from_pretrained(model, root / "adapter", is_trainable=False, local_files_only=True).eval()
        rows = []
        pad = tokenizer.pad_token_id if tokenizer.pad_token_id is not None else tokenizer.eos_token_id
        for offset in range(0, len(tests), 6):
            group = tests[offset : offset + 6]
            prompts, targets = [], []
            for row in group:
                prompts.append(
                    tokenizer.apply_chat_template(
                        [
                            {"role": "system", "content": SYSTEM},
                            {
                                "role": "user",
                                "content": json.dumps(row["input"], ensure_ascii=False, separators=(",", ":")),
                            },
                        ],
                        tokenize=True,
                        add_generation_prompt=True,
                    )
                )
                targets.append(
                    tokenizer.encode(
                        json.dumps(row["output"], ensure_ascii=False, separators=(",", ":")), add_special_tokens=False
                    )
                    + [tokenizer.eos_token_id]
                )
            print(f"{name}: batch {offset // 6 + 1} teacher-forced loss", flush=True)
            losses = []
            with torch.inference_mode():
                for prompt, target in zip(prompts, targets):
                    seq = torch.tensor([prompt + target])
                    labels = torch.tensor([[-100] * len(prompt) + target])
                    loss = model(input_ids=seq, labels=labels, use_cache=False).loss.item()
                    if not math.isfinite(loss):
                        raise ValueError("Nonfinite loss")
                    losses.append(loss)
                width = max(map(len, prompts))
                ids = torch.tensor([[pad] * (width - len(p)) + p for p in prompts])
                mask = torch.tensor([[0] * (width - len(p)) + [1] * len(p) for p in prompts])
                print(f"{name}: batch {offset // 6 + 1} generating", flush=True)
                start = time.monotonic()
                generated = model.generate(
                    input_ids=ids,
                    attention_mask=mask,
                    do_sample=False,
                    max_new_tokens=192,
                    use_cache=True,
                    pad_token_id=pad,
                    eos_token_id=tokenizer.eos_token_id,
                )[:, width:]
                duration = time.monotonic() - start
            for row, target, loss, tokens in zip(group, targets, losses, generated):
                values = tokens.tolist()
                stopped = tokenizer.eos_token_id in values
                if stopped:
                    values = values[: values.index(tokenizer.eos_token_id) + 1]
                raw = tokenizer.decode(values, skip_special_tokens=True)
                grade = assess(raw, row)
                record = {
                    "id": row["id"],
                    "role": row["role"],
                    "nll": loss,
                    "target_tokens": len(target),
                    "generation_seconds": duration / len(group),
                    "generation_capped": len(values) == 192 and not stopped,
                    "raw": raw,
                    **grade,
                }
                rows.append(record)
                print(json.dumps({"model": name, **record}, ensure_ascii=False), flush=True)
        report["models"][name] = {
            "summary": summarize(rows),
            "roles": {r: summarize([x for x in rows if x["role"] == r]) for r in sorted({x["role"] for x in rows})},
            "cases": rows,
        }
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps({n: r["summary"] for n, r in report["models"].items()}, indent=2), flush=True)


if __name__ == "__main__":
    main()

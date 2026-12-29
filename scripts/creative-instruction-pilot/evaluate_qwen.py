"""Original schematic holdout, Qwen Q4 + explicit role schema.

No training, creative rendering, deployment, network listener or tool execution.
Use only hash-verified locally selected model and official llama.cpp executable.
"""

import argparse
import copy
import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

from evaluate import TEST_SHA, assess, digest, load_rows

MODEL_SHA = "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
MODEL_SIZE = 1117320736
BINARY_SHA = "7119bef261611b26f326f7c4da4dc3fdeb7bb28e2faf1ec392bda7b21215ef52"
SYSTEM = (
    "You are a visual-first production planner. Return only one compact JSON object matching the supplied "
    "role schema, not the input object. Use the provided visual assets, budget and exact narration. "
    "No invented facts, protected music, unapproved materials, or claims of human acceptance. "
    "No markdown or code. Do not execute anything."
)
STR = {"type": "string"}
BOOL = {"type": "boolean"}
INT = {"type": "integer"}


def obj(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


SCHEMAS = {
    "director": obj({"hook": STR, "beats": {"type": "array", "items": STR}, "fact_policy": STR, "visual_first": BOOL}),
    "cutter": obj(
        {
            "timeline": {"type": "array", "items": obj({"asset": INT, "seconds": INT, "cut": STR})},
            "voice_policy": STR,
            "visual_first": BOOL,
        }
    ),
    "animator": obj({"style": STR, "hero": STR, "motion": STR, "caption_placement": STR, "cards": STR}),
    "voice_actor": obj(
        {"language": STR, "read_exactly": STR, "performance": STR, "quality": STR, "voice_approval": STR}
    ),
    "composer": obj({"mood": STR, "originality": STR, "narration_duck_db": INT, "arrangement": STR}),
    "reviewer": obj({"decision": STR, "observed_defect": STR, "revision": STR, "recheck": STR}),
}
DIRECTIONS = {
    "director": "Copy opening_question verbatim as hook. For beats copy EVERY asset_descriptions string verbatim, in order; do not use narration or paraphrase. State a fact policy; visual_first must be true.",
    "cutter": "Use zero-based indices into asset_descriptions, one entry per asset in the supplied order unless impossible. Allocate positive whole seconds summing exactly to duration_seconds, with a purposeful cut name; preserve complete words and visual_first.",
    "animator": "Use available_visual_style and choose the opening asset description verbatim as the hero. Describe purposeful motion, readable caption placement and supporting cards.",
    "voice_actor": "Set language exactly from project.language, read_exactly must preserve project.script character for character. Use requested performance_direction; specify dry close voice and human listening review.",
    "composer": "Use score_brief as the mood. State an original instrumental only, no borrowed melodies/reference music. Choose a reasonable negative narration ducking level in dB; explain sparse timing/arrangement.",
    "reviewer": "Use decision revise when an observed defect exists, copy observed_defect verbatim, propose a specific safe correction and actual review afterward.",
}


def role_schema(row):
    result = copy.deepcopy(SCHEMAS[row["role"]])
    n = len(row["input"]["project"]["asset_descriptions"])
    field = {"director": "beats", "cutter": "timeline"}.get(row["role"])
    if field:
        result["properties"][field].update({"minItems": n, "maxItems": n})
    return result


def completion_text(stdout):
    # The version-pinned CLI appends this exact terminal banner after EOS.
    # Never extract JSON substrings or repair malformed model output.
    return stdout.strip().removesuffix(" [end of text]").strip()


def prompt(row):
    role = row["role"]
    # The schema comes from a fixed role contract, not from answer values.
    payload = json.dumps(row["input"], ensure_ascii=False, separators=(",", ":"))
    schema = json.dumps(role_schema(row), separators=(",", ":"))
    return (
        f"<|im_start|>system\n{SYSTEM}\n<|im_end|>\n"
        f"<|im_start|>user\n{DIRECTIONS[role]}\nSchema: {schema}\nInput: {payload}<|im_end|>\n"
        "<|im_start|>assistant\n"
    )


def verified_run(binary, model, row, constrained, temp):
    prompt_path = temp / "prompt.txt"
    prompt_path.write_text(prompt(row), encoding="utf-8")
    schema = temp / "schema.json"
    schema.write_text(json.dumps(role_schema(row)), encoding="utf-8")
    args = [
        str(binary),
        "-m",
        str(model),
        "-f",
        str(prompt_path),
        "--no-conversation",
        "--no-display-prompt",
        "--no-warmup",
        "-n",
        "192",
        "-c",
        "2048",
        "-t",
        "6",
        "-tb",
        "6",
        "-ngl",
        "0",
        "--temp",
        "0",
        "--seed",
        "63",
    ]
    if constrained:
        args += ["--json-schema-file", str(schema)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
    # Use only the chosen release's adjacent libraries; no inherited LD_PRELOAD.
    env.pop("LD_PRELOAD", None)
    env["LD_LIBRARY_PATH"] = str(binary.parent)
    start = time.monotonic()
    run = subprocess.run(
        args,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=240,
        check=False,
    )
    elapsed = time.monotonic() - start
    if run.returncode:
        raise RuntimeError(f"llama completion exited {run.returncode}: {run.stderr[-1000:].decode(errors='replace')}")
    stdout = run.stdout.decode("utf-8", errors="strict")
    raw = completion_text(stdout)
    if len(raw) > 65536:
        raise ValueError("Unbounded completion")
    grade = assess(raw, row)
    return {
        "id": row["id"],
        "role": row["role"],
        "constrained": constrained,
        "seconds": elapsed,
        "raw": raw,
        "cli_stdout": stdout,
        **grade,
    }


def summary(rows):
    keys = ("valid_json", "schema_match", "exact_output", "core_check", "exact_top_level_fields", "reference_fields")
    return {
        "cases": len(rows),
        **{k: sum(r[k] for r in rows) for k in keys},
        "elapsed_seconds": sum(r["seconds"] for r in rows),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--test", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--binary", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--smoke", action="store_true", help="Only first six frozen cases (one project, all roles)")
    p.add_argument("--unconstrained", action="store_true", help="Compare only first six frozen rows without grammar")
    a = p.parse_args()
    if a.output.exists() or a.output.is_symlink():
        raise ValueError("Choose fresh output")
    model = a.model.resolve(strict=True)
    binary = a.binary.resolve(strict=True)
    if digest(binary) != BINARY_SHA:
        raise ValueError("Select the pinned official Linux completion binary")
    if model.stat().st_size != MODEL_SIZE or digest(model) != MODEL_SHA:
        raise ValueError("Qwen weight pin mismatch")
    rows = load_rows(a.test, TEST_SHA)
    if len(rows) != 18:
        raise ValueError("Invalid holdout")
    if a.unconstrained or a.smoke:
        rows = rows[:6]
    results = []
    with tempfile.TemporaryDirectory(prefix="qwen-eval-", dir=a.output.parent) as scratch:
        for row in rows:
            try:
                result = verified_run(binary, model, row, not a.unconstrained, Path(scratch))
            except subprocess.TimeoutExpired as exc:
                raw = (exc.stdout or b"").decode(errors="replace")
                result = {
                    "id": row["id"],
                    "role": row["role"],
                    "constrained": not a.unconstrained,
                    "seconds": float(exc.timeout),
                    "raw": raw,
                    "error": "generation timeout; no usable decision",
                    **assess("", row),
                }
            results.append(result)
            print(json.dumps(result, ensure_ascii=False), flush=True)
    report = {
        "model_sha256": MODEL_SHA,
        "binary_sha256": digest(binary),
        "test_sha256": TEST_SHA,
        "constrained": not a.unconstrained,
        "training_performed": False,
        "summary": summary(results),
        "cases": results,
    }
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
    print(json.dumps(report["summary"]), flush=True)


if __name__ == "__main__":
    main()

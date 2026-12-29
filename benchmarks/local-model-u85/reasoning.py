"""Bounded Qwen3 reasoning-on trial on six identical text questions and one cutter case.

Store only the final answers, timing, token totals and validity checks; never
record or export the model's intermediate reasoning. This is inference, not
fine-tuning, and is deliberately separate from the off-mode paired benchmark.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import httpx

from run import CASES, CUT_CASES, MODELS, ROOT, RUNTIME_SHA, cutter, digest, exact_answer, local_json, parse, write_json


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server", required=True, type=Path)
    p.add_argument("--runtime-archive", required=True, type=Path)
    p.add_argument("--model", required=True, type=Path)
    p.add_argument("--fixture-work", required=True, type=Path)
    p.add_argument("--off-proof", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    if a.output.exists():
        raise SystemExit("choose a new output")
    server, model = a.server.resolve(), a.model.resolve()
    alias, expected_model = MODELS[1][1:]
    if digest(model) != expected_model or digest(a.runtime_archive) != RUNTIME_SHA:
        raise SystemExit("model/runtime hash mismatch")
    with tarfile.open(a.runtime_archive, "r:gz") as archive:
        match = [m for m in archive.getmembers() if m.isfile() and Path(m.name).name == "llama-server"]
        assert len(match) == 1
        with archive.extractfile(match[0]) as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == digest(server)
    old = parse((a.off_proof / "candidate.json").read_bytes())
    spec = CUT_CASES[1]
    inp = a.fixture_work.resolve() / (spec["id"] + ".json")
    assert inp.read_bytes() == (a.off_proof / inp.name).read_bytes()
    req = parse(inp.read_bytes())
    sources = {}
    for clip in req["clips"]:
        path = a.fixture_work.resolve() / (clip["id"] + ".mp4")
        assert digest(path) == clip["sha256"]
        sources[clip["id"]] = {"path": path, "sha256": clip["sha256"], "frames": clip["frames"]}
    a.output.mkdir(parents=True)
    sys.path.insert(0, str(ROOT / "src"))
    with tempfile.TemporaryDirectory(prefix="u85-reasoning-") as td:
        home = Path(td)
        auth = secrets.token_hex(24)
        key = home / "local-key"
        key.write_text(auth)
        key.chmod(0o600)
        config = home / "config.toml"
        config.write_text('[base_urls]\n"openai-compatible" = "http://127.0.0.1:18089/v1"\n')
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "XDG_CONFIG_HOME": str(home),
               "PYTHONPATH": str(ROOT / "src"), "OPENAI_COMPATIBLE_API_KEY": auth,
               "LD_LIBRARY_PATH": str(server.parent), "PYTHONIOENCODING": "utf-8"}
        with (home / "server.log").open("wb") as log:
            proc = subprocess.Popen([str(server), "-m", str(model), "--alias", alias, "--host", "127.0.0.1",
                "--port", "18089", "-t", "4", "-c", "4096", "-np", "1", "-ngl", "0", "--offline",
                "--reasoning", "on", "--reasoning-format", "deepseek", "--reasoning-budget", "96",
                "--no-webui", "--no-webui-mcp-proxy", "--cors-origins", "localhost", "--api-key-file", str(key)],
                cwd=home, env=env, stdout=log, stderr=log)
            try:
                with httpx.Client(base_url="http://127.0.0.1:18089", trust_env=False, follow_redirects=False,
                                  headers={"Authorization": "Bearer " + auth}, timeout=httpx.Timeout(180, connect=3)) as client:
                    for _ in range(180):
                        if proc.poll() is not None:
                            raise RuntimeError("server stopped")
                        try:
                            if any(item.get("id") == alias for item in local_json(client, "GET", "/v1/models")["data"]):
                                break
                        except (httpx.HTTPError, ValueError, KeyError):
                            time.sleep(1)
                    else:
                        raise RuntimeError("server unavailable")
                    rows = []
                    for name, question, expected in CASES[:6]:
                        start = time.monotonic()
                        row = {"case": name, "schema_valid": False, "core_pass": False}
                        try:
                            schema = {"type": "object", "properties": {"answer": {"type": "integer"}},
                                      "required": ["answer"], "additionalProperties": False}
                            data = local_json(client, "POST", "/v1/chat/completions", payload={
                                "model": alias, "messages": [
                                    {"role": "system", "content": "Answer the synthetic test in exactly one JSON object with key answer. Do not use tools."},
                                    {"role": "user", "content": question}],
                                "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
                                "temperature": 0, "seed": 42, "max_tokens": 256, "stream": False})
                            choice = data["choices"][0]
                            msg = choice["message"]
                            raw = msg.get("content", "")
                            if data.get("model") != alias or choice["finish_reason"] != "stop" or msg.get("tool_calls") or type(raw) is not str or len(raw) > 1900:
                                raise ValueError("unexpected completion")
                            row["reasoning_channel_present"] = bool(msg.get("reasoning_content"))
                            row["schema_valid"], row["core_pass"] = exact_answer(raw, expected)
                            # Store final valid JSON only, never intermediate thoughts
                            if row["schema_valid"]:
                                row["final_answer"] = parse(raw)["answer"]
                            row["completion_tokens"] = data.get("usage", {}).get("completion_tokens")
                        except (ValueError, KeyError, TypeError, IndexError, httpx.HTTPError) as exc:
                            row["error"] = type(exc).__name__
                        row["elapsed_s"] = round(time.monotonic() - start, 3)
                        rows.append(row)
                        print(name, row["core_pass"], row["elapsed_s"], flush=True)
                    cut = cutter(alias, spec, inp, sources, env, config, home)
                    selected = old["text"][:6]
                    off_cutter = next(r for r in old["cutter"] if r["case"] == spec["id"])
                    result = {"schema": "freefall.local-model-u85.reasoning.v1", "model": alias,
                              "model_sha256": expected_model, "reasoning_budget_tokens": 96,
                              "same_questions_and_exact_cutter_input": True, "text_max_tokens": 256,
                              "off_text_core_pass": sum(r["core_pass"] for r in selected),
                              "on_text_core_pass": sum(r["core_pass"] for r in rows),
                              "text_total": len(rows), "off_text_elapsed_s": round(sum(r["elapsed_s"] for r in selected), 3),
                              "on_text_elapsed_s": round(sum(r["elapsed_s"] for r in rows), 3),
                              "off_cutter_contract": off_cutter["contract_valid"], "on_cutter_contract": cut["contract_valid"],
                              "off_cutter_semantic": off_cutter["semantic_pass"], "on_cutter_semantic": cut["semantic_pass"],
                              "text": rows, "cutter": cut, "hosted_calls": 0, "executed": False,
                              "intermediate_reasoning_saved": False}
                    write_json(a.output / "reasoning-proof.json", result)
                    print(json.dumps({k: v for k, v in result.items() if k not in ("text", "cutter")}, indent=2), flush=True)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    main()

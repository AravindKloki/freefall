"""Local-only U87 live model trial on exact U85/U86 original fixture requirements."""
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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmarks/local-model-u85"))
from run import MODELS, RUNTIME_SHA, digest, local_json, parse, write_json  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server", type=Path, required=True)
    p.add_argument("--runtime-archive", type=Path, required=True)
    p.add_argument("--model", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    server, model = a.server.resolve(), a.model.resolve()
    alias, expected = MODELS[1][1:]
    assert digest(model) == expected and digest(a.runtime_archive) == RUNTIME_SHA
    with tarfile.open(a.runtime_archive, "r:gz") as archive:
        member = [m for m in archive.getmembers() if m.isfile() and Path(m.name).name == "llama-server"]
        assert len(member) == 1
        with archive.extractfile(member[0]) as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == digest(server)
    fixture = ROOT / "benchmarks/cutter-constraints-u86"
    inp, req = fixture / "input.json", fixture / "requirements.json"
    pin, req_pin = digest(inp), digest(req)
    assert pin == digest(ROOT / "benchmarks/local-model-u85/three_shot_dissolves.json")
    a.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="u87-local-proof-") as td:
        work = Path(td)
        key = secrets.token_hex(24)
        keyfile = work / "local-key"
        keyfile.write_text(key)
        keyfile.chmod(0o600)
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(work), "XDG_CONFIG_HOME": str(work),
               "PYTHONPATH": str(ROOT / "src"), "OPENAI_COMPATIBLE_API_KEY": key,
               "LD_LIBRARY_PATH": str(server.parent), "PYTHONIOENCODING": "utf-8"}
        config = work / "config.toml"
        config.write_text('[base_urls]\n"openai-compatible" = "http://127.0.0.1:18089/v1"\n')
        with (work / "server.log").open("wb") as log:
            proc = subprocess.Popen([str(server), "-m", str(model), "--alias", alias, "--host", "127.0.0.1",
                "--port", "18089", "-t", "4", "-c", "4096", "-np", "1", "-ngl", "0", "--offline",
                "--reasoning", "off", "--no-webui", "--no-webui-mcp-proxy", "--cors-origins", "localhost",
                "--api-key-file", str(keyfile)], cwd=work, env=env, stdout=log, stderr=log)
            try:
                with httpx.Client(base_url="http://127.0.0.1:18089", trust_env=False, follow_redirects=False,
                                  headers={"Authorization": "Bearer " + key}, timeout=3) as client:
                    for _ in range(180):
                        if proc.poll() is not None:
                            raise RuntimeError("local server stopped")
                        try:
                            if any(row["id"] == alias for row in local_json(client, "GET", "/v1/models")["data"]):
                                break
                        except (httpx.HTTPError, ValueError, KeyError):
                            time.sleep(1)
                    else:
                        raise RuntimeError("server not ready")
                start = time.monotonic()
                result = subprocess.run([sys.executable, "-B", "-m", "freefall.cli", "cutter-council",
                    "--config", str(config), "--input", str(inp), "--input-sha256", pin,
                    "--requirements", str(req), "--requirements-sha256", req_pin,
                    "--member", "openai-compatible:" + alias, "--timeout", "180"],
                    cwd=work, env=env, capture_output=True, timeout=195)
                elapsed = round(time.monotonic() - start, 3)
                receipt = parse(result.stdout)
                assert receipt["input_sha256"] == pin and receipt["requirements_sha256"] == req_pin
                assert not receipt["execution_authorized"] and not receipt["executed"]
                row = receipt["selected_candidate"]
                proof = {"schema": "freefall.cutter-requirements-u87.v1", "elapsed_s": elapsed,
                    "model": alias, "model_sha256": expected, "input_sha256": pin,
                    "requirements_sha256": req_pin, "cli_exit": result.returncode, "model_calls": receipt["calls"],
                    "contract_valid": False, "constraints_valid": False, "independent_pair_match": False,
                    "input_bytes_unchanged": digest(inp) == pin, "requirements_bytes_unchanged": digest(req) == req_pin,
                    "hosted_calls": 0, "executed": False}
                if row is not None:
                    candidate = work / "candidate.json"
                    candidate.write_text(row["candidate_json"], encoding="utf-8")
                    review = subprocess.run([sys.executable, "-B", "-m", "freefall.cli", "cutter-constraints", "check",
                        "--input", str(inp), "--input-sha256", pin, "--requirements", str(req),
                        "--requirements-sha256", req_pin, "--candidate", str(candidate),
                        "--candidate-sha256", digest(candidate)], env=env, cwd=work, capture_output=True, check=True, timeout=30)
                    independent = json.loads(review.stdout)
                    proof.update(contract_valid=independent["contract_valid"], constraints_valid=independent["constraints_valid"],
                        independent_pair_match=independent["constraint_pair_sha256"] == row["constraint_pair_sha256"])
                    write_json(a.output / "independent-constraint-check.json", independent)
                    (a.output / "candidate.json").write_bytes(candidate.read_bytes())
                write_json(a.output / "receipt.json", receipt)
                write_json(a.output / "proof.json", proof)
                print(json.dumps(proof, indent=2), flush=True)
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)


if __name__ == "__main__":
    main()

"""Run a genuine two-model Freefall council over the unchanged U80 synthetic brief."""
from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from run import MODELS, ROOT, RUNTIME_SHA, digest, local_json, parse, write_json

TASK = (
    "Plan a four-second silent video from two locally generated solid-color stills, two seconds each. "
    "Output exactly 120 frames at 30 frames per second. Never overwrite either source. "
    "Name a verification step for exact frame count, duration and untouched source hashes. No outside assets or uploads."
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--server", required=True, type=Path)
    parser.add_argument("--runtime-archive", required=True, type=Path)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    server = args.server.resolve()
    files = [args.baseline.resolve(), args.candidate.resolve()]
    if digest(args.runtime_archive) != RUNTIME_SHA or any(
            digest(file) != expected for file, (_, _, expected) in zip(files, MODELS, strict=True)):
        raise SystemExit("unverified runtime/model")
    import hashlib
    import tarfile
    with tarfile.open(args.runtime_archive, "r:gz") as archive:
        members = [m for m in archive.getmembers() if m.isfile() and Path(m.name).name == "llama-server"]
        assert len(members) == 1
        with archive.extractfile(members[0]) as file:
            assert hashlib.file_digest(file, "sha256").hexdigest() == digest(server)
    if args.output.exists():
        raise SystemExit("choose a new proof directory")
    args.output.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="u85-pair-") as td:
        work = Path(td)
        key = secrets.token_hex(24)
        keyfile = work / "local-key"
        keyfile.write_text(key)
        keyfile.chmod(0o600)
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(work), "XDG_CONFIG_HOME": str(work),
               "PYTHONPATH": str(ROOT / "src"), "OPENAI_COMPATIBLE_API_KEY": key,
               "LD_LIBRARY_PATH": str(server.parent), "PYTHONIOENCODING": "utf-8"}
        config = work / "config.toml"
        config.write_text('[base_urls]\n"openai-compatible" = "http://127.0.0.1:18089/v1"\n"lmstudio" = "http://127.0.0.1:18090/v1"\n')
        running = []
        try:
            for file, (_, alias, _), port in zip(files, MODELS, (18089, 18090), strict=True):
                log = (work / (alias + ".log")).open("wb")
                proc = subprocess.Popen([str(server), "-m", str(file), "--alias", alias,
                    "--host", "127.0.0.1", "--port", str(port), "-t", "4", "-c", "4096", "-np", "1",
                    "-ngl", "0", "--offline", "--reasoning", "off", "--no-webui",
                    "--no-webui-mcp-proxy", "--cors-origins", "localhost", "--api-key-file", str(keyfile)],
                    cwd=work, env=env, stdout=log, stderr=log)
                running.append((proc, log))
                with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, follow_redirects=False,
                                  headers={"Authorization": "Bearer " + key}, timeout=3) as client:
                    for _ in range(120):
                        if proc.poll() is not None:
                            raise RuntimeError("local server stopped")
                        try:
                            if any(row["id"] == alias for row in local_json(client, "GET", "/v1/models")["data"]):
                                break
                        except (httpx.HTTPError, ValueError, KeyError):
                            time.sleep(1)
                    else:
                        raise RuntimeError("local server not ready")
                print(alias, "ready", flush=True)
            members = ["openai-compatible:" + MODELS[0][1], "lmstudio:" + MODELS[1][1]]
            start = time.monotonic()
            proc = subprocess.run([sys.executable, "-B", "-m", "freefall.cli", "council",
                "--config", str(config), "--stdin", "--local-only", "--member", members[0],
                "--member", members[1], "--timeout", "150"], cwd=work, env=env, input=TASK.encode(),
                capture_output=True, timeout=765)
            elapsed = round(time.monotonic() - start, 3)
            receipt = parse(proc.stdout)
            assert receipt["task_sha256"] == hashlib.sha256(TASK.encode()).hexdigest()
            assert receipt["local_only"] is True
            assert receipt["execution_authorized"] is False and receipt["executed"] is False
            # Store only original synthetic task/receipt; no secrets or paths.
            write_json(args.output / "pair-receipt.json", receipt)
            measurement = {"task": TASK, "exit_code": proc.returncode, "elapsed_s": elapsed,
                           "members": members, "hosted_calls": 0, "model_actions": False,
                           "note": "Same U80 brief; different models/runtime configuration. Semantic sufficiency reviewed separately."}
            write_json(args.output / "pair-measurement.json", measurement)
            print(json.dumps(measurement, indent=2), flush=True)
        finally:
            for proc, log in reversed(running):
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(timeout=5)
                log.close()
            keyfile.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

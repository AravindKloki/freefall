"""Exercise the real CLI against one local synthetic metadata endpoint, not Ollama inference."""

import hashlib
import json
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def main():
    valid = {
        "name": "qwen3:4b",
        "model": "qwen3:4b",
        "size": 2497280256,
        "digest": "a" * 64,
        "details": {"format": "gguf", "parameter_size": "4.0B", "quantization_level": "Q4_K_M"},
    }
    other = dict(valid, name="smollm2:135m", model="smollm2:135m", size=100000000, digest="b" * 64)
    cloud = dict(valid, name="gemma:cloud", model="gemma:cloud", remote_host="https://example.invalid")
    alias = dict(valid, name="remote:latest", model="remote:latest", remote_model="cloud-model")
    raw = json.dumps({"models": [valid, other, cloud, alias]}).encode()
    rows = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            rows.append({"method": "GET", "path": self.path, "authorization_sent": "Authorization" in self.headers})
            assert self.path == "/api/tags"
            if len(rows) == 2:
                self.send_response(302)
                self.send_header("Location", "https://example.invalid/never-follow")
                self.end_headers()
                return
            body = raw if len(rows) == 1 else b'{"models":[],"models":[]}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 11434), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    try:
        thread.start()
        started = time.monotonic()
        results = []
        for expected in (0, 2, 2):
            p = subprocess.run(
                [sys.executable, "-I", "-B", "-m", "freefall.cli", "local-model-inventory"],
                capture_output=True,
                check=False,
                timeout=15,
            )
            assert p.returncode == expected, (p.returncode, p.stderr.decode()[:500])
            receipt = json.loads(p.stdout)
            assert (
                not receipt["model_requested"]
                and not receipt["download_requested"]
                and not receipt["execution_authorized"]
            )
            results.append(receipt)
        assert results[0]["response_sha256"] == hashlib.sha256(raw).hexdigest()
        assert [m["model"] for m in results[0]["models"]] == ["qwen3:4b", "smollm2:135m"]
        assert results[0]["excluded_count"] == 2
        assert all(r["status"] == "unavailable" and not r["models"] for r in results[1:])
        assert len(rows) == 3 and all(not r["authorization_sent"] for r in rows)
        proof = {
            "schema": "freefall.local-model-inventory-wire.u92",
            "actual_subprocesses": 3,
            "fixture_only": True,
            "local_http_requests": rows,
            "receipts": results,
            "elapsed_seconds": round(time.monotonic() - started, 3),
            "actual_ollama_or_model_inference": False,
            "external_request_observed": False,
            "paid_or_hosted_account_used": False,
        }
        Path(sys.argv[1]).write_text(json.dumps(proof, indent=2) + "\n")
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    main()

from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from freefall import cli, model_council


def pipe(monkeypatch, data):
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data), encoding="utf-8"))


def test_capabilities_never_load_config_or_provider(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_config", lambda *_: pytest.fail("loaded config"))
    monkeypatch.setattr(model_council, "convene", lambda *_: pytest.fail("called model"))
    assert cli.main(["council", "--capabilities"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["schema"] == "freefall.council.capabilities.v1" and result["stdin_utf8"] is True
    assert result["local_only_supported"] is True and result["execution_authorized"] is False


def test_stdin_preserves_multilingual_exact_task_hash(monkeypatch, capsys):
    task = "தமிழில் ஒரு திட்டம்\nKeep exact whitespace. "
    pipe(monkeypatch, task.encode())

    async def mock(text, specs, config, **kwargs):
        assert text == task and specs == ["ollama:qwen3:4b"]
        assert kwargs["hosted"] == kwargs["metered"] == []
        return {
            "task_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "recommended_plan": {"summary": "test"},
            "execution_authorized": False,
        }

    monkeypatch.setattr(model_council, "convene", mock)
    assert cli.main(["council", "--stdin", "--local-only"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["task_sha256"] == hashlib.sha256(task.encode()).hexdigest() and result["local_only"]


@pytest.mark.parametrize("data", [b"", b"   ", b"\xff", b"a\0b", b"\x1b[31m", b"a" * 6001, b"a" * 24001])
def test_invalid_pipe_fails_before_provider(monkeypatch, capsys, data):
    pipe(monkeypatch, data)
    monkeypatch.setattr(cli, "load_config", lambda *_: pytest.fail("loaded config"))
    assert cli.main(["council", "--stdin", "--local-only"]) == 2
    assert "error" in capsys.readouterr().err.lower()


@pytest.mark.parametrize(
    "extra",
    [
        ["--member", "chatgpt:"],
        ["--member", "deepseek:deepseek-flash"],
        ["--allow-hosted", "chatgpt:"],
        ["--allow-api", "gemini:flash"],
    ],
)
def test_local_only_rejects_hosted_members_and_permissions_first(monkeypatch, extra):
    monkeypatch.setattr(cli, "load_config", lambda *_: pytest.fail("loaded config"))
    assert cli.main(["council", "--stdin", "--local-only", *extra]) == 2


def test_text_stdin_capability_are_exclusive():
    with pytest.raises(SystemExit) as exc:
        cli.build_parser().parse_args(["council", "--stdin", "--text", "x"])
    assert exc.value.code == 2


def test_real_entrypoint_loopback_stdio_fixture(tmp_path):
    observed = []
    plan = {
        "summary": "Safe local proposal",
        "steps": ["Use a copy"],
        "checks": ["Verify output"],
        "risks": ["No user approval"],
    }

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            observed.append(json.loads(raw))
            body = (
                "data: "
                + json.dumps({"choices": [{"delta": {"content": json.dumps(plan)}, "finish_reason": "stop"}]})
                + "\n\ndata: [DONE]\n\n"
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = Thread(target=s.serve_forever, daemon=True)
    t.start()
    task = "தமிழ் task, keep spaces. "
    env = {k: v for k, v in os.environ.items() if not k.startswith("FREEFALL_") and not k.endswith("API_KEY")}
    env.update(
        HOME=str(tmp_path), USERPROFILE=str(tmp_path), FREEFALL_OLLAMA_BASE_URL=f"http://127.0.0.1:{s.server_port}/v1"
    )
    try:
        r = subprocess.run(
            [sys.executable, "-m", "freefall", "council", "--stdin", "--local-only", "--timeout", "5"],
            input=task.encode(),
            capture_output=True,
            env=env,
            timeout=20,
        )
    finally:
        s.shutdown()
        s.server_close()
        t.join(3)
    assert r.returncode == 0, r.stderr.decode(errors="replace")
    out = json.loads(r.stdout)
    assert out["local_only"] is True and out["task_sha256"] == hashlib.sha256(task.encode()).hexdigest()
    assert out["recommended_plan"] == plan and not out["execution_authorized"] and not out["executed"]
    assert len(observed) == 1 and json.loads(observed[0]["messages"][-1]["content"])["task"] == task

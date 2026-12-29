"""Installed-package self-test: local, synthetic, no model, screen or network."""
from __future__ import annotations

import base64
import hashlib
import importlib
import importlib.resources
import json
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def _require(condition, label):
    if not condition:
        raise RuntimeError(label)


def smoke():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from . import __version__, companion_auth, private_dir

    modules = (
        "companion_approval", "companion_worker", "companion_auth", "music_score",
        "blender_lookdev", "blender_glb", "structural_review", "document_copy",
        "game_project", "unity_project", "app_mcp", "motion_graphics", "motion_templates", "cinematic_previs", "story_planner",
        "news_discovery", "narration_mix", "creative_training", "creative_specialists", "windows_workflow",
    )
    for name in sorted(set(modules)):
        importlib.import_module("freefall." + name)
    # The data catalog files are needed by normal installed entry points.
    for filename in ("tested_models.json", "update_keys.json", "model_picks.json"):
        json.loads(importlib.resources.files("freefall").joinpath(filename).read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix="freefall-package-smoke-") as tmp:
        root = Path(tmp).resolve()
        workspace = root / "workspace"
        workspace.mkdir()
        directory = root / "pairing"
        private_dir.make_private_dir(directory)
        key = Ed25519PrivateKey.generate()
        public = key.public_key().public_bytes_raw()
        pairing = companion_auth.pair(workspace, directory, public.hex(), hashlib.sha256(public).hexdigest())
        args = [sys.executable, "-I", "-B", "-m", "freefall.companion_worker",
                "--workspace", str(workspace), "--auth-dir", str(directory)]
        inner = json.dumps({"version": 1, "request_id": "package-smoke", "action": "capabilities", "params": {}}).encode()
        stamp, nonce = int(time.time()), secrets.token_hex(32)
        # Encode the wire contract independently from the receiver.
        signature_input = (b"freefall-companion-request-v1\0" + bytes.fromhex(pairing["audience"])
                           + stamp.to_bytes(8, "big") + bytes.fromhex(nonce) + inner)
        envelope = json.dumps({"auth_version": 1, "audience": pairing["audience"], "issued_at": stamp,
                               "nonce": nonce, "request_b64": base64.b64encode(inner).decode("ascii"),
                               "signature": key.sign(signature_input).hex()}).encode()

        def invoke(data):
            completed = subprocess.run(args, input=data, capture_output=True, timeout=30, cwd=root)
            return completed.returncode, json.loads(completed.stdout)

        code, reply = invoke(envelope)
        _require(code == 0 and reply.get("status") == "done", "signed handshake failed")
        info = reply["result"]
        _require(info.get("request_authentication") == "ed25519-paired"
                 and info.get("render_requires_local_approval") is True
                 and info.get("screen_capture") is False
                 and info.get("network_listener") is False
                 and info.get("publishes_content") is False, "unexpected signed capability contract")
        for raw in (envelope, inner):
            code, reply = invoke(raw)
            _require(code == 2 and reply.get("status") == "rejected", "replay or unsigned handshake accepted")
        # Menu checks that a client file exists. An empty non-executable
        # fixture satisfies that check without starting a real native client.
        (root / "not-started.exe").touch()
        menu = subprocess.run([sys.executable, "-I", "-B", "-m", "freefall.windows_workflow",
                               "--client", str(root / "not-started.exe")],
                              input=b"q\n", capture_output=True, timeout=30, cwd=root)
        _require(menu.returncode == 0 and b"Preview a task" in menu.stdout
                 and b"Inspect Unreal project" in menu.stdout
                 and b"Edit exact paragraphs" in menu.stdout
                 and b"Review and export local creative training" in menu.stdout, "installed menu did not open and quit")

    return {"status": "passed", "freefall_version": __version__,
            "modules_imported": len(set(modules)), "catalogs_verified": 3,
            "signed_handshake": True, "replay_rejected": True, "unsigned_rejected": True,
            "menu_open_quit": True, "native_client_started": False, "network_used": False,
            "scope": "synthetic installed Python package smoke check"}


def main():
    try:
        result = smoke()
    except (OSError, ValueError, KeyError, TypeError, ImportError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Package smoke failed: {type(exc).__name__}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

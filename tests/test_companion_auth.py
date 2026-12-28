import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from freefall import companion_approval, companion_auth as auth, companion_worker as worker


@pytest.fixture
def pairing(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    directory = tmp_path / "pair"
    directory.mkdir(mode=0o700)
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes_raw()
    result = auth.pair(workspace, directory, public.hex(), hashlib.sha256(public).hexdigest())
    return workspace, directory, private, result["audience"]


def envelope(pair, request_id="req1", action="capabilities", params=None, stamp=None, nonce=None, key=None,
             audience=None, inner=None):
    _, _, private, bound = pair
    stamp = int(time.time()) if stamp is None else stamp
    audience = audience or bound
    nonce = nonce or secrets.token_hex(32)
    body = inner if inner is not None else json.dumps(
        {"version": 1, "request_id": request_id, "action": action, "params": params or {}}).encode()
    # Independent wire construction, not auth.signing_message.
    message = (b"freefall-companion-request-v1\0" + bytes.fromhex(audience)
               + stamp.to_bytes(8, "big") + bytes.fromhex(nonce) + body)
    return json.dumps({"auth_version": 1, "audience": audience, "issued_at": stamp,
                       "nonce": nonce, "request_b64": base64.b64encode(body).decode(),
                       "signature": (key or private).sign(message).hex()}).encode()


def invoke(pair, data, *extra):
    workspace, directory, *_ = pair
    run = subprocess.run([sys.executable, "-I", "-B", "-m", "freefall.companion_worker",
                          "--workspace", str(workspace), "--auth-dir", str(directory), *map(str, extra)],
                         input=data, capture_output=True, timeout=60)
    assert not run.stderr
    return run.returncode, json.loads(run.stdout)


def test_actual_worker_and_no_unsigned_fallback(pairing):
    raw = envelope(pairing)
    code, response = invoke(pairing, raw)
    assert code == 0
    assert response["result"]["request_authentication"] == "ed25519-paired"
    assert invoke(pairing, raw)[0] == 2
    assert invoke(pairing, envelope(pairing, request_id="REQ1"))[0] == 2
    unsigned = b'{"version":1,"request_id":"unsigned","action":"capabilities","params":{}}'
    assert invoke(pairing, unsigned)[0] == 2
    assert invoke(pairing, envelope(pairing, request_id="fresh"))[0] == 0


def test_invalid_signatures_envelopes_and_expiry(pairing):
    original = json.loads(envelope(pairing))
    updates = [
        {"signature": "0"*128}, {"nonce": "b"*64}, {"auth_version": True},
        {"request_b64": base64.b64encode(b"{}").decode()}, {"extra": "not allowed"},
    ]
    for data in updates:
        assert invoke(pairing, json.dumps({**original, **data}).encode())[0] == 2
    assert invoke(pairing, envelope(pairing, stamp=int(time.time())-auth.TTL))[0] == 2
    assert invoke(pairing, envelope(pairing, stamp=int(time.time())+120))[0] == 2
    assert invoke(pairing, envelope(pairing, key=Ed25519PrivateKey.generate()))[0] == 2
    assert invoke(pairing, envelope(pairing, audience="c"*64))[0] == 2
    assert invoke(pairing, b"x"*(auth.MAX_ENVELOPE+1))[0] == 2
    assert invoke(pairing, b'{"auth_version":1,"auth_version":1}')[0] == 2
    assert invoke(pairing, envelope(pairing, inner=b'{"version":1,"version":1}'))[0] == 2
    assert invoke(pairing, json.dumps(original).encode())[0] == 0


def test_nonce_replay_and_atomic_competition(pairing):
    workspace, directory, *_ = pairing
    nonce = secrets.token_hex(32)
    raw = envelope(pairing, nonce=nonce)

    def attempt(_):
        try:
            auth.read_authenticated(io.BytesIO(raw), workspace, directory, None, worker.read_request)
            return True
        except auth.AuthError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(16))) == 1
    assert invoke(pairing, envelope(pairing, request_id="req2", nonce=nonce))[0] == 2
    assert invoke(pairing, envelope(pairing, request_id="req2"))[0] == 0


def test_bound_workspace_and_ledger(pairing, tmp_path):
    workspace, directory, private, audience = pairing
    other = tmp_path / "other"
    other.mkdir()
    assert invoke((other, directory, private, audience), envelope(pairing))[0] == 2
    (directory / "requests.sqlite").unlink()
    assert invoke(pairing, envelope(pairing))[0] == 2
    assert not (directory / "requests.sqlite").exists()


def test_ledger_bound(pairing, monkeypatch):
    workspace, directory, *_ = pairing
    monkeypatch.setattr(auth, "MAX_REQUESTS", 1)
    auth.read_authenticated(io.BytesIO(envelope(pairing)), workspace, directory, None, worker.read_request)
    with pytest.raises(auth.AuthError, match="full"):
        auth.read_authenticated(io.BytesIO(envelope(pairing, request_id="new")), workspace, directory, None,
                                worker.read_request)
    with sqlite3.connect(directory / "requests.sqlite") as db:
        assert db.execute("SELECT count(*) FROM requests").fetchone()[0] == 1


def test_pair_local_confirmation_and_fingerprint(tmp_path):
    workspace, directory = tmp_path/"workspace", tmp_path/"pair"
    workspace.mkdir()
    directory.mkdir(mode=0o700)
    public = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
    cmd = [sys.executable, "-I", "-B", "-m", "freefall.companion_auth",
           "--workspace", str(workspace), "--auth-dir", str(directory), "--peer-public-key-hex", public.hex(),
           "--fingerprint-sha256", hashlib.sha256(public).hexdigest()]
    assert subprocess.run(cmd, capture_output=True, timeout=15).returncode != 0
    assert not list(directory.iterdir())
    with pytest.raises(auth.AuthError, match="fingerprint"):
        auth.pair(workspace, directory, public.hex(), "a"*64)
    run = subprocess.run([*cmd, "--confirm", "PAIR"], capture_output=True, timeout=15)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)["peer_public_key_sha256"] == hashlib.sha256(public).hexdigest()
    assert subprocess.run([*cmd, "--confirm", "PAIR"], capture_output=True, timeout=15).returncode != 0


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode test")
def test_public_store_fails_closed(pairing):
    _, directory, *_ = pairing
    directory.chmod(0o755)
    assert invoke(pairing, envelope(pairing))[0] == 2
    directory.chmod(0o700)
    (directory / "pairing.json").chmod(0o644)
    assert invoke(pairing, envelope(pairing))[0] == 2


def test_signed_failed_request_does_not_allow_manual_or_arbitrary_execution(pairing):
    job = {"job_id": "sample"}
    assert invoke(pairing, envelope(pairing, action="render_shorts", params=job))[0] == 2
    assert invoke(pairing, envelope(pairing, request_id="fresh"), "--approved-job", "sample")[0] == 2
    assert invoke(pairing, envelope(pairing, request_id="bad", action="run_script", params={"script": "x"}))[0] == 2
    assert invoke(pairing, envelope(pairing, request_id="bad"))[0] == 2


def test_signed_real_review_render_and_both_replay_guards(pairing, tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg required")
    workspace, directory, *_ = pairing
    approvals = tmp_path / "approvals"
    approvals.mkdir(mode=0o700)
    job = workspace / "jobs" / "sample"
    job.mkdir(parents=True)
    source = job / "source.mp4"
    subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=24",
                    "-t", "2", "-c:v", "libx264", "-threads", "2", str(source)], check=True, timeout=30)
    plan = {"source": "source.mp4", "rights": "owned", "rights_note": "Original synthetic test pattern",
            "audio_rights_confirmed": True, "made_for_kids": False, "contains_synthetic_media": False,
            "clips": [{"start": 0, "duration": 1, "title": "Test", "description": "Test"}]}
    (job / "plan.json").write_text(json.dumps(plan))
    args = ["--approval-dir", approvals, "--ffmpeg", ffmpeg, "--ffprobe", ffprobe]
    params = {"job_id": "sample"}
    code, review = invoke(pairing, envelope(pairing, request_id="review", action="review_shorts", params=params), *args)
    assert code == 0 and not review["result"]["rendered"]
    denied = envelope(pairing, request_id="denied", action="render_shorts", params=params)
    assert invoke(pairing, denied, *args)[0] == 2 and not (job / "output").exists()
    companion_approval.issue(workspace, approvals, "sample", review["result"]["manifest_sha256"],
                             review["result"]["source_sha256"])
    request = envelope(pairing, request_id="render", action="render_shorts", params=params)
    code, response = invoke(pairing, request, *args)
    assert code == 0, response
    clip = response["result"]["clips"][0]
    output = job / clip["file"]
    assert hashlib.sha256(output.read_bytes()).hexdigest() == clip["sha256"]
    assert not response["result"]["uploaded"]
    assert invoke(pairing, request, *args)[0] == 2
    assert invoke(pairing, envelope(pairing, request_id="newrender", action="render_shorts", params=params), *args)[0] == 2
    assert hashlib.sha256(output.read_bytes()).hexdigest() == clip["sha256"]
    assert (approvals / "sample.used").is_file()


def test_windows_acl_check_fails_closed_without_mutating(tmp_path, monkeypatch):
    from freefall import private_dir
    me = "S-1-5-21-1000"
    monkeypatch.setattr(private_dir, "_current_user_sid", lambda: me)
    monkeypatch.setattr(private_dir, "_read_security", lambda _p: (me, [(0, 0, private_dir.WRITE_RIGHTS, me)]))
    private_dir.require_private_windows_acl(tmp_path)
    for aces in (None, [(0, 0, 1, "S-1-1-0")], [(0, 0, private_dir.WRITE_RIGHTS, "S-1-1-0")]):
        monkeypatch.setattr(private_dir, "_read_security", lambda _p, aces=aces: (me, aces))
        with pytest.raises(PermissionError):
            private_dir.require_private_windows_acl(tmp_path)

    def unavailable(_path):
        raise OSError("mock native ACL failure")

    monkeypatch.setattr(private_dir, "_read_security", unavailable)
    with pytest.raises(OSError):
        private_dir.require_private_windows_acl(tmp_path)


def test_stale_after_ledger_lock(pairing, monkeypatch):
    workspace, directory, *_ = pairing
    stamp = int(time.time())
    signed = envelope(pairing, stamp=stamp)
    samples = iter([stamp, stamp + auth.TTL])
    monkeypatch.setattr(auth.time, "time", lambda: next(samples))
    with pytest.raises(auth.AuthError, match="expired before dispatch"):
        auth.read_authenticated(io.BytesIO(signed), workspace, directory, None, worker.read_request)
    with sqlite3.connect(directory / "requests.sqlite") as db:
        assert db.execute("SELECT count(*) FROM requests").fetchone()[0] == 0

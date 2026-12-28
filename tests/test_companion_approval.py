"""The local issuer is distinct from the untrusted request protocol."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
import subprocess
import sys

import pytest

from freefall import companion_approval as a

M, S = "a" * 64, "b" * 64


@pytest.fixture
def dirs(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    store = tmp_path / "approvals"
    store.mkdir(mode=0o700)
    return workspace, store


def test_local_cli(dirs):
    workspace, store = dirs
    cmd = [
        sys.executable,
        "-I",
        "-B",
        "-m",
        "freefall.companion_approval",
        "--workspace",
        str(workspace),
        "--approval-dir",
        str(store),
        "--job",
        "job",
        "--manifest-sha256",
        M,
        "--source-sha256",
        S,
    ]
    result = subprocess.run(cmd, capture_output=True, timeout=10)
    assert result.returncode != 0 and not (store / "job.json").exists()
    result = subprocess.run([*cmd, "--confirm", "APPROVE"], capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    a.consume(*dirs, "job", M, S)
    with pytest.raises(a.ApprovalError, match="consumed"):
        a.consume(*dirs, "job", M, S)


def test_changed_hash_never_consumes(dirs):
    a.issue(*dirs, "job", M, S)
    with pytest.raises(a.ApprovalError, match="changed"):
        a.consume(*dirs, "job", M, "c" * 64)
    assert not (dirs[1] / "job.used").exists()
    a.consume(*dirs, "job", M, S)


def test_expiration_and_clock_rollback(dirs, monkeypatch):
    monkeypatch.setattr(a.time, "time", lambda: 1000)
    a.issue(*dirs, "job", M, S)
    for stamp in (999, 1000 + a.TTL_SECONDS):
        monkeypatch.setattr(a.time, "time", lambda stamp=stamp: stamp)
        with pytest.raises(a.ApprovalError, match="expired"):
            a.consume(*dirs, "job", M, S)
    assert not (dirs[1] / "job.used").exists()


def test_concurrent_consumption(dirs):
    a.issue(*dirs, "job", M, S)

    def attempt(_):
        try:
            a.consume(*dirs, "job", M, S)
            return True
        except a.ApprovalError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(16))) == 1


def test_store_not_inside_workspace(dirs):
    workspace, _ = dirs
    inside = workspace / "approvals"
    inside.mkdir(mode=0o700)
    with pytest.raises(a.ApprovalError, match="separate"):
        a.issue(workspace, inside, "job", M, S)
    with pytest.raises(a.ApprovalError, match="separate"):
        a.issue(workspace, workspace.parent, "job", M, S)


@pytest.mark.skipif(os.name != "posix", reason="POSIX modes only")
def test_public_store_denied(dirs):
    dirs[1].chmod(0o755)
    with pytest.raises(a.ApprovalError, match="private"):
        a.issue(*dirs, "job", M, S)


def test_no_overwrite_or_other_workspace(dirs, tmp_path):
    a.issue(*dirs, "job", M, S)
    original = (dirs[1] / "job.json").read_bytes()
    with pytest.raises(a.ApprovalError, match="already exists"):
        a.issue(*dirs, "job", M, "c" * 64)
    assert (dirs[1] / "job.json").read_bytes() == original
    other = tmp_path / "other"
    other.mkdir()
    with pytest.raises(a.ApprovalError, match="changed"):
        a.consume(other, dirs[1], "job", M, S)


def test_malformed_or_missing_receipt(dirs):
    with pytest.raises(a.ApprovalError, match="valid"):
        a.consume(*dirs, "job", M, S)
    (dirs[1] / "job.json").write_text(json.dumps({"version": True}))
    with pytest.raises(a.ApprovalError, match="Invalid"):
        a.consume(*dirs, "job", M, S)


def test_store_alias_denied(dirs, tmp_path):
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(dirs[1], target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlinks unavailable")
    with pytest.raises(a.ApprovalError, match="separate"):
        a.issue(dirs[0], alias, "job", M, S)

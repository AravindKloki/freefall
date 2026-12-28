"""Test the local companion process itself, without network or live PC control."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

import pytest

from freefall import companion_approval as approval
from freefall import companion_worker as worker
from freefall import youtube_workflow as yt


def invoke(action, params, *args, raw=None, request_id="req-1", timeout=60):
    data = {"version": 1, "request_id": request_id, "action": action, "params": params}
    run = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "freefall.companion_worker", *map(str, args)],
        input=raw if raw is not None else json.dumps(data).encode(),
        capture_output=True,
        timeout=timeout,
    )
    assert not run.stderr, run.stderr
    return run.returncode, json.loads(run.stdout)


def test_installed_style_handshake():
    code, reply = invoke("capabilities", {})
    assert code == 0 and reply["request_id"] == "req-1" and reply["status"] == "done"
    assert reply["result"]["protocol"] == 1
    assert not reply["result"]["network_listener"] and not reply["result"]["publishes_content"]
    assert reply["result"]["local_approval_store"] == "expiring-single-use"


@pytest.mark.parametrize(
    "raw",
    [
        b"{}",
        b'{"version":1,"version":1,"request_id":"r","action":"capabilities","params":{}}',
        b'{"version":true,"request_id":"r","action":"capabilities","params":{}}',
        b"x" * (worker.MAX_REQUEST + 1),
        b'{ "version": 1, "request_id": "bad/path", "action": "capabilities", "params": {} }',
    ],
)
def test_bad_requests(raw):
    code, reply = invoke("capabilities", {}, raw=raw)
    assert code == 2 and reply["status"] == "rejected"


@pytest.mark.parametrize(
    "action,params",
    [
        ("run_script", {"script": "evil.py"}),
        ("open_url", {"url": "https://example.com"}),
        ("render_shorts", {"job_id": "abc", "approved": True}),
        ("capabilities", {"args": ["--help"]}),
    ],
)
def test_no_general_remote_execution(action, params):
    code, reply = invoke(action, params)
    assert code == 2 and reply["status"] == "rejected"


@pytest.fixture
def job(tmp_path):
    folder = tmp_path / "workspace" / "jobs" / "sample"
    folder.mkdir(parents=True)
    (folder / "source.mp4").write_bytes(b"placeholder")
    (folder / "plan.json").write_text(
        json.dumps(
            {
                "source": "source.mp4",
                "rights": "owned",
                "rights_note": "Synthetic test",
                "audio_rights_confirmed": True,
                "made_for_kids": False,
                "contains_synthetic_media": False,
                "clips": [{"start": 0, "duration": 1, "title": "Test", "description": "Synthetic test"}],
            }
        ),
        encoding="utf-8",
    )
    return folder


def test_review_is_not_approval(job):
    root = job.parent.parent
    code, reply = invoke("review_shorts", {"job_id": "sample"}, "--workspace", root)
    assert code == 0 and reply["result"]["manifest_sha256"] == yt.sha256(job / "plan.json")
    assert not reply["result"]["rendered"] and not (job / "output").exists()
    code, reply = invoke("render_shorts", {"job_id": "sample"}, "--workspace", root)
    assert code == 2 and "approval" in reply["error"] and not (job / "output").exists()


@pytest.mark.parametrize("job_id", ["../sample", "C:\\example", "a&echo", "NUL", "sample/a"])
def test_invalid_job(job, job_id):
    code, reply = invoke("review_shorts", {"job_id": job_id}, "--workspace", job.parent.parent)
    assert code == 2 and "identifier" in reply["error"]


def test_source_alias_rejected(job, tmp_path):
    source = job / "source.mp4"
    source.unlink()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"secret")
    try:
        source.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    code, reply = invoke("review_shorts", {"job_id": "sample"}, "--workspace", job.parent.parent)
    assert code == 2 and "aliases" in reply["error"]
    assert "secret" not in str(reply)


def approval_args(job):
    return [
        "--workspace",
        job.parent.parent,
        "--approved-job",
        "sample",
        "--approved-manifest-sha256",
        yt.sha256(job / "plan.json"),
        "--approved-source-sha256",
        yt.sha256(job / "source.mp4"),
    ]


def test_changed_source_denied(job):
    args = approval_args(job)
    (job / "source.mp4").write_bytes(b"replaced")
    code, reply = invoke("render_shorts", {"job_id": "sample"}, *args, "--ffmpeg", "unused", "--ffprobe", "unused")
    assert code == 2 and "changed" in reply["error"] and not (job / "output").exists()


@pytest.mark.parametrize("use_store", [False, True])
def test_actual_approved_job_and_no_duplicate(job, use_store, tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg required")
    source = job / "source.mp4"
    source.unlink()
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24",
            "-t",
            "2",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            str(source),
        ],
        check=True,
        timeout=30,
    )
    if use_store:
        root = job.parent.parent
        store = root.parent / (root.name + "-approvals")
        store.mkdir(mode=0o700)
        approval.issue(root, store, "sample", yt.sha256(job / "plan.json"), yt.sha256(source))
        args = ["--workspace", root, "--approval-dir", store, "--ffmpeg", ffmpeg, "--ffprobe", ffprobe]
    else:
        args = [*approval_args(job), "--ffmpeg", ffmpeg, "--ffprobe", ffprobe]
    code, reply = invoke("render_shorts", {"job_id": "sample"}, *args)
    assert code == 0, reply
    assert reply["result"]["rendered"] and not reply["result"]["uploaded"]
    clip = reply["result"]["clips"][0]
    file = job / clip["file"]
    assert yt.sha256(file) == clip["sha256"]
    assert (job / "output" / "review.json").is_file()
    code, reply = invoke("render_shorts", {"job_id": "sample"}, *args)
    assert code == (2 if use_store else 1) and reply["status"] == ("rejected" if use_store else "failed")
    assert yt.sha256(file) == clip["sha256"]


def test_background_snapshot_hash_binding(job, tmp_path):
    bed = job / "effect.wav"
    bed.write_bytes(b"fixture, not actual audio")
    data = json.loads((job / "plan.json").read_text())
    data["background_audio"] = {
        "file": bed.name,
        "sha256": yt.sha256(bed),
        "rights": "owned",
        "rights_note": "Fixture",
        "gain_db": -22,
    }
    (job / "plan.json").write_text(json.dumps(data))
    code, result = invoke("review_shorts", {"job_id": "sample"}, "--workspace", job.parent.parent)
    assert code == 0 and result["result"]["manifest_sha256"] == yt.sha256(job / "plan.json")
    args = approval_args(job)
    bed.write_bytes(b"mutated")
    code, result = invoke("render_shorts", {"job_id": "sample"}, *args, "--ffmpeg", "unused", "--ffprobe", "unused")
    assert code != 0 and not (job / "output").exists()


def test_approved_background_on_silent_source(job):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg required")
    source = job / "source.mp4"
    source.unlink()
    bed = job / "effect.wav"
    subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=320x180:rate=24",
            "-t",
            "2",
            "-c:v",
            "libx264",
            "-threads",
            "2",
            str(source),
        ],
        check=True,
        timeout=30,
    )
    subprocess.run(
        [ffmpeg, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=700:sample_rate=48000", "-t", "0.5", str(bed)],
        check=True,
        timeout=30,
    )
    data = json.loads((job / "plan.json").read_text())
    data["background_audio"] = {
        "file": bed.name,
        "sha256": yt.sha256(bed),
        "rights": "owned",
        "rights_note": "Synthetic tone",
        "gain_db": -22,
    }
    data["contact_sheet"] = True
    (job / "plan.json").write_text(json.dumps(data))
    code, reply = invoke(
        "render_shorts", {"job_id": "sample"}, *approval_args(job), "--ffmpeg", ffmpeg, "--ffprobe", ffprobe
    )
    assert code == 0, reply
    receipt = json.loads((job / "output" / "review.json").read_text())
    assert receipt["background_audio"]["sha256"] == yt.sha256(bed)
    from pathlib import Path

    assert yt.probe(Path(ffprobe), job / reply["result"]["clips"][0]["file"])["audio"]

    clip = reply["result"]["clips"][0]
    assert yt.sha256(job / clip["contact_sheet_file"]) == clip["contact_sheet_sha256"]


def test_remote_cannot_select_approval_store(job):
    code, response = invoke(
        "render_shorts", {"job_id": "sample", "approval_dir": "anything"}, "--workspace", job.parent.parent
    )
    assert code == 2 and response["status"] == "rejected"


def test_store_approval_mutation_denied(job, tmp_path):
    root = job.parent.parent
    store = tmp_path / "approvals"
    store.mkdir(mode=0o700)
    approval.issue(root, store, "sample", yt.sha256(job / "plan.json"), yt.sha256(job / "source.mp4"))
    (job / "source.mp4").write_bytes(b"changed")
    args = ["--workspace", root, "--approval-dir", store, "--ffmpeg", "unused", "--ffprobe", "unused"]
    code, response = invoke("render_shorts", {"job_id": "sample"}, *args)
    assert code == 2 and "changed" in response["error"]
    assert not (store / "sample.used").exists() and not (job / "output").exists()
    code, response = invoke("render_shorts", {"job_id": "sample"}, *args, "--approved-job", "sample")
    assert code == 2 and "one local approval" in response["error"]

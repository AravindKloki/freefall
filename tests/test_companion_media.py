"""End-to-end local subprocess motion/timeline approvals, no remote server."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PIL import Image

from freefall import companion_approval as approval
from freefall import youtube_workflow as yt
from test_companion_worker import invoke


def key(frame, x, y):
    return dict(frame=frame, x=x, y=y, scale=1, rotation=0, opacity=1, ease="smooth")


def create_motion(root: Path, name="motion", *, fmt="vertical-hd"):
    folder = root / "jobs" / name
    folder.mkdir(parents=True)
    tile = folder / "tile.png"
    Image.new("RGB", (100, 60), (36, 206, 186)).save(tile)
    asset = dict(file=tile.name, sha256=yt.sha256(tile), rights="owned", rights_note="Synthetic original fixture")
    fps = 60 if fmt.endswith("-hd") else 30
    data = dict(
        version=1,
        format=fmt,
        frames=fps,
        background="#102534",
        layers=[
            dict(
                kind="rect",
                width=320,
                height=170,
                radius=12,
                color="#E2CC55",
                keyframes=[key(0, 540, 250), key(fps - 1, 540, 1100)],
            ),
            dict(
                kind="image", width=240, height=140, asset=asset, keyframes=[key(0, 320, 320), key(fps - 1, 760, 950)]
            ),
        ],
    )
    (folder / "plan.json").write_text(json.dumps(data), encoding="utf-8")
    return folder


def local_args(root, store, ffmpeg, ffprobe):
    return ["--workspace", root, "--approval-dir", store, "--ffmpeg", ffmpeg, "--ffprobe", ffprobe]


def review(root, job, kind):
    code, reply = invoke("review_" + kind, {"job_id": job}, "--workspace", root)
    assert code == 0, reply
    result = reply["result"]
    assert result["ready_for_local_review"] and not result["rendered"]
    assert result["source_sha256"] == result["asset_set_sha256"]
    return result


def test_new_capabilities_and_no_remote_path_or_approval():
    code, reply = invoke("capabilities", {})
    assert code == 0
    result = reply["result"]
    assert {"review_motion", "render_motion", "review_timeline", "render_timeline"} <= set(result["actions"])
    assert "vertical-hd" in result["motion_timeline_profiles"]
    assert result["editorial_framings"] == ["fit", "center-crop", "guided-crop"]
    assert not result["network_listener"] and not result["screen_capture"]
    for action, params in [
        ("render_motion", {"job_id": "x", "approved": True}),
        ("review_timeline", {"job_id": "x", "path": "C:/secret"}),
        ("render_timeline", {"job_id": "../x"}),
    ]:
        code, reply = invoke(action, params)
        assert code == 2 and reply["status"] == "rejected"


def test_review_asset_mutation_and_no_alias(tmp_path):
    root = tmp_path / "workspace"
    job = create_motion(root, fmt="vertical")
    receipt = review(root, "motion", "motion")
    assert receipt["asset_count"] == 1
    args = [
        "--workspace",
        root,
        "--approved-job",
        "motion",
        "--approved-manifest-sha256",
        receipt["manifest_sha256"],
        "--approved-source-sha256",
        receipt["source_sha256"],
        "--ffmpeg",
        "unused",
        "--ffprobe",
        "unused",
    ]
    (job / "tile.png").write_bytes(b"changed")
    code, reply = invoke("render_motion", {"job_id": "motion"}, *args)
    assert code != 0 and not (job / "output").exists()
    (job / "tile.png").unlink()
    outside = tmp_path / "outside.png"
    Image.new("RGB", (100, 60), "red").save(outside)
    try:
        (job / "tile.png").symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation unavailable")
    code, reply = invoke("review_motion", {"job_id": "motion"}, "--workspace", root)
    assert code != 0 and "outside" not in str(reply)


def test_motion_and_editorial_actual_hd_approval_chain(tmp_path):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg required")
    root = tmp_path / "workspace"
    job = create_motion(root)
    store = tmp_path / "private-approvals"
    store.mkdir(mode=0o700)
    mr = review(root, "motion", "motion")
    assert (mr["width"], mr["height"], mr["fps"], mr["frames"]) == (1080, 1920, 60, 60)
    assert not (job / "output").exists()
    code, reply = invoke("render_motion", {"job_id": "motion"}, *local_args(root, store, ffmpeg, ffprobe))
    assert code == 2 and not (job / "output").exists()
    approval.issue(root, store, "motion", mr["manifest_sha256"], mr["source_sha256"])
    code, reply = invoke("render_motion", {"job_id": "motion"}, *local_args(root, store, ffmpeg, ffprobe))
    assert code == 0, reply
    m = reply["result"]
    clip = job / m["file"]
    assert m["rendered"] and not m["uploaded"] and m["fps"] == 60 and m["frames"] == 60
    assert m["sha256"] == yt.sha256(clip)
    assert m["contact_sheet_sha256"] == yt.sha256(job / m["contact_sheet_file"])
    code, _ = invoke("render_motion", {"job_id": "motion"}, *local_args(root, store, ffmpeg, ffprobe))
    assert code == 2 and yt.sha256(clip) == m["sha256"]

    timeline = root / "jobs" / "timeline"
    timeline.mkdir()
    shutil.copyfile(clip, timeline / "clip.mp4")
    asset = dict(file="clip.mp4", sha256=m["sha256"], rights="owned", rights_note="Original rendered fixture")
    shots = [
        dict(
            asset=asset,
            start_frame=0,
            frames=40,
            transition_frames=0,
            framing="guided-crop",
            crop_keyframes=[{"frame": 0, "x": 0, "y": 500}, {"frame": 39, "x": 1000, "y": 500}],
            grade="neutral",
            purpose="opening",
        ),
        dict(
            asset=asset,
            start_frame=20,
            frames=40,
            transition_frames=10,
            transition_style="diagonal",
            framing="fit",
            grade="neutral",
            purpose="detail",
        ),
    ]
    (timeline / "plan.json").write_text(json.dumps(dict(version=1, format="vertical-hd", shots=shots, narration=None)))
    tr = review(root, "timeline", "timeline")
    assert tr["asset_count"] == 1 and tr["frames"] == 70 and tr["source_sha256"] != mr["source_sha256"]
    code, reply = invoke(
        "render_timeline",
        {"job_id": "timeline"},
        "--workspace",
        root,
        "--approved-job",
        "timeline",
        "--approved-manifest-sha256",
        tr["manifest_sha256"],
        "--approved-source-sha256",
        mr["source_sha256"],
        "--ffmpeg",
        ffmpeg,
        "--ffprobe",
        ffprobe,
    )
    assert code == 2 and not (timeline / "output").exists()
    approval.issue(root, store, "timeline", tr["manifest_sha256"], tr["source_sha256"])
    code, reply = invoke("render_timeline", {"job_id": "timeline"}, *local_args(root, store, ffmpeg, ffprobe))
    assert code == 0, reply
    t = reply["result"]
    assert (t["width"], t["height"], t["fps"], t["frames"]) == (1080, 1920, 60, 70)
    assert yt.sha256(timeline / t["file"]) == t["sha256"]
    assert yt.sha256(timeline / t["contact_sheet_file"]) == t["contact_sheet_sha256"]
    assert yt.sha256(clip) == m["sha256"]
    timeline_receipt = json.loads((timeline / "output" / "review.json").read_text())
    assert timeline_receipt["shots"][0]["crop_keyframes"] == shots[0]["crop_keyframes"]
    assert timeline_receipt["shots"][0]["crop_source_pixels"] == [1080, 1920]


def test_snapshot_open_detects_replacement_before_read(tmp_path, monkeypatch):
    import os
    from freefall import companion_media

    path = tmp_path / "asset.png"
    replacement = tmp_path / "replacement.png"
    path.write_bytes(b"approved")
    replacement.write_bytes(b"unreviewed")
    actual_open = os.open

    def replace_then_open(name, flags, *args, **kwargs):
        if Path(name) == path:
            os.replace(replacement, path)
        return actual_open(name, flags, *args, **kwargs)

    monkeypatch.setattr(companion_media.os, "open", replace_then_open)
    with pytest.raises(ValueError, match="identity changed"):
        with companion_media.verified_open(path) as source:
            pytest.fail(f"Unexpected access: {source}")

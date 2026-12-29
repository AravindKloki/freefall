"""Synthetic-only U86 proof; no model request, user media or real approval.

Independently selects the exact three-shot timing specification used by U85;
checks it separately, prepares the existing source-bound handoff, and issues
an isolated development-only permit for this original solid-color fixture.
This script is not part of the production command or an approval mechanism
available to models.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from freefall import companion_approval as ca  # noqa: E402
from freefall import companion_media as cm  # noqa: E402
from freefall import cutter_handoff as ch  # noqa: E402
from freefall import specialist_proposal as sp  # noqa: E402


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return sha(path)


def run_cli(args, expected=0):
    env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(ROOT / "src"),
           "HOME": str(ROOT), "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.run([sys.executable, "-B", "-m", "freefall.cli", *args],
                          capture_output=True, check=False, env=env)
    assert proc.returncode == expected, proc.stderr.decode(errors="replace")
    return json.loads(proc.stdout)


def refused(fn, *args):
    try:
        fn(*args)
    except ca.ApprovalError:
        return True
    return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--original-work", type=Path, required=True)
    p.add_argument("--proof", type=Path, required=True)
    a = p.parse_args()
    proof = a.proof.resolve()
    proof.mkdir(parents=True, exist_ok=False)
    reviewed = ROOT / "benchmarks/local-model-u85/three_shot_dissolves.json"
    original = a.original_work.resolve(strict=True)
    assert (original / reviewed.name).read_bytes() == reviewed.read_bytes()
    request = json.loads(reviewed.read_bytes())
    assert [r["id"] for r in request["clips"]] == ["green", "yellow", "cyan"]
    assert request["target_frames"] == 78
    ffmpeg = Path(shutil.which("ffmpeg")).resolve()
    ffprobe = Path(shutil.which("ffprobe")).resolve()

    with tempfile.TemporaryDirectory(prefix="u86-original-only-") as td:
        work = Path(td).resolve()
        job = work / "job"
        job.mkdir()
        approvals = work / "fixture-only-approvals"
        approvals.mkdir(mode=0o700)
        inp = job / "input.json"
        inp.write_bytes(reviewed.read_bytes())
        input_hash = sha(inp)
        mapping = {"assets": {}, "narration": None}
        originals = {}
        for clip in request["clips"]:
            name = clip["id"] + ".mp4"
            source = original / name
            assert not source.is_symlink() and sha(source) == clip["sha256"]
            originals[name] = clip["sha256"]
            shutil.copyfile(source, job / name)
            mapping["assets"][clip["id"]] = {"file": name, "sha256": clip["sha256"], "rights": "owned",
                "rights_note": "Original synthetic solid-color fixture generated locally by U85; no external source."}
        map_path = job / "asset-map.json"
        map_hash = write(map_path, mapping)

        # This exact specification is selected by the independent synthetic
        # fixture, not inferred from prose or attributed to a real human.
        req = job / "requirements.json"
        req_hash = write(req, {"schema": "freefall.cutter.constraints.v1", "input_sha256": input_hash,
            "shots": [{"source_id": color, "start_frame": None, "frames": 30, "transition_frames": overlap,
                       "transition_style": style, "framing": "fit", "grade": "neutral"}
                      for color, overlap, style in (("green", 0, "cut"), ("yellow", 6, "dissolve"),
                                                   ("cyan", 6, "dissolve"))]})
        out = job / "candidate.json"
        common = ["--input", str(inp), "--input-sha256", input_hash, "--requirements", str(req),
                  "--requirements-sha256", req_hash]
        start = time.monotonic()
        compiled = run_cli(["cutter-constraints", "compile", *common, "--output", str(out)])
        compile_time = round(time.monotonic() - start, 3)
        checked = run_cli(["cutter-constraints", "check", *common, "--candidate", str(out),
                           "--candidate-sha256", sha(out)])
        assert compiled["constraints_valid"] and checked["constraints_valid"]
        assert not compiled["human_approved"] and not checked["execution_authorized"]
        production = sp.review("cutter", inp, out, input_hash)
        assert production == compiled["contract_review"] == checked["contract_review"]
        rpath = job / "independent-review.json"
        write(rpath, production)
        # Deliberately construct a contract-valid but semantically wrong
        # permutation. This is not an actual model answer.
        bad = json.loads(out.read_bytes())
        bad["shots"][1]["source_id"], bad["shots"][2]["source_id"] = "cyan", "yellow"
        bad_path = job / "wrong-order.json"
        bad_hash = write(bad_path, bad)
        wrong = run_cli(["cutter-constraints", "check", *common, "--candidate", str(bad_path),
                         "--candidate-sha256", bad_hash], 2)
        assert wrong["contract_valid"] and not wrong["constraints_valid"]

        prepared = job / "prepared.json"
        handoff = ch.prepare(inp, out, rpath, map_path, prepared, input_sha256=input_hash,
                             pair_sha256=production["pair_sha256"], mapping_sha256=map_hash, ffprobe=ffprobe)
        assert handoff["source_bytes_verified"] and handoff["frames"] == 78 and handoff["fps"] == 30
        assert not handoff["human_approved"] and not handoff["approved_to_render"]
        raw_manifest = prepared.read_bytes()
        manifest = json.loads(raw_manifest)
        shots = manifest["shots"]
        assert [s["asset"]["file"] for s in shots] == ["green.mp4", "yellow.mp4", "cyan.mp4"]
        assert [s["frames"] for s in shots] == [30, 30, 30]
        assert [s["transition_frames"] for s in shots] == [0, 6, 6]
        assert manifest["narration"] is None

        snapshot = work / "snapshot"
        snapshot.mkdir()
        hashes, info = cm.snapshot(job, snapshot, raw_manifest, manifest, "timeline")
        assert hashes == (handoff["manifest_sha256"], handoff["asset_set_sha256"])
        assert info["frames"] == 78
        jid = "u86-synthetic-development-test"
        missing = refused(ca.consume, job, approvals, jid, *hashes)
        assert missing
        ca.issue(job, approvals, jid, *hashes)
        stale_hash = ("0" * 64 if hashes[0] != "0" * 64 else "1" * 64, hashes[1])
        stale = refused(ca.consume, job, approvals, jid, *stale_hash)
        assert stale
        ca.consume(job, approvals, jid, *hashes)
        replay = refused(ca.consume, job, approvals, jid, *hashes)
        assert replay
        start = time.monotonic()
        render = cm.render(job, snapshot, "timeline", hashes, ffmpeg, ffprobe)
        render_time = round(time.monotonic() - start, 3)
        movie = job / render["file"]
        data = json.loads(subprocess.check_output([str(ffprobe), "-v", "error", "-count_frames",
            "-show_streams", "-of", "json", str(movie)]))
        streams = data["streams"]
        assert len(streams) == 1 and streams[0]["codec_type"] == "video"
        video = streams[0]
        assert int(video["nb_read_frames"]) == 78 and video["avg_frame_rate"] == "30/1"
        assert int(video["width"]) == 1280 and int(video["height"]) == 720
        duration = float(video["duration"])
        assert abs(duration - 2.6) < 0.001
        sampled = subprocess.check_output([str(ffmpeg), "-v", "error", "-i", str(movie), "-vf",
            "scale=1:1,format=rgb24", "-f", "rawvideo", "-"])
        assert len(sampled) == 78 * 3
        rgb = [list(sampled[i:i + 3]) for i in range(0, len(sampled), 3)]
        # Actual observed colors, allowing codec/color conversion rounding.
        def is_green(v):
            return v[0] < 15 and 100 <= v[1] <= 150 and v[2] < 15

        def is_yellow(v):
            return v[0] > 235 and v[1] > 235 and v[2] < 20

        def is_cyan(v):
            return v[0] < 20 and v[1] > 235 and v[2] > 235
        assert all(is_green(x) for x in rgb[:22])
        assert all(is_yellow(x) for x in rgb[32:46])
        assert all(is_cyan(x) for x in rgb[56:])
        # Both transition interiors visibly contain mixed colors.
        assert 15 < rgb[27][0] < 240 and 110 < rgb[27][1] < 240 and rgb[27][2] < 25
        assert 15 < rgb[51][0] < 240 and rgb[51][1] > 230 and 15 < rgb[51][2] < 240
        assert all(sha(original / name) == expected and sha(job / name) == expected for name, expected in originals.items())
        result = {"schema": "freefall.cutter-constraints-u86.fixture.v1", "input_sha256": input_hash,
                  "requirements_sha256": req_hash, "candidate_sha256": sha(out), "constraint_pair_sha256": compiled["constraint_pair_sha256"],
                  "contract_pair_sha256": production["pair_sha256"], "compile_cli_seconds": compile_time,
                  "three_shot_exact": True, "contract_valid_wrong_order_rejected": True,
                  "manifest_sha256": hashes[0], "asset_set_sha256": hashes[1], "source_hashes_unchanged": originals,
                  "missing_approval_refused": missing, "stale_approval_refused": stale, "replay_refused": replay,
                  "development_fixture_only_permit": True, "human_approval_claimed": False,
                  "render_seconds": render_time, "decoded_frames": 78, "duration_seconds": duration,
                  "fps": 30, "width": 1280, "height": 720, "audio_streams": 0,
                  "pure_green_initial_hold": True, "pure_yellow_middle_hold": True, "pure_cyan_final_hold": True,
                  "sample_frames": {str(i): rgb[i] for i in (0, 23, 27, 35, 47, 51, 60, 77)},
                  "both_dissolve_interiors_mixed": True, "output_sha256": sha(movie),
                  "model_calls": 0, "hosted_calls": 0, "uploaded": False}
        for filename, content in [("compiled-receipt.json", compiled), ("verified-receipt.json", checked),
                                  ("wrong-order-rejection.json", wrong), ("handoff.json", handoff),
                                  ("fixture-render-proof.json", result)]:
            write(proof / filename, content)
        for source, name in [(inp, "input.json"), (req, "requirements.json"), (out, "candidate.json"),
                             (rpath, "independent-review.json"), (map_path, "asset-map.json"), (prepared, "prepared-timeline.json"),
                             (job / "output" / "review.json", "render-review.json")]:
            shutil.copyfile(source, proof / name)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

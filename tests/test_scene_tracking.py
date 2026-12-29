"""Exact-frame hard-cut proposals and independent model/tracker integration."""

import json
import os
import shutil
from pathlib import Path

import pytest

from freefall import editorial_timeline as ed
from freefall import scene_tracking as st
from freefall import youtube_workflow as yt


def test_cut_exact_boundary_and_no_static_motion_cut():
    np = pytest.importorskip("numpy")
    a = np.full((64, 64, 3), 25, np.uint8)
    b = np.full((64, 64, 3), 220, np.uint8)
    frames = [a.copy() for _ in range(20)] + [b.copy() for _ in range(20)]
    for i in range(20):
        frames[i][20:24, i : i + 4, :] = 170
    cuts = st._cuts(np.asarray(frames).tobytes(), 40)
    assert [r["frame"] for r in cuts] == [20]
    spans, reason = st._segments(cuts, 40, 7, 30)
    assert not reason and [s["start_frame"] for s in spans] == [7, 27]
    assert [s["frames"] for s in spans] == [20, 20]
    with pytest.raises(ValueError, match="Decoded"):
        st._cuts(b"short", 40)


def test_rapid_and_excessive_cuts_withheld():
    assert st._segments([{"frame": 5}], 50, 2, 30)[1]
    assert st._segments([{"frame": i} for i in (20, 40, 60, 80)], 100, 2, 30)[1]


def test_neighboring_transition_and_shot_limit():
    plan = {"shots": [{}, {"transition_frames": 8}]}
    spans = [{"frames": 15}, {"frames": 15}]
    assert st._scope({"transition_frames": 0}, plan, 0, spans)
    assert st._scope({"transition_frames": 6}, {"shots": [{}]}, 0, spans)
    assert st._scope({"transition_frames": 0}, {"shots": [{"transition_frames": 0}] * ed.MAX_SHOTS}, 0, spans)


def test_invalid_category_before_access():
    with pytest.raises(ValueError, match="object class"):
        st.propose(Path("not-a-plan"), 0, "not-supported", Path("model"), Path("ffmpeg"), Path("ffprobe"))


@pytest.mark.parametrize("name", ["cut-both", "cut-missing", "rapid-cut"])
def test_actual_cut_scene(name, tmp_path):
    folder = os.environ.get("FREEFALL_SCENE_FIXTURES")
    model = os.environ.get("FREEFALL_YOLOX_MODEL")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not folder or not model or not ffmpeg or not ffprobe:
        pytest.skip("Select exact local reviewed model and scene test sources")
    root = Path(folder)
    plan = root / (name + ".json")
    original = yt.sha256(plan)
    result = st.propose(plan, 0, "car", Path(model), Path(ffmpeg), Path(ffprobe))
    assert not result["auto_applied"] and result["manifest_sha256"] == original == yt.sha256(plan)
    if name == "rapid-cut":
        assert result["status"] == "manual-review-required"
        assert [r["frame"] for r in result["cut_candidates"]] == [3]
        assert not result["replacement_shots"]
        assert "subminimum" in result["reason"]
    else:
        assert [r["frame"] for r in result["cut_candidates"]] == [23]
        assert [r["start_frame"] for r in result["segments"]] == [2, 25]
        assert [r["frames"] for r in result["segments"]] == [23, 27]
        assert result["segments"][0]["detection"]["tracked_frames"] == 23
        if name == "cut-both":
            assert result["status"] == "candidate", result
            assert result["segments"][1]["detection"]["tracked_frames"] == 27
            assert [r["start_frame"] for r in result["replacement_shots"]] == [2, 25]
            assert result["replacement_shots"][1]["transition_style"] == "cut"
            # Explicitly render a freshly reviewed combination.
            data = json.loads(plan.read_text())
            source = root / (name + ".mp4")
            shutil.copyfile(source, tmp_path / source.name)
            data["shots"] = result["replacement_shots"] + data["shots"][1:]
            next_plan = tmp_path / "reviewed.json"
            next_plan.write_text(json.dumps(data))
            render = ed.render(next_plan, tmp_path / "out", Path(ffmpeg), Path(ffprobe))
            assert render["frames"] == 65 and render["shots"][1]["timeline_start_frame"] == 23
        else:
            assert result["status"] == "manual-review-required"
            assert result["segments"][1]["detection"]["seed_box_source_pixels"] is None
            assert result["replacement_shots"] is None


def test_scene_menu_cancel(monkeypatch, capsys):
    from freefall.windows_workflow import scene_tracking_menu

    answers = iter(["timeline.json", "0", "car", "model.onnx", "ffmpeg", "ffprobe", "NO"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))

    def never(*args, **kwargs):
        raise AssertionError("No analysis before ANALYZE")

    monkeypatch.setattr(st, "propose", never)
    scene_tracking_menu()
    assert "Cancelled" in capsys.readouterr().out

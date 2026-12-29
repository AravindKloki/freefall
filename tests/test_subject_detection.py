"""Local detector validation; real ONNX/translated photo tests are opt-in."""

import os
import shutil
from pathlib import Path

import pytest

from freefall import subject_detection as sd
from freefall import youtube_workflow as yt
from freefall import _subject_detector_worker as worker


def test_pick_unique_vs_ambiguous():
    a = {"box_source_pixels": [20, 30, 150, 100], "score": 0.9}
    b = {"box_source_pixels": [220, 30, 150, 100], "score": 0.5}
    assert sd._pick([a], 640, 360)[0] == a["box_source_pixels"]
    assert sd._pick([a, b], 640, 360)[0] is None
    assert sd._pick([], 640, 360)[0] is None
    assert sd._pick([{**a, "score": 0.59}], 640, 360)[0] is None
    assert sd._pick([{**a, "box_source_pixels": [20, 30, 3, 3]}], 640, 360)[0] is None


def test_coordinate_validation_and_mapping():
    result = {"version": "4.13.0", "candidates": [{"box": [10.0, 20.0, 50.0, 100.0], "score": 0.8}]}
    assert sd._source_candidates(result, 320, 180, 640, 360) == [
        {"box_source_pixels": [20, 40, 100, 200], "score": 0.8}
    ]
    for v in ([float("nan"), 20, 50, 100], [-1, 0, 50, 100], [310, 0, 50, 100], [1, 2, -3, 4]):
        result["candidates"][0]["box"] = v
        with pytest.raises(ValueError):
            sd._source_candidates(result, 320, 180, 640, 360)


def test_model_pin_before_loading(tmp_path):
    model = tmp_path / "fake.onnx"
    target = tmp_path / "copy.onnx"
    model.write_bytes(b"not the model")
    with pytest.raises(ValueError, match="hash mismatch"):
        sd._model_copy(model, target)
    assert not target.exists()


def test_decoder_rejects_invalid_and_filters_class():
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    out = np.zeros((1, 8400, 85), dtype=np.float32)
    # Row index 40*80+40: stride-8 grid center (320,320), decoded width and height 80.
    out[0, 3240, :4] = [0, 0, np.log(10), np.log(10)]
    out[0, 3240, 4] = 0.95
    out[0, 3240, 7] = 0.95
    car = worker.decode(out, 2, cv2, np, (640, 640))
    assert len(car) == 1
    assert car[0]["box"] == pytest.approx([280, 280, 80, 80])
    assert worker.decode(out, 0, cv2, np, (640, 640)) == []
    with pytest.raises(ValueError):
        worker.decode(out[:, :1], 2, cv2, np, (640, 640))


def test_menu_cancel(monkeypatch, capsys):
    from freefall.windows_workflow import subject_detection_menu

    answers = iter(["timeline.json", "0", "car", "model.onnx", "ffmpeg", "ffprobe", "FOLLOW", "NO"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))

    def never(*args, **kwargs):
        raise AssertionError("No analysis before DETECT")

    monkeypatch.setattr(sd, "detect", never)
    subject_detection_menu()
    assert "Cancelled" in capsys.readouterr().out


@pytest.mark.parametrize(
    "name,expected", [("moving", "candidate"), ("two", "manual-review-required"), ("empty", "manual-review-required")]
)
def test_real_pinned_detector(name, expected):
    if not os.environ.get("FREEFALL_YOLOX_FIXTURES") or not os.environ.get("FREEFALL_YOLOX_MODEL"):
        pytest.skip("Select exact pinned local model and rights-cleared fixture directory")
    root = Path(os.environ["FREEFALL_YOLOX_FIXTURES"])
    p = root / (name + ".json")
    before = yt.sha256(p)
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        pytest.skip("FFmpeg required")
    result = sd.detect(p, 0, "car", Path(os.environ["FREEFALL_YOLOX_MODEL"]), Path(ffmpeg), Path(ffprobe), follow=True)
    assert result["status"] == expected, result
    assert not result["auto_applied"] and result["manifest_sha256"] == before == yt.sha256(p)
    assert result["model_sha256"] == sd.MODEL_SHA256
    if name == "moving":
        assert result["seed_box_source_pixels"] and result["tracking"]["crop_keyframes"]
    else:
        assert result["seed_box_source_pixels"] is None and result["tracking"] is None
        assert len(result["candidates"]) >= 2 if name == "two" else len(result["candidates"]) == 0

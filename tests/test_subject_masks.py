"""Pinned prompted mask geometry, alpha readback and actual model integration."""

import hashlib
import os
import shutil
from pathlib import Path

import pytest

from freefall import subject_masks as sm
from freefall import youtube_workflow as yt


def test_mask_selection_and_geometry(tmp_path):
    np = pytest.importorskip("numpy")
    rows = []
    # Best model score is a false full-frame mask; select the valid alternate.
    for i, score in enumerate((1.12, 1.03, 0.8)):
        m = np.zeros((40, 60), np.uint8)
        if i == 0:
            m[:] = 255
        elif i == 1:
            m[12:26, 22:38] = 255
        else:
            m[0:8, 0:8] = 255
        (tmp_path / f"mask-{i}.bin").write_bytes(m.tobytes())
        rows.append({"index": i, "predicted_iou": score})
    selected, all_masks = sm._choose({"opencv_version": "test", "candidates": rows}, tmp_path, 60, 40, [20, 10, 20, 20])
    assert selected[1]["index"] == 1
    assert selected[1]["foreground_pixels"] == 224
    assert selected[1]["score_outside_unit_interval"] is True
    assert [c["passes_geometry"] for c in all_masks] == [False, True, False]
    (tmp_path / "mask-1.bin").write_bytes(b"x")
    with pytest.raises(ValueError, match="dimensions"):
        sm._choose({"opencv_version": "test", "candidates": rows}, tmp_path, 60, 40, [20, 10, 20, 20])


def test_bad_model_rejected(tmp_path):
    p = tmp_path / "bad.onnx"
    p.write_bytes(b"not the pinned model")
    target = tmp_path / "copy.onnx"
    with pytest.raises(ValueError, match="hash"):
        sm._copy_model(p, target)
    assert not target.exists()


def test_no_overwrite(tmp_path):
    pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    with pytest.raises(ValueError, match="fresh"):
        sm.isolate(Path("absent"), 0, Path("model"), tmp_path, Path("ffmpeg"), Path("ffprobe"))


def test_mask_menu_cancel(monkeypatch, capsys):
    from freefall.windows_workflow import subject_mask_menu

    answers = iter(["timeline.json", "0", "10 10 90 90", "model.onnx", "", "ffmpeg", "ffprobe", "out", "NO"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))

    def never(*args, **kwargs):
        raise AssertionError("No output before CREATE")

    monkeypatch.setattr(sm, "isolate", never)
    subject_mask_menu()
    assert "Cancelled" in capsys.readouterr().out


def test_actual_pinned_detect_mask(tmp_path):
    np = pytest.importorskip("numpy")
    cv2 = pytest.importorskip("cv2")
    folder = os.environ.get("FREEFALL_YOLOX_FIXTURES")
    detector = os.environ.get("FREEFALL_YOLOX_MODEL")
    model = os.environ.get("FREEFALL_EFFICIENTSAM_MODEL")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not folder or not detector or not model or not ffmpeg or not ffprobe:
        pytest.skip("Select local pinned models and licensed photo-based fixture")
    p = Path(folder) / "moving.json"
    before = yt.sha256(p)
    source_before = yt.sha256(Path(folder) / "moving.mp4")
    out = tmp_path / "cutout"
    r = sm.isolate(p, 0, Path(model), out, Path(ffmpeg), Path(ffprobe), detector_model=Path(detector), category="car")
    assert r["status"] == "candidate" and r["alpha_verified"] and not r["auto_applied"]
    assert r["manifest_sha256"] == before == yt.sha256(p)
    assert r["asset_sha256"] == source_before == yt.sha256(Path(folder) / "moving.mp4")
    assert r["model_sha256"] == sm.MODEL_SHA256
    rgba = cv2.imread(str(out / "subject.png"), cv2.IMREAD_UNCHANGED)
    mask = cv2.imread(str(out / "mask.png"), cv2.IMREAD_UNCHANGED)
    assert rgba.shape == (540, 960, 4) and mask.shape == (540, 960)
    assert np.array_equal(rgba[:, :, 3], mask)
    assert 10000 < np.count_nonzero(mask) < 20000
    assert np.all(rgba[mask == 0, :3] == 0)
    assert hashlib.sha256((out / "subject.png").read_bytes()).hexdigest() == r["subject_sha256"]


def test_actual_ambiguous_subject_no_output(tmp_path):
    folder = os.environ.get("FREEFALL_YOLOX_FIXTURES")
    detector = os.environ.get("FREEFALL_YOLOX_MODEL")
    model = os.environ.get("FREEFALL_EFFICIENTSAM_MODEL")
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not folder or not detector or not model or not ffmpeg or not ffprobe:
        pytest.skip("Select local pinned models and licensed photo-based fixture")
    out = tmp_path / "not-created"
    with pytest.raises(ValueError, match="unique reliable subject"):
        sm.isolate(
            Path(folder) / "two.json",
            0,
            Path(model),
            out,
            Path(ffmpeg),
            Path(ffprobe),
            detector_model=Path(detector),
            category="car",
        )
    assert not out.exists()


def test_exclusion_validation_and_gate(tmp_path):
    np = pytest.importorskip("numpy")
    assert sm._exclusions([(20, 20)], 60, 40) == [[20, 20]]
    for bad in ([[60, 10]], [[0, -1]], [[1, 1], [1, 1]], [[1.5, 2]], [[x, 1] for x in range(5)]):
        with pytest.raises(ValueError, match="exclusion|Exclusion"):
            sm._exclusions(bad, 60, 40)
    rows = []
    for i in range(3):
        m = np.zeros((40, 60), np.uint8)
        m[12:26, 22:38] = 255
        if i == 1:
            m[15, 24] = 0
        (tmp_path / f"mask-{i}.bin").write_bytes(m.tobytes())
        rows.append({"index": i, "predicted_iou": 0.95 - i * 0.05})
    result, checked = sm._choose(
        {"opencv_version": "test", "candidates": rows}, tmp_path, 60, 40, [20, 10, 20, 20], [[24, 15]]
    )
    assert result[1]["index"] == 1
    assert [x["exclusions_clear"] for x in checked] == [False, True, False]

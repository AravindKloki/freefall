import csv
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from freefall import structural_review as review
from freefall import windows_workflow


def snapshot(folder, revision, unit="m", joints=None, frames=None, **meta):
    folder.mkdir()
    manifest = dict(schema=1, model_id="Demo", revision=revision, app_version="synthetic",
                    length_unit=unit, scope="all-frame-objects")
    manifest.update(meta)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for name, header, rows in [
        ("joints.csv", review.JOINT_COLUMNS, joints if joints is not None else [
            ("J1", "Base", 0, 0, 0), ("J2", "L1", 0, 0, 3), ("J3", "L1", 4, 0, 3)]),
        ("frames.csv", review.FRAME_COLUMNS, frames if frames is not None else [
            ("F1", "C1", "L1", "J1", "J2", "S1"), ("F2", "B1", "L1", "J2", "J3", "S2")]),
    ]:
        with (folder / name).open("w", newline="", encoding="utf-8-sig") as stream:
            writer = csv.writer(stream)
            writer.writerow(header)
            writer.writerows(rows)
    return folder


def test_before_after_and_units(tmp_path):
    before = snapshot(tmp_path / "before", "01")
    after = snapshot(tmp_path / "after", "02", "mm", joints=[
        ("J1", "Base", 0, 0, 0), ("J2", "L1", 0, 0, 3000), ("J3", "L1", 4000, 0, 3200),
        ("J4", "L1", 6000, 0, 3200)], frames=[
        ("F1", "C1", "L1", "J1", "J2", "S3"),
        ("F2", "B1", "L1", "J2", "J3", "S2"),
        ("F3", "B2", "L1", "J3", "J4", "S2")])
    receipt = review.write_report(before, after, tmp_path / "result.json")
    assert receipt["joint_changes"]["added_count"] == 1
    assert receipt["joint_changes"]["changed_sample"][0]["changes"] == ["global_coordinates"]
    assert receipt["joint_changes"]["changed_sample"][0]["unique_name"] == "J3"
    assert receipt["joint_changes"]["changed_sample"][0]["after"]["global_coordinates_m"] == ["4.000", "0.000", "3.200"]
    assert [{k: v for k, v in item.items() if k in {"unique_name", "changes"}} for item in receipt["frame_changes"]["changed_sample"]] == [
        {"unique_name": "F1", "changes": ["section"]},
        {"unique_name": "F2", "changes": ["endpoint_coordinates"]}]
    assert receipt["frame_changes"]["added_sample"] == ["F3"]
    assert receipt["before"]["sha256"]["joints.csv"] == hashlib.sha256((before / "joints.csv").read_bytes()).hexdigest()
    assert json.loads((tmp_path / "result.json").read_text()) == receipt
    with pytest.raises(FileExistsError):
        review.write_report(before, after, tmp_path / "result.json")


@pytest.mark.parametrize("kwargs", [
    {"model_id": "Other"}, {"revision": "01"}, {"scope": "selected"},
    {"length_unit": "unknown"}, {"length_unit": []}, {"schema": True},
])
def test_reject_metadata(tmp_path, kwargs):
    before = snapshot(tmp_path / "before", "01")
    rev = kwargs.pop("revision", "02")
    after = snapshot(tmp_path / "after", rev, **kwargs)
    with pytest.raises(ValueError):
        review.reconcile(before, after)


@pytest.mark.parametrize("joints", [
    [("J1", "Base", "nan", 0, 0)],
    [("J1", "Base", "1e999", 0, 0)],
    [("J1", "Base", "1000001", 0, 0)],
    [("J1", "Base", 0, 0, 0), ("J1", "Base", 1, 0, 0)],
    [("J1", "Base", 0, 0, 0), ("J2", "L1", 0, 0, 0)],
    [("J1", "Base", 0, 0, 0)],
    [],
])
def test_bad_coordinates_or_endpoints(tmp_path, joints):
    after = snapshot(tmp_path / "after", "02", joints=joints,
                     frames=[("F1", "C1", "L1", "J1", "J2", "S1")])
    with pytest.raises(ValueError):
        review.load_snapshot(after)


def test_reordered_rows_and_reversed_ends(tmp_path):
    before = snapshot(tmp_path / "before", "01")
    after = snapshot(tmp_path / "after", "02", frames=[
        ("F2", "B1", "L1", "J3", "J2", "S2"), ("F1", "C1", "L1", "J1", "J2", "S1")])
    result = review.reconcile(before, after)
    assert [{k: v for k, v in item.items() if k in {"unique_name", "changes"}} for item in result["frame_changes"]["changed_sample"]] == [
        {"unique_name": "F2", "changes": ["joint_i", "joint_j", "endpoint_coordinates"]}]


def test_duplicate_frame_and_manifest(tmp_path):
    folder = snapshot(tmp_path / "bad", "01", frames=[
        ("F", "B1", "L1", "J2", "J3", "S2"), ("F", "B2", "L1", "J1", "J2", "S1")])
    with pytest.raises(ValueError, match="Duplicate frame"):
        review.load_snapshot(folder)
    (folder / "manifest.json").write_text('{"schema":1,"schema":1}')
    with pytest.raises(ValueError, match="Duplicate manifest"):
        review.load_snapshot(folder)


def test_sample_bounds_and_honest_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "SAMPLE_LIMIT", 1)
    before = snapshot(tmp_path / "before", "01", frames=[])
    after = snapshot(tmp_path / "after", "02")
    diff = review.reconcile(before, after)["frame_changes"]
    assert diff["added_count"] == 2 and diff["added_sample"] == ["F1"] and diff["samples_truncated"]


def test_header_and_row_bounds(tmp_path, monkeypatch):
    folder = snapshot(tmp_path / "sample", "01")
    monkeypatch.setattr(review, "MAX_ROWS", 1)
    with pytest.raises(ValueError, match="row limit"):
        review.load_snapshot(folder)
    (folder / "joints.csv").write_text("x,y,z\n0,1,2\n")
    with pytest.raises(ValueError, match="header"):
        review.load_snapshot(folder)


def test_read_only_and_menu(tmp_path):
    before = snapshot(tmp_path / "before", "01")
    after = snapshot(tmp_path / "after", "02")
    originals = {p: p.read_bytes() for folder in (before, after) for p in folder.iterdir()}
    output = tmp_path / "report.json"
    with patch("builtins.input", side_effect=["14", str(before), str(after), str(output), "NO", "q"]):
        assert windows_workflow.menu(Path("unused")) == 0
    assert not output.exists()
    with patch("builtins.input", side_effect=["14", str(before), str(after), str(output), "REVIEW", "q"]):
        assert windows_workflow.menu(Path("unused")) == 0
    assert output.exists()
    assert all(p.read_bytes() == data for p, data in originals.items())
    with pytest.raises(FileExistsError):
        review.write_report(before, after, before / "joints.csv")
    assert all(p.read_bytes() == data for p, data in originals.items())

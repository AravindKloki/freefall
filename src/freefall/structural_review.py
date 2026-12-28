"""Offline reconciliation of explicitly normalized structural object exports.

No native solver, analysis results, member capacity or safety determination.
The author of the export is responsible for the declared scope and units.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import stat
from collections import Counter
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path

MAX_ROWS = 100_000
MAX_BYTES = 16 * 1024 * 1024
SAMPLE_LIMIT = 100
UNITS = {"m": Decimal("1"), "mm": Decimal("0.001"), "cm": Decimal("0.01"),
         "ft": Decimal("0.3048"), "in": Decimal("0.0254")}
JOINT_COLUMNS = ("unique_name", "story", "x", "y", "z")
FRAME_COLUMNS = ("unique_name", "label", "story", "joint_i", "joint_j", "section")


def _read(directory, name, cap=MAX_BYTES):
    path = directory / name
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
        raise ValueError(f"{name} must be a regular, non-reparse file")
    if info.st_size > cap:
        raise ValueError(f"{name} exceeds input size limit")
    with path.open("rb") as source:
        data = source.read(cap + 1)
    if len(data) > cap:
        raise ValueError(f"{name} exceeds input size limit")
    return data, hashlib.sha256(data).hexdigest()


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate manifest key")
        result[key] = value
    return result


def _name(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 128 or value != value.strip():
        raise ValueError("Invalid identifier")
    if any(ord(c) < 32 or ord(c) == 127 or not c.isprintable() for c in value):
        raise ValueError("Control or non-printable character in identifier")
    return value


def _coord(value, scale):
    if not re.fullmatch(r"[+-]?(?:[0-9]{1,12}(?:\.[0-9]{1,12})?|\.[0-9]{1,12})", value):
        raise ValueError("Coordinates must be finite plain decimal numbers")
    with localcontext() as ctx:
        ctx.prec = 40
        result = Decimal(value) * scale
    if abs(result) > 1_000_000:
        raise ValueError("Coordinate outside supported metre range")
    return result


def _rows(data, header):
    reader = csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    if tuple(next(reader, [])) != header:
        raise ValueError("Unexpected normalized CSV header")
    for index, row in enumerate(reader, 1):
        if index > MAX_ROWS:
            raise ValueError("CSV row limit exceeded")
        if len(row) != len(header):
            raise ValueError("CSV row width does not match header")
        yield row


def load_snapshot(directory: Path):
    """Return validated normalized objects plus receipts of exact input bytes."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError("Select a directory containing the three normalized export files")
    manifest, manifest_sha = _read(directory, "manifest.json", 4096)
    meta = json.loads(manifest.decode("utf-8"), object_pairs_hook=_pairs)
    if not isinstance(meta, dict) or set(meta) != {
        "schema", "model_id", "revision", "app_version", "length_unit", "scope"
    } or type(meta["schema"]) is not int or meta["schema"] != 1:
        raise ValueError("Unexpected manifest schema")
    for key in ("model_id", "revision", "app_version"):
        _name(meta[key])
    if not isinstance(meta["length_unit"], str) or meta["length_unit"] not in UNITS:
        raise ValueError("Explicit supported length_unit required")
    if meta["scope"] != "all-frame-objects":
        raise ValueError("Declare complete frame-object export scope")
    scale = UNITS[meta["length_unit"]]
    joint_bytes, joint_sha = _read(directory, "joints.csv")
    frame_bytes, frame_sha = _read(directory, "frames.csv")
    joints = {}
    for key, story, x, y, z in _rows(joint_bytes, JOINT_COLUMNS):
        _name(key)
        if key in joints:
            raise ValueError("Duplicate joint unique_name")
        joints[key] = (_name(story), *(_coord(v, scale) for v in (x, y, z)))
    if not joints:
        raise ValueError("No joints in export")
    frames = {}
    pairs = Counter()
    degree = Counter()
    for row in _rows(frame_bytes, FRAME_COLUMNS):
        key, label, story, i, j, section = map(_name, row)
        if key in frames:
            raise ValueError("Duplicate frame unique_name")
        if i not in joints or j not in joints:
            raise ValueError("Frame endpoint missing in selected joint export")
        if i == j or joints[i][1:] == joints[j][1:]:
            raise ValueError("Frame has coincident endpoint coordinates")
        frames[key] = (label, story, i, j, section)
        pairs[tuple(sorted((i, j)))] += 1
        degree.update((i, j))
    receipt = {**meta, "sha256": {"manifest.json": manifest_sha,
                                 "joints.csv": joint_sha, "frames.csv": frame_sha},
               "joints": len(joints), "frames": len(frames),
               "frames_by_story": dict(sorted(Counter(v[1] for v in frames.values()).items())),
               "joints_not_referenced_by_frames": len(joints) - len(degree),
               "endpoint_pairs_with_multiple_frames": sum(v > 1 for v in pairs.values())}
    return receipt, joints, frames


def _change_set(before, after, flags, describe_before, describe_after):
    added = sorted(after.keys() - before.keys())
    removed = sorted(before.keys() - after.keys())
    changed = []
    counts = Counter()
    for key in sorted(before.keys() & after.keys()):
        reasons = flags(key, before[key], after[key])
        if reasons:
            counts.update(reasons)
            item = {"unique_name": key, "changes": reasons}
            if len(changed) < SAMPLE_LIMIT:
                item.update(before=describe_before(before[key]), after=describe_after(after[key]))
            changed.append(item)
    return {"added_count": len(added), "removed_count": len(removed),
            "changed_count": len(changed), "unchanged_count": len(before) - len(removed) - len(changed),
            "change_counts": dict(sorted(counts.items())),
            "added_sample": added[:SAMPLE_LIMIT], "removed_sample": removed[:SAMPLE_LIMIT],
            "changed_sample": changed[:SAMPLE_LIMIT],
            "samples_truncated": max(len(added), len(removed), len(changed)) > SAMPLE_LIMIT}


def reconcile(before: Path, after: Path):
    b, bj, bf = load_snapshot(before)
    a, aj, af = load_snapshot(after)
    if b["model_id"] != a["model_id"] or b["revision"] == a["revision"]:
        raise ValueError("Snapshots must declare the same model and different revisions")

    def joint_flags(_key, old, new):
        return [name for name, differs in (
            ("story", old[0] != new[0]), ("global_coordinates", old[1:] != new[1:])) if differs]

    def frame_flags(_key, old, new):
        result = [name for name, x, y in zip(
            ("label", "story", "joint_i", "joint_j", "section"), old, new, strict=True) if x != y]
        # Compare physical end positions even if an unchanged frame row refers
        # to a joint whose coordinates changed. Reversed I/J remains visible.
        if (bj[old[2]][1:], bj[old[3]][1:]) != (aj[new[2]][1:], aj[new[3]][1:]):
            result.append("endpoint_coordinates")
        return result

    def describe_joint(row):
        return {"story": row[0], "global_coordinates_m": [format(v, "f") for v in row[1:]]}

    def describe_frame(row, joints):
        return {**dict(zip(FRAME_COLUMNS[1:], row, strict=True)),
                "endpoint_coordinates_m": [
                    [format(v, "f") for v in joints[key][1:]] for key in row[2:4]]}

    return {"schema": 1, "kind": "normalized-frame-export-reconciliation",
            "identity_and_scope": "User-declared; not authenticated against an ETABS model",
            "coordinate_comparison": "exact decimal metres; no tolerance or rounding",
            "sample_limit": SAMPLE_LIMIT, "before": b, "after": a,
            "joint_changes": _change_set(bj, aj, joint_flags, describe_joint, describe_joint),
            "frame_changes": _change_set(bf, af, frame_flags, lambda row: describe_frame(row, bj),
                                         lambda row: describe_frame(row, aj)),
            "limitations": ["Frame object subset only; excludes shells, links, analysis and design results.",
                            "Unreferenced joints and repeated endpoint pairs are observations, not errors.",
                            "A renamed unique name appears as removed and added; no inferred matching.",
                            "No structural adequacy, load path, code compliance or safety determination."]}


def write_report(before: Path, after: Path, output: Path):
    report = reconcile(before, after)
    # Exclusive creation; never replace a source or existing report.
    with Path(output).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=True, indent=2, allow_nan=False)
        stream.write("\n")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = write_report(args.before, args.after, args.output)
    except (OSError, ValueError, csv.Error, InvalidOperation, RecursionError) as exc:
        parser.exit(2, f"Structural export review stopped: {exc}\n")
    print(json.dumps({k: result[k] for k in ("joint_changes", "frame_changes")}, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

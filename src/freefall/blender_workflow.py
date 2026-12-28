"""Bounded native Blender operations, independent of desktop screen capture.

Only operate on user-selected, trusted local project files. Blender starts
with factory settings and automatic script execution disabled. These fixed
operations do not accept or execute user/model Python, use hosted models,
or replace the selected original file.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

WORKER = Path(__file__).with_name("blender_scene_worker.py")


def validate_delta(values: Sequence[float | str]) -> tuple[float, float, float]:
    if len(values) != 3:
        raise ValueError("Supply exactly three translation values")
    x, y, z = (float(v) for v in values)
    if any(not math.isfinite(v) or abs(v) > 10000 for v in (x, y, z)):
        raise ValueError("Translation must be finite and within 10,000 scene units")
    return x, y, z


def _existing_blend(path: Path) -> Path:
    result = path.resolve(strict=True)
    if result.suffix.lower() != ".blend" or not result.is_file():
        raise ValueError("Choose an existing .blend project")
    return result


def new_blend_path(path: Path) -> Path:
    if path.suffix.lower() != ".blend" or not path.name:
        raise ValueError("The new file must end in .blend")
    target = path.parent.resolve(strict=True) / path.name
    if target.exists() or target.is_symlink():
        raise FileExistsError("Choose a new output file; existing files are never replaced")
    return target


def _digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _blender_environment(folder: Path) -> dict[str, str]:
    from .windows_workflow import desktop_app_env

    env = desktop_app_env(dict(os.environ))
    # Keep configuration, scripts, caches and temporary files distinct from
    # the user's live installation. Never inherit provider or owner tokens.
    for name in ("BLENDER_USER_CONFIG", "BLENDER_USER_SCRIPTS", "BLENDER_USER_DATAFILES"):
        directory = folder / name.lower()
        directory.mkdir()
        env[name] = str(directory)
    env["XDG_CACHE_HOME"] = str(folder)
    if os.name != "nt":
        env["HOME"] = str(folder)
    return env


def _run(exe: Path, source: Path | None, operation: str, *args: str, timeout: float = 120) -> dict:
    exe = exe.resolve(strict=True)
    if not exe.is_file() or exe.name.lower() not in {"blender", "blender.exe"}:
        raise ValueError("Select the trusted Blender executable")
    if source is not None:
        source = _existing_blend(source)
    with tempfile.TemporaryDirectory(prefix="freefall-blender-") as td:
        folder = Path(td)
        result = folder / "result.json"
        command = [
            str(exe),
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
            *([str(source)] if source is not None else []),
            "--python",
            str(WORKER),
            "--",
            operation,
            str(result),
            *args,
        ]
        # Blender diagnostics stay local; don't surface arbitrary contents or
        # allow process output to grow an unbounded in-memory buffer.
        with tempfile.TemporaryFile() as log:
            try:
                process = subprocess.run(
                    command,
                    shell=False,
                    check=False,
                    timeout=timeout,
                    env=_blender_environment(folder),
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError("Blender did not finish within the time limit") from exc
            if process.returncode != 0 or not result.is_file():
                raise RuntimeError(f"Blender operation did not complete (exit {process.returncode})")
        # The fixed worker emits only a bounded result; reject anything else.
        if result.stat().st_size > 1_048_576:
            raise RuntimeError("Unexpectedly large Blender result")
        payload = json.loads(result.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise RuntimeError("Invalid Blender result")
        return payload


def inspect_scene(exe: Path, source: Path) -> dict:
    """Read the active scene's object inventory without saving anything."""
    return _run(exe, source, "inspect")


def audit_mesh(exe: Path, source: Path, object_name: str = "") -> dict:
    """Audit stored meshes in a selected project, without modifying the source."""
    if len(object_name) > 1024 or "\0" in object_name:
        raise ValueError("Choose an exact mesh object name or leave blank for all")
    source = _existing_blend(source)
    original = _digest(source)
    report = _run(exe, source, "audit-mesh", object_name, timeout=120)
    if _digest(source) != original:
        raise RuntimeError("Source changed during mesh audit; discard the report")
    return report


def translate_object_copy(exe: Path, source: Path, output: Path, object_name: str, delta: Sequence[float]) -> dict:
    """Translate one object in a new copy, then reopen and verify before publishing."""
    source = _existing_blend(source)
    output = new_blend_path(output)
    xyz = validate_delta(delta)
    if not object_name or len(object_name) > 1024 or "\0" in object_name:
        raise ValueError("Choose an exact object name")
    original_digest = _digest(source)
    before = _run(exe, source, "object", object_name)["location"]
    expected = [a + b for a, b in zip(before, xyz)]
    # Stage an exclusively created file in the final directory, not a
    # subfolder: Blender's relative resource remapping depends on that
    # location. The original and final destination are never overwritten.
    fd, name = tempfile.mkstemp(prefix=".freefall-blender-", suffix=".blend", dir=output.parent)
    os.close(fd)
    staged = Path(name)
    try:
        _run(exe, source, "translate-copy", object_name, str(staged), *(str(v) for v in xyz))
        actual = _run(exe, staged, "object", object_name)["location"]
        if _digest(source) != original_digest:
            raise RuntimeError("Original project changed while processing; no output published")
        if len(actual) != 3 or not all(
            math.isclose(got, want, rel_tol=1e-6, abs_tol=1e-5) for got, want in zip(actual, expected)
        ):
            raise RuntimeError("Reopened project does not contain the expected translation")
        # Hard-link within the same volume is atomic/no-replace. If an FS
        # does not support it, fail safely rather than use an overwriting move.
        os.link(staged, output)
    finally:
        staged.unlink(missing_ok=True)
    return {"name": object_name, "location": actual, "output": str(output), "verified": True}


def create_sports_car(exe: Path, output: Path) -> dict:
    """Create an original fixed car template in a fresh, verified project."""
    return _create_vehicle(exe, output, "create-car")


def create_oem_coupe(exe: Path, output: Path) -> dict:
    """Create a fixed original 1990s-inspired coupe and verify the new file."""
    return _create_vehicle(exe, output, "create-coupe")


def create_ardent_gt(exe: Path, output: Path) -> dict:
    """Validate the fixed metric package and construct an original Ardent GT."""
    from .ardent_package import HARDPOINTS, PACKAGING
    from .automotive_design import VehiclePackaging
    from .vehicle_package_layout import Hardpoints

    package = Hardpoints(**HARDPOINTS).validate(VehiclePackaging(**PACKAGING))
    result = _create_vehicle(exe, output, "create-ardent")
    return {**result, "package_checks": package}


def _create_vehicle(exe: Path, output: Path, operation: str) -> dict:
    output = new_blend_path(output)
    fd, name = tempfile.mkstemp(prefix=".freefall-car-", suffix=".blend", dir=output.parent)
    os.close(fd)
    staged = Path(name)
    try:
        report = _run(exe, None, operation, str(staged))
        inventory = inspect_scene(exe, staged)
        names = {obj["name"] for obj in inventory["objects"]}
        expected = {"Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR"}
        if operation == "create-ardent":
            expected |= {"Body | main shell", "Hood", "Trunk", "Door_L", "Door_R"}
            if expected <= names:
                locations = {obj["name"]: obj["location"] for obj in inventory["objects"]}
                observed = [
                    locations["Wheel_FL"][0],
                    locations["Wheel_RL"][0],
                    abs(locations["Wheel_FL"][1] - locations["Wheel_FR"][1]),
                    abs(locations["Wheel_RL"][1] - locations["Wheel_RR"][1]),
                    locations["Wheel_FL"][2],
                    locations["Wheel_RL"][2],
                ]
                intended = [-1.4, 1.36, 1.62, 1.61, 0.3393, 0.33405]
                if not all(math.isclose(a, b, abs_tol=1e-5) for a, b in zip(observed, intended)):
                    raise RuntimeError("Reopened Ardent wheel hard points differ from its validated package")
        else:
            expected.add("Body | sculpted shell")
        if not expected <= names:
            raise RuntimeError("Reopened vehicle is missing required components")
        if operation == "create-ardent":
            report["clearance_checks"] = _run(exe, staged, "verify-ardent-source")
            if any(
                test["body_tire_surface_intersections"]
                for tests in report["clearance_checks"]["samples"].values()
                for test in tests
            ):
                raise RuntimeError("Ardent source has tire/main-shell intersections at tested package poses")
        os.link(staged, output)
    finally:
        staged.unlink(missing_ok=True)
    return {**report, "output": str(output), "verified": True, "object_count": inventory["object_count"]}


def prepare_oem_coupe(exe: Path, source: Path, output: Path) -> dict:
    """Prepare the fixed Sora template in a separate, verified skeletal asset copy."""
    return _prepare_vehicle(exe, source, output, "prepare-coupe", "verify-coupe")


def prepare_ardent_gt(exe: Path, source: Path, output: Path) -> dict:
    """Prepare the package-led Ardent with rigid wheel and panel bones in a new copy."""
    return _prepare_vehicle(exe, source, output, "prepare-ardent", "verify-ardent")


def _prepare_vehicle(exe: Path, source: Path, output: Path, prepare: str, verify: str) -> dict:
    source = _existing_blend(source)
    output = new_blend_path(output)
    before = _digest(source)
    fd, name = tempfile.mkstemp(prefix=".freefall-coupe-prep-", suffix=".blend", dir=output.parent)
    os.close(fd)
    staging = Path(name)
    try:
        _run(exe, source, prepare, str(staging), timeout=300)
        verified = _run(exe, staging, verify, timeout=120)
        if _digest(source) != before:
            raise RuntimeError("Source changed while preparing vehicle")
        os.link(staging, output)
    finally:
        staging.unlink(missing_ok=True)
    return {**verified, "output": str(output), "verified": True}

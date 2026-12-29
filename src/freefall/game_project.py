"""Bounded, read-only inventory of explicitly selected Unreal project files."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
from collections import Counter
from pathlib import Path

MAX_DESCRIPTOR = 1024 * 1024
MAX_ENTRIES = 100_000
MAX_DEPTH = 64
MAX_REPORT_SAMPLES = 100
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}\Z")
ASSETS = {".uasset", ".umap", ".uexp", ".ubulk", ".uptnl"}


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate project descriptor field")
        result[key] = value
    return result


def _direct(path, is_dir):
    path = Path(path).absolute()
    info = path.lstat()
    if (path.resolve(strict=True) != path or getattr(info, "st_file_attributes", 0) & 1024
            or not (stat.S_ISDIR(info.st_mode) if is_dir else stat.S_ISREG(info.st_mode))):
        raise ValueError("Project paths must be direct local files or directories")
    return path


def _name(value):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise ValueError("Unsupported descriptor name")
    return value


def _declarations(data, name, *, plugins):
    raw = data.get(name, [])
    if not isinstance(raw, list) or len(raw) > 512:
        raise ValueError("Invalid or oversized descriptor declarations")
    result = []
    seen = set()
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError("Invalid descriptor declaration")
        key = _name(entry.get("Name"))
        if key.casefold() in seen:
            raise ValueError("Duplicate case-insensitive descriptor name")
        seen.add(key.casefold())
        if plugins:
            if type(entry.get("Enabled")) is not bool:
                raise ValueError("Plugin declarations require an explicit Enabled Boolean")
            result.append({"name": key, "enabled": entry["Enabled"]})
        else:
            result.append({"name": key, "type": _name(entry.get("Type"))})
    return sorted(result, key=lambda row: row["name"].casefold())


def inspect_unreal(descriptor):
    selected = _direct(descriptor, False)
    if selected.suffix.lower() != ".uproject":
        raise ValueError("Select an explicit .uproject descriptor")
    if selected.stat().st_size > MAX_DESCRIPTOR:
        raise ValueError("Project descriptor exceeds size budget")
    with selected.open("rb") as stream:
        raw = stream.read(MAX_DESCRIPTOR + 1)
    if len(raw) > MAX_DESCRIPTOR:
        raise ValueError("Project descriptor exceeds size budget")
    data = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=_pairs)
    if not isinstance(data, dict) or type(data.get("FileVersion")) is not int or data["FileVersion"] != 3:
        raise ValueError("Only Unreal project descriptor FileVersion 3 is supported")
    engine = data.get("EngineAssociation", "")
    if not isinstance(engine, str) or len(engine) > 128 or any(not c.isprintable() for c in engine):
        raise ValueError("Invalid engine association declaration")
    modules = _declarations(data, "Modules", plugins=False)
    plugins = _declarations(data, "Plugins", plugins=True)
    root = selected.parent
    content = root / "Content"
    entries = 0
    counts = Counter()
    byte_counts = Counter()
    packages = set()
    sidecars = []
    maps = []
    folded = set()
    inventory = hashlib.sha256(b"freefall-unreal-file-inventory-v1\0")
    if content.exists() or content.is_symlink():
        content = _direct(content, True)
        pending = [(content, 0)]
        while pending:
            folder, depth = pending.pop()
            if depth > MAX_DEPTH:
                raise ValueError("Content tree exceeds depth budget")
            _direct(folder, True)
            children = []
            with os.scandir(folder) as scan:
                for entry in scan:
                    entries += 1
                    if entries > MAX_ENTRIES:
                        raise ValueError("Content tree exceeds entry budget")
                    children.append(entry)
            for entry in sorted(children, key=lambda e: (e.name.casefold(), e.name)):
                info = entry.stat(follow_symlinks=False)
                rel = Path(entry.path).relative_to(root).as_posix()
                if (entry.is_symlink() or getattr(info, "st_file_attributes", 0) & 1024
                        or any(not c.isprintable() for c in rel) or len(rel) > 1024):
                    raise ValueError("Unsupported link, reparse point or name in Content")
                if rel.casefold() in folded:
                    raise ValueError("Case-insensitive Content path collision")
                folded.add(rel.casefold())
                if stat.S_ISDIR(info.st_mode):
                    pending.append((Path(entry.path), depth + 1))
                    continue
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError("Non-regular entry in Content")
                suffix = Path(entry.name).suffix.lower()
                if suffix not in ASSETS:
                    continue
                counts[suffix] += 1
                byte_counts[suffix] += info.st_size
                record = json.dumps([rel, info.st_size], ensure_ascii=True, separators=(",", ":")).encode()
                inventory.update(record + b"\n")
                package = str(Path(rel).with_suffix("")).replace("\\", "/").casefold()
                if suffix in {".uasset", ".umap"}:
                    if package in packages:
                        raise ValueError("Conflicting Unreal package paths")
                    packages.add(package)
                else:
                    sidecars.append((package, rel))
                if suffix == ".umap":
                    maps.append(rel)
    orphan = sorted(rel for key, rel in sidecars if key not in packages)
    return {"kind": "unreal-offline-project-file-inventory-v1",
            "descriptor_sha256": hashlib.sha256(raw).hexdigest(),
            "engine_association": engine, "modules": modules, "declared_plugins": plugins,
            "content_exists": content.is_dir(), "scanned_entries": entries,
            "counts_by_extension": dict(sorted(counts.items())),
            "bytes_by_extension": dict(sorted(byte_counts.items())),
            "package_count": len(packages), "map_count": len(maps),
            "map_samples": sorted(maps)[:MAX_REPORT_SAMPLES],
            "sidecars_without_primary_package_count": len(orphan),
            "sidecar_samples": orphan[:MAX_REPORT_SAMPLES],
            "inventory_path_size_sha256": inventory.hexdigest(),
            "limitations": ["Only file names and sizes in root Content; asset bytes not read.",
                            "Descriptor declarations are not evidence that modules or plugins are installed.",
                            "No native engine connection, asset validity, dependencies, level contents or packaging verification.",
                            "Use a stable scratch project; the inventory is not an atomic filesystem snapshot."]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("descriptor", type=Path)
    args = parser.parse_args(argv)
    try:
        report = inspect_unreal(args.descriptor)
    except (OSError, ValueError, RecursionError) as exc:
        parser.exit(2, f"Unreal project inventory stopped: {exc}\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

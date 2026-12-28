import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from freefall import game_project, windows_workflow


@pytest.fixture
def project(tmp_path):
    descriptor = tmp_path / "Roadster.uproject"
    descriptor.write_text(json.dumps({"FileVersion": 3, "EngineAssociation": "5.9",
                                      "Modules": [{"Name": "Roadster", "Type": "Runtime"}],
                                      "Plugins": [{"Name": "ChaosVehiclesPlugin", "Enabled": True}]}))
    content = tmp_path / "Content"
    content.mkdir()
    (content / "Maps").mkdir()
    (content / "Maps/Track.umap").write_bytes(b"not a real Unreal binary")
    (content / "Car.uasset").write_bytes(b"synthetic test")
    (content / "Car.ubulk").write_bytes(b"bulk test")
    (content / "Orphan.uexp").write_bytes(b"synthetic sidecar")
    (tmp_path / "Config").mkdir()
    (tmp_path / "Config/private.ini").write_text("Not in scope")
    return descriptor


def test_inventory_and_stable_source(project):
    original = {p: hashlib.sha256(p.read_bytes()).hexdigest()
                for p in project.parent.rglob("*") if p.is_file()}
    result = game_project.inspect_unreal(project)
    assert result["package_count"] == 2 and result["map_count"] == 1
    assert result["map_samples"] == ["Content/Maps/Track.umap"]
    assert result["sidecar_samples"] == ["Content/Orphan.uexp"]
    assert result["declared_plugins"] == [{"name": "ChaosVehiclesPlugin", "enabled": True}]
    assert result["descriptor_sha256"] == original[project]
    assert result == game_project.inspect_unreal(project)
    assert all(hashlib.sha256(p.read_bytes()).hexdigest() == sha for p, sha in original.items())
    with patch("builtins.input", side_effect=["16", str(project), "q"]):
        assert windows_workflow.menu(Path("unused")) == 0


@pytest.mark.parametrize("data", [
    {"FileVersion": True}, {"FileVersion": 2},
    {"FileVersion": 3, "Plugins": [{"Name": "x", "Enabled": "true"}]},
    {"FileVersion": 3, "Modules": [{"Name": "x", "Type": "Runtime"}, {"Name": "X", "Type": "Editor"}]},
    {"FileVersion": 3, "EngineAssociation": []},
])
def test_descriptor_validation(project, data):
    project.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        game_project.inspect_unreal(project)


def test_link_and_package_collision(project, tmp_path):
    content = project.parent / "Content"
    (content / "Car.umap").write_bytes(b"invalid colliding name")
    with pytest.raises(ValueError, match="Conflicting"):
        game_project.inspect_unreal(project)
    (content / "Car.umap").unlink()
    try:
        (content / "outside").symlink_to(tmp_path / "Config", target_is_directory=True)
    except OSError:
        pytest.skip("Symlinks unavailable")
    with pytest.raises(ValueError, match="link"):
        game_project.inspect_unreal(project)


def test_entry_budget_and_duplicate_json(project, monkeypatch):
    monkeypatch.setattr(game_project, "MAX_ENTRIES", 2)
    with pytest.raises(ValueError, match="entry budget"):
        game_project.inspect_unreal(project)
    project.write_text('{"FileVersion":3,"FileVersion":3}')
    with pytest.raises(ValueError, match="Duplicate"):
        game_project.inspect_unreal(project)

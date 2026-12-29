"""Exercise every actual native scene, not merely palette selection."""

import json
import hashlib

import pytest

from freefall import motion_templates as mt, motion_graphics as mg

BRIEF = dict(
    eyebrow="TECH / EXPLAINED",
    headline="POWER IN MOTION",
    subtitle="A schematic ratio example",
    metric_a="12",
    label_a="INPUT TEETH",
    metric_b="36",
    label_b="OUTPUT TEETH",
    source="Original schematic data",
    value_a=12,
    value_b=36,
)


@pytest.mark.parametrize("name", mt.CATALOG)
@pytest.mark.parametrize("profile", ("vertical", "vertical-hd"))
def test_template_native_composition(name, profile, tmp_path):
    plan = mt.create(name, BRIEF, format=profile)
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(plan))
    read = mg.read_scene(p)
    surfaces = [mg._prepare(layer) for layer in read["layers"]]
    first = mg.compose(read, surfaces, 0)
    last = mg.compose(read, surfaces, read["frames"] - 1)
    assert first.size == last.size == mg.FORMATS[profile]
    assert hashlib.sha256(first.tobytes()).digest() != hashlib.sha256(last.tobytes()).digest()


def test_templates_have_different_layout_geometry():
    def signature(p):
        return tuple(
            (x["kind"], x["keyframes"][-1]["x"], x["keyframes"][-1]["y"], x.get("width"), x.get("height"))
            for x in p["layers"]
        )

    assert len({signature(mt.create(k, BRIEF)) for k in mt.CATALOG}) == len(mt.CATALOG)


def test_invalid_template_inputs():
    with pytest.raises(ValueError):
        mt.create("unknown", BRIEF)
    with pytest.raises(ValueError):
        mt.create("editorial", dict(BRIEF, headline="x" * 80))
    with pytest.raises(ValueError):
        mt.create("editorial", BRIEF, format="landscape")
    with pytest.raises(ValueError):
        mt.create("editorial", BRIEF, fonts={"unknown": "anything"})


def test_manifest_menu_prepares_and_never_overwrites(tmp_path, monkeypatch, capsys):
    from freefall.windows_workflow import motion_template_menu

    brief = tmp_path / "brief.json"
    brief.write_text(json.dumps(BRIEF))
    out = tmp_path / "scene.json"
    args = iter(["poster", str(brief), "", "", str(out), "CREATE"])
    monkeypatch.setattr("builtins.input", lambda _: next(args))
    motion_template_menu()
    assert out.exists() and mg.read_scene(out)["format"] == "vertical-hd"
    assert "option 12 to render" in capsys.readouterr().out
    previous = out.read_bytes()
    with pytest.raises(FileExistsError):
        mt.prepare_manifest("editorial", brief, out)
    assert previous == out.read_bytes()


def test_content_aware_selection_varies_scene_roles():
    for topic, compatible in mt.CONTENT_TEMPLATES.items():
        prev = None
        for role in mt.SCENE_PREFERENCES:
            result = mt.select_template(topic, role, previous=prev)
            assert result["template"] in compatible and result["template"] != prev
            prev = result["template"]
    assert mt.select_template("technical", "evidence")["template"] == "data"
    assert mt.select_template("product", "detail")["template"] == "product"


def test_chart_numeric_labels_use_supplied_values_not_display_claims():
    d = mt.create("data", dict(BRIEF, metric_a="999", metric_b="000"))
    texts = [x["text"] for x in d["layers"] if x["kind"] == "text"]
    assert "12" in texts and "36" in texts and "999" not in texts

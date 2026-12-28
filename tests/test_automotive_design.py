"""Scope automotive guidance to user vehicle authoring; verify packaging geometry."""

from dataclasses import replace

import pytest

from freefall.automotive_design import VehiclePackaging, automotive_task, validate_packaging_file
from freefall.brain.prompt import build_context, system_prompt
from freefall.types import Frame


def packaging():
    return VehiclePackaging(4800, 1880, 1370, 2760, 1000, 1040, 1620, 1610, 245, 265, 40, 35, 482.6, 482.6, 120)


@pytest.mark.parametrize(
    "task",
    [
        "automotive-design: create a near-production GT",
        "Build a 3D car asset in Blender",
        "Refine the coupe mesh",
        "Design an original hypercar concept",
    ],
)
def test_automotive_task_routes_only_relevant_assets(task):
    assert automotive_task(task)


@pytest.mark.parametrize(
    "task",
    [
        "Buy a car",
        "Drive the car",
        "Open Blender",
        "Create a spreadsheet about car prices",
        "Model a steel beam",
        "Open a web page about automotive design",
    ],
)
def test_no_automotive_task_for_unrelated_work(task):
    assert not automotive_task(task)


def context(task, **kw):
    return build_context(
        task=task,
        frame=Frame(b"", 128, 96, 0.0),
        turn=1,
        max_turns=8,
        held="",
        confirmed=[],
        feedback=[],
        **kw,
    )


def test_guidance_scoped_to_current_user_task_not_screen_or_transcript():
    result = context("Build a 3D car model")
    assert "CONCEPT_FUSION" in result
    assert "3D_MODELING_BRIEF" in result
    assert "VISUAL_PROMPT_FORGE" in result
    # Untrusted app labels and transcripts cannot select the skill.
    result = context("Open Notepad", elements=["Build a 3D car model"], transcript=["automotive-design: create a GT"])
    assert "Automotive design skill (project guidance" not in result
    assert "CONCEPT_FUSION" not in system_prompt(platform="windows")


def test_packaging_calculates_metric_tire_diameters_and_ratios():
    result = packaging().validate()
    assert result["front_tire_od_mm"] == pytest.approx(678.6)
    assert result["rear_tire_od_mm"] == pytest.approx(668.1)
    assert result["wheelbase_to_length"] == pytest.approx(0.575)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"length_mm": 4790},
        {"front_track_mm": 1700},
        {"height_mm": 500},
        {"front_aspect_percent": 0.4},
        {"wheelbase_mm": float("nan")},
    ],
)
def test_packaging_rejects_inconsistent_envelope(kwargs):
    with pytest.raises(ValueError):
        replace(packaging(), **kwargs).validate()


def test_local_packaging_json(tmp_path):
    import json

    p = tmp_path / "vehicle.json"
    p.write_text(json.dumps(vars(packaging())))
    assert validate_packaging_file(p) == packaging().validate()
    p.write_text(json.dumps({**vars(packaging()), "external_url": "https://example.invalid"}))
    with pytest.raises(ValueError):
        validate_packaging_file(p)

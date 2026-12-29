import pytest

from freefall import cinematic_previs as cp, blender_animation as ba
import json


def fixture():
    return dict(
        schema=1,
        title="Original illustrative machine",
        fps=60,
        frames=240,
        aspect="9:16",
        subjects=[dict(id="gear", description="Original schematic gear", color="teal")],
        style_reference="Original dark studio and metallic accents",
        shots=[
            dict(
                camera_id="cam1",
                start_frame=0,
                end_frame=240,
                lens_mm=35,
                move="dolly",
                subject_ids=["gear"],
                action="Move from macro detail to wider shot.",
                keyframes=[
                    dict(frame=0, position=[0, -5, 3], target=[0, 0, 0]),
                    dict(frame=239, position=[2, -6, 4], target=[0, 0, 0]),
                ],
            )
        ],
    )


def test_camera_transform_matches_existing_local_contract(tmp_path):
    r = cp.review(fixture())
    assert not r["previs_built"] and not r["rendered"]
    p = tmp_path / "plan.json"
    p.write_text(json.dumps(r["camera_plans"][0]["transform_plan"]))
    parsed = ba.read_plan(p)
    assert parsed["object"] == "cam1" and parsed["keys"][-1]["frame"] == 240
    handoff = cp.reference_handoff(
        fixture(), dict(asset_sha256="a" * 64, rights="owned", asset_description="Original previs clip")
    )
    assert handoff["duration"] == 4 and handoff["mode"] == "omni_reference" and not handoff["submitted"]
    assert not handoff["generate_audio"]


def test_camera_degenerate_and_unknown_references():
    a = fixture()
    a["shots"][0]["keyframes"][0]["target"] = [0, -5, 3]
    with pytest.raises(ValueError, match="Degenerate"):
        cp.review(a)
    a = fixture()
    a["shots"][0]["subject_ids"] = ["unknown"]
    with pytest.raises(ValueError, match="explicit original subjects"):
        cp.review(a)


def test_invalid_timing_and_rights():
    a = fixture()
    a["shots"][0]["end_frame"] = 239
    with pytest.raises(ValueError):
        cp.review(a)
    with pytest.raises(ValueError, match="authorized"):
        cp.reference_handoff(
            fixture(), dict(asset_sha256="a" * 64, rights="review-only", asset_description="Unlicensed clip")
        )


def test_actual_mcp_contract():
    import asyncio
    from unittest.mock import AsyncMock
    from freefall import mcp
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run():
        async with create_connected_server_and_client_session(mcp.build(bridge=AsyncMock())) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools.tools}
            assert {
                "freefall_motion_template_catalog",
                "freefall_choose_motion_template",
                "freefall_review_camera_previs",
                "freefall_prepare_reference_video_handoff",
            } <= names
            out = await client.call_tool("freefall_motion_template_catalog", {})
            assert (
                not out.isError and len((out.structuredContent or json.loads(out.content[0].text))["templates"]) == 10
            )
            out = await client.call_tool("freefall_review_camera_previs", {"plan": fixture()})
            assert (
                not out.isError and (out.structuredContent or json.loads(out.content[0].text))["previs_built"] is False
            )
            out = await client.call_tool(
                "freefall_prepare_reference_video_handoff",
                {
                    "plan": fixture(),
                    "reference": dict(asset_sha256="a" * 64, rights="owned", asset_description="Owned scene"),
                },
            )
            assert not out.isError and (out.structuredContent or json.loads(out.content[0].text))["submitted"] is False

    asyncio.run(run())

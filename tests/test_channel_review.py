import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from freefall import mcp
from freefall.channel_review import review_package, review_reply
from freefall.youtube_workflow import youtube_guidance


def package():
    return {
        "format": "long",
        "duration_seconds": 45,
        "title": "Original Tamil tutorial",
        "description": "வணக்கம்",
        "tags": ["Tamil", "original video"],
        "chapters": [
            {"timestamp": "00:00", "label": "Start"},
            {"timestamp": "00:15", "label": "Demo"},
            {"timestamp": "00:30", "label": "Result"},
        ],
        "assets": [
            {
                "name": "Original recording",
                "kind": "video",
                "rights": "owned",
                "evidence": "Recorded for this tutorial",
                "attribution": "",
            }
        ],
        "made_for_kids": False,
        "contains_synthetic_media": True,
    }


def test_package():
    result = review_package(package())
    assert result["metadata"]["status"] == {
        "privacyStatus": "private",
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,
    }
    assert result["requires_review"] and not result["uploaded"]
    assert len(result["warnings"]) == 3
    assert result["metadata"]["snippet"]["description"] == "வணக்கம்"


@pytest.mark.parametrize(
    "key,value",
    [
        ("duration_seconds", True),
        ("duration_seconds", float("inf")),
        ("duration_seconds", 39),
        ("format", "other"),
        ("title", "அ" * 101),
        ("title", "<html>"),
        ("description", "அ" * 2000),
        ("tags", ["x" * 100] * 6),
        ("tags", ["One", "one"]),
        ("tags", "tag"),
        ("made_for_kids", 1),
        ("contains_synthetic_media", None),
        ("assets", []),
        ("chapters", [{"timestamp": "00:00", "label": "Only"}]),
        ("chapters", [{"timestamp": "00:01", "label": "Bad"}]),
        ("chapters", [{"timestamp": "00:00", "label": "First"}, {"timestamp": "00:04", "label": "Too short"}]),
    ],
)
def test_invalid_package(key, value):
    data = package()
    data[key] = value
    with pytest.raises(ValueError):
        review_package(data)


def test_asset_and_unknown_fields():
    data = package()
    data["assets"][0]["rights"] = "unknown"
    with pytest.raises(ValueError):
        review_package(data)
    data = package()
    data["publish"] = True
    with pytest.raises(ValueError):
        review_package(data)


def test_short_and_reply_unicode():
    data = package()
    data.update(format="short", duration_seconds=15, chapters=[])
    assert not review_package(data)["uploaded"]
    result = review_reply("சூப்பர்!", "நன்றி! உங்களுக்கு எந்த பகுதி பிடித்தது?", "ta")
    assert result["posted"] is False and result["reply"].startswith("நன்றி")
    with pytest.raises(ValueError):
        review_reply("comment", "", "en")


@pytest.mark.parametrize(
    "command",
    ["channel-setup", "ideate", "script", "edit", "publish", "reply", "maintain", "repurpose", "copyright-check"],
)
def test_guidance(command):
    assert f"Requested channel stage: {command}" in youtube_guidance(f"/{command} task")
    assert not youtube_guidance(f"file /{command} task")


def test_actual_mcp_calls():
    from mcp.shared.memory import create_connected_server_and_client_session

    async def call():
        bridge = AsyncMock()
        async with create_connected_server_and_client_session(mcp.build(bridge=bridge)) as client:
            result = await client.call_tool("freefall_review_youtube_package", {"package": package()})
            assert not result.isError
            payload = result.structuredContent or json.loads(result.content[0].text)
            assert payload["requires_review"] and not payload["uploaded"]
            result = await client.call_tool(
                "freefall_review_youtube_reply", {"comment": "Nice", "draft": "Thanks!", "language": "en"}
            )
            assert not result.isError
            payload = result.structuredContent or json.loads(result.content[0].text)
            assert not payload["posted"]
            failure = await client.call_tool("freefall_review_youtube_package", {"package": {}})
            assert failure.isError
        bridge.call.assert_not_called()

    asyncio.run(call())

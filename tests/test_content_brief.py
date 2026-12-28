import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from freefall import mcp
from freefall.content_brief import review_script


def example():
    profile = {
        "name": "Design Lab",
        "audience": "Tamil game developers",
        "language": "ta-en",
        "tone": "Confident and clear",
        "style_notes": ["Avoid clickbait"],
    }
    script = {
        "title": "Ardent GT: opening panels",
        "duration_ms": 12000,
        "sources": [
            {
                "id": "model",
                "title": "Original model",
                "reference": "local:Ardent GT",
                "evidence": "Inspect the opening panel rig",
            }
        ],
        "beats": [
            {
                "start_ms": 0,
                "end_ms": 4000,
                "role": "hook",
                "narration": "வணக்கம்! Meet Ardent GT.",
                "visual": "Reveal exterior",
                "factual": False,
                "source_ids": [],
            },
            {
                "start_ms": 4000,
                "end_ms": 12000,
                "role": "payoff",
                "narration": "Separate opening panels.",
                "visual": "Show hood opening",
                "factual": True,
                "source_ids": ["model"],
            },
        ],
    }
    return profile, script


def test_packet():
    p, s = example()
    result = review_script(p, s)
    assert result["requires_review"] and not result["uploaded"]
    assert result["voiceover_text"] == "வணக்கம்! Meet Ardent GT.\nSeparate opening panels."
    assert result["shot_list"][1]["source_ids"] == ["model"]
    assert result["profile"]["language"] == "ta-en"
    assert not any(key in result for key in ("posted", "approved", "learned_rules"))


@pytest.mark.parametrize(
    "mutation",
    [
        lambda p, s: p.update(style_notes=["a"] * 13),
        lambda p, s: p.update(account_token="secret"),
        lambda p, s: s.update(duration_ms=True),
        lambda p, s: s["beats"][1].update(start_ms=3999),
        lambda p, s: s["beats"][1].update(end_ms=11999),
        lambda p, s: s["beats"][0].update(role="context"),
        lambda p, s: s["beats"][1].update(role="cta"),
        lambda p, s: s["beats"][1].update(source_ids=[]),
        lambda p, s: s["beats"][1].update(source_ids=["unknown"]),
        lambda p, s: s["beats"][1].update(source_ids=["model", "model"]),
        lambda p, s: s["beats"][1].update(source_ids=[{}]),
        lambda p, s: s["sources"][0].update(reference="http://example.test"),
        lambda p, s: s["sources"][0].update(reference="https://user:pass@example.test"),
        lambda p, s: s["sources"].append(s["sources"][0]),
        lambda p, s: s.update(publish=True),
    ],
)
def test_reject(mutation):
    p, s = example()
    mutation(p, s)
    with pytest.raises(ValueError):
        review_script(p, s)


def test_inline_mcp():
    from mcp.shared.memory import create_connected_server_and_client_session

    async def call():
        bridge = AsyncMock()
        async with create_connected_server_and_client_session(mcp.build(bridge=bridge)) as client:
            p, s = example()
            output = await client.call_tool("freefall_review_content_script", {"profile": p, "script": s})
            assert not output.isError
            packet = output.structuredContent or json.loads(output.content[0].text)
            assert packet["requires_review"] and not packet["uploaded"]
        bridge.call.assert_not_called()

    asyncio.run(call())

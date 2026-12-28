"""Synthetic provider-contract tests, not an independent creative benchmark."""

import asyncio
import json

import pytest

from freefall.providers.base import Delta
from freefall.providers.fake import FakeProvider
from freefall.story_planner import plan_story
from test_narrative_review import example


def packet():
    profile, script, narrative = example()
    sources = [
        {
            "id": "s1",
            "title": "Synthetic first",
            "reference": "https://example.org/fake",
            "evidence": "Only fixture data.",
        },
        {
            "id": "s2",
            "title": "Synthetic second",
            "reference": "https://example.net/fake",
            "evidence": "Only fixture data.",
        },
    ]
    brief = dict(
        title=script["title"],
        duration_ms=script["duration_ms"],
        mode="news",
        objective="Demonstrate only the contract",
        max_beats=4,
        sources=sources,
    )
    reply = dict(beats=script["beats"], narrative=narrative)
    return profile, brief, reply


def stub(reply):
    return FakeProvider("scripted", script=json.dumps(reply), chunk=71)


def test_one_headless_fixture_turn_validates_draft_and_preserves_evidence():
    p, b, r = packet()
    provider = stub(r)
    result = asyncio.run(plan_story(p, b, provider, approved=True, allow_fixture=True))
    assert result["fixture"] and not result["model_generated"]
    assert not result["rendered"] and not result["facts_verified"] and not result["sources_fetched"]
    assert result["review"]["summary"]["questions_resolved"] == 1
    assert result["script"]["sources"] == b["sources"] and result["script"]["title"] == b["title"]
    assert len(provider.calls) == 1 and provider.calls[0]["images"] == 0


@pytest.mark.parametrize("case", ["not_approved", "fixture", "one_host", "bad_profile", "bad_duration"])
def test_no_model_call_on_unapproved_or_malformed_source_packet(case):
    p, b, r = packet()
    provider = stub(r)
    if case == "one_host":
        b["sources"][1]["reference"] = "https://www.example.org/other"
    if case == "bad_profile":
        p["unexpected"] = True
    if case == "bad_duration":
        b["duration_ms"] = 0
    with pytest.raises(ValueError):
        asyncio.run(plan_story(p, b, provider, approved=case != "not_approved", allow_fixture=case != "fixture"))
    assert not provider.calls


@pytest.mark.parametrize(
    "case", ["extra", "mode", "source", "bad_anchor", "too_many", "duplicate_json", "plain_text", "large"]
)
def test_malformed_reply_is_never_accepted(case):
    p, b, r = packet()
    if case == "extra":
        r["shell"] = "execute something"
    if case == "mode":
        r["narrative"]["mode"] = "fiction"
    if case == "source":
        r["beats"][1]["source_ids"] = ["invented"]
    if case == "bad_anchor":
        r["narrative"]["payoff_anchor"] = "Absent"
    if case == "too_many":
        b["max_beats"] = 2
    text = json.dumps(r)
    if case == "duplicate_json":
        text = '{"beats": [],' + text[1:]
    if case == "plain_text":
        text = "Sure, here is a story instead of JSON."
    if case == "large":
        text = "a" * 65537
    provider = FakeProvider("scripted", script=text, chunk=2048)
    with pytest.raises(ValueError):
        asyncio.run(plan_story(p, b, provider, approved=True, allow_fixture=True))


def test_replayed_stream_is_rejected():
    p, b, _ = packet()

    class Replay:
        name = "fake:replay"

        async def stream(self, *_args, **_kwargs):
            yield Delta("{", 0)
            yield Delta("{", 0)

    with pytest.raises(ValueError, match="out-of-order"):
        asyncio.run(plan_story(p, b, Replay(), approved=True, allow_fixture=True))

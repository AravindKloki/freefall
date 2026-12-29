import pytest

from freefall.voice_cue_tools import prepare_voice_cue, review_voice_evidence


def test_pronunciation_aliases_exact_nonrecursive_source_retained():
    result = prepare_voice_cue(
        "ETABS and ETABS-Pro, update",
        "en",
        "en_female",
        "neutral",
        [
            {"source": "ETABS-Pro", "spoken": "E tabs professional"},
            {"source": "ETABS", "spoken": "E tabs"},
            {"source": "E tabs", "spoken": "recursive"},
        ],
    )
    assert result["source_text"] == "ETABS and ETABS-Pro, update"
    assert result["spoken_text"] == "E tabs and E tabs professional, update"
    assert len(result["applied_aliases"]) == 2 and not result["generation_performed"]


def test_tamil_combining_mark_is_not_a_word_boundary():
    result = prepare_voice_cue("கல் கலை update", "ta-en", "ta_male", "warm", [{"source": "கல", "spoken": "கால"}])
    assert result["spoken_text"] == "கல் கலை update" and result["applied_aliases"] == []


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(language="ta", text="vanakkam"),
        dict(language="en", text="வணக்கம்"),
        dict(profile_id="../voice"),
        dict(text="<custom_token_1>"),
        dict(aliases=[{"source": "foo", "spoken": "<happy>"}]),
        dict(aliases=[{"source": "foo", "spoken": "a"}, {"source": "foo", "spoken": "b"}]),
    ],
)
def test_reject_unsafe_or_mismatching_cues(kwargs):
    base = dict(text="foo", language="en", profile_id="en_female", direction="neutral")
    base.update(kwargs)
    with pytest.raises(ValueError):
        prepare_voice_cue(**base)


def evidence(**changes):
    e = dict(
        sha256="0" * 64, duration_seconds=4.2, sample_rate=24000, clipped_samples=0, peak_dbfs=-2.0, rms_dbfs=-17.0
    )
    e.update(changes)
    return e


def test_review_unicode_and_does_not_approve_training():
    r = review_voice_evidence("இந்த update நல்லா இருக்கு!", "இந்த update நல்லா இருக்கு", evidence())
    assert r["normalized_character_error_rate"] == 0 and not r["issues"]
    assert not r["training_approved"] and not r["naturalness_verified"]


def test_review_flags_clipping_silence_and_transcript_mismatch():
    r = review_voice_evidence("hello world", "hello", evidence(clipped_samples=2, peak_dbfs=0, rms_dbfs=-45))
    assert len(r["issues"]) == 3 and r["technical_review"] == "needs_attention"


@pytest.mark.parametrize(
    "bad",
    [
        dict(sha256="x"),
        dict(duration_seconds=float("inf")),
        dict(clipped_samples=-1),
        dict(peak_dbfs=-20, rms_dbfs=-5),
        dict(sample_rate=1),
    ],
)
def test_reject_invalid_pcm_evidence(bad):
    with pytest.raises(ValueError):
        review_voice_evidence("hello", "hello", evidence(**bad))


def test_actual_mcp_protocol_does_not_invoke_desktop():
    import asyncio
    import json
    from unittest.mock import AsyncMock

    from freefall import mcp
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run():
        bridge = AsyncMock()
        async with create_connected_server_and_client_session(mcp.build(bridge=bridge)) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            assert {"freefall_prepare_voice_cue", "freefall_review_voice_evidence"} <= names
            cue = dict(
                text="ETABS update",
                language="en",
                profile_id="en_female",
                direction="neutral",
                aliases=[dict(source="ETABS", spoken="E tabs")],
            )
            answer = await client.call_tool("freefall_prepare_voice_cue", cue)
            assert not answer.isError
            parsed = answer.structuredContent or json.loads(answer.content[0].text)
            assert parsed["spoken_text"] == "E tabs update" and not parsed["generation_performed"]
            review = await client.call_tool(
                "freefall_review_voice_evidence",
                dict(expected_text=parsed["spoken_text"], asr_text="E tabs update", evidence=evidence()),
            )
            assert not review.isError
            payload = review.structuredContent or json.loads(review.content[0].text)
            assert not payload["issues"] and not payload["training_approved"]
            bad = await client.call_tool("freefall_prepare_voice_cue", {**cue, "text": "<custom_token_1>"})
            assert bad.isError
        bridge.call.assert_not_called()

    asyncio.run(run())

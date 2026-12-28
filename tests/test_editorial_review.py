"""Deterministic editorial review of synthetic supplied drafts only."""

import asyncio
import copy
import json
from unittest.mock import AsyncMock

import pytest

from freefall import mcp
from freefall.editorial_review import review_editorial_script, visible_units, word_units


def example():
    profile = dict(
        name="Example studio",
        audience="First-time viewers",
        language="en",
        tone="Specific and calm",
        style_notes=["Use plain language"],
    )
    script = dict(
        title="Synthetic trial",
        duration_ms=10000,
        sources=[
            dict(
                id="origin",
                title="Synthetic primary",
                reference="https://primary.test/result",
                evidence="The synthetic trial measured 12 units.",
            ),
            dict(
                id="second",
                title="Synthetic independent",
                reference="https://other.test/result",
                evidence="The sample recorded 12 units in the trial.",
            ),
        ],
        beats=[
            dict(
                start_ms=0,
                end_ms=2000,
                role="hook",
                narration="A trial changed.",
                visual="Open with an original illustration",
                factual=False,
                source_ids=[],
            ),
            dict(
                start_ms=2000,
                end_ms=10000,
                role="payoff",
                narration="The trial measured 12 units.",
                visual="Show an original scale and number",
                factual=True,
                source_ids=["origin", "second"],
            ),
        ],
    )
    editorial = dict(
        purpose="news",
        objective="Explain a synthetic fixture without exaggeration",
        as_of_date="2026-12-28",
        narration_wpm=150,
        overlay_cps=15,
        avoid_phrases=["guaranteed"],
        source_metadata=[
            dict(source_id="origin", kind="primary", published_on="2026-12-27", accessed_on="2026-12-28"),
            dict(source_id="second", kind="independent", published_on="2026-12-28", accessed_on="2026-12-28"),
        ],
        beat_details=[
            dict(beat_index=0, claims=[], overlays=[]),
            dict(
                beat_index=1,
                claims=[
                    dict(
                        text="12 units",
                        kind="fact",
                        evidence=[
                            dict(source_id="origin", excerpt="measured 12 units"),
                            dict(source_id="second", excerpt="recorded 12 units"),
                        ],
                    )
                ],
                overlays=[dict(text="12 units", start_ms=3000, end_ms=8000)],
            ),
        ],
    )
    return profile, script, editorial


def codes(report):
    return {item["code"] for item in report["issues"]}


def test_clean_structure_is_not_fact_certification():
    p, s, e = example()
    report = review_editorial_script(p, s, e)
    assert report["status"] == "draft_for_editorial_review" and report["requires_review"]
    assert not report["facts_verified"] and not report["sources_fetched"] and not report["published"]
    assert report["summary"]["blocking_issue_count"] == 0 and not report["issues"]
    assert report["summary"]["linked_claims"] == 1
    assert report["summary"]["distinct_linked_https_hosts"] == ["other.test", "primary.test"]
    assert report["draft"]["beat_details"][1]["estimated_narration_ms"] == 2000
    assert report["draft"]["beat_details"][1]["overlays"][0]["estimated_chars_per_second"] == 1.6
    assert review_editorial_script(*example())["packet_sha256"] == report["packet_sha256"]
    e["objective"] = "A different specific editorial objective"
    assert review_editorial_script(p, s, e)["packet_sha256"] != report["packet_sha256"]


def test_precise_review_without_automatic_rewrite():
    p, s, e = example()
    s["beats"][0]["narration"] = "Guaranteed 100% results you won't believe, it always works."
    e["beat_details"][0]["overlays"] = [
        dict(text="A very long overlay that cannot be read this quickly", start_ms=0, end_ms=100),
        dict(text="Second", start_ms=0, end_ms=1000),
        dict(text="Third", start_ms=0, end_ms=1000),
    ]
    s["beats"][1]["narration"] = "The trial measured 14 units."
    e["beat_details"][1]["claims"][0]["text"] = "14 units"
    e["beat_details"][1]["overlays"][0]["text"] = "14 units"
    e["source_metadata"][0]["published_on"] = "2026-12-01"
    e["source_metadata"][1]["accessed_on"] = None
    report = review_editorial_script(p, s, e)
    assert {
        "narration_budget",
        "overlay_reading_budget",
        "overlay_density",
        "explicit_style_conflict",
        "absolute_promise",
        "numeric_evidence_gap",
        "unlinked_numeral",
        "older_news_source",
        "missing_source_date",
    } <= codes(report)
    assert report["draft"]["shot_list"][0]["narration"] == s["beats"][0]["narration"]
    assert not report["facts_verified"]


def test_news_missing_claims_is_blocked_even_with_unused_declared_sources():
    p, s, e = example()
    e["beat_details"][1]["claims"] = []
    result = review_editorial_script(p, s, e)
    assert result["status"] == "needs_editorial_revision"
    assert {"missing_claim_anchor", "unlinked_numeral", "news_source_diversity", "news_primary_source"} <= codes(result)
    assert result["summary"]["linked_source_ids"] == []


def test_host_aliases_and_future_dates_are_not_clean():
    p, s, e = example()
    s["sources"][1]["reference"] = "https://www.primary.test/other"
    e["source_metadata"][1]["published_on"] = "2026-12-29"
    e["source_metadata"][1]["accessed_on"] = "2026-12-30"
    result = review_editorial_script(p, s, e)
    assert result["summary"]["distinct_linked_https_hosts"] == ["primary.test"]
    assert {"news_source_diversity", "future_source_date"} <= codes(result)
    assert result["status"] == "needs_editorial_revision"


def test_reported_claim_requires_review_of_attribution():
    p, s, e = example()
    e["beat_details"][1]["claims"][0]["kind"] = "estimate"
    assert "attribution_check" in codes(review_editorial_script(p, s, e))


def test_local_explainer_and_tamil_estimate():
    p, s, e = example()
    p["language"] = "ta-en"
    s["duration_ms"] = 10000
    s["beats"][0]["narration"] = "தமிழ் மொழி ஒரு சோதனை"
    s["beats"][1]["narration"] = "தமிழ் சோதனை முடிவு"
    s["beats"][1]["factual"] = False
    s["beats"][1]["source_ids"] = []
    s["sources"] = []
    e["purpose"] = "explainer"
    e["as_of_date"] = None
    e["source_metadata"] = []
    e["beat_details"][1] = dict(beat_index=1, claims=[], overlays=[])
    r = review_editorial_script(p, s, e)
    assert r["draft"]["beat_details"][0]["narration_word_units"] == 4
    assert word_units("தமிழ் மொழி 12 units") == 4
    assert visible_units("கி") == 1
    assert "news_source_diversity" not in codes(r)


@pytest.mark.parametrize(
    "edit",
    [
        lambda p, s, e: e.update(publish=True),
        lambda p, s, e: e.update(purpose=[]),
        lambda p, s, e: e.update(as_of_date=None),
        lambda p, s, e: e.update(as_of_date="2026-02-30"),
        lambda p, s, e: e.update(narration_wpm=float("nan")),
        lambda p, s, e: e.update(overlay_cps=True),
        lambda p, s, e: e.update(avoid_phrases=["Wow", "wow"]),
        lambda p, s, e: e["source_metadata"].pop(),
        lambda p, s, e: e["source_metadata"][1].update(source_id="origin"),
        lambda p, s, e: e["source_metadata"][1].update(kind="fake"),
        lambda p, s, e: e["source_metadata"][1].update(accessed_on="2026-12-20"),
        lambda p, s, e: e["beat_details"][1].update(beat_index=True),
        lambda p, s, e: e["beat_details"][1]["overlays"][0].update(end_ms=10001),
        lambda p, s, e: e["beat_details"][1]["claims"][0].update(text="100 units"),
        lambda p, s, e: e["beat_details"][1]["claims"][0]["evidence"][0].update(excerpt="invented evidence"),
        lambda p, s, e: e["beat_details"][1]["claims"][0]["evidence"][0].update(source_id="unknown"),
        lambda p, s, e: e["beat_details"][1]["claims"][0]["evidence"].append(
            e["beat_details"][1]["claims"][0]["evidence"][0]
        ),
        lambda p, s, e: e["beat_details"][1]["claims"].append(copy.deepcopy(e["beat_details"][1]["claims"][0])),
    ],
)
def test_invalid_editorial_inputs(edit):
    p, s, e = example()
    edit(p, s, e)
    with pytest.raises(ValueError):
        review_editorial_script(p, s, e)


def test_inline_mcp_does_not_call_bridge():
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run():
        bridge = AsyncMock()
        async with create_connected_server_and_client_session(mcp.build(bridge=bridge)) as client:
            p, s, e = example()
            result = await client.call_tool("freefall_review_editorial_script", dict(profile=p, script=s, editorial=e))
            assert not result.isError
            report = result.structuredContent or json.loads(result.content[0].text)
            assert report["requires_review"] and not report["facts_verified"]
        bridge.call.assert_not_called()

    asyncio.run(run())


def test_companion_editorial_summary_is_read_only_and_does_not_return_draft(tmp_path):
    from test_companion_worker import invoke

    root = tmp_path / "workspace"
    job = root / "jobs" / "editorial1"
    job.mkdir(parents=True)
    p, s, e = example()
    s["beats"][0]["narration"] = "Private draft example."
    e["avoid_phrases"] = ["Private draft"]
    (job / "plan.json").write_text(json.dumps(dict(profile=p, script=s, editorial=e)), encoding="utf-8")
    code, reply = invoke("review_editorial", {"job_id": "editorial1"}, "--workspace", root)
    assert code == 0, reply
    report = reply["result"]
    assert (
        report["requires_review"] and not report["facts_verified"] and not report["rendered"] and not report["uploaded"]
    )
    assert report["linked_claims"] == 1 and report["linked_source_count"] == 2
    assert "draft" not in report and "source_sha256" not in report
    assert {"explicit_style_conflict"} <= {issue["code"] for issue in report["issues"]}
    assert "Private draft" not in str(reply) and "primary.test" not in str(reply)
    assert not (job / "output").exists()
    code, bad = invoke("render_editorial", {"job_id": "editorial1"}, "--workspace", root)
    assert code == 2 and bad["status"] == "rejected"

"""Original synthetic story diagnostics and review-only entry points."""

import asyncio
import json
from unittest.mock import AsyncMock

import pytest

from freefall import mcp
from freefall.narrative_review import review_narrative_script


def example():
    profile = {
        "name": "Example studio",
        "audience": "General viewers",
        "language": "en",
        "tone": "Clear",
        "style_notes": ["Use concrete evidence"],
    }
    rows = [
        (0, 2500, "hook", "Why did the sample move?", "Show a sample and question.", False),
        (2500, 5500, "context", "The control sample held steady.", "Compare the two samples.", True),
        (5500, 10500, "detail", "The observed sample moved four units.", "Animate the observed scale.", True),
        (10500, 14000, "payoff", "The measured change answers our question.", "Reveal the verified comparison.", True),
    ]
    script = {
        "title": "Synthetic sample",
        "duration_ms": 14000,
        "sources": [
            {"id": "s1", "title": "Synthetic source", "reference": "local:fixture", "evidence": "Sample moved."}
        ],
        "beats": [
            dict(start_ms=a, end_ms=b, role=role, narration=n, visual=v, factual=f, source_ids=["s1"] if f else [])
            for a, b, role, n, v, f in rows
        ],
    }
    functions = ["hook", "setup", "evidence", "resolution"]
    emotions = ["curiosity", "neutral", "confidence", "satisfaction"]
    modes = ["graphic", "diagram", "data", "graphic"]
    transitions = ["opening", "contrast", "evidence", "resolution"]
    annotations = []
    for i, beat in enumerate(script["beats"]):
        annotations.append(
            {
                "beat_index": i,
                "function": functions[i],
                "transition": transitions[i],
                "link": None
                if i == 0
                else {
                    "from_index": i - 1,
                    "from_anchor": script["beats"][i - 1]["narration"],
                    "current_anchor": beat["narration"],
                },
                "emotion": emotions[i],
                "visual_mode": modes[i],
                "movement": "reveal",
                "visual_focus": beat["visual"],
                "opens": [{"id": "question", "prompt_anchor": "Why did the sample move?"}] if i == 0 else [],
                "resolves": [{"id": "question", "answer_anchor": "The measured change"}] if i == 3 else [],
            }
        )
    story = dict(
        mode="news",
        premise="Explain the synthetic comparison.",
        opening_anchor="Why did the sample move?",
        payoff_anchor="The measured change",
        annotations=annotations,
    )
    return profile, script, story


def test_clear_story_structure_is_review_not_certification():
    p, s, n = example()
    r = review_narrative_script(p, s, n)
    assert r["status"] == "draft_for_narrative_review"
    assert not r["issues"] and r["summary"]["questions_resolved"] == 1
    assert r["requires_review"] and not r["facts_verified"] and not r["retention_predicted"]
    assert not r["generated"] and not r["uploaded"]
    assert review_narrative_script(p, s, n)["packet_sha256"] == r["packet_sha256"]
    n["premise"] = "Another premise"
    assert review_narrative_script(p, s, n)["packet_sha256"] != r["packet_sha256"]


def test_flags_broken_continuity_unresolved_payoff_and_static_composition():
    p, s, n = example()
    n["annotations"][3]["resolves"] = []
    n["annotations"][1]["link"] = None
    for a in n["annotations"]:
        a["visual_mode"] = "text"
        a["movement"] = "static"
        a["emotion"] = "neutral"
    r = review_narrative_script(p, s, n)
    assert r["status"] == "needs_narrative_revision"
    assert {x["code"] for x in r["issues"]} >= {
        "unresolved_question",
        "missing_continuity_link",
        "repeated_static_composition",
        "uniform_emotion_direction",
    }


@pytest.mark.parametrize(
    "change",
    [
        lambda p, s, n: n.update(opening_anchor="Absent"),
        lambda p, s, n: n.update(payoff_anchor="Absent"),
        lambda p, s, n: n["annotations"][1]["link"].update(from_index=2),
        lambda p, s, n: n["annotations"][1]["link"].update(current_anchor="Absent"),
        lambda p, s, n: n["annotations"][2].update(function="hook"),
        lambda p, s, n: n["annotations"][1].update(transition="opening"),
        lambda p, s, n: n["annotations"][1].update(visual_focus="Absent"),
        lambda p, s, n: n["annotations"][3]["resolves"][0].update(id="unknown"),
        lambda p, s, n: n["annotations"][0].update(resolves=[{"id": "question", "answer_anchor": "sample"}]),
        lambda p, s, n: n["annotations"][2].update(opens=[{"id": "question", "prompt_anchor": "sample"}]),
        lambda p, s, n: n["annotations"][1].update(emotion="anything"),
        lambda p, s, n: n.update(mode="unsafe_code"),
    ],
)
def test_invalid_structural_data_rejected(change):
    p, s, n = example()
    change(p, s, n)
    with pytest.raises(ValueError):
        review_narrative_script(p, s, n)


def test_review_mcp_has_no_bridge_call():
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run():
        bridge = AsyncMock()
        async with create_connected_server_and_client_session(mcp.build(bridge=bridge)) as client:
            p, s, n = example()
            answer = await client.call_tool("freefall_review_narrative_script", dict(profile=p, script=s, narrative=n))
            assert not answer.isError
            result = answer.structuredContent or json.loads(answer.content[0].text)
            assert result["requires_review"] and not result["retention_predicted"]
        bridge.call.assert_not_called()

    asyncio.run(run())


def test_worker_review_private_summary(tmp_path):
    from test_companion_worker import invoke

    root = tmp_path / "workspace"
    job = root / "jobs" / "narrative1"
    job.mkdir(parents=True)
    p, s, n = example()
    (job / "plan.json").write_text(json.dumps(dict(profile=p, script=s, narrative=n)))
    code, reply = invoke("review_narrative", {"job_id": "narrative1"}, "--workspace", root)
    assert code == 0, reply
    assert reply["result"]["summary"]["questions_resolved"] == 1
    assert not reply["result"]["rendered"] and not reply["result"]["uploaded"]
    assert "Why did the sample move" not in json.dumps(reply)
    assert not (job / "output").exists()
    code, _ = invoke("render_narrative", {"job_id": "narrative1"}, "--workspace", root)
    assert code != 0

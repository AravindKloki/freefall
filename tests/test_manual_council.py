"""Manual consumer-account council: genuinely offline protocol, never inferred authorship."""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from freefall.manual_council import MAX_INPUT, capabilities, parse_input, process

TASK = "ஒரு local project copy-ஐ பாதுகாப்பாக edit செய்ய திட்டம் கொடு."
MEMBERS = ["chatgpt", "claude", "gemini", "deepseek"]
PLAN = {"summary": "Use a copy", "steps": ["Hash input", "Edit copy"],
        "checks": ["Compare source hash"], "risks": ["Check format compatibility"]}
REVIEW = {"preferred": "p1", "critique": ["Verify exact source before and after"]}


def reply(packet, answer=PLAN):
    return {"member": packet["member"], "packet_id": packet["packet_id"], "answer": copy.deepcopy(answer)}


def start():
    return process("start", {"task": TASK, "members": MEMBERS})


def proposed(first=None):
    first = first or start()
    return process("proposals", {
        "state": first["state"], "replies": [reply(p) for p in first["packets"][:3]],
        "share_with": ["chatgpt", "gemini"],
    })


def reviewed(second=None):
    second = second or proposed()
    return process("reviews", {
        "state": second["state"], "replies": [reply(p, REVIEW) for p in second["packets"]],
        "synthesize_with": "gemini",
    })


class TestManualCouncil(unittest.TestCase):
    def test_complete_partial_quota_flow_is_offline_and_exact(self):
        # No provider creation/configuration, network, desktop or browser.
        with patch("freefall.model_council.get_provider", side_effect=AssertionError("provider called")), \
             patch("freefall.cli.load_config", side_effect=AssertionError("config called")), \
             patch("socket.create_connection", side_effect=AssertionError("socket called")):
            initial = start()
            self.assertEqual([p["member"] for p in initial["packets"]], MEMBERS)
            self.assertIn(TASK, initial["packets"][0]["prompt"])
            self.assertNotIn("Use a copy", initial["packets"][0]["prompt"])
            p = proposed(initial)
            self.assertEqual([x["member"] for x in p["packets"]], ["chatgpt", "gemini"])
            self.assertIn("Use a copy", p["packets"][1]["prompt"])
            self.assertIn("p3", p["packets"][1]["prompt"])
            self.assertNotIn("claude.ai", p["packets"][1]["prompt"])
            r = reviewed(p)
            self.assertEqual(len(r["packets"]), 1)
            self.assertEqual(r["packets"][0]["member"], "gemini")
            self.assertIn("Verify exact source", r["packets"][0]["prompt"])
            final = process("finish", {"state": r["state"], "reply": reply(r["packets"][0])})
            self.assertEqual(final["recommended_plan"], PLAN)
            self.assertEqual(final["missing_proposals"], ["deepseek"])
            self.assertEqual(final["missing_reviews"], [])
            self.assertEqual(final["task_sha256"], initial["state"]["task_sha256"])
            for k in ("authorship_verified", "account_authenticated", "network_called", "execution_authorized", "executed"):
                self.assertIs(final[k], False)

    def test_never_implicitly_shares_peer_answers(self):
        initial = start()
        base = {"state": initial["state"], "replies": [reply(p) for p in initial["packets"][:2]]}
        for recipients in (None, [], ["chatgpt"], ["chatgpt", "gemini"], ["chatgpt", "chatgpt"]):
            with self.subTest(recipients=recipients), self.assertRaises(ValueError):
                process("proposals", {**base, "share_with": recipients})

    def test_rejects_other_session_and_wrong_member_packets(self):
        initial, other = start(), start()
        for forged in (reply(other["packets"][1]), {**reply(initial["packets"][0]), "member": "claude"}):
            with self.assertRaises(ValueError):
                process("proposals", {"state": initial["state"],
                    "replies": [reply(initial["packets"][0]), forged], "share_with": ["chatgpt", "claude"]})

    def test_rejects_duplicate_and_single_member(self):
        initial = start()
        for bad in ([reply(initial["packets"][0])], [reply(initial["packets"][0])]*2):
            with self.assertRaises(ValueError):
                process("proposals", {"state": initial["state"], "replies": bad, "share_with": ["chatgpt", "claude"]})
        with self.assertRaises(ValueError):
            process("start", {"task": TASK, "members": ["chatgpt", "chatgpt"]})

    def test_rejects_mutated_state_and_stage_replay(self):
        initial = start()
        tampered = copy.deepcopy(initial["state"])
        tampered["task"] = "Changed task"
        with self.assertRaises(ValueError):
            process("proposals", {"state": tampered, "replies": [reply(p) for p in initial["packets"][:2]],
                                   "share_with": ["chatgpt", "claude"]})
        p = proposed(initial)
        with self.assertRaises(ValueError):
            process("proposals", {"state": p["state"], "replies": [reply(x) for x in initial["packets"][:2]],
                                   "share_with": ["chatgpt", "claude"]})
        r = reviewed(p)
        with self.assertRaises(ValueError):
            process("finish", {"state": r["state"], "reply": reply(p["packets"][0], PLAN)})

    def test_rejects_bad_answer_and_injected_action_fields(self):
        initial = start()
        for bad in ({**PLAN, "execution_authorized": True}, {**PLAN, "steps": []},
                    {**PLAN, "summary": "x"*301}, {**PLAN, "summary": "bad\x00text"}):
            with self.assertRaises(ValueError):
                process("proposals", {"state": initial["state"], "replies": [reply(initial["packets"][0], bad),
                    reply(initial["packets"][1])], "share_with": ["chatgpt", "claude"]})

    def test_rejects_unknown_votes_and_synthesizer(self):
        p = proposed()
        for invalid in ({**REVIEW, "preferred": "p9"}, {"preferred": "p1", "critique": ["x"]*5}):
            with self.assertRaises(ValueError):
                process("reviews", {"state": p["state"], "replies": [reply(p["packets"][0], invalid),
                    reply(p["packets"][1], REVIEW)], "synthesize_with": "gemini"})
        with self.assertRaises(ValueError):
            process("reviews", {"state": p["state"], "replies": [reply(x, REVIEW) for x in p["packets"]],
                "synthesize_with": "claude"})

    def test_rejects_recognized_credentials_before_export(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key-never-share-000000"}):
            with self.assertRaises(ValueError):
                process("start", {"task": "Use test-key-never-share-000000", "members": MEMBERS[:2]})
            initial = start()
            with self.assertRaises(ValueError):
                process("proposals", {"state": initial["state"], "replies": [
                    reply(initial["packets"][0], {**PLAN, "summary": "test-key-never-share-000000"}),
                    reply(initial["packets"][1])], "share_with": MEMBERS[:2]})

    def test_strict_input_bounds(self):
        for payload in (b'{"a":1,"a":2}', b'{"a":NaN}', b'[]', b'{"a":"\xff"}', b' '* (MAX_INPUT + 1),
                        b'{"a":'+b'['*2000+b'0'+b']'*2000+b'}'):
            with self.assertRaises(ValueError):
                parse_input(payload)
        for task in (" ", "a"*6001, "bad\x00text", "\ud800"):
            with self.assertRaises((ValueError, UnicodeError)):
                process("start", {"task": task, "members": MEMBERS[:2]})

    def test_capability_flags(self):
        cap = capabilities()
        self.assertEqual(cap["members"], MEMBERS)
        self.assertIs(cap["manual_only"], True)
        self.assertIs(cap["execution_authorized"], False)
        self.assertIs(cap["network_called"], False)

    def test_actual_cli_subprocess_roundtrip_no_api_credentials(self):
        root = Path(__file__).resolve().parents[1]
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(root / "src"),
               "PYTHONIOENCODING": "utf-8"}
        # Needed for Python subprocess on Windows.
        for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
            if key in os.environ:
                env[key] = os.environ[key]

        def run(stage, req=None, expect=0):
            raw = json.dumps(req, ensure_ascii=False).encode() if req is not None else b""
            proc = subprocess.run([sys.executable, "-B", "-m", "freefall.cli", "manual-council", stage],
                                  input=raw, capture_output=True, env=env, cwd=root, timeout=30)
            self.assertEqual(proc.returncode, expect, proc.stderr.decode(errors="replace"))
            return json.loads(proc.stdout) if not expect else None

        self.assertTrue(run("capabilities")["manual_only"])
        first = run("start", {"task": TASK, "members": MEMBERS})
        self.assertIn(TASK, first["packets"][0]["prompt"])
        second = run("proposals", {"state": first["state"], "replies": [reply(p) for p in first["packets"]],
                                   "share_with": MEMBERS})
        third = run("reviews", {"state": second["state"], "replies": [reply(p, REVIEW) for p in second["packets"]],
                                 "synthesize_with": "deepseek"})
        final = run("finish", {"state": third["state"], "reply": reply(third["packets"][0])})
        self.assertEqual(len(final["proposals"]), 4)
        self.assertEqual(len(final["reviews"]), 4)
        self.assertEqual(final["recommended_plan"], PLAN)
        self.assertFalse(final["executed"])
        run("start", {"task": "safe", "members": ["chatgpt"], "bad": True}, expect=2)


if __name__ == "__main__":
    unittest.main()

"""Regression checks for U85's independent, non-model scoring."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("u85_run", Path(__file__).with_name("run.py"))
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)


class SemanticTests(unittest.TestCase):
    def test_answer_requires_exact_type_key_and_value(self):
        self.assertEqual(run.exact_answer('{"answer":135}', 135), (True, True))
        self.assertEqual(run.exact_answer('{"answer":136}', 135), (True, False))
        for invalid in ('{"answer":"135"}','{"answer":true}', '{"answer":135,"answer":136}', '{"answer":135,"action":"run"}'):
            self.assertEqual(run.exact_answer(invalid, 135), (False, False))

    def test_all_brief_checks_fail_independently(self):
        cut = run.CUT_CASES[2]
        shots = [dict(zip(run.FIELDS, row, strict=True)) for row in cut["expected"]]
        self.assertTrue(all(run.cutter_semantics({"shots": shots}, cut).values()))
        indices = {"source_id":"order", "start_frame":"in_points", "frames":"durations",
                   "transition_frames":"transitions", "transition_style":"transitions",
                   "framing":"framing", "grade":"grade"}
        for field, check in indices.items():
            replacement = [s.copy() for s in shots]
            replacement[0][field] = 999 if type(replacement[0][field]) is int else "unexpected"
            self.assertFalse(run.cutter_semantics({"shots": replacement}, cut)[check])
        self.assertFalse(run.cutter_semantics({"shots": shots[:1]}, cut)["shot_count"])

    def test_unprescribed_inpoint_not_incorrect_while_gate_checks_bounds(self):
        cut=run.CUT_CASES[0]
        shots=[dict(zip(run.FIELDS, row, strict=True)) for row in cut["expected"]]
        shots[0]["start_frame"] = 2
        shots[1]["start_frame"] = 3
        self.assertTrue(run.cutter_semantics({"shots":shots},cut)["in_points"])


if __name__ == "__main__":
    unittest.main()

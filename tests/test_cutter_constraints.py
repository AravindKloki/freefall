"""Exact explicit requirements never confer model/execution authority."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from freefall.cutter_constraints import SCHEMA, check_candidate, compile_candidate
from freefall.specialist_proposal import review


def put(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CutterConstraintsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.inp = self.root / "input.json"
        self.req = self.root / "requirements.json"
        self.out = self.root / "candidate.json"
        self.prompt = {"brief": "Three 30-frame shots, overlapping twice by six frames; exact total 78.",
                       "format": "landscape", "target_frames": 78,
                       "clips": [{"id": name, "sha256": char * 64, "frames": count,
                                  "description": "Original silent fixture", "transcript": []}
                                 for name, char, count in (("green", "a", 40), ("yellow", "b", 42), ("cyan", "c", 38))],
                       "speech_beats": [], "beat_frames": [0, 24, 48]}
        self.input_sha = put(self.inp, self.prompt)
        self.requirements = {"schema": SCHEMA, "input_sha256": self.input_sha,
            "shots": [{"source_id": name, "start_frame": start, "frames": 30,
                       "transition_frames": overlap, "transition_style": style, "framing": "fit", "grade": "neutral"}
                      for name, start, overlap, style in (("green", None, 0, "cut"),
                      ("yellow", 4, 6, "dissolve"), ("cyan", None, 6, "dissolve"))]}
        self.req_sha = put(self.req, self.requirements)

    def tearDown(self):
        self.tmp.cleanup()

    def compile(self):
        return compile_candidate(self.inp, self.req, self.out, input_sha256=self.input_sha,
                                 requirements_sha256=self.req_sha)

    def check(self):
        return check_candidate(self.inp, self.req, self.out, input_sha256=self.input_sha,
                               requirements_sha256=self.req_sha, candidate_sha256=sha(self.out))

    def update_requirements(self, updated):
        self.req_sha = put(self.req, updated)

    def test_compiler_exact_three_shot_dissolves(self):
        out = self.compile()
        self.assertTrue(out["constraints_valid"])
        self.assertTrue(out["contract_valid"])
        self.assertTrue(out["compiled_without_model"])
        self.assertEqual(out["candidate_sha256"], sha(self.out))
        self.assertEqual(out["requirements_sha256"], self.req_sha)
        current = json.loads(self.out.read_text())
        self.assertEqual([s["start_frame"] for s in current["shots"]], [0, 4, 0])
        self.assertEqual(sum(s["frames"] - s["transition_frames"] for s in current["shots"]), 78)
        self.assertEqual(out["contract_review"], review("cutter", self.inp, self.out, self.input_sha))
        self.assertEqual(out["pair_sha256"], self.check()["pair_sha256"])
        for k in ("artifact_verified", "human_approved", "execution_authorized", "executed"):
            self.assertIs(out[k], False)

    def test_contract_valid_wrong_order_rejected(self):
        self.compile()
        candidate = json.loads(self.out.read_text())
        candidate["shots"][1]["source_id"], candidate["shots"][2]["source_id"] = "cyan", "yellow"
        put(self.out, candidate)
        result = self.check()
        self.assertTrue(result["contract_valid"])
        self.assertFalse(result["constraints_valid"])
        self.assertIn("shot 2: source_id differs", result["constraint_issues"])

    def test_contract_valid_wrong_requested_start_rejected(self):
        self.compile()
        c = json.loads(self.out.read_text())
        c["shots"][1]["start_frame"] = 3
        put(self.out, c)
        r = self.check()
        self.assertTrue(r["contract_valid"])
        self.assertFalse(r["constraints_valid"])
        self.assertIn("shot 2: start_frame differs", r["constraint_issues"])

    def test_null_start_allows_other_legal_range(self):
        self.compile()
        c = json.loads(self.out.read_text())
        c["shots"][0]["start_frame"] = 10
        c["shots"][2]["start_frame"] = 8
        put(self.out, c)
        self.assertTrue(self.check()["constraints_valid"])

    def test_contract_invalid_source_range_rejected_even_if_unspecified(self):
        self.compile()
        c = json.loads(self.out.read_text())
        c["shots"][0]["start_frame"] = 11
        put(self.out, c)
        r = self.check()
        self.assertFalse(r["contract_valid"])
        self.assertFalse(r["constraints_valid"])

    def test_impossible_structured_timing_refuses_no_output(self):
        for field, value in (("start_frame", 20), ("frames", 31), ("transition_frames", 11),
                             ("transition_style", "cut"), ("source_id", "unknown"), ("grade", "invented")):
            with self.subTest(field=field):
                bad = copy.deepcopy(self.requirements)
                bad["shots"][1][field] = value
                self.update_requirements(bad)
                with self.assertRaises(ValueError):
                    self.compile()
                self.assertFalse(self.out.exists())

    def test_wrong_input_binding_refused_even_when_sidecar_hash_matches(self):
        r = copy.deepcopy(self.requirements)
        r["input_sha256"] = "d" * 64
        self.update_requirements(r)
        with self.assertRaises(ValueError):
            self.compile()
        self.assertFalse(self.out.exists())

    def test_modified_input_or_requirements_refused(self):
        raw = self.req.read_bytes()
        self.req.write_bytes(raw + b" ")
        with self.assertRaises(ValueError):
            self.compile()
        self.req.write_bytes(raw)
        self.inp.write_bytes(self.inp.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            self.compile()
        self.assertFalse(self.out.exists())

    def test_stale_candidate_hash_refused(self):
        self.compile()
        prior = sha(self.out)
        self.out.write_bytes(self.out.read_bytes() + b" ")
        with self.assertRaises(ValueError):
            check_candidate(self.inp, self.req, self.out, input_sha256=self.input_sha,
                            requirements_sha256=self.req_sha, candidate_sha256=prior)

    def test_refuse_overwrite_including_existing_input(self):
        self.compile()
        before = self.out.read_bytes()
        with self.assertRaises(ValueError):
            self.compile()
        self.assertEqual(self.out.read_bytes(), before)
        with self.assertRaises(ValueError):
            compile_candidate(self.inp, self.req, self.inp, input_sha256=self.input_sha,
                              requirements_sha256=self.req_sha)
        self.assertEqual(sha(self.inp), self.input_sha)

    def test_strict_fields_and_duplicate_json_refused(self):
        bad = copy.deepcopy(self.requirements)
        bad["shots"][1]["script"] = "execute anything"
        self.update_requirements(bad)
        with self.assertRaises(ValueError):
            self.compile()
        self.req.write_bytes(b'{"schema":"wrong","schema":"freefall.cutter.constraints.v1"}')
        self.req_sha = sha(self.req)
        with self.assertRaises(ValueError):
            self.compile()

    def test_unsupported_guided_crop_refused(self):
        bad = copy.deepcopy(self.requirements)
        bad["shots"][0]["framing"] = "guided-crop"
        self.update_requirements(bad)
        with self.assertRaises(ValueError):
            self.compile()
        self.assertFalse(self.out.exists())

    def test_recognized_credential_refused_without_candidate(self):
        changed = copy.deepcopy(self.prompt)
        changed["brief"] = "Do not share test-key-never-share-87654321"
        self.input_sha = put(self.inp, changed)
        self.requirements["input_sha256"] = self.input_sha
        self.update_requirements(self.requirements)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key-never-share-87654321"}), self.assertRaises(ValueError):
            self.compile()
        self.assertFalse(self.out.exists())

    def test_atomic_publication_failure_does_not_leave_a_partial_candidate(self):
        with patch("freefall.cutter_constraints.os.link", side_effect=FileExistsError("destination raced")):
            with self.assertRaises(FileExistsError):
                self.compile()
        self.assertFalse(self.out.exists())
        self.assertFalse(list(self.root.glob(".cutter-constraints-*")))

    def test_cli_actual_compile_check_and_reject(self):
        repo = Path(__file__).resolve().parents[1]
        env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(repo / "src")}
        for name in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
            if name in os.environ:
                env[name] = os.environ[name]
        common = ["--input", str(self.inp), "--input-sha256", self.input_sha,
                  "--requirements", str(self.req), "--requirements-sha256", self.req_sha]

        def run(mode, extra, expected):
            proc = subprocess.run([sys.executable, "-B", "-m", "freefall.cli", "cutter-constraints",
                                   mode, *common, *extra], env=env, capture_output=True, timeout=30)
            self.assertEqual(proc.returncode, expected, proc.stderr.decode(errors="replace"))
            return json.loads(proc.stdout) if proc.stdout else None

        compiled = run("compile", ["--output", str(self.out)], 0)
        self.assertFalse(compiled["execution_authorized"])
        result = run("check", ["--candidate", str(self.out), "--candidate-sha256", sha(self.out)], 0)
        self.assertTrue(result["constraints_valid"])
        c = json.loads(self.out.read_text())
        c["shots"][0]["grade"] = "studio"
        put(self.out, c)
        rejected = run("check", ["--candidate", str(self.out), "--candidate-sha256", sha(self.out)], 2)
        self.assertTrue(rejected["contract_valid"])
        self.assertFalse(rejected["constraints_valid"])
        self.assertFalse(rejected["execution_authorized"])


if __name__ == "__main__":
    unittest.main()

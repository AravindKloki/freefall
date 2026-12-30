import hashlib
import json
from collections import Counter
from pathlib import Path

from dataset import ROLES, SPLITS, dataset, oracle

ROOT = Path(__file__).resolve().parent


def test_unique_semantics_and_prompt_isolation():
    rows = dataset()
    assert len(rows) == 780
    semantics = [json.dumps([x["role"], x["contract"], x["candidate"]], sort_keys=True) for x in rows]
    assert len(set(semantics)) == 780
    assert len({x["prompt"] for x in rows}) == 780
    assert len({x["id"] for x in rows}) == 780


def test_balanced_roles_and_issues():
    counts = Counter((x["role"], x["split"], x["answer"]["issue"]) for x in dataset())
    for role, issues in ROLES.items():
        for split, n in SPLITS.items():
            for issue in ("none", *issues):
                assert counts[(role, split, issue)] == n


def test_oracle_recomputes_answers():
    for x in dataset():
        a = oracle(x["role"], x["contract"], x["candidate"])
        assert a == x["answer"]
        assert (a["decision"] == "accept") == (a["issue"] == "none")


def test_artifact_hashes_match_predeclared():
    proof = json.loads((ROOT / "dataset-proof.json").read_text())
    assert proof["sha256"] == hashlib.sha256((ROOT / "dataset.jsonl").read_bytes()).hexdigest()
    assert proof["unique_semantic_cases"] == 780
    assert (
        hashlib.sha256((ROOT / "prose.jsonl").read_bytes()).hexdigest()
        == "3b086c9302fb21c032c6fba8c07a8a3fb5303103115db55ec65a192eed2c23d8"
    )
    rows = [json.loads(x) for x in (ROOT / "prose.jsonl").read_text().splitlines()]
    assert len(rows) == 30 and all(x["id"].startswith("prose-") for x in rows)
    for role in ROLES:
        assert {x["answer"]["issue"] for x in rows if x["role"] == role} == {"none", *ROLES[role]}

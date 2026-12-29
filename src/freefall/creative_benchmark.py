"""Compare reviewed baseline/candidate creative decisions on held-out projects.

No inference, training, render, upload or synthetic review is performed.
Pairs must share an exact prompt, role, project and held-out split, while
pointing to distinct reviewed artifacts. Human ratings drive quality gates.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .creative_training import (
    MAX_PACKET, RUBRICS, STRONG_DIMENSIONS, _fields, _id, _sha, analyze,
    digest, read_corpus,
)
from .creative_specialists import ROLES

MIN_PROJECTS = 2
MIN_PAIRS = 2


def compare(corpus, plan, corpus_sha):
    report, _ = analyze(corpus)
    _fields(plan, "schema corpus_sha256 pairs", "benchmark plan")
    if type(plan["schema"]) is not int or plan["schema"] != 1 or _sha(plan["corpus_sha256"]) != corpus_sha:
        raise ValueError("Plan must bind the exact reviewed corpus")
    pairs = plan["pairs"]
    if not isinstance(pairs, list) or not 1 <= len(pairs) <= 600:
        raise ValueError("Provide a bounded list of reviewed benchmark pairs")
    records = {r["id"]: r for r in corpus["records"]}
    reviews = {r["id"]: r for r in report["review_results"]}
    used, prompt_keys, rows = set(), set(), []
    for item in pairs:
        _fields(item, "baseline candidate", "benchmark pair")
        old_id, new_id = _id(item["baseline"]), _id(item["candidate"])
        if old_id == new_id or old_id in used or new_id in used:
            raise ValueError("Do not reuse benchmark records")
        used.update((old_id, new_id))
        if old_id not in records or new_id not in records:
            raise ValueError("Benchmark records must exist in reviewed corpus")
        old, new = records[old_id], records[new_id]
        split, role = old["split"], old["specialist"]
        if split not in ("validation", "test") or role not in ROLES:
            raise ValueError("Only held-out specialist benchmarks are allowed")
        if (new["split"] != split or new["specialist"] != role
                or new["project_id"].casefold() != old["project_id"].casefold()
                or old["input"] is None or new["input"] != old["input"]
                or new["candidate"] is None or old["candidate"] is None):
            raise ValueError("Pair must preserve held-out project, split, role, exact brief and typed decision")
        if new["artifact_sha256"] == old["artifact_sha256"]:
            raise ValueError("Benchmark requires distinct artifacts")
        key = (split, role, old["project_id"].casefold(), digest(old["input"]))
        if key in prompt_keys:
            raise ValueError("Do not count repeated alternatives for one reviewed task twice")
        prompt_keys.add(key)
        a, b = reviews[old_id], reviews[new_id]
        if a["decision"] == "pending" or b["decision"] == "pending" or a["score"] is None or b["score"] is None:
            raise ValueError("Both artifacts require actual completed scored reviews")
        # Contract validation does not establish the legitimacy of the review.
        # Match reviewer identity to reduce score-scale drift across a pair.
        ra, rb = old["review"], new["review"]
        if ra["reviewer"] != rb["reviewer"] or ra["critical_checks"] is None or rb["critical_checks"] is None:
            raise ValueError("Use the same named reviewer and completed critical checks for each pair")
        dimension_changes = {dim: rb["scores"][dim] - ra["scores"][dim] for dim in RUBRICS[role]}
        delta = round(b["score"] - a["score"], 3)
        no_key_regression = all(dimension_changes[k] >= 0 for k in STRONG_DIMENSIONS[role])
        no_critical_regression = all(not passed or rb["critical_checks"][k] for k, passed in ra["critical_checks"].items())
        candidate_eligible = (b["decision"] == "approved" and not b.get("contract_issues")
                              and new["training_rights"] != "review-only")
        passed = candidate_eligible and delta >= 0 and no_key_regression and no_critical_regression
        rows.append(dict(split=split, role=role, project=old["project_id"], baseline=old_id, candidate=new_id,
                         baseline_artifact_sha256=old["artifact_sha256"], candidate_artifact_sha256=new["artifact_sha256"],
                         baseline_score=a["score"], candidate_score=b["score"], delta=delta,
                         dimension_changes=dimension_changes, accepted=passed))
    by_role = {}
    for role in ROLES:
        by_role[role] = {}
        for split in ("validation", "test"):
            group = [row for row in rows if row["role"] == role and row["split"] == split]
            count = len(group)
            projects = len({row["project"].casefold() for row in group})
            average_delta = round(sum(row["delta"] for row in group) / count, 3) if count else None
            ready = count >= MIN_PAIRS and projects >= MIN_PROJECTS
            passed = ready and all(row["accepted"] for row in group) and average_delta > 0
            by_role[role][split] = dict(pairs=count, independent_projects=projects, ready=ready,
                                       passed=passed, average_delta=average_delta,
                                       missing_pairs=max(0, MIN_PAIRS - count),
                                       missing_projects=max(0, MIN_PROJECTS - projects))
    return dict(schema=1, corpus_sha256=corpus_sha, pairs=rows, by_specialist=by_role,
                all_specialists_passed=all(s["passed"] for role in by_role.values() for s in role.values()),
                training_performed=False, weights_verified=False, benchmark_is_human_review_comparison=True,
                note="Pilot comparison only. No model training, weight provenance, independent review or frontier claim.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args(argv)
    try:
        corpus, sha = read_corpus(args.corpus)
        with args.plan.open("rb") as f:
            raw = f.read(MAX_PACKET + 1)
        if len(raw) > MAX_PACKET:
            raise ValueError("Benchmark plan exceeds byte budget")
        from .youtube_workflow import _unique_pairs
        plan = json.loads(raw, object_pairs_hook=_unique_pairs)
        result = compare(corpus, plan, sha)
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        parser.exit(2, f"Creative benchmark stopped: {exc}\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

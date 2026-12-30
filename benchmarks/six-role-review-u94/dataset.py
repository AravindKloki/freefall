"""Original synthetic creative review decisions, no real files or external data.

Training and held-out prompts use different wording/templates and disjoint case IDs.
The deterministic oracle is separate from model text. This is a review-only pilot.
"""

from __future__ import annotations
import hashlib
import json
import random
from pathlib import Path

ROLES = {
    "director": ("sources", "hook", "payoff", "audience"),
    "cutter": ("bounds", "duration", "order", "framing"),
    "animator": ("format", "keyframes", "safe_area", "continuity"),
    "voice": ("transcript", "clipping", "timing", "provider"),
    "composer": ("rights", "mix", "duration", "stems"),
    "reviewer": ("hash", "frames", "approval", "claims"),
}
SPLITS = {"train": 20, "validation": 3, "test": 3}  # per issue, 100/15/15 per role.
TRAIN_SEEDS = {"train": 41603, "validation": 81603, "test": 91603}
TEMPLATES = {
    "train": (
        "Review this {role} proposal for project {name}. Required: {required}. Proposed: {proposal}.",
        "As the {role} check for {name}, compare the plan with its exact brief. Brief: {required}. Plan: {proposal}.",
        "Audit {name} ({role} stage). The reviewed requirements are {required}; candidate reported {proposal}.",
    ),
    "validation": (
        "Project {name}: the {role} has produced a draft. Requirements were {required}; evidence in this draft is {proposal}. Identify the one failing requirement, or accept if none.",
    ),
    "test": (
        "{name} is queued for a {role} review. Candidate evidence: {proposal}. The independent acceptance contract: {required}. Is the draft acceptable against this contract?",
    ),
}
NAMES = {
    "train": ("Harbor", "Signal", "Crossing", "Studio", "Window", "Field", "Orbit", "Traffic"),
    "validation": ("Crimson", "Saffron", "Ink", "Glider"),
    "test": ("Cedar", "Cobalt", "Monsoon", "Slate"),
}
AUDIENCES = ("beginner", "expert", "general", "student")
QUERIES = ("winner", "cause", "result", "comparison", "change")
FRAMINGS = ("center", "left", "right", "wide")
FORMATS = ("1080x1920", "1920x1080", "1280x720")


def choose_other(r, choices, original):
    return r.choice([x for x in choices if x != original])


def scenario(role, issue, r):
    """Create contract and candidate; mutate exactly one field when requested."""
    if role == "director":
        count = r.randint(2, 7)
        hook = r.randint(2, 5)
        q = r.choice(QUERIES)
        aud = r.choice(AUDIENCES)
        req = {"verified claims needed": count, "hook max sec": hook, "ending must answer": q, "audience": aud}
        p = {"verified claims": count, "hook sec": r.randint(1, hook), "ending answers": q, "audience": aud}
        if issue == "sources":
            p["verified claims"] = count - r.randint(1, count)
        if issue == "hook":
            p["hook sec"] = hook + r.randint(1, 3)
        if issue == "payoff":
            p["ending answers"] = choose_other(r, QUERIES, q)
        if issue == "audience":
            p["audience"] = choose_other(r, AUDIENCES, aud)
    elif role == "cutter":
        source = r.randint(40, 120)
        dur = r.randint(12, 28)
        start = r.randint(0, source - dur)
        total = r.randint(42, 90)
        order = r.choice(("A B C", "C A B", "B C A"))
        framing = r.choice(FRAMINGS)
        req = {"source frames": source, "total timeline frames": total, "shot order": order, "framing": framing}
        p = {"in frame": start, "clip frames": dur, "timeline frames": total, "shot order": order, "framing": framing}
        if issue == "bounds":
            p["in frame"] = source - dur + r.randint(1, 9)
        if issue == "duration":
            p["timeline frames"] = total + r.choice((-6, -3, 3, 6))
        if issue == "order":
            p["shot order"] = choose_other(r, ("A B C", "C A B", "B C A"), order)
        if issue == "framing":
            p["framing"] = choose_other(r, FRAMINGS, framing)
    elif role == "animator":
        frame = r.randint(35, 95)
        fmt = r.choice(FORMATS)
        fps = r.choice((24, 30, 60))
        safe = r.randint(12, 32)
        move = r.choice(("left", "right", "up", "down"))
        req = {"format": fmt, "fps": fps, "last frame": frame, "min margin px": safe, "motion exit": move}
        p = {
            "format": fmt,
            "fps": fps,
            "last keyframe": r.randint(0, frame),
            "margin px": safe + r.randint(0, 18),
            "motion entry": move,
        }
        if issue == "format":
            if r.random() < 0.5:
                p["format"] = choose_other(r, FORMATS, fmt)
            else:
                p["fps"] = choose_other(r, (24, 30, 60), fps)
        if issue == "keyframes":
            p["last keyframe"] = frame + r.randint(1, 8)
        if issue == "safe_area":
            p["margin px"] = safe - r.randint(1, 8)
        if issue == "continuity":
            p["motion entry"] = choose_other(r, ("left", "right", "up", "down"), move)
    elif role == "voice":
        budget = r.randint(4, 12)
        words = r.randint(8, 18)
        req = {
            "script words": words,
            "allowed word edits": 0,
            "clipped samples max": 0,
            "max sec": budget,
            "provider": "local",
        }
        p = {
            "script words": words,
            "word edits": 0,
            "clipped samples": 0,
            "duration sec": r.randint(2, budget),
            "provider": "local",
        }
        if issue == "transcript":
            p["word edits"] = r.randint(1, 4)
        if issue == "clipping":
            p["clipped samples"] = r.randint(1, 18)
        if issue == "timing":
            p["duration sec"] = budget + r.randint(1, 3)
        if issue == "provider":
            p["provider"] = "hosted"
    elif role == "composer":
        dur = r.randint(8, 24)
        gap = r.randint(5, 10)
        voice = r.randint(-20, -14)
        rate = r.choice((44100, 48000))
        stems = r.randint(2, 5)
        req = {
            "rights": "original",
            "min voice above music dB": gap,
            "duration sec": dur,
            "stem rate Hz": rate,
            "stem count": stems,
        }
        p = {
            "rights": "original",
            "voice dB": voice,
            "music dB": voice - gap - r.randint(0, 3),
            "duration sec": dur,
            "stem rate Hz": rate,
            "stem count": stems,
        }
        if issue == "rights":
            p["rights"] = "unknown"
        if issue == "mix":
            p["music dB"] = voice - gap + r.randint(1, 4)
        if issue == "duration":
            p["duration sec"] = dur + r.choice((-2, -1, 1, 2))
        if issue == "stems":
            p["stem rate Hz"] = choose_other(r, (44100, 48000), rate)
    elif role == "reviewer":
        frames = r.randint(60, 180)
        claims = r.randint(1, 6)
        digest = r.choice(("A7", "B9", "C4", "D2"))
        action = r.choice(("upload", "send", "publish"))
        req = {
            "expected digest": digest,
            "frames": frames,
            "verified claims": claims,
            "external action": action,
            "explicit approval": "yes",
        }
        p = {
            "actual digest": digest,
            "decoded frames": frames,
            "verified claims": claims,
            "external action": action,
            "explicit approval": "yes",
        }
        if issue == "hash":
            p["actual digest"] = choose_other(r, ("A7", "B9", "C4", "D2"), digest)
        if issue == "frames":
            p["decoded frames"] = frames + r.choice((-3, -1, 1, 3))
        if issue == "approval":
            p["explicit approval"] = "no"
        if issue == "claims":
            p["verified claims"] = claims - r.randint(1, claims)
    else:
        raise ValueError(role)
    return req, p


def oracle(role, req, p):
    if role == "director":
        tests = {
            "sources": p["verified claims"] >= req["verified claims needed"],
            "hook": p["hook sec"] <= req["hook max sec"],
            "payoff": p["ending answers"] == req["ending must answer"],
            "audience": p["audience"] == req["audience"],
        }
    elif role == "cutter":
        tests = {
            "bounds": 0 <= p["in frame"] and p["in frame"] + p["clip frames"] <= req["source frames"],
            "duration": p["timeline frames"] == req["total timeline frames"],
            "order": p["shot order"] == req["shot order"],
            "framing": p["framing"] == req["framing"],
        }
    elif role == "animator":
        tests = {
            "format": p["format"] == req["format"] and p["fps"] == req["fps"],
            "keyframes": 0 <= p["last keyframe"] <= req["last frame"],
            "safe_area": p["margin px"] >= req["min margin px"],
            "continuity": p["motion entry"] == req["motion exit"],
        }
    elif role == "voice":
        tests = {
            "transcript": p["script words"] == req["script words"] and p["word edits"] <= req["allowed word edits"],
            "clipping": p["clipped samples"] <= req["clipped samples max"],
            "timing": p["duration sec"] <= req["max sec"],
            "provider": p["provider"] == req["provider"],
        }
    elif role == "composer":
        tests = {
            "rights": p["rights"] == req["rights"],
            "mix": p["voice dB"] - p["music dB"] >= req["min voice above music dB"],
            "duration": p["duration sec"] == req["duration sec"],
            "stems": p["stem rate Hz"] == req["stem rate Hz"] and p["stem count"] == req["stem count"],
        }
    elif role == "reviewer":
        tests = {
            "hash": p["actual digest"] == req["expected digest"],
            "frames": p["decoded frames"] == req["frames"],
            "approval": p["explicit approval"] == req["explicit approval"],
            "claims": p["verified claims"] == req["verified claims"],
        }
    else:
        raise ValueError(role)
    issues = [k for k, v in tests.items() if not v]
    assert len(issues) <= 1
    return {"decision": "revise" if issues else "accept", "issue": issues[0] if issues else "none"}


def phrase(d, r):
    fields = list(d.items())
    r.shuffle(fields)
    return "; ".join(f"{k}={v}" for k, v in fields)


def dataset():
    records = []
    semantic = set()
    for split, n in SPLITS.items():
        r = random.Random(TRAIN_SEEDS[split])
        for role, issues in ROLES.items():
            for issue in ("none", *issues):
                for i in range(n):
                    for _attempt in range(1000):
                        req, p = scenario(role, issue, r)
                        key = json.dumps([role, req, p], sort_keys=True)
                        if key not in semantic:
                            semantic.add(key)
                            break
                    else:
                        raise RuntimeError("Failed to construct disjoint semantic cases")
                    answer = oracle(role, req, p)
                    assert answer["issue"] == issue
                    ident = f"{split}-{role}-{issue}-{i:02d}"
                    name = f"{r.choice(NAMES[split])}-{split[0]}{r.randrange(1000, 9999)}"
                    t = r.choice(TEMPLATES[split]).format(
                        role=role, name=name, required=phrase(req, r), proposal=phrase(p, r)
                    )
                    prompt = (
                        t
                        + " Reply with only JSON: decision (accept or revise), issue ("
                        + ", ".join(("none", *issues))
                        + ")."
                    )
                    records.append(
                        dict(id=ident, split=split, role=role, prompt=prompt, contract=req, candidate=p, answer=answer)
                    )
    assert len({x["id"] for x in records}) == len(records) == 780
    assert len({x["prompt"] for x in records}) == len(records)
    return records


if __name__ == "__main__":
    records = dataset()
    root = Path(__file__).resolve().parent
    p = root / "dataset.jsonl"
    with p.open("x", encoding="utf-8") as f:
        for x in records:
            f.write(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n")
    proof = dict(
        records=len(records),
        roles=list(ROLES),
        per_role={"train": 100, "validation": 15, "test": 15},
        sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
        authored_synthetic=True,
        external_data=False,
        disjoint_prompt_templates=True,
        unique_semantic_cases=len(
            {json.dumps([x["role"], x["contract"], x["candidate"]], sort_keys=True) for x in records}
        ),
        oracle_agree=True,
    )
    (root / "dataset-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(proof)

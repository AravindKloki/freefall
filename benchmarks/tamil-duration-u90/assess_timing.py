"""Fail-closed research acceptance for duration adapter candidates.
Even a timing pass would not confer human speech-quality or production approval.
"""

import json
from pathlib import Path


def assess(baseline, candidate, recognition_before, recognition_after):
    # Both original and fresh heldout groups must improve MAE. ASR is merely
    # an independent non-regression proxy, not a human pronunciation rating.
    improvements = {
        name: 1 - candidate[name]["mae_seconds"] / baseline[name]["mae_seconds"] for name in ("test", "new_test")
    }
    passes_timing = all(x > 0 for x in improvements.values())
    passes_recognition = recognition_after <= recognition_before
    return {
        "relative_mae_improvements": improvements,
        "recognition_character_edits_before": recognition_before,
        "recognition_character_edits_after": recognition_after,
        "timing_pass": passes_timing,
        "recognition_proxy_pass": passes_recognition,
        "eligible_for_further_human_review": passes_timing and passes_recognition,
        "production_approved": False,
    }


def main():
    root = Path(__file__).resolve().parent
    proof = json.loads((root / "bias-research-proof.json").read_text())
    head = json.loads((root / "head-research-proof.json").read_text())

    def edits(name):
        return sum(x["character_edits"] for x in json.loads((root / name).read_text())["rows"])

    baseline_asr = json.loads((root.parent / "rasa-voice-u89/asr-results.json").read_text())
    matched = [
        x
        for x in baseline_asr["rows"]
        if x["case"] == "emotion-phrase" and x["emotion"] in {"happy", "sad", "surprise"}
    ]
    assert len(matched) == 3
    before = sum(x["character_edits"] for x in matched)
    result = {
        "schema": "freefall.u90.timing-decision.v1",
        "actual_257_parameter_head_trained": head["actual_timing_head_weights_trained"],
        "actual_1_parameter_bias_trained": proof["learned_log_duration_bias"] != 0,
        "same_base_pretrained_weights": True,
        "projection_head": assess(proof["before"], proof["previous_257_head"], before, edits("head-audition-asr.json")),
        "bias_head": assess(proof["before"], proof["after_bias_head"], before, edits("bias-audition-asr.json")),
        "production_replacement": False,
        "human_speech_quality_review_performed": False,
        "voice_identity_or_emotion_embedding_trained": False,
        "note": "The second experiment uses new utterances by the same five heldout volunteers after observing the initial test. It is not a new independent speaker population.",
    }
    (root / "decision.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

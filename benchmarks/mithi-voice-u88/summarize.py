import json
import statistics
import pathlib
import hashlib

root = pathlib.Path(__file__).resolve().parent


def load(name):
    return json.loads((root / name).read_text())


rows = load("asr-results.json")["rows"]
assert len(rows) == 36
result = {
    "schema": "freefall.mithi.u88-comparison.v1",
    "speech_training_performed": False,
    "physical_windows_inference_verified": False,
    "human_listening_review_performed": False,
    "commercial_api_calls": 0,
    "original_unique_benchmark_utterances": 7,
    "matched_voices": ["charvi", "satvik"],
    "synthesized_utterances": 36,
    "minimal_pair_takes": 12,
    "asr_model": "Systran/faster-whisper-small@536b0662742c02347bc0e980a01041f333bce120",
    "note": "ASR CER excludes spaces and punctuation (NFC codepoints), not human pronunciation accuracy. Mixed-script comparisons penalize Tamil transliteration of English words. No reverb/RT60 or MOS measurement. Model timings are CPU observations, not hardware benchmarks.",
    "models": {},
}
for mode in ("edge", "flash"):
    j = load(f"{mode}-results.json")
    r = j["rows"]
    assert all(x["status"] == "ok" for x in r)
    same = [x for x in r if x["voice"] in ("charvi", "satvik")]
    model = load(f"{mode}/api-metadata.json")
    pairs = {}
    for title, cases in [
        ("english", {"en-neutral", "en-expressive"}),
        ("tamil", {"ta-neutral", "ta-expressive", "ta-retroflex"}),
        ("mixed_script", {"mixed-script"}),
        ("romanized_tamil", {"romanized"}),
    ]:
        a = [x for x in rows if x["model"] == mode and x["voice"] in ("charvi", "satvik") and x["case"] in cases]
        we = sum(x["word_edits"] for x in a)
        nw = sum(x["reference_words"] for x in a)
        ce = sum(x["character_edits"] for x in a)
        nc = sum(x["reference_characters"] for x in a)
        pairs[title] = dict(
            takes=len(a),
            word_edits=we,
            reference_words=nw,
            wer=round(we / nw, 4),
            character_edits=ce,
            reference_characters=nc,
            cer=round(ce / nc, 4),
            exact_space_punctuation_normalized=sum(x["exact"] for x in a),
        )
    pros = load(f"{mode}-prosody-results.json")["rows"]
    assert len(pros) == 6 and all(x["status"] == "ok" for x in pros)
    result["models"][mode] = dict(
        model=model["id"],
        revision=model["sha"],
        license=model["cardData"]["license"],
        total_takes=len(r),
        matched_takes=len(same),
        total_matched_synthesis_seconds=round(sum(x["seconds"] for x in same), 3),
        median_matched_realtime_factor=statistics.median(x["rtf"] for x in same),
        load_seconds=j["load_seconds"],
        clipped_samples=sum(x["clipped_samples"] for x in r),
        rms_min_dbfs=min(x["rms_dbfs"] for x in r),
        rms_max_dbfs=max(x["rms_dbfs"] for x in r),
        asr=pairs,
        prosody=[
            dict(
                case=x["case"],
                duration_s=x["duration_s"],
                f0_median_hz=x["f0_median_hz"],
                f0_p90_hz=x["f0_p90_hz"],
                clipped_samples=x["clipped_samples"],
            )
            for x in pros
        ],
        built_in_voices=j["voices"],
    )
    # Verify WAV payloads exactly as received at benchmark.
    for x in r + pros:
        p = root / "output" / f"{mode}-{x['voice']}-{x['case']}.wav"
        assert hashlib.sha256(p.read_bytes()).hexdigest() == x["wav_sha256"]
(root / "summary.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(result, indent=2, ensure_ascii=False))

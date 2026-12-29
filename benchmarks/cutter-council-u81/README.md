# Actual cutter council and exact-byte review

Dec 30, 2026; Linux cloud CPU inference only. Same checksum-verified official
Qwen2.5 1.5B Instruct Q4_K_M, SmolLM2 360M Instruct Q8_0, llama.cpp b13368 assets
as [U80's native council](../model-council-u80/README.md), freshly redownloaded
and independently matched. Two loopback servers were authenticated using a
fresh random temporary key, with the web UI off and CORS limited to localhost.
No hosted inference or paid service.

**Original synthetic source fixture:** FFmpeg `color=c=red:s=320x180:r=30` and
`color=c=blue:s=320x180:r=30`, 35 and 36 output frames respectively, H.264
`yuv420p`, silent. `ffprobe -count_frames` independently measured both frame
counts before inference. Exact source hashes and original reviewed brief are
in [input.json](input.json); both source files' byte hashes were rechecked
unchanged after inference. Asset files were generated in scratch, not uploaded.

Actual `freefall cutter-council` **two model calls, 41.09 seconds** excluding
source creation and model-server startup; CLI exit 0 because one contract-valid
candidate was available. [Exact CLI receipt](receipt.json) and [measurement](measurement.json).

- Qwen submitted red start=0, 30 frames; blue start=3, 30 frames; zero overlap,
  hard cut, neutral grade, fit. This matches source ranges, order, rate/duration
  and two-shot brief. Its second shot's free-text purpose confusingly says
  blue followed by red; the actual shot ordering is correct. The gate validates
  the deterministic range/shot decision, not whether prose is truthful.
- SmolLM2's proposed shot range exceeded the available source and was rejected
  by the existing production specialist validator despite structured decoding.
  The council did not ask it to approve or send an invalid plan to another model.
- Only Qwen survived, so **no peer review** or consensus was claimed. The exact
  kept [candidate JSON bytes](selected-candidate.json) were separately passed to
  the existing U78 CLI; [independent review receipt](independent-review.json)
  matches the exact pair hash. Both receipts expressly deny authorization.

This is actual model-generated, contract-validated editing advice on one small
original test, not a video render, production-quality editing, acoustic training,
Windows acceptance or live paid-provider proof. Model quality is not established
by one passing plan. A next test should check independent task semantics,
source binding and an explicitly approved fixture render without granting
execution permission to the model itself.

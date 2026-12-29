# Source-bound cutter handoff (U82)

`freefall cutter-handoff` joins an exact U78 `specialist_proposal` review and
U81 candidate to the existing local timeline format. It never starts a model,
a renderer, a desktop action, a publisher or an approval issuer.

## Local workflow

1. Review exact input SHA-256, then use `cutter-council` (or supply an exact
   local candidate). The model cannot choose file paths.
2. Save the selected `candidate_json` **as its exact bytes**, no reserialization
   or trailing newline added. Run the existing review gate:
   `python -m freefall.specialist_proposal --role cutter --input reviewed.json --candidate candidate.json --input-sha256 INPUT_SHA > review.json`.
3. Independently inspect the source files and their rights. Prepare a local
   JSON mapping with exactly the used source IDs, e.g.
   `{"assets":{"red":{"file":"red.mp4","sha256":"...","rights":"owned","rights_note":"original fixture"}},"narration":null}`.
   Include each used source once. The source files and fresh output manifest
   must be in the same ordinary local folder. Pin the mapping SHA-256 before
   requesting preparation. This initial bridge deliberately accepts silent
   timelines only; narration or music requires separate review.
4. Run the review-only handoff using the exact reviewed pair and mapping:

```shell
freefall cutter-handoff --input reviewed.json --candidate candidate.json --review review.json --mapping asset-map.json --output new-timeline.json --input-sha256 INPUT_SHA --pair-sha256 PAIR_SHA --mapping-sha256 MAP_SHA --ffprobe /path/to/trusted/ffprobe
```

Use a trusted installed FFprobe executable (on Windows, an explicit `ffprobe.exe`
path). Output must be fresh; the command never overwrites files. It checks
all input and mapping pins, independently recomputes the full inert specialist
receipt, refuses modified or stale receipt labels, validates exact mapping and
real source-byte hashes, creates a temporary verified snapshot using the
existing companion media boundary, measures decoded native frame counts and
regular timestamps, and refuses rate/count discrepancies. In this bounded
pilot, source clips must be native CFR 30 or 60 fps, at most 60 seconds; native
60 fps also retains the existing HD resolution requirements. The original
source files and reviewed JSON packets are rehashed after probing and any
change stops publication. All temporary preparation files are removed.

The generated manifest and receipt include the same manifest and asset-set
hashes the existing companion approval code binds. Inspect that exact
manifest, source rights and actual action before issuing a separate local
approval. The receipt does not certify truth of source descriptions or source
provenance/ownership, visual quality, or human consent. Its flags intentionally
remain `human_approved: false`, `approved_to_render: false`,
`execution_authorized: false`, `rendered: false`. A later rendering path must
re-snapshot and validate the actual asset bytes; the preflight is not an
execution token.

## Verification

62 scoped tests passed (including real FFprobe measurement, wrong frame rate,
stale input/candidate/map/pair, forged receipt, altered source and non-overwrite
cases). The exact U81 model proposal was source-bound to the original measured
35/36-frame clips. A separate synthetic development test checked missing/stale/
replayed approvals and rendered exactly 60 frames, red then blue, at native
30 fps with no audio. Both source hashes remained unchanged. That test used a
fixture-only test permit, not human approval or permission conferred by the
model. [Technical evidence](../benchmarks/cutter-handoff-u82/README.md).

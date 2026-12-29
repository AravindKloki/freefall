# Contract-validated cutter council (U81)

The generic U80 council demonstrated actual local model deliberation, but its
recommendation missed an explicitly requested verification step. Agreement and
valid JSON are not correctness. The first specialized council therefore uses
Freefall's existing **production cutter decision contract** and U78 exact-byte
proposal review gate to accept or reject each raw model answer.

## Run on a reviewed input

Prepare the same cutter input JSON used by `creative_training.validate_cutter`:
`brief`, `format`, `target_frames`, `clips` (identified clip descriptions,
source SHA-256, measured frame count and timed transcript), `speech_beats` and
`beat_frames`. Review the exact source inventory, rights, and measured frames
first. The council does not open source media, verify its labels/hashes or
render a video. The pilot supports 2–4 shots with fit or center-crop schema
constraints; the independent production validator remains authoritative.

Capture the exact input hash before inference (for example PowerShell
`(Get-FileHash -Algorithm SHA256 -LiteralPath 'reviewed.json').Hash.ToLowerInvariant()`
or `sha256sum reviewed.json`). Use that exact value:

```shell
freefall cutter-council --input reviewed.json --input-sha256 EXACT_SHA256 --member ollama:qwen3:4b --member ollama:ANOTHER_INSTALLED_MODEL
```

A blank `--member` list is the same local Ollama default as the generic
council. A separately authorized hosted endpoint uses the same `--allow-hosted`
and, where applicable, `--allow-api` flags. Those members receive reviewed
inventory/transcripts and valid peer decisions, not source files or paths;
never send sensitive material to a hosted model. No paid or hidden fallback.
The entire request is validated before any provider is created. The selected
file is rehashed before/after calls; a changed file discards the run and no
candidate is selected. The request's file path stays local. Known credential
patterns are refused rather than silently changing the hash-bound data.

## What is actually checked

- Local compatible servers receive a per-source JSON schema, which limits
  known clip identifiers, frame ranges, shot count and allowed treatment.
  `--plain-local` is available for older servers; validation still applies.
- Every raw proposal goes through the same U78 in-memory exact-byte gate:
  duplicate fields, nonfinite JSON, unknown source, zero/oversized shot,
  out-of-source range, transition arithmetic, unsupported treatment/framing,
  and total target-duration mismatch are rejected. Source IDs and hashes
  represent the reviewed input only, not an independent audit of real files.
- Only contract-valid proposals can be shared for peer critique. One accepted
  candidate remains explicitly unreviewed. If multiple are valid, peer votes
  may recommend an existing exact candidate only with at least two reviews and
  strict majority of all valid proposers. A tie stays unresolved. No synthesis
  can rewrite the accepted bytes. No suggestion is returned when all fail.
- The output contains each checked candidate's exact-byte SHA-256 and pair
  hash, valid candidate JSON text (unchanged), review preferences and failure
  categories. Any kept `candidate_json` can be written exactly to a chosen
  file and re-reviewed by `python -m freefall.specialist_proposal --role cutter
  --input ... --candidate ... --input-sha256 ...`. It is still not authorization.
- The domain gate validates hard structural constraints, not every phrase in
  the natural-language brief, creative quality, source-file truth, rights or
  user consent. Every receipt is inert: `human_approved`, `execution_authorized`,
  `executed` and artifact verification flags remain false. No media is changed
  and no command is passed to the computer-use brain.

Scope: cutter first; extending the same boundary to additional production
specialists, source verification, review-bound execution and local Windows MGC
integration remain separate tasks. A generic plan is not a valid edit decision.

## Verified U81 result

On two measured locally generated source clips, Qwen's actual 30+30 frame
candidate passed the production range/duration validator, while SmolLM2's
candidate was refused for exceeding a clip. Two actual calls took 41.09 s.
The exact selected bytes re-passed the U78 CLI with matching pair hash; no
execution or peer agreement was inferred. 87 scoped regression tests passed.
[Benchmark and exact receipts](../benchmarks/cutter-council-u81/README.md).

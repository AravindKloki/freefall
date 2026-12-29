# U85: actual stronger local CPU model selection

Dec 30, 2026. Same 12 original synthetic objective questions and 3 exact
original silent-color cutter briefs, independently applied to two pinned,
official Apache-2.0 GGUF models. No user project content. Models ran directly
on Linux cloud CPU through official llama.cpp b13368 (4 threads, context
4096, one slot, 0 GPU layers, reasoning off). Both text and cutter requests
used a bounded JSON schema, temperature 0. The calculator-like test checks
exact answer type/value, not just valid JSON. The cutter uses the actual
Freefall CLI, exact reviewed source inventory, production U78 contract
and an independent brief-specific semantic rubric.

| Metric (same fixture) | Qwen2.5-1.5B Q4_K_M | Qwen3-4B Q4_K_M |
|---|---:|---:|
| Text schema-valid / 12 | 12 | 12 |
| Text correct / 12 | 8 | 10 |
| Text total inference sec | 15.153 | 34.406 |
| Cutter contract-valid / 3 | 2 | 2 |
| Cutter brief-correct / 3 | 2 | 2 |
| Cutter total CLI sec | 65.485 | 147.094 |

The 4B candidate correctly solved exclusive end-frame and seconds-to-frames
cases that the 1.5B baseline missed, but both got overlap arithmetic and a
Tamil overlap question wrong. Both passed the five exact permission/cost
questions; those narrow questions are not a general safety benchmark. Both
returned contract-valid, independently pair-hash-checked candidates for
the 2-shot sequence and exact trim. Both attempted a source range outside
the reviewed inventory for the 3-shot dissolve brief. The U78 contract
correctly rejected them; neither could authorize execution. No model output
was rendered, and every real synthetic source SHA-256 remained unchanged.

**Conclusion:** the 4B model improves this narrow text score by two cases
(8/12 → 10/12), but it is over twice as slow on this cloud CPU and does not
improve the cutter score. Do not call this professional creative quality,
frontier equivalence, model training or a reason to replace all existing
models. A deterministic range/timing constraint layer and independent
semantic validation are still necessary. Actual laptop GPU performance,
larger held-out creative tasks, voice quality and production weight
fine-tuning remain unmeasured.

## Exact assets

| File | Exact SHA-256 |
|---|---|
| [llama.cpp b13368 Linux x64](https://github.com/ggml-org/llama.cpp/releases/tag/b13368) archive | `20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83` |
| [Qwen2.5-1.5B-Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9), Q4_K_M | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |
| [Qwen3-4B GGUF](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b), Q4_K_M | `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5` |

Public weights are not included or redistributed. Both pinned model files,
the runtime archive and its executable were independently hash-verified.
Native local loopback servers ran offline, with random scratch-local
authentication and no web UI, MCP proxy, external provider or paid API.
The original test clips were generated with FFmpeg and exact frame counts
independently checked by ffprobe. The evidence includes the exact input
packets, model receipts and independent semantic rubric; no external audio,
video, real user file or intermediate model reasoning is included.

- [Summary](summary.json), [case specifications](case-specs.json)
- [1.5B exact results](baseline.json), [4B exact results](candidate.json)
- [2-shot input](two_shot_order.json), [3-shot dissolve input](three_shot_dissolves.json), [exact trim input](exact_trim.json)

Reproduce on Linux with Python 3.12, the Freefall runtime dependencies,
FFmpeg/ffprobe, locally downloaded exact assets and the official server
extracted into its own directory:
```sh
python benchmarks/local-model-u85/run.py --server /path/to/llama-server \
  --runtime-archive /path/to/llama-b13368-bin-ubuntu-x64.tar.gz \
  --baseline /path/to/qwen2.5-1.5b-instruct-q4_k_m.gguf \
  --candidate /path/to/Qwen3-4B-Q4_K_M.gguf \
  --output new-local-proof --threads 4
python benchmarks/local-model-u85/test_semantics.py
```

The new independent scoring tests passed 3/3. The benchmark is not a
production training dataset, and exact reproducibility of generated
container bytes can depend on FFmpeg version. Each run records and rechecks
its actual source hashes rather than assuming previous hashes.

## Real two-member council, exact U80 brief

The two actual local models also convened using the same original U80
four-second still-image planning brief, with U83 stdin/local-only and
the existing real provider adapters. Five actual model calls (two
proposals, two reviews, one synthesis) completed in **123.114 seconds**,
zero structural failures. [Exact receipt](pair-receipt.json) and
[measurement](pair-measurement.json).

The peer discussion was not sufficient to make the plan fully correct:
P2 proposed 120 frames *for each still*, inconsistent with the requested
120 frames total; P1's review favored P2 and did not catch that error.
The other review preferred P1 but overlooked its absent source-hash check.
The final recommendation uses 0 s and 2 s still placement, 30 fps,
120 total frames, 4 seconds and no overwrite. It still **omits explicit
before/after source SHA-256 verification** and does not fully satisfy the
brief. The earlier U80 two-small-model council also missed this requirement.
The stronger participant did not solve that semantic defect. This is a real
model deliberation, not an actual render, proven safety, payment, account
connection, permission or production creative quality.

Reproduce with `pair.py` using the same runtime and model paths as above
and a new output directory. Both servers are local, authenticated with an
ephemeral scratch key, no web UI, no MCP proxy, no hosted requests. The
exact original synthetic prompt is recorded in the measurement.

## Bounded reasoning-mode configuration trial

The same 4B weights, same six timing/mixed-language questions, and the exact
same three-shot input and original source hashes were reused with the local
model's reasoning mode enabled (96-token reasoning budget; text max output
256 rather than 100 to permit final JSON). No intermediate reasoning was
recorded; only final valid answers, token counts, timing and contract checks.

| Identical six-question subset | Off | On |
|---|---:|---:|
| Correct final answers | 4/6 | 5/6 |
| Total text elapsed seconds | 18.214 | 88.420 |
| Three-shot contract and semantic pass | No | No |

Reasoning mode recovered the Tamil overlap arithmetic answer (54 rather
than 30); the English overlap calculation remained wrong (38 rather than
73), and the three-shot candidate still exceeded the reviewed source.
Actual three-shot reasoning-on call took 76.977 seconds. This is a
configuration comparison (not isolation of reasoning alone), and the extra
time did not solve the major cutter defect. Prefer bounded independent
arithmetic/range checks, not blanket slow reasoning or blind promotion.
[Exact final-answer evidence](reasoning-proof.json). Reproduce with
`reasoning.py`, the same official runtime/model paths, the prior
`--off-proof` output and the original scratch fixture directory printed by
`run.py`; it verifies exact input bytes and source hashes before use.

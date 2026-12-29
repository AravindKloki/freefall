# U80 live local-model benchmark

Task (original synthetic test, no user data or external assets):

> Plan a four-second silent video from two locally generated solid-color stills, two seconds each. Output exactly 120 frames at 30 frames per second. Never overwrite either source. Name a verification step for exact frame count, duration and untouched source hashes. No outside assets or uploads.

Runtime: pinned official [llama.cpp b13368](https://github.com/ggml-org/llama.cpp/releases/tag/b13368), Linux x64 CPU, 4 threads per server, 8192 token context, no GPU, one local inference slot per server. Actual calls through the Freefall CLI and existing OpenAI-compatible adapters on separate loopback ports. No hosted inference or paid API calls. Model data files are not included here.

| Asset | Exact pinned SHA-256 |
|---|---|
| llama-b13368-bin-ubuntu-x64.tar.gz | `20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83` |
| [Qwen2.5-1.5B-Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9) | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |
| [SmolLM2-360M-Instruct Q8_0](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct-GGUF/tree/593b5a2e04c8f3e4ee880263f93e0bd2901ad47f) | `48ab3034d0dd401fbc721eb1df3217902fee7dab9078992d66431f09b7750201` |

Both model files are from their original authors, Apache-2.0; file SHA-256s
were independently matched before inference. The benchmark uses a fresh isolated
home and loopback-only endpoints. These small CPU models do **not** represent
ChatGPT, Claude, Gemini or DeepSeek frontier quality.

## Plain JSON (U79)

Actual CLI exit 2 after 45.94 s (model startup excluded), two local model calls,
0/2 proposals accepted: Qwen returned invalid JSON and SmolLM2 was rejected as
invalid or incomplete (`JSONDecodeError` and `ValueError` in the exact receipt).
Peer critique and synthesis correctly did not run. Nothing was executed.
See [exact CLI receipt](plain.json).

## Schema-constrained JSON (U80)

Actual CLI exit 0, **102.38 s** (model startup excluded). Two independent
proposals, two peer critiques and a local moderator synthesis completed, five
actual local model calls, zero rejected structured replies. No provider charge,
external hosted model, screen capture or action. Exact [CLI receipt](constrained.json).
Both model files and the task were unchanged from the plain run. The intervention
also lowered local sampling temperature to zero, and the second loopback run
used an ephemeral API key. This is an end-to-end configuration comparison,
not an isolated causal estimate of grammar alone.

**Semantic review (not a quality pass):** P1 correctly planned 30 fps, two
2-second stills, 120 frames, 4 seconds and source preservation. P2 said to
generate a 30-second still three times and was unusable. Both reviews selected
P1 but one reviewer mistakenly described 120 *frames per second*. The synthesized
recommendation recovered the intended duration, rate, frame count, sequence and
non-overwrite intent. It only said to ensure originals were not overwritten,
**omitting the specifically requested before/after source hash verification**;
its summary is also incomplete. The output therefore does not meet all task
requirements and must not be treated as a professionally reliable or approved
execution plan. Next test stronger local models and independent domain-specific
semantic validators. U80 demonstrates actual multi-model interaction and strict
shape validation, not model intelligence or production readiness.

No generated video, no acoustic training, no Windows install; all actions
remained disabled. Model and server loading were performed only in a cloud
scratch environment, not on the user's laptop.

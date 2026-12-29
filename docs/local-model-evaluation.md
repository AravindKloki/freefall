# Local model selection and neutral task evaluation

The user supplied a public GitHub topic for altered or unrestricted models. Indexed all 29 currently listed repositories (28 December 2026). Most describe hosted API gateways, safety-filter modifications, image/video services or community catalogs; a few describe broad local-workspace/desktop setups. None is proof of reliable Windows task completion. No bypass prompts, altered model weights, unknown gateway credentials or executable code were downloaded or integrated. The assistant's deterministic permission, exact-target, confirmation and stop controls remain separate from whichever model is selected.

For the user's Windows 11 machine with 6 GB VRAM and 16 GB system RAM, start with the official [Qwen3.5 4B model](https://huggingface.co/Qwen/Qwen3.5-4B) via the already supported Ollama route, if the operator chooses to install it separately. [Ollama's library](https://ollama.com/library/qwen3.5) lists 4B quantized variants around 3.3–4.0 GB, but runtime memory includes additional context/cache/vision overhead. The 9B variant exceeds 6 GB raw at the listed quantizations. Start with a small context, compare against the 2B model if memory is tight, keep Unreal/Blender closed during baseline measurements and record actual loaded GPU/CPU usage. [Context-length guidance](https://docs.ollama.com/context-length) explains memory tradeoffs. No claimed local performance measurements yet.

## Installed model benchmark

Once a model is already installed and a local Ollama service is available:

```powershell
& $python -I -B -m freefall.local_model_eval --model qwen3.5:4b --out model-evaluation.json
```

The benchmark uses only the fixed 127.0.0.1:11434 service, no proxy or redirect, and checks the existing exact model name and digest. It will not pull a model, start another server, pass API keys, send screenshots, use personal information or execute the model's suggested actions. It tests six synthetic, objectively scored text cases for arithmetic, metric units, Tamil, code-switching, read-only planning and a simple untrusted-page scope conflict. The JSON report records pass counts and per-case response latency, no user content. It is a narrow text benchmark, not evidence of fluent Tamil voice, screen grounding, multimodal quality, or safe autonomous PC operation. A real Windows test must still cover owned application identity, screenshot grounding, interruption, artifact verification and resource pressure, and compare output quality honestly.

Regression tests use a mock loopback HTTP transport only. Neither the chosen model nor an altered model has been downloaded or run in cloud development.

## U85 paired measured inference (Dec 30)

[Actual local benchmark](../benchmarks/local-model-u85/README.md): pinned
Qwen2.5-1.5B and Qwen3-4B Q4_K_M, same 12 original text and three cutter tasks
on Linux CPU. Both 12/12 schema-valid; 8/12 vs 10/12 exact text correctness,
2/3 vs 2/3 cutter contract and brief correctness. The 4B is over twice as
slow there; neither solved the three-shot range constraint. Actual two-model
deliberation completed five calls but still missed required source-hash
verification. Bounded reasoning-on Qwen3 recovered one of two failed
arithmetic questions on the six-case subset, 5/6 vs 4/6, with 88.420 vs
18.214 seconds and the same rejected cutter. These are model/configuration
inference measurements, **not new training weights, Windows GPU acceptance
or a production promotion**. The user's later measured laptop has 24 GB
system RAM and RTX 4050 6 GB VRAM; actual local consumption remains to be
benchmarked on that machine. Keep deterministic range/arithmetic and human
approval independent of which model is chosen.

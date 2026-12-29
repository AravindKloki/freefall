# U87: constraints-aware actual local cutter council

The same U85 original 3-shot input (green/yellow/cyan, target 78 frames)
failed on both tested models; the 4B also failed with bounded reasoning
enabled. U86 demonstrated that explicitly specified timing can be compiled
deterministically and independently checked. U87 adds optional exact
requirements directly to the existing cutter council.

If the operator selects the exact requirements sidecar and SHA-256, the
local structured-decoding schema couples each source and required duration
to a legal in-point bound. Fixed duration, transition, framing, grade and
specified in-point values are constrained. Shot order and every requirement
are independently checked against the exact candidate bytes, even when
plain local decoding is used. A contract-valid but semantically wrong
candidate is excluded from peer review and selection. The sidecar is
rechecked before/after each call and its hash is included in the receipt.
No guessing, repair, fallback or authority infusion.

**Actual local model result:** the same official Qwen3-4B Q4_K_M, llama.cpp
b13368 CPU, four threads, context 4096, reasoning off, same U85 input SHA
and exact U86 requirements SHA. One real model call in **94.475 seconds**
returned green at start 0, yellow at start 0, cyan at start 6, each 30 frames,
two 6-frame dissolves, fit and neutral grade; all ranges legal, 78 output
frames. The existing production contract and the new independent exact
constraint check both passed and matched the exact pair hash. No inference
or execution approval was conferred; no render in this test and no hosted
API calls. Source input and requirement bytes unchanged. The model's
previous unconstrained failures are not erased: the improvement is from
explicit structured requirements and bounded decoding/checks, not new
model weights or autonomous interpretation of free text.

The deterministic U86 compiler took 0.401 seconds and solved the same
fully specified timing task without any model. Prefer it when timing and
shot choices are already known. Use the model for meaningful creative
choices only within reviewed bounds, not for arithmetic or permission.

- [Actual council receipt](receipt.json)
- [Exact model candidate](candidate.json)
- [Independent constraints check](independent-constraint-check.json)
- [Measurement](proof.json)

Reproduce with `run.py --server ... --runtime-archive ... --model ...
--output new-proof` using the exact official U85 runtime/4B model files.
The test is a strictly local original synthetic fixture, not proof of
professional creative decisions, human approval, or Windows inference.

149 scoped regression tests + 11 subtests passed, including the new
constraints filtering, exact digest mutation and range schema checks;
Ruff passed changed sources and proof harness. No failed tests.

# U86: deterministic, exact timing proof for the U85 failure

Both actual local models in [U85](../local-model-u85/README.md) failed the
three-shot dissolve brief because a shot range exceeded its reviewed source.
The stronger 4B model's bounded reasoning mode also failed. Instead of
silently clamping the model output or spending extra model calls, U86 uses a
separately selected, exact, machine-readable timing specification.

The measured synthetic fixture reused the exact original U85 input bytes
and original green/yellow/cyan clips (40/42/38 native frames respectively).
A development test selected the explicit [requirements](requirements.json):
three 30-frame ranges, first cut then two 6-frame dissolves, fit and neutral
grade, in-points explicitly unspecified. The new actual CLI generated the
deterministic [candidate](candidate.json) in 0.401 seconds; no model calls.
Zero in-points are a documented neutral choice when explicitly unspecified,
not an artistic judgment. The existing U78 gate independently revalidated
the exact candidate bytes. The new constraints check also rejects a
constructed contract-valid but wrong-order candidate, rather than treating
shape/timing as complete semantic correctness.

- [Compiler receipt](compiled-receipt.json), [independent constraints check](verified-receipt.json),
  [wrong-order rejection](wrong-order-rejection.json)
- [Exact U78 review](independent-review.json), [asset map](asset-map.json),
  [U82 source-bound handoff](handoff.json), [prepared timeline](prepared-timeline.json)

The existing U82 preflight then verified all exact original source hashes,
native frame counts and timestamps; no approval issued. After a separate
synthetic-only development harness independently inspected the three exact
shots, it created a private snapshot and exercised the existing local permit
mechanism. Missing, stale and replay permits were refused. The harness issued
and consumed its own test-only permit; this is **not any user's human approval,
not model-granted authority, and not a new production execution entry point**.
The existing media renderer produced a silent 1280×720, 30 fps, 78-frame
(2.600 s) output in 4.058 seconds. Independent FFprobe and decoded RGB samples
confirmed green, yellow and cyan holds in their correct order and mixed
colors inside both 6-frame dissolves, source hashes unchanged.
[Exact render proof](fixture-render-proof.json), [native review](render-review.json).
No media file or real user data was uploaded. Repeat run reproduced the same
output SHA-256. This is a tiny deterministic technical fixture, not
professional creative video, model training or Windows hardware acceptance.

Reproduce with Python 3.12 and the original U85 scratch files:
```sh
python benchmarks/cutter-constraints-u86/run_fixture.py \
  --original-work /path/to/u85-original-fixtures \
  --proof new-u86-proof
```
The proof harness refuses changed source hashes and never accepts arbitrary
user media. Production `cutter-constraints` only compiles or checks exact
operator-specified JSON constraints; it cannot render or issue approvals.

Scoped regression: 146 tests and 11 subtests passed (15 new constraints
tests; existing cutter, exact handoff, specialist training contracts,
council, Windows menu, stdin/manual council and U85 scoring checks).
Ruff passed the changed source and proof harness. One dependency pytest
deprecation warning, no failed tests.

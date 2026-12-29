# U78: Untrusted specialist proposal review gate

The U77 Qwen formatting experiment used schematic exercises. Even correctly
formatted JSON can contain impossible cuts or hallucinated values; the
experimental exercise schema is not the real editing contract. Option 23,
or the separate CLI below, checks a raw model-generated candidate against
the existing production specialist validators rather than inventing another
editing schema.

Capture the exact SHA-256 of the local role input before presenting it to a
model. The model is not trusted to report that hash or bind its own output.
Select the exact returned JSON file locally and inspect:

```bash
python -m freefall.specialist_proposal --role cutter --input role-input.json \
  --candidate model-candidate.json --input-sha256 EXACT_INPUT_SHA256
```

The input and candidate must be ordinary bounded local files (64 KiB each).
Duplicate keys, non-finite numbers, unexpected nesting and surrounding prose
are refused, never repaired. Strict role schemas are reused via
`creative_specialists.validate`: source IDs, source ranges, overlapping
transition frames, exact output duration, supported framing/grading and
other role-specific checks. The resulting receipt binds the exact input and
candidate bytes, role, and a pair digest; it is not a signature or identity
attestation. A stale pre-inference input hash stops the check. The CLI
exits 0 only for a contract-valid proposal requiring review; invalid or
malformed candidates exit 2 with no execution.

Every receipt explicitly has artifact verification, human approval, execution,
rendering, publishing and training approval set to false. Passing the schema
does not validate the underlying media hashes, prove source rights or
justify human acceptance. Voice-sample counts and model reviewer scores
are not independently measured evidence. Composer originality declarations
are not rights clearance. The gate neither calls a model nor invokes any
renderer. The existing corpus approval/compile and rendering gates remain
separate and must not be bypassed.

## Actual local Qwen decision test

Using the same verified Qwen Q4 model/runtime as U77, a new technical
request used the actual SHA-256 and probed frame inventories of two local
U73/U75 licensed-photo-based fixture clips: translated car (35 frames)
and full car still (36 frames), both 30 fps. The request was two 30-frame
shots totaling 60 frames with no overlap. This is a silent engineering
fixture, not filmed action or a finished creative edit.

The generated response had two syntactically well-formed native shots,
but the model placed the second 30-frame range at source start 30 (end 60)
in a clip of only 36 frames. The actual CLI refused it with exit 2:
`Shot range exceeds its reviewed source`, not a fictitious render success.
It also refused the previously generated U77 schematic cutter output and
a manual zero-duration negative control. A manual correct 0–30 / 0–30
control matched the native contract and exited 0, still with all approval
flags false. Fixture source files and generated proposals stay outside Git.

One actual bounded model revision was prompted with the exact rejection:
the detail source was 36 frames, so a 30-frame shot could not start at 30.
The revised response switched to two in-points at zero but unexpectedly
reordered the clips and allocated 36 + 30 = 66 frames. The validator
refused it with exit 2 for incorrect target duration. It never silently
trimmed or reordered footage to make the model appear successful.
The model remains unfit for autonomous native editing on this fixture.

75 distinct focused unit/regression tests passed (15 proposal gate, 9
specialist contracts, 22 creative corpus, 29 Windows menu). Ruff and
staged diff checks passed. Native Windows installation/test remains separate.

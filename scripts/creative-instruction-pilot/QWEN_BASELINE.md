# U77: stronger quantized local planner with explicit role schemas

The failed U76 pilot must not be deployed. For a new baseline we tested
[official Qwen2.5-1.5B-Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)
(Apache-2.0, ungated, revision `91cad51170dc346986eccefdc2dd33a9da36ead9`),
Q4_K_M, 1,117,320,736 bytes, SHA-256
`6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`.
The verified official [llama.cpp b13368 CPU Linux release](https://github.com/ggml-org/llama.cpp/releases/tag/b13368)
(MIT) was extracted from `llama-b13368-bin-ubuntu-x64.tar.gz`,
SHA-256 `20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83`.
Its completion binary SHA is pinned by the script. No network listener,
paid services, remote executable model code or model weights in Git.

The first six U61 frozen test cases cover one fictional project and all six
roles. This is a **smoke comparison**, not a fresh holdout or full 18-case
evaluation. The same original scorer was reused. Unlike the U76 prompt,
the new prompt explicitly names an output schema and role directions; the
llama.cpp grammar constrains structural generation. Required array length
is derived from provided asset inventory, not reference answer values.
The script removes only the versioned CLI's known terminal EOS banner;
it retains stdout and does not repair JSON or extract fragments.

| Criterion | U76 base, first 6 | U76 adapter, first 6 | Qwen + schema |
|---|---:|---:|---:|
| Valid JSON | 6/6 | 3/6 | 6/6 |
| Reference schema shape | 0/6 | 0/6 | 6/6 |
| Narrow role core checks | 0/6 | 0/6 | 2/6 |
| Exact reference objects | 0/6 | 0/6 | 0/6 |
| Exact top-level fields | 1/25 | 1/25 | 9/25 |

Qwen matched 9/25 top-level reference fields. Director copied the hook and
all asset descriptions; Voice Actor copied the narration exactly and
preserved its language. Both still had weak free-text fields. Cutter made
one zero-duration shot despite the timeline sum matching 12 seconds;
Animator repeated narration rather than the visual hero; Composer output
generic labels rather than a responsible original-score plan; Reviewer
returned an explanatory decision instead of the required decision label.
Total CPU subprocess time was 332.9 s on this run, including load/prompt
processing. RTX 4050 performance/VRAM is untested; this is not a benchmark
on the user's Windows laptop.

The model-plus-schema combination improved formatting, not sufficient
semantic reliability, and we cannot attribute the improvement entirely
to model weights. Do not enable automatic action. The next decision
architecture should enforce deterministic input bindings (source IDs,
nonzero durations, exact narration, enums and approval gates) outside the
model and evaluate genuinely fresh projects with stronger model candidates.
No training or acoustic change was done in this update.

Reproduce with the pinned, independently verified archive and GGUF and
the original `author_data.py` test set. Run:

```sh
python evaluate_qwen.py --smoke --test test.jsonl --model model.gguf \
  --binary llama-b13368/llama-completion --output qwen-smoke.json
```

Omit --smoke for all 18 rows; --unconstrained compares first six with the
same explicit prompt but no grammar. The latter comparison was not run in
this update. Both reproduction options are experimental local benchmarks,
not deployed providers or executable editing decisions. Five focused
unit tests (including the earlier scorer tests) passed.

# U76 frozen unseen-project comparison

The completed U63 experimental adapter had 144 original planning exercises
over 108 optimizer steps across both stages. We recovered the saved stage-2
safetensors and verified its SHA-256 against the original training report.
This was a text-only instruction experiment, not acoustic training or a
creative-video benchmark. Both model variants were evaluated against the
same 18 previously frozen U61 test rows across three distinct projects and
six roles; no project overlaps the two training sets. The reference targets
are author-created schematic decisions, not human-approved artifacts.

Actual CPU comparison with local pinned SmolLM2-135M-Instruct and PEFT
adapter (PyTorch 2.8.0+cpu, Transformers 4.57.3, PEFT 0.18.1). Greedy decoding,
192 new-token cap, six cases per batch, identical prompt and token grid.
Mean answer-token negative log-likelihood is token-weighted (lower is
better). Exact JSON means a dictionary with unique keys and no surrounding
prose; schema checks require the same key/type/list shape as the frozen
reference. Core checks are narrow role constraints, not creative ratings.

| Metric | Base | Stage 2 |
|---|---:|---:|
| Answer-token mean negative log-likelihood | 3.325590 | 2.077071 |
| Valid JSON objects | 10/18 | 10/18 |
| Reference schema matches | 0/18 | 0/18 |
| Core constraints satisfied | 0/18 | 0/18 |
| Exact reference outputs | 0/18 | 0/18 |
| Exact top-level fields | 1/75 | 1/75 |
| Hit generation cap | 7/18 | 6/18 |
| Total greedy generation wall time (batched CPU) | 541.6 s | 1288.9 s |

Teacher-forced fit improved ~37.5%, across every role. **The learned adapter
did not improve executable decision validity.** It often repeated or
reformatted the input, omitted required fields, or created unrelated schemas.
Neither should be used to drive the production toolchain. The slow CPU
generation timings are observed on this cloud run, not Windows or GPU
latency claims. No new weight update was made in U76.

A useful next model experiment should establish a materially stronger
instruction-model baseline on separate projects, use role-specific output
schemas and validate every decision before execution, then train on actual
reviewed artifact/decision pairs rather than repeatedly extending this
tiny-model text-only dataset. Acoustic voice fine-tuning and professional
visual acceptance remain separate gates.

To reproduce: recover the final U63 adapter separately, recreate the first
72 train and frozen test rows with `author_data.py`, place the saved
second-stage `train-v2.jsonl` in the work directory, and use the pinned model
assets from `download.py`. In the isolated CPU environment run:

```sh
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 python evaluate.py WORKDIR --output new-report.json
```

Verify output hashes against the saved receipt; no weights or generated
model outputs in Git. The evaluation requires no downloads or remote model
code and cannot drive a device or publish anything. Three focused scorer
tests exercised duplicate keys/trailing prose, exact narration, source and
duration limits and strict type/schema matching.

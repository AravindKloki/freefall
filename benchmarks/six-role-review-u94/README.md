# U94: six experimental creative-review adapters (preregistered pilot)

This is a **narrow supervised LoRA research experiment**, not six full
production-grade creative models, an autonomous editor, a visual-quality
score, or action authority. No user recordings, copyrighted media, personal
data, external training dataset, API keys, paid providers or hosted inference.
Deterministic verified acceptance checks remain authoritative; model advice can
never authorize action, upload, rendering or publication.

## Frozen base and original task material

Official Apache-2.0 [HuggingFaceTB/SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac)
base pinned to revision `12fd25f77366fa6b3b4b768ec3050bf629380bac`; verified
safetensors SHA-256
`5af571cbf074e6d21a03528d2330792e532ca608f24ac70a143f6b369968ab8c`,
269,060,552 bytes. Exact other assets and Git/LFS metadata in
`model-proof.json`. No base weight copy is published.

`dataset.py` authors 780 synthetic creative-review contract/candidate
pairs, with independently computed single-violation labels, balanced
five categories per role. There are 600 train, 90 separate validation and 90
held-out tests (100/15/15 per role). Each semantic contract+candidate and
prompt is distinct, and validation/test wording templates and project-name
groups are disjoint from training. Dataset SHA-256:
`da9d90adc76332e4ea3c45ead966eea347bfdd50162cbbc9cb8243460e3a1b81`.
These are structured numeric/metadata review exercises, not actual creative
reference projects or human editorial ratings.

| Role | Four single-violation categories (plus valid) |
|---|---|
| Director | verified sources, hook timing, payoff, audience |
| Cutter | clip bounds, timeline duration, shot order, framing |
| Animator | output format, keyframe bounds, safe area, continuity |
| Voice | transcript, clipping, duration, local provider |
| Composer | rights, voice/music levels, duration, stems |
| Reviewer | asset digest, decoded frame count, approval, claim evidence |

`prose_cases.py` predeclares 30 separately hand-authored short natural-language
cases (five per role, one valid plus four respective violations); SHA-256
`3b086c9302fb21c032c6fba8c07a8a3fb5303103115db55ec65a192eed2c23d8`.
These are never used for optimization, validation selection or retuning.

## Training/evaluation plan

Each role independently initializes rank-8 LoRA q/v adapters (460,800
trainable parameters per adapter) on the same frozen base. CPU, four threads,
float32, two epochs, minibatch four, AdamW 1e-3, fixed per-role initialization
and training order. Cross entropy includes only response tokens; validation
loss chooses the checkpoint. Free greedy generation (max 40 new tokens)
evaluates each unadapted baseline on its own exact same test cases before
optimization and selected adapter after. Record exact JSON decision/issue,
decision accuracy, structural JSON parse and erroneous accept count. Baseline
invalid JSON is not counted as a false accept; it is counted as a failure in
exact and decision accuracy. Test reports are never used for checkpoint
selection. All roles and their failures are reported, rather than only best.

Independent prose evaluation repeats exact baseline versus each finished
adapter, without updating weights. Further human review would require at
least 12/15 exact structured tests and 4/5 exact prose tests, no erroneous
accept in either, and lower validation loss. This stringent research filter
does not authorize production usage. A passing classifier would still not
demonstrate creative quality, professional editing ability or model safety
across open-ended requests. An otherwise improved result can be rejected.

Resume only interrupted roles using identical inputs/seed; never retrain a
completed evaluated role. `--resume` verifies prior experiment metadata and
finished adapter hashes. It restarts unfinished roles from their original
initialization, leaving completed roles untouched.

## Reproduce

Fresh chosen research directory, copy these scripts and manifests. Explicitly
run `python prepare.py` to obtain only pinned public official model assets,
never runtime download. Create an isolated Python 3.12 environment with
Torch 2.6.0+cpu, numpy 1.26.4, transformers 5.2.0, tokenizers 0.22.2,
huggingface-hub 1.33.0 and safetensors 0.5.3. Run
`python dataset.py`, `python prose_cases.py`, `pytest test_dataset.py`,
then `python -I train.py` and `python -I evaluate_prose.py`.
The local audit guard blocks ordinary Python network calls, not an OS sandbox.
Save checkpoint weights only as safetensors; keep each adapter separate.

**This checkpoint preregisters the experiment and corpus; it does not claim
completed training or accuracy results.**

## First completed role checkpoint (Director)

Actual CPU training completed for the first role; the other five are not
represented as trained at this checkpoint. The selected epoch-2 Director
adapter reduced validation response cross-entropy 3.120215 to 0.247664 and
changed its actual weight tensors (L2 9.907303). Structural JSON results
improved 0/15 to 15/15, but the exact held-out answer improved only to 3/15
and five independent original prose cases improved only to 1/5. The
adapter returned the **same revise/payoff answer for every structured
held-out sample**, including all three valid plans. It therefore had no
false accepts, but its apparent improvement is output-format learning,
not adequate semantic review. The further-review threshold failed and
the trained research weights are **not approved for deployment**.
See `director-checkpoint-proof.json`; no adapter files are published.

An interrupted role may reuse its already-observed **unadapted baseline**
only when the frozen base/protocol manifest and the full exact held-out
record IDs/expected outputs match the saved checkpoint, and no trained
after-result was observed. Its partially trained weights are discarded.
Restart training from the identical preregistered seed/order/epochs; this
avoids spending CPU on a redundant baseline while preserving the locked
test and selection rules.

## Second completed role checkpoint (Cutter)

Actual independent two-epoch training selected epoch 2; validation response cross-entropy 3.129198 to 0.203898. The unadapted baseline was preserved from the exact interrupted run. Held-out exact answers improved from 0/15 to 4/15, but false accepts increased from zero to 7. Independent prose exact answers improved from 0/5 to 1/5, with zero false accepts. Runtime 762.35s. This adapter is rejected and cannot be promoted. Two of six roles have now completed; neither passed the predeclared further-review gate. See `cutter-checkpoint-proof.json`. No public adapter binaries or production changes.

## Third completed role checkpoint (Animator)

Actual two-epoch independent training selected epoch 2, reducing validation response cross-entropy 2.884739 to 0.209861. Held-out exact answers improved 0/15 to 5/15, independent original prose 0/5 to 1/5, with zero false accepts in both. Runtime 300.557s. Still rejected by the predeclared threshold. Three of six narrow review adapters are trained, none approved. See `animator-checkpoint-proof.json`.

## Atomic training continuation

An interrupted training role now writes a local/private atomic progress file after each minibatch and epoch. The file contains only locally generated tensors and primitive metadata: frozen-protocol identity, LoRA tensors, AdamW optimizer, RNG, original deterministic minibatch position, epoch losses and best validation checkpoint. Restore uses `torch.load(..., weights_only=True)`, checks the exact protocol identity and preserved unadapted baseline, and continues the original order, without tuning against test outputs. Never load an arbitrary external training state. The interim optimizer file is not a published model; completed adapters remain safetensors.

Actual interrupted Voice review run resumed epoch 2, next record offset 4, confirmed by the running training log; it proceeded through the original second epoch and completed held-out evaluation. The three completed prior roles were skipped. Public source AST matches the exercised local trainer; repository Ruff and four dataset tests passed. This is demonstrated recovery, not a claimed bit-for-bit interrupted-versus-uninterrupted equivalence test. The Voice role is script-review classification, not acoustic voice synthesis.

## Final six-role research pilot outcome

All six independent adapters actually completed their preregistered two epochs. Validation loss fell in all six; however, the trained review outputs passed only 21/90 exact structured cases (baseline 0/90), despite 90/90 parseable JSON, and 5/30 separately authored prose cases (baseline 0/30). There were **19 unsafe false accepts** on structured cases, from Cutter (7) and Voice (12). **Zero of six** passed the preregistered further-review threshold; none are approved or loaded in production. The format gains do not establish semantic or creative quality.

| Role | Structured exact /15 | False accepts | Prose exact /5 | Promotion |
|---|---:|---:|---:|---|
| director | 3 | 0 | 1 | Rejected |
| cutter | 4 | 7 | 1 | Rejected |
| animator | 5 | 0 | 1 | Rejected |
| voice | 3 | 12 | 1 | Rejected |
| composer | 4 | 0 | 1 | Rejected |
| reviewer | 2 | 0 | 0 | Rejected |

See `final-pilot-proof.json` for aggregate and the per-role checkpoint proofs for original baseline/after records. Six separate 460,800-parameter adapters, not six full models. No acoustic model training in this pilot. Keep deterministic checks authoritative. Next research should improve independent semantic discrimination on a new development split, with a fresh untouched evaluation suite, rather than repeatedly tuning this consumed holdout or treating low validation loss as success.

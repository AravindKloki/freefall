# All-specialist improvement loop (Update 58)

The previous creative and acoustic training gates curate human-approved
examples. This comparison tool measures a different thing: whether a new
candidate is actually better than its baseline on matched held-out tasks.
Do not use a unit test result as training accuracy.

## Original practice curriculum

Start with independent, self-authored practice projects. No external clip,
music, voice or claim can be introduced without a rights/source review.

| Training brief | Direction | Cut/animation challenge | Voice and music challenge |
| --- | --- | --- | --- |
| An original tabletop product reveal | a benefit, a visual proof, a close | macro detail, shape reveals, crisp type | a warm voice, restrained original score |
| A fictional sprint-race finish | stakes, reversal, payoff; label fiction | timing chart, dynamic cut, scoreboard | excited Tamil with tension and release |
| A demonstration of a bridge model under a simple weight | explain concept, no invented real load measurements | clear diagram and cause/effect transitions | plain English, pauses around terms |
| A fictional weather dashboard UI | distinguish sample data, not actual news | motion chart and readable numeric typography | code-mixed Tanglish, subtle original pulse |
| A fictional nighttime train scene | one emotional narrative thread | visual contrast, rhythmic scene transitions | close-mic reflective narration, original ambience |
| An original animation showing how gears turn | visual sequence and plain-language takeaway | stepwise vector movement and callouts | clear Tamil; avoid music masking technical narration |

Create separate projects for validation and test and freeze the briefs **before**
trying revised models. Do not copy validation/test examples into the training
split. Use at least two independent reviewed projects per role per held-out
split for a minimal pilot; larger representative sets are needed for meaningful
evaluation. Keep a fixed unseen set across versions. The Reviewer must be
judged on accurate artifact observations and actionable revisions, not on how
many defects it labels. All roles require real renders or measured actual
deliverables and explicit human ratings; these briefs are not positive data.

## Run the improvement check

1. Record the baseline and revised outputs as distinct records in a reviewed
   creative corpus (see `creative-training.md`). Both use **the exact same**
   input, project, role and validation/test split, the same named reviewer,
   and the actual rendered artifact hashes. Keep qualitative rejections if no
   scores are available; do not invent scores to use this comparison.
2. Obtain the corpus SHA using the existing corpus review tool. Create a local
   plan with `schema: 1`, `corpus_sha256` and a `pairs` list of
   `{"baseline":"old-record-id","candidate":"new-record-id"}`.
3. Run `python -m freefall.creative_benchmark CORPUS.json PLAN.json`. It refuses
   a changed corpus, train-set evaluation, repeated tasks, duplicate artifacts,
   missing review evidence and inconsistent project/input bindings.

For each role and validation/test split, the report records matched pair
counts, independent project counts, average human score improvement,
dimension-level changes, missing evidence and pass/fail. A pilot passes only
with at least two pairs across two projects, all candidates approved,
non-regressing key dimensions/critical checks and strictly positive average
score improvement. A candidate that gets a better total but worse critical
quality cannot pass. This is an evidence gate, not an independent claim of
model superiority, changed weights or frontier performance.

Current status: no approved positive training examples from the owner's
latest video and voice benchmarks. The curriculum, data contracts, evaluated
inference auditions, and render tests are real; actual model fine-tuning
and a held-out before/after comparison are still pending. See
`speech-training.md` for the separate acoustic corpus and compute requirements.

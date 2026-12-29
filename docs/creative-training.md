# Creative specialist training foundation (U54)

Passing technical tests is necessary but does not establish frontier-quality
creative work. The U53 benchmark's video had real synthesized speech and a
verified 1080p60 timeline; its owner rejected the voice and editing quality.
Do not convert a technically valid render into a positive training label.

The user asked for six collaborating roles: Director (story), Cutter (edit
decisions), Animator (motion composition), Voice Actor (performance), Composer
(original score), Reviewer (evaluation). The build should learn each role from
human-reviewed examples, then compare end-to-end results on unseen projects.
U54 implements local review/export infrastructure and the first validated,
non-executable Cutter action contract. U55 expands these into all six typed
specialist decision contracts (see [specialist contracts](creative-specialist-contracts.md)).
Neither checkpoint trains model weights or claims a human-quality result.

## 1. Collect a review-bound dataset, not a list of repositories

The original artifacts, raw footage, speech takes and licenses stay in a
private local workspace. Use a bounded JSON file following
[`creative-corpus-example.json`](creative-corpus-example.json) (placeholders,
not approved examples) with `schema:1` and `records`. Each record declares a
unique ID, project, fixed `train`, `validation` or `test` split, specialist,
training rights (`owned`, `licensed-for-training`, `review-only`), rights note,
input/decision JSON and the SHA-256 of the **actual reviewed output**.

`review` binds `candidate_sha256` to the complete non-review record via
canonical sorted JSON SHA-256 (`creative_training.candidate_sha`). The owner
or an actual human editor declares the decision and feedback. Rejection can
be qualitative with no numerical score; pending is not positive data.
This binding detects changed data, not reviewer identity or rights. For an
approved decision, record every rubric dimension (integer 0–5), critical
checks, and feedback. Approved examples must score at least 85/100, each
rated dimension at least 3/5, role-critical dimensions at least 4/5 (for a full
video, voice and visuals), and all critical checks true (permission,
factual review, verified output, no critical defect). Rubrics are role-specific;
the full-video rubric weights voice 25, story 20, visuals 20, footage 15,
pacing 10, and mix 10. A human should compare a render against source material,
not invent scores from render logs. Labels are human declarations, not actual
model assessment or copyright certification.

- Keep complete projects in one split, not adjacent shots from the same video
  across training and test sets. Exact input and clip/artifact hashes cannot
  cross splits, including project IDs with different capitalization. Near-
  duplicates and related projects still require human review; exact hashing
  does not detect semantic duplicates.
- SFT exports only approved, eligible, typed specialist decisions. Preference pairs
  use an approved candidate and a genuinely rejected alternative for the same
  project and exact input, not unrelated clips. A negative-only record is not
  a fabricated preference pair. `review-only` material is excluded.
- Full-video assessments and incomplete decisions stay feedback-only. Each
  specialist has its own validated schema and separate split files. Do not
  train a role on unrelated JSON or use synthetic test labels as real training data.
- Initial pilot threshold: 80 approved training examples, 10 validation, 10 test,
  at least 2 distinct approved projects per split. Aim for 100–300 clean Cutter
  examples first. This is a data sufficiency target, not a quality guarantee.
- Future model benchmark: freeze held-out examples before tuning; compare
  untrained and tuned models on structural validity, factual/visual relevance,
  cut timing, narration quality, human preference and render cost. Publish
  both wins and failures; do not claim frontier performance without an
  independent comparison to appropriate contemporary models.

```
python -m freefall.creative_training reviewed-corpus.json
python -m freefall.creative_training reviewed-corpus.json --output NEW_DATASET --corpus-sha256 EXACT_SHA --confirm EXPORT
```

Menu 17 previews the corpus and exports only on explicit confirmation. JSONL
training and preference files are split separately and a review report states
`trained:false`, `model_evaluated:false`, `rights_verified:false`. No downloads,
external calls, training runs, secrets, arbitrary generated scripts or uploads.

## 2. First Cutter action contract and actual edit compilation

Use source clip IDs and actual hashes, a fixed output format (the Freefall
30/60 fps presets), exact target frame count, bounded source descriptions and
timed transcript segments, speech beats and music beat markers. Model outputs
choose only clip IDs, source in/out ranges, approved transitions, framing (including reviewed shot-relative guided-crop keyframes),
grading and purpose. No generated Python, shell or FFmpeg commands. The v1
contract is deliberately limited to the existing native sequential timeline;
layered B-roll, audio J/L cuts, caption tracks and OTIO interchange remain
future typed capabilities. Word timestamps should be checked against audio.

A trusted local operator maps selected IDs to exact direct local filenames and
hashes, with explicit existing timeline rights declarations, as
`{"assets":{"a":{"file":"clip.mp4","sha256":"...","rights":"owned","rights_note":"..."}},"narration":null}`.
The compiler rehashes media, checks bounds and emits a fresh timeline JSON
beside its assets. It does not authorize rendering. Menu 11 retains its own
approval, native FPS/size verification and source validation.

```
python -m freefall.creative_training reviewed-corpus.json --compile-record CASE_ID --asset-map ASSETS.json --output NEW_TIMELINE.json --corpus-sha256 EXACT_SHA --confirm COMPILE
```

## 3. Creative curriculum and references

These sources informed the roadmap, not the training corpus. No third-party
media, branded assets, paid lessons, music or template files downloaded or
copied into Freefall. Use our original editable designs and only material
explicitly authorized for training. Commercial use rights alone are not the
same as a data-training license.

- [Qwen3-VL](https://github.com/QwenLM/Qwen3-VL), small multimodal candidates;
  [Whisper](https://github.com/openai/whisper), timed transcripts;
  [OpenTimelineIO](https://opentimelineio.readthedocs.io/en/latest/), an
  interchange option; [QLoRA](https://huggingface.co/docs/transformers/quantization/bitsandbytes),
  low-memory adapter training. Evaluate a small model's actual memory footprint
  and compare no-fine-tuning baseline before any paid GPU use. The target
  laptop RTX 4050 6GB does not guarantee VLM fine-tuning fits; current cloud
  has no visible NVIDIA GPU. No model access or training credits assumed.
- [Jitter template gallery](https://jitter.video/templates/): public design
  categories inspire an original library of kinetic typography, masked
  reveals, animated background loops, layered image cards, product reveals,
  charts, lower thirds, and showreel transitions. Design with motion pacing,
  consistent hierarchy, actual asset content, editable layers and readable
  keyframes, not a cloned reference. Jitter's general commercial-template
  statement does not grant us training or redistribution rights for all
  illustrative community works/brands. Use only original implementations.
- [Motion Canvas](https://github.com/motion-canvas/motion-canvas) and
  [Manim](https://github.com/ManimCommunity/manim) as MIT source-informed
  candidates for new vector/technical motion templates; [Remotion](https://www.remotion.dev/docs/license/faq)
  has its own source-available license. Code-based graphics first, video
  diffusion only as a later independently benchmarked optional tool; Wan2.1's
  documented small standard inference exceeds the laptop's GPU memory.
- Public curriculum objectives from [The Art of Storytelling](https://www.coursera.org/learn/the-art-of-storytelling-editing-in-adobe-premiere-pro),
  [Commercial Video Production](https://www.coursera.org/specializations/commercial-video-production-premiere-pro-editing),
  [Riverside's editor guide](https://riverside.com/blog/video-editor-tutorial),
  and [Film Editing Pro](https://www.filmeditingpro.com/):
  test shot choice, motivation of cuts, rhythm, continuity, narration-first
  alignment, transcript-driven trims, B-roll, matching colors, visual titles,
  audio cleanup/mixing, captions, and final review. No enrollment or lesson
  copying. Turn concepts into original exercises with approved raw/final pairs.
  The latter public course outlines also motivate trailer escalation, dialogue
  clarity, dramatic performance and score pacing. Original exercise sequence:
  (1) transcript-based cut with silence removed; (2) match action and cutaway
  coverage; (3) voice-led technical explainer with linked data chart; (4) photo
  or product reveal with layered, editable original graphics; (5) sports-style
  story with escalating rhythm and a verified payoff; (6) a cinematic trailer
  scored with original stems and purposeful audio bridges. Review A/B edits
  against the same brief; do not reuse course footage/audio without permission.
- [ElevenLabs speech best practices](https://elevenlabs.io/docs/overview/capabilities/text-to-speech/best-practices)
  and [timestamp output](https://elevenlabs.io/docs/api-reference/text-to-speech/convert-with-timestamps):
  benchmark controlled prosody, pause/emphasis, voice coherence, Tamil and
  English pronunciation, timing alignment. Its API is optional, not a required
  paid dependency. Neural local voice inference remains the first creative
  priority; static rate/pitch changes alone do not establish human performance.
- [Suno terms](https://suno.com/terms) prohibit using service/output to train
  other models, scraping or building competing services. No community music
  or service output is acquired or used as training material. Use original
  Freefall MIDI/stems and user-authorized training data. MusicGen weights
  are non-commercial and Stable Audio Open has its own terms; no new music
  model installed or run. Never use music models to reproduce protected
  songs, distinctive passages or unauthorized recordings.

## 4. Current limitations and next acceptance milestones

U54 is training infrastructure, not trained weights. A real model must be
configured under the operator's authorization. First collect original raw
footage + final timeline pairs with accepted and rejected revisions; hold out
projects. Next train the six decision models and report real training/evaluation logs
on a suitable GPU with appropriate licensed data. For acoustic model weights,
use an independently authorized speech or original music corpus with a separate
provider-specific training contract. Native
Windows acceptance and actual MGC pairing remain separate.

# Six specialist decision datasets (U55)

U55 extends the reviewed [creative corpus](creative-training.md) to all six
proposed specialists. Each record still requires review bound to exact input,
output, rights and artifact SHA; an actual human decides acceptance. The
exporter writes aggregate split JSONL and six independent role directories
with train/validation/test SFT and same-input, same-project, same-role
preference pairs. The earlier Cutter pilot flag remains for compatibility;
`pilot_dataset_ready_by_specialist` gives individual readiness and
`all_specialists_pilot_ready` requires the six roles individually. Counts
never claim model training or an external evaluation.

## Typed targets

| Specialist | Reviewable input | Decision output |
| --- | --- | --- |
| Director | Existing creator profile + evidence-reviewed story brief | Existing `beats` and `narrative`, validated against exact source IDs, mode and duration via story planner and narrative review. Substantive story issues cannot be approved. |
| Cutter | Fixed clip-ID catalog and source hashes, timed transcript and cue/beat windows | Existing bounded cut/transition decisions, compiled separately to a native editorial timeline with operator-local asset map. |
| Animator | Brief, output profile, exact frames, cue frames, style notes | Native asset-free scene v1, bounded original rect, ellipse, gradient, gear, counter, text and chart layers. Uses existing scene validator, no generated scripts, paths, source media or fonts. |
| Voice Actor | Exact spoken text, language, 30/60 FPS, cue frames, acting intent | Text unchanged, voice method (`neural`, `human`, `non-neural`), emotion direction, descriptive performance guidance, indexed pauses/emphasis and measured 48k audio samples. A take exceeding the cue or a non-neural take cannot pass professional acceptance; they can be actual rejected alternatives. |
| Composer | Brief, mood, exact 30/60 FPS and frame count, beat and reviewed narration windows | Original native MIDI/WAV score schema, validated by existing score validator; no re-used songs or external audio. Duration matches exact video timebase. Originality/rights are declarations, not automatically certified. |
| Reviewer | Specialist, actual artifact hash, task brief, observed evaluation evidence | Evaluator decision, exact dimension scores, critical checks, reason and bounded revision suggestions. An internally inconsistent approval cannot qualify; rejected decisions need actionable revisions. This does NOT grant render or publication approval. |

For full-video rejection, leave `input`/`candidate` null if no typed decision
exists; keep qualitative feedback without invented scores. Approved proposals
must pass the 85/100 human acceptance gate AND specialist checks. An accepted
voice direction or score decision is **not** data for an acoustic neural model
unless a separate consented dataset with real aligned speech/audio and its own
training permissions has been prepared. No weight updates or model downloads
are performed by corpus review/export.

## Tests and curriculum

Synthetic test fixtures exercise all six schema paths in one corpus, separate
role exports, rejected non-neural voice preference pair, overlong cue refusal,
path/code rejection by Animator, mismatched Director mode, non-original score
and duration refusal, and inconsistent Reviewer approval. These are contract
tests, not actual positive training examples. The existing U53 owner's
rejection is stored privately as qualitative feedback, not pushed to the repo.

Content strategy references shared by the owner:
- [Free Courses in England content creation guide](https://freecoursesinengland.co.uk/digital-content-marketing/),
  [HubSpot Academy public content marketing objectives](https://academy.hubspot.com/courses/content-marketing),
  and [LearnTube public copywriting outline](https://learntube.ai/learn/course/copywriting):
  author original briefs addressing audience intent, useful research, editorial
  structure, accurate engaging hooks, distinct platform formats, careful
  proofreading, performance measurement and ethical revision. Do not infer
  that course access means permission to copy lessons or train on them, or use
  unverified social proof, manufactured urgency, deceptive headlines or fake
  performance metrics. No account creation, enrollment, lesson copying or
  content uploads.
- Other editing, Jitter, ElevenLabs and Suno references remain in the U54
  [training plan](creative-training.md); benchmark principles only, never
  scrape third-party footage/music or assume training rights.

Next: make multiple original challenges (sports/news factual explainer,
product reveal, technical animation, cinematic teaser, short educational
story). Use authorized models to generate candidate decisions and native
renders, collect explicit human scores and revisions, and freeze unseen projects.
Train only when each role has substantive data and appropriate measured compute;
6GB laptop GPU is not an assumed frontier training machine. Per-role baseline
vs tuned comparison must include human preferences and hard technical gates.

## Narrative coherence and expressive speech curriculum

- [TinyStories](https://huggingface.co/datasets/roneneldan/TinyStories)
  (dataset card identifies CDLA-Sharing-1.0) and its
  [research paper](https://arxiv.org/abs/2305.07759) are candidates for a
  separate small-model coherence experiment, not a substitute for approved
  professionally edited timelines. Study setup, escalation, payoff and
  continuity on project-separated original stories. Check the license and
  distribution obligations before any dataset use.
- [Harvard Online's storytelling strategy overview](https://pll.harvard.edu/course/storytelling-strategy-narrative-and-ai)
  informs original narrative evaluation dimensions, not copying course lessons.
- [ElevenLabs speech](https://elevenlabs.io/docs/overview/capabilities/text-to-speech)
  and [cloning requirements](https://elevenlabs.io/docs/eleven-creative/voices/voice-cloning)
  are references for expressive performance and verified voice ownership.
  [Sarvam Bulbul](https://docs.sarvam.ai/api/api-guides-tutorials/models/bulbul)
  documents Tamil/Indian English and code-mixed inputs (Indic text in native
  script, English in Latin script) and configurable personas. Audition the
  language-specific voices independently before choosing a production provider.
  [Hume audio expression measurement](https://dev.hume.ai/expression-measurement/docs/audio)
  is a possible optional evaluation provider for perceived naturalness,
  monotony and expression; its model scores are supplementary evidence,
  not proof of subjective emotional state or human acceptance.
- Collect consented, license-cleared high-quality utterances by recording
  speaker, language, exact transcript, delivery style, pacing and pauses,
  pronunciation, expressive context, acoustic conditions, and explicit
  permitted training uses. Keep one person's speaker identity and recording
  conditions coherent while varying delivery with explicit style labels;
  record conversational backchannels and turn-taking separately for dialog
  modeling. Partition speakers/projects appropriately for held-out evaluation.
  Compare blind human preferences and pronunciation, intelligibility, timing,
  noise/clipping, expressive fit, latency and cost versus original baselines;
  never award automatic approval on a TTS or expression-model score alone.

These are public reference capabilities, not connected or fine-tuned
providers. Use explicit permission and terms review before sending private
speech/audio or using an external service, and require verified speaker
consent and suitable dataset rights before cloning or training.

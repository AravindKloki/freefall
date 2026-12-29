# U88: actual free local voice-model comparison

This is a **pretrained voice audition and optional provider integration**, not
new acoustic weights, voice cloning, emotion-model fine-tuning or a subjective
quality pass. No hosted inference, API keys, payments, protected music, or
speaker recordings were used. All speech text is original. Both checkpoint
authors provide built-in voices under the upstream Apache-2.0 model license:

* [Oomni/mithi-v1-edge, revision 7daa03162a](https://huggingface.co/Oomni/mithi-v1-edge/tree/7daa03162a35644293950c8db367d9690e9552ee), tested PyTorch checkpoint.
* [Oomni/mithi-v2-flash, revision 1fc0dd6849](https://huggingface.co/Oomni/mithi-v2-flash/tree/1fc0dd68496a2483508ec764d310146c41ff90be), tested PyTorch checkpoint.
* [Systran/faster-whisper-small, revision 536b066274](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120), independent MIT-licensed transcription proxy.

Actual pinned downloads were verified against official Hub Git blob / LFS
SHA-256 metadata. The exact local digests and byte sizes are in
`model-file-manifest.json`. No model weights/audio files are published here.
Original voice audition files are supplied separately for the owner to review,
not as accepted training positives.

## Results

Linux cloud CPU, four Torch threads, fixed seed 0, native mono 24 kHz PCM16.
Seven same original phrases (English x2, Tamil x3, mixed script x1, Romanized
Tamil x1) × two same built-in voices × two models = 28 matched takes.
Eight additional Flash Tamil voice auditions = 36 total main takes. All 36
generated, no clipped samples measured (absolute PCM16 >= 32760). The normalized
transcript recognition proxy was run independently on each of these 36 WAVs.

| Matched comparison | Edge | Flash |
|---|---:|---:|
| Synthesis time across 14 takes | 43.382 s | 74.951 s |
| Median real-time factor | 0.6915 | 1.452 |
| English ASR exact normalized transcripts | 4/4 | 4/4 |
| Tamil ASR codepoint CER, excluding spaces/punctuation | 7/264 = 2.65% | 7/264 = 2.65% |
| Tamil ASR word edits | 12/42 = 28.57% | 12/42 = 28.57% |
| Mixed-script ASR CER | 52/88 = 59.09% | 56/88 = 63.64% |
| Fully Romanized Tamil ASR CER | 67/88 = 76.14% | 71/88 = 80.68% |

The Edge preview is the lower-latency candidate on this envelope, not a
certified quality winner. ASR is an imperfect metric, especially Tamil and
code-switched spelling. Tamil word segmentation differences can count as
word edits even at zero codepoint edits. Mixed-script scores also penalize
English words transcribed in Tamil script; do not interpret these percentages
as true intelligibility. Both frontends treated fully Latin Romanized Tamil as
English G2P. Both lack distinct `ɭ` in the phoneme vocabulary, mapping it to
`l`; in 3/4 matched retroflex cases the ASR transcribed intended பள்ளியில்
as பல்லியில், changing meaning. The new provider refuses fully Romanized
Tamil cues and flags ள and mixed script for listening review instead of making
an undisclosed substitution. Review other possible pronunciation errors too.

Matched raw RMS ranges: Edge −27.235 to −25.067 dBFS; Flash (all 22 main takes)
−26.808 to −24.921 dBFS. These are descriptive amplitude metrics, not loudness
or dryness judgments; no reverb was added in the adapter. Do not mistake
amplitude metrics for proof that recordings are free from audible room effects.

### Controlled punctuation check

Another 12 real takes test exactly the same lexical content (Tamil and English
each with period, question mark or exclamation mark) with Charvi, fixed seed,
same model and no style setting. Example autocorrelation-derived median F0:

| Same English phrase | Period | Question | Exclamation |
|---|---:|---:|---:|
| Edge | 228.57 Hz | 252.63 Hz | 240.00 Hz |
| Flash | 205.13 Hz | 266.67 Hz | 240.00 Hz |

Both checkpoints respond acoustically to punctuation. This is an objective
pitch estimate, **not proof of human emotion, naturalness, or ElevenLabs parity**.
No explicit style/emotion control is claimed for these two models. The
minimal-pair runs shared the CPU with transcription work, so their timing must
not be used to compare inference speed.

## Production-path proof

`freefall.narration_speech --provider mithi-edge|mithi-flash` is explicit and
optional. Readiness and actual CLI synthesis were run independently in the
pinned local environment, with 24 kHz mono PCM16 verified, including English,
Tamil, mixed Tamil-English and one separate 48 kHz mix-ready conversion.
A size-correct, modified runner was refused before output; so was a fully
Romanized Tamil cue. The actual retroflex receipt contains the warning.
See `integration-proof.json`. 34 scoped narration/voice/training tests passed,
one pre-existing opt-in eSpeak/FFmpeg integration was skipped, Ruff checked
all changed Python files. Physical Windows/GPU use and human listening
acceptance are not established. Both providers remain experimental.

## Reproduce

Use a separate Python 3.12 environment with PyTorch 2.10.0+cpu, Transformers
5.27.1, safetensors 0.8.0, sentencepiece 0.2.3, SoundFile 0.14.0, Misaki 0.9.4,
eSpeakNG-loader 0.2.4, phonemizer-fork 3.3.2, spaCy 3.8.21, en_core_web_sm 3.8.0,
num2words 0.5.14, scipy/numpy, faster-whisper 1.2.1 and CTranslate2 4.9.5.
Pin and verify the specific official model revisions above before running;
retain their LICENSE and attribution. Put model folders `edge/`, `flash/`,
and `asr/` next to these scripts, including the official local runner and files
from the manifest (no external credentials). The ASR script reads the WAV with
SoundFile and resamples only its **analysis copy** to 16 kHz, avoiding the
observed PyAV 19.1 compatibility issue. Speech output stays unchanged.

Use an isolated writable HOME/HF_HOME, no inherited provider credentials,
`HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1`.
Run `python benchmark.py flash`, `python benchmark.py edge` sequentially,
then both `python prosody_benchmark.py edge` and `python prosody_benchmark.py flash`,
`python asr_benchmark.py`, and `python summarize.py`. Scripts perform Python
network audit checks before loading model packages; this is not an OS-level
native sandbox. Source metadata JSON cached from each official Hub model API
is used by the summary script. The production adapter verifies and copies
only the exact pinned model files itself, before loading any runner code.

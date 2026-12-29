# Video narration: voice-agent integration boundary

This stage applies voice-agent architecture to the editor, not to real phone
calls. The three requested topic indexes were screened on 28 December 2026:
[calling-agent](https://github.com/topics/calling-agent),
[voice-agent-framework](https://github.com/topics/voice-agent-framework), and
[ai-voice-assistant](https://github.com/topics/ai-voice-assistant).

Selected reference projects, README and stated repository licenses reviewed:
- [Pipecat](https://github.com/pipecat-ai/pipecat), BSD-2-Clause: separate STT,
  model and expressive TTS processing stages, including provider-specific
  expressive delivery. This is a candidate for a future optional adapter.
- [Voice-Agents](https://github.com/The-Swarm-Corporation/Voice-Agents),
  Apache-2.0: provider-neutral TTS/STT and audio conversion.
- [Universal Calling Agent Toolkit](https://github.com/vasikmansuri/universal-calling-agent-toolkit),
  Apache-2.0: explicit media contracts, one audio processing chain and honest
  processing status. No telephone or contact features were imported.
- [Unmute](https://github.com/slng-ai/unmute), MIT: declarative voice pipelines
  and selectable runtime. No compiler or calling service was added.

No external code, model, service credential, private audio, API key or payment
configuration was copied. The new mixer is an original local implementation
with no new dependencies. A reviewed local WAV take may come from an authorized
provider, local speech model or human performer. The source is explicit; this
module does not claim it synthesizes speech, understands the words, or
guarantees the desired emotion.

## Local workflow

1. Draft a source-checked script and select a voice profile/language; break into
   cues with exact video frame windows and delivery directions. Use a trusted
   selected TTS provider to make one take per cue; no silent provider switching.
2. Listen to takes, review pronunciation and permission. Convert to mono,
   48 kHz, signed PCM16 WAV with a trusted local tool. Preserve originals.
3. Create a local JSON manifest with direct regular filenames, SHA-256 and
   rights for every cue, optional music and effects. A 60fps frame is exactly
   800 samples at 48 kHz; 30fps is 1,600.
4. Invoke `python -m freefall.narration_mix plan.json NEW_OUTPUT_DIRECTORY`.
   The mixer verifies bytes, sample format, actual duration, non-overlapping
   cue windows, and bounded gains. It rejects a take that cannot fit instead
   of trimming words. Music ducks with a short RMS envelope around the voice;
   effects are mixed separately. The mix sample peak is bounded.
5. Review `narration.wav` and `review.json` (exact frame/sample count,
   input and output SHA-256, timing and peak). Provide the mixed WAV to the
   existing local editorial timeline's narration input. Its independent
   measured loudness and actual visual review remain required.

Example manifest (replace hashes, use real authorized local files):

```json
{
  "version": 1, "fps": 60, "frames": 600,
  "language": "en", "voice_profile": "Reviewed built-in voice",
  "cues": [{
    "start_frame": 15, "end_frame": 300,
    "text": "Explain the result clearly.", "direction": "excited",
    "asset": {"file":"take.wav","sha256":"HASH","rights":"owned","rights_note":"Original voice take"}
  }],
  "music": {"asset":{"file":"music.wav","sha256":"HASH","rights":"owned","rights_note":"Original music"},"gain_db":-6,"duck_db":-8},
  "effects": null
}
```

Directions retain neutral, warm, energetic, confident, calm and dramatic, plus
excited, tense, triumphant and empathetic. Directions are metadata about
intent, not a claim the performer achieved it. Each cue is a bounded local
audio asset; the render path does not accept code, URLs, model credentials,
untrusted shell options, or direct remote requests.

Next: add explicit provider selection and a verified synthesis adapter with
structured per-cue emotion/language capabilities, maximum duration and cost,
timeout/cancellation, actual response bytes and optional transcription check.
Integrate with the existing companion approval flow only after those contract
tests pass. No automatic outbound calls or paid account actions.

## Optional direct speech-provider adapter

`freefall.narration_speech` introduces the `SpeechProvider` contract and the
explicit VoiceLabs REST implementation. It uses the provider's
[documented async synthesis API](https://voicelabs.now/docs/api), profile
inventory and short-lived signed audio response. It requires an explicitly
configured `VOICELABS_API_KEY` with read/generate scope and eligible account;
the REST API is a **paid-plan capability**. No subscription, new key,
or automatic paid request is created by Freefall.

Read-only readiness: `python -m freefall.narration_speech --doctor`.

An operator can explicitly generate a single reviewed cue with
`python -m freefall.narration_speech --text-file cue.txt --profile-id PROFILE_ID --language en --direction excited --job-id cue1 --output TAKE_DIR --confirm GENERATE`.
Use the same stable job ID and body for controlled recovery; no automatic
resubmission after a failure. The operation returns the actual bounded PCM WAV
and measured duration in a new directory; normalize to mono 48 kHz with
trusted FFmpeg, then use the cue mixer.

VoiceLabs currently provides style through the selected profile, not through
a per-request instructions field. The adapter therefore requires the exact
built-in profile ID and matching language, rejects an unavailable/cloned
profile or unsupported sampling control, does not substitute another voice,
and records direction only as review metadata. An operator can map different
approved profiles to each emotional cue. Tamil is outside this documented
REST language enum, so the adapter refuses that language rather than claiming
support; a future local multilingual provider can implement the same contract.

Sandbox responses are explicitly marked and rejected by the real production
route. Only an opt-in tester may inspect their canned waveform; it must never
be passed off as speech. No account changes, outbound calls, clone creation
or automatic publishing are available. See [Pipecat's expressive processing
examples](https://github.com/pipecat-ai/pipecat) for a possible future
capability-aware adapter. The legacy OpenAI Speech endpoint is
[scheduled for shutdown on January 6, 2027](https://developers.openai.com/api/reference/resources/audio/subresources/speech/methods/create);
do not start a new implementation on that deprecated endpoint.

The free VoiceLabs MCP connector can generate reviewed takes for an assisted
edit as already demonstrated, but its authenticated connection is not yet
available directly inside the standalone Freefall runtime. Keep those separate
from REST paid-account configuration. A local or MCP synthesis adapter remains
a future integration; no claim the current paid REST adapter works with a free
MCP login.

On 28 December 2026, the documented keyless sandbox was exercised against the
actual REST service: read-only preset discovery, an authorized canned
synthesis request, generation polling and signed WAV retrieval succeeded
(2.1 seconds at 16 kHz); normal production mode rejected the sandbox. That
fixture is explicitly a tone, not spoken text, and cannot establish real
voice quality or paid-account readiness. The separate assisted video used
five genuinely generated MCP voice takes, not that fixture. No paid API
request or subscription was made.


## Local multilingual synthesis and mixer-ready output

The existing command now has an explicit `--provider espeak-ng` choice. Install
a trusted eSpeak NG executable separately (no bundle or auto-install), then:

```powershell
python -m freefall.narration_speech --provider espeak-ng --espeak-path 'C:\Program Files\eSpeak NG\espeak-ng.exe' --doctor
python -m freefall.narration_speech --provider espeak-ng --espeak-path 'C:\Program Files\eSpeak NG\espeak-ng.exe' --text-file cue-ta.txt --language ta --profile-id ta --direction excited --job-id ta1 --output TAKE_DIR --mix-ffmpeg /path/to/ffmpeg --confirm GENERATE
```

Use the exact installed executable and FFmpeg paths. On POSIX, an explicitly
trusted unpacked local eSpeak bundle can additionally declare its installed
data parent and library directory; no inherited linker paths or credentials.
Read-only doctor returns actual installed locale entries. For English use
`en` with a reported built-in locale such as `en-gb`. Tamil `ta`, Hindi,
Malayalam, Kannada and other locales are supported only if installed and
listed. Per-cue direction maps to actual rate, pitch and word-gap parameters;
this is lightweight **non-neural speech**, not natural human emotion or
automatic code switching. Explicitly split Tamil and English cues, then
listen and mix. No hidden profile or provider fallback.

Optional `--mix-ffmpeg` preserves the exact original provider WAV and
produces a separate validated 48 kHz mono PCM16 take, with its actual sample
count, duration and SHA-256 in take.json. Its duration must match the original
within two output samples. Rejected conversion leaves no take directory.
This works for all selected non-sandbox providers.

Source: [eSpeak NG 1.52.0](https://github.com/espeak-ng/espeak-ng/tree/4870adfa25b1a32b4361592f1be8a40337c58d6c)
GPL-3.0 project, COPYING, language table and CLI manual reviewed. Adapter calls
the separately installed program; no GPL source code or runtime is included
in Freefall. Verified actual Debian 1.52.0+dfsg-5 packages in private scratch
(checksums matched Debian package pages, no global install). Actual inventory
included Tamil and English, and both calm/excited takes yielded different
decoded durations and valid 22.05 kHz PCM. Tamil same text 6.302→3.824 seconds;
English same text 4.138→2.459 seconds. Separate actual Tamil and English
takes were normalized and mixed into a frame-exact 60 fps voice timeline.
These are mechanical prosody controls, not native listener ratings.

### Optional expressive neural route: Indic Parler-TTS

The explicit `--provider indic-parler` adapter maps Tamil and Indian English
cue directions into descriptive neural prosody prompts and uses documented
built-in voices (Tamil Jaya/Kavitha; English Thoma/Mary), not voice cloning.
It requires the separately obtained [Indic Parler-TTS model](https://huggingface.co/ai4bharat/indic-parler-tts)
(Apache-2.0 model card), exactly revision
`660bc53c64ae83150613264111708a0465211237`, and its matching description
tokenizer folder. This model uses two different tokenizers. Its official
metadata reports 937.8M float32 parameters and 3.75 GB of weights.
**Access is gated:** the official metadata reported automatic gated access,
and an unauthenticated config fetch returned HTTP 401. The user must accept
the model's access conditions through the official model page and supply the
local files; the build never enrolls, downloads, pays, or sends cue text.
The weights and all inference dependencies are optional, not bundled.

Use a trusted environment with compatible PyTorch, Transformers, Parler-TTS
and NumPy installed separately. Confirm the matching description tokenizer
from the pinned model config's `text_encoder._name_or_path` and supply its
local folder. Copy the model files directly (no symlinked snapshot blobs).
For example:

```powershell
python -m freefall.narration_speech --provider indic-parler --indic-model-dir MODEL_DIR --indic-tokenizer-dir DESCRIPTION_TOKENIZER_DIR --device cpu --doctor
python -m freefall.narration_speech --provider indic-parler --indic-model-dir MODEL_DIR --indic-tokenizer-dir DESCRIPTION_TOKENIZER_DIR --device cpu --text-file cue-ta.txt --language ta --profile-id Jaya --direction excited --job-id ta1 --output TAKE_DIR --confirm GENERATE
```

Doctor checks model file size, config/tokenizer hashes and optional package
availability but does not imply inference has been verified. Generation uses
a separate bounded offline-configured process, verifies the full safetensors
SHA-256 against official model metadata, loads the fixed model class and local
tokenizers without remote custom code, and requests a short bounded waveform.
It refuses a missing checkpoint, unsupported speaker/language, automatic
fallback, overlong/silent or invalid output. CUDA is explicit, not an automatic
fallback; 6 GB VRAM memory, CPU speed, actual intelligibility and emotional
delivery remain to be measured. For Tamil use Tamil script; code-mixing is
not verified. Never present a contract fixture or non-neural fallback as the
neural result.

References: [Parler-TTS source](https://github.com/huggingface/parler-tts/tree/d108732cd57788ec86bc857d99a6cabd66663d68)
Apache-2.0, README, LICENSE, modeling generation interface reviewed; original
adapter uses public model API, no source or weights copied. The local provider
contract/blocked model and direction mapping were tested, but real neural
inference could not run in the current cloud due to gated model access and
missing optional dependencies.

### Free local Mithi Flash voice audition (U88)

The explicitly selected `mithi-flash` preview is a CPU-only, optional
[Oomni Mithi v2 Flash](https://huggingface.co/Oomni/mithi-v2-flash/tree/1fc0dd68496a2483508ec764d310146c41ff90be)
adapter. The upstream model card lists Apache-2.0, ten built-in voices, and
24 kHz mono speech. The upstream model uses a Kokoro-derived acoustic decoder
and a separate Mithi prosody writer. It is not an ElevenLabs replica or a
fine-tuned Freefall acoustic checkpoint. The model and large optional inference
dependencies are **not** built into Freefall's standard installer.

Download the model separately from that exact revision and keep its original
LICENSE, README/credits and required model/tokenizer files together. The local
adapter copies only the exact pinned files into a temporary folder while
checking each file's SHA-256 or Git blob digest, and imports the pinned runner
from that verified copy. It never installs packages/downloads models at runtime,
auto-falls back to a hosted service, or accepts a custom script/voice clone.
Readiness checks sizes and package availability, not synthesis success.

The tested Linux CPU environment used Python 3.12, PyTorch 2.10.0+cpu,
Transformers 5.27.1, Safetensors 0.8.0, SentencePiece 0.2.3, SoundFile 0.14.0,
Misaki 0.9.4, eSpeakNG-loader 0.2.4, phonemizer-fork 3.3.2, spaCy 3.8.21,
en_core_web_sm 3.8.0 and num2words 0.5.14. Install these optional dependencies
in a separate trusted local Python environment with Freefall; the CPU wheel
comes from PyTorch's official index and the spaCy model from its official
release. Native Windows inference is not yet verified.

Use Tamil script for Tamil words, even in mixed Tamil-English dialogue; English
words can remain in English. Fully Romanized Tamil was phonemized as English
by the upstream frontend in the actual comparison, so the adapter requires
Tamil letters in Tamil cues instead of silently transliterating. Review mixed
language, retroflex consonants, names, numbers and all pronunciation by ear.
Select one of the ten named built-in voices. Direction is review metadata only;
this model does not expose a dedicated emotional-style setting. Expressing
emotion with text punctuation is not equivalent to explicit acoustic control.

```bash
python -m freefall.narration_speech --provider mithi-flash --mithi-model-dir ABSOLUTE_MODEL_DIR --device cpu --doctor
python -m freefall.narration_speech --provider mithi-flash --mithi-model-dir ABSOLUTE_MODEL_DIR --device cpu --text-file cue-ta.txt --language ta --profile-id charvi --direction warm --job-id take1 --output FRESH_TAKE_DIR --confirm GENERATE
```

Use the existing optional `--mix-ffmpeg` stage to convert a separately reviewed
take to mono 48 kHz PCM. Generation itself does not add reverb, EQ or dynamics
processing. Reject silent/clipped output; review all resulting audio before
use. The benchmark in `benchmarks/mithi-voice-u88/` evaluates actual local
synthesis with objective recognition/acoustic proxies and original utterances,
not a trained model, MOS, proof of dryness, or an ElevenLabs quality match.

A second explicit preview, `--provider mithi-edge`, uses the lighter
[Mithi v1 Edge](https://huggingface.co/Oomni/mithi-v1-edge/tree/7daa03162a35644293950c8db367d9690e9552ee)
PyTorch checkpoint with its independent pinned manifest and the same local
dependencies. Supply the corresponding Edge directory via `--mithi-model-dir`.
The comparison uses the PyTorch model, not its separately published ONNX
variant. Neither preview automatically prefers or falls back to the other.

Important Tamil limitation: both upstream frontends map the retroflex lateral
`ɭ` (Tamil ள) to `l`. The model output may consequently change meaning, e.g.
பள்ளி (school) vs பல்லி (lizard). A voice receipt warns for this letter and for
mixed-script Tamil-English cues. No automatic substitution is made. These
warnings are not an exhaustive pronunciation validator and cannot replace
human transcript review.

### Explicit six-emotion Tamil preview (U89)

Another optional, CPU-only provider is `rasa-tamil`. It uses the public
[AI4Bharat Rasa v2 Tamil FastPitch release](https://github.com/AI4Bharat/Rasa/releases/tag/v2)
and [Indic-TTS Tamil HiFi-GAN v1](https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release)
with **exactly matching original audio configuration**. It is one built-in
Tamil female voice, not a voice clone, neutral model or multilingual engine.
The selected emotion is one of `angry, disgust, fear, happy, sad, surprise`;
the normal narration direction is still review metadata. There is no automatic
mapping between the two and no neutral emotion checkpoint.

Prepare the separately downloaded, exact public archives using
`benchmarks/rasa-voice-u89/prepare_bundle.py`. It loads only the pinned
checkpoints with `weights_only=True`, rejects unsafe globals, extracts only
the actual model/generator tensors to Safetensors and validates every output
hash. The adapter itself uses only the eight prepared files and rejects any
modified source archive before extracting just pinned Python source/VERSION.
It refuses raw PyTorch checkpoint loading in inference. The isolated worker
does not download models, inherit provider credentials or use a hosted API.
It has a Python network audit guard, not an OS isolation claim. Optional old
Coqui dependencies need a dedicated trusted local Python environment; the
actual Linux CPU test used Torch/Torchaudio 2.10.0+cpu, Python 3.12,
Safetensors 0.8.0, Coqpit 0.0.17, Librosa 0.11.0, PyWorld 0.3.5
(compiled with gcc/g++), NumPy 1.26.4 and Setuptools 80.9.0 (PyWorld still
uses pkg_resources). See the benchmark README for the exact tested setup.

```bash
python -m freefall.narration_speech --provider rasa-tamil --rasa-model-dir ABSOLUTE_PREPARED_DIR --doctor
python -m freefall.narration_speech --provider rasa-tamil --rasa-model-dir ABSOLUTE_PREPARED_DIR --rasa-emotion happy --profile-id expressive_female --language ta --direction excited --text-file cue-ta.txt --job-id rasa1 --output FRESH_TAKE_DIR --confirm GENERATE
```

Use short Tamil-script cues, and individually review the chosen emotion and
pronunciation. The model has a true grapheme for Tamil ள (unlike Mithi's
frontend), but actual transcription errors remain, and many English words are
not supported by this checkpoint's vocabulary. The runtime refuses mixed or
Romanized Tamil, unknown tokens, and text the tokenizer would discard or
modify. Output is native mono 22.05 kHz PCM16, no automated EQ or reverb. The
separate existing `--mix-ffmpeg` creates the reviewable 48 kHz mix-ready copy.
Rasa's six explicit emotion embeddings yielded distinct mel outputs and
acoustic pitch/pacing in actual matched-phrase tests, but listening acceptance
and native Windows installation remain pending; it is not an ElevenLabs
quality claim or a newly trained acoustic model.

U90 trained two research-only duration-projection variants on a public
consented neutral Tamil speech corpus, with no changes to speaker/emotion
embeddings or the pinned production voice. Both failed the consistent heldout
timing acceptance gate despite improvement on validation and fresh utterances.
The original U89 model remains the only supported Rasa bundle. See
benchmarks/tamil-duration-u90/README.md for actual training and evaluation
evidence; do not substitute these unaccepted weights.

U91 trained a research duration projection using confidence-filtered frozen
aligner pseudo labels from a larger neutral Tamil corpus. New third-shard
heldout total timing MAE improved 12.21%, but independent recognition on
six matched emotion auditions regressed from 28 to 34 codepoint edits.
The candidate was not promoted. See benchmarks/tamil-aligned-duration-u91;
the exact pinned U89 provider remains unchanged.

### Optional English Chatterbox Nano preview (U93)

The explicit CPU-only `chatterbox-nano` provider uses the pinned MIT
Chatterbox built-in English voice; no voice reference, custom clone,
download, account or fallback. `--nano-model-dir` must identify the
exact prepared 10 model files and two verified source archives (see
`benchmarks/chatterbox-nano-u93`). The worker verifies each asset before
loading only the official source and Perth watermark; watermark detection
on the native mono PCM16 24 kHz take is required. The user's cue may use
at most one of the auditioned explicit text markers `[chuckle]`,
`[happy]`, or `[angry]`; narration direction is review metadata,
not automatic emotion conditioning. A short English cue, explicit
profile `builtin` and generation confirmation are mandatory. The preview
refuses unvalidated 48 kHz mix conversion to keep its native official
watermarked take. 8/8 generated original takes had exact independent
normalized English transcript, no clipping, and watermark score 1.0;
human quality/expressiveness and native Windows use remain unverified.
This provider was slower than prior Mithi previews on the tested cloud CPU.

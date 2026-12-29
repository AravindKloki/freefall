# U93: actual local English Chatterbox Nano audition

This is **optional pretrained English voice inference**, not new weights,
voice cloning, a full speech-quality gate, or equivalence to ElevenLabs.
Uses only official, built-in conditioning. No user recording, account,
credential, hosted inference, or payment. The model's original official
Perth watermark was applied and independently detected on all eight resulting
native PCM files (score 1.0 each), and in a separate four-take listen-only
comparison with one-second silent gaps (score 1.0). No EQ, artificial reverb,
or loudness mastering was added. User listening acceptance is pending.

- [ResembleAI/chatterbox-nano pinned model](https://huggingface.co/ResembleAI/chatterbox-nano/tree/71ccd1d0081b430592cea481f4307e764e07bc64), MIT.
- [Pinned official Chatterbox source](https://github.com/resemble-ai/chatterbox/tree/cc812d31d4a9b05452a1b906b086f5417a4cbd4a), MIT.
- [Pinned official Perth watermark source](https://github.com/resemble-ai/Perth/tree/ff1c8ac55a976971245cdd53c18d6131ca00d993), MIT.
- [Independent Whisper-small proxy, pinned](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120), MIT.

All 10 required model assets were verified by official Hub LFS SHA-256/Git
blob identity before use; exact local SHA-256 and byte counts are in
`model-proof.json`. Chatterbox source archive SHA-256
`e6538ec58a623c9cc951944c9794555b9d2e33e4f26992822388ec17b0c2eee1`,
Perth archive SHA-256
`00e89ff833f7efc1a0ae0ca3c5420ae108b9adbed9c0fb7b03750b854d30f149`.
Model assets total about 1.94 GB (not the advertised 110M core parameter
count alone). No model weights or generated WAVs published in this repo.

## Actual local CPU result

Linux cloud, four CPU threads, Torch/Torchaudio 2.6.0+cpu, fixed sampling seed
155; eight original utterances, 25.48 s speech, 66.247 s synthesis, 6.040 s
initial runtime load, median RTF 2.198 (slower than real time on this tested
CPU, not the vendor's speed claim). First take includes first-run overhead;
no indication of the user's Windows GPU performance.

| Objective result | Value |
|---|---:|
| Native audio | 24 kHz mono PCM16 |
| Completed takes | 8/8 |
| Clipped PCM samples (abs ≥ 32760) | 0 |
| Whisper normalized lexical exactness | 8/8 |
| Word/character edits | 0/94 words, 0/328 letters |
| Same two prior U88 English texts | 2/2 exact |
| Official watermark detector | 8/8, score 1.0 |

Both U88 Mithi providers also recognized the two comparison texts exactly
across two voices (4/4 per provider); this is not a head-to-head naturalness
win. Actual latency is higher, so Mithi remains the faster preview option
on prior comparable CPU tests. A separately timed CPU setup is not a
strict performance ranking.

Fixed-seed same phrase (no changes to lexical words), native acoustic results:

| Text marker | Duration | Median voiced F0 estimate |
|---|---:|---:|
| none | 3.36 s | 240.00 Hz |
| [chuckle] | 3.52 s | 218.18 Hz |
| [happy] | 3.36 s | 235.29 Hz |
| [angry] | 3.28 s | 222.22 Hz |

The pinned tokenizer exposes these three tokens, output waveforms differ,
and lexical proxy remained exact. This does not prove a perceived laugh,
emotion, quality improvement or natural delivery. Unsupported tags are
refused by the optional adapter, no automatic direction-to-emotion mapping.
Direction remains review metadata. See `proof.json`, `asr.json`,
`metrics.json`, `combined-proof.json`, `integration-proof.json`.

## Explicit Freefall local preview integration

`freefall.narration_speech --provider chatterbox-nano --nano-model-dir <absolute prepared folder> --doctor`
reports available dependencies and file sizes, not an inference claim.
Use the native WAV with explicit profile `builtin`, language `en`,
a short cue, separate job ID, fresh output, and `--confirm GENERATE`.
The worker copies and SHA-verifies each required model and official source
archive, extracts only bounded verified Python and exact watermark assets,
forces torch weights-only loading, uses offline environment and an audit
guard (not an OS sandbox), and refuses a missing, silent, clipped, or
undetected-watermark take. No auto-download, fallback, custom conditioning
or arbitrary speaker selection. Only three auditioned markers (at most one
per cue) accepted. Native 24 kHz preview only; unvalidated mix conversion
is explicitly refused. Actual protected CLI produced the identical
watermarked [chuckle] WAV SHA-256 as the benchmark
`e59c63eda82bf638e6fc1b8299f3b648fbac72e17d0321b2b6f2d5c004a23fa0`.
Actual same-size modified source, unconfirmed generation and unvalidated
mix conversion all refused before output creation. 53 scoped tests passed,
one older opt-in integration skipped.

## Reproduce

Use an isolated Python 3.12 environment with Torch/Torchaudio 2.6.0+cpu,
numpy 1.26.4, librosa 0.11.0, transformers 5.2.0, tokenizers 0.22.2,
huggingface-hub 1.33.0, diffusers 0.29.0, safetensors .5.3,
soundfile .14.0, s3tokenizer .3.0, conformer .3.2, onnx 1.24.0,
protobuf 7.37.1, ml-dtypes .5.4 (numpy 1.x compatibility),
pyloudnorm .2.0, omegaconf 2.4.0, pykakasi 2.3.0, spacy-pkuseg 1.0.2,
pydub .25.1, faster-whisper 1.2.1 and CTranslate2 4.9.5. Install trusted
dependencies in a separate environment, not in the other model setup.
The official Chatterbox project distribution metadata `chatterbox-tts==0.1.7`
is required; install the pinned, verified local source with no dependencies
after installing those trusted packages. The benchmark uses the verified
source package and Perth archive, not an arbitrary installed source.

Copy this benchmark directory into a fresh work folder, explicitly run
`python prepare.py` and `python prepare_asr.py` to retrieve only the pinned
public assets. Those scripts are preparation, never runtime download.
Use the official extracted source as a trusted research input. Run
`python -I audition.py`, then `python -I asr_eval.py` and
`python metrics.py`; use an isolated writable HOME/cache. All WAVs remain
native and watermarked; ASR resamples its analysis copy only.
For production-path preview, copy the verified source.tar.gz and perth.tar.gz
into the model folder; leave all ten other exact assets there. Invoke the
Freefall CLI separately. No human-perceived quality pass or Windows acceptance
is claimed here.

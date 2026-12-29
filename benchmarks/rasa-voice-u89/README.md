# U89: explicit Tamil emotion, real local inference

## Sources and limits

* [AI4Bharat Rasa v2 official model](https://github.com/AI4Bharat/Rasa/releases/tag/v2), repository currently states CC BY 4.0. Cite Praveen S V et al., *Rasa: Building Expressive Speech Synthesis Systems for Indian Languages in Low-resource Settings*, Interspeech 2024.
* [AI4Bharat Indic-TTS v1 official Tamil vocoder](https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release), official repository MIT license and publicly released pretrained models. Cite Gokul Karthik Kumar et al., *Towards Building Text-to-Speech Systems for the Next Billion Users*, ICASSP 2023.
* [Systran faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120), MIT, independent offline recognition proxy.

The models are existing public pretrained checkpoints. Only the one named
built-in Rasa Tamil female voice and six actual emotion IDs were used; no
speaker reference, clone, gated dataset, new weights, paid API, hosted
inference, or human listening rating. Native Windows/GPU inference remains
unverified. Weights, source archives and speech WAVs are not published here.

## Verified preparation

Official releases (local SHA-256, no upstream digest provided):

* Rasa v2 `checkpoints.tar.gz` 1,786,598,723 bytes,
  `b96508c525a09847d557ad6c4395b0cca5a27e5660098b04cb9c578e40190c06`.
* Indic-TTS v1 Tamil `ta.zip` 1,520,799,925 bytes,
  `9c443f2304df959db3e8ae308a6380cefb24084901551a9e77188a992cf578e5`.
* Rasa source tag v2 codeload archive 608648 bytes,
  `21144445edcf063086564eed5530534122328d37fa1f7949da378c7bc38fa1a0`.

Actual model conversion inspected unsafe globals (empty) and used
`torch.load(weights_only=True)`, never a pickle fallback. Only 183 finite
FastPitch model tensors (55,963,874 parameters, 6×512 learned emotion
embedding) and 234 finite HiFi-GAN generator tensors (13,936,130 parameters)
were converted; oscillator/optimizer/discriminator training data were not
used. Source audio configurations match completely (80 mel channels,
22,050 Hz, FFT 1024, hop 256, mel fmax 8000, no signal normalization).
Strict loading verified exact model/vocoder tensors. The actual eight-file
bundle was reproduced from the public preparation script with all hashes
matching, and the prepared bundle itself then generated the CLI sad take.

## Actual 16-take benchmark

Same original two phrases × six explicit emotion labels, plus two additional
matched U88 Tamil phrases × two emotion labels. The production runtime's
tokenizer decoded the exact whitespace-normalized Tamil text on all 16
takes. All 16 different mel/wave outputs are hash-pinned; no measured clipping
(absolute PCM16 sample >=32760). Total generation 27.266s, median real-time
factor 0.4984 on the four-thread cloud CPU; initial source verification and
model load 7.853s. These are particular cloud observations, not laptop latency.

Same phrase (நாம் இன்று ஒரு நல்ல செய்தியைக் கேள்விப்பட்டோம்.):

| Explicit checkpoint emotion | Duration (s) | Median F0 (Hz, autocorrelation estimate) |
|---|---:|---:|
| angry | 2.5658 | 245.0 |
| disgust | 2.7632 | 214.08 |
| fear | 2.8212 | 229.69 |
| happy | 2.7864 | 282.74 |
| sad | 2.9838 | 200.45 |
| surprise | 2.7516 | 290.13 |

Distinct mel hashes, durations and pitch are objective evidence of explicit
conditioning, **not a human emotion recognition/naturalness assessment**.
All amplitudes are unchanged apart from PCM16 quantization. No EQ, reverb or
normalization is applied. The same-source gap audition is available privately
for the project owner to review.

### Independent pronunciation proxy

Whisper-small Tamil ASR produced 74/698 codepoint edits (10.60% CER, after
normalization and exclusion of spaces/punctuation) and 38/106 word edits
(35.85% WER) across the 16 samples. Some styles were substantially less clearly
recognized. For the exact retroflex phrase tested at U88, Rasa happy got
0/47 character edits (ASR transcribed பள்ளி rather than பல்லி); the other
five emotions still had errors (31/282 combined across six). On the three
matched U88 Tamil phrases under happy Rasa got 11/132 codepoint edits, versus
7/264 across six matched takes for each of the Mithi models. The denominators
and voice/style conditions differ; do not interpret this as an overall quality
win. Rasa adds real emotional conditioning and the missing ள grapheme, while
Mithi remains useful for clear general English/Tamil and code-switch review.
ASR itself can make Tamil recognition and segmentation mistakes. No automatic
rater of emotion or true intelligibility is claimed.

## Integration and reproduction

`rasa-tamil` is an explicit optional narration provider. The actual CLI
generated separate happy/sad native mono 22.05 kHz PCM16 takes and a separate
48 kHz mix-ready happy copy. The same-size modified source archive was refused,
as was missing emotion (no automatic fallback). 45 scoped tests passed; one
pre-existing opt-in eSpeak integration skipped; Ruff passed on changed Python.

Use a dedicated trusted Python 3.12 local environment containing Freefall and
the optional CPU dependencies: torch/torchaudio 2.10.0+cpu (official PyTorch
CPU index), safetensors 0.8.0, coqpit 0.0.17, librosa 0.11.0, numpy 1.26.4,
pyworld 0.3.5, soundfile 0.14.0, pandas 2.3.3, matplotlib 3.11.2, inflect
7.6.0, anyascii 0.3.3, pysbd 0.3.4, pyyaml, fsspec, tqdm, scipy, plus
setuptools 80.9.0 (old pyworld's pkg_resources import). PyWorld needed
`CC=gcc CXX=g++` for the observed Linux wheel build. This is optional,
not a change to the packaged Freefall lock or user workstation.
The single verified-source compatibility patch converts the original
FastPitchArgs mutable default to a Python 3.11+ dataclass default_factory.
It does not change its values, model parameters, tokenizer or inference math.

```bash
python prepare_bundle.py --rasa ABSOLUTE_RASA_ARCHIVE --indic ABSOLUTE_INDIC_ARCHIVE --source ABSOLUTE_SOURCE_ARCHIVE --output FRESH_BUNDLE
python -m freefall.narration_speech --provider rasa-tamil --rasa-model-dir ABSOLUTE_BUNDLE --doctor
python -m freefall.narration_speech --provider rasa-tamil --rasa-model-dir ABSOLUTE_BUNDLE --rasa-emotion happy --language ta --profile-id expressive_female --direction excited --text-file cue.txt --job-id local1 --output FRESH_TAKE --confirm GENERATE
```

For benchmark reproduction use an isolated writable HOME/XDG_CACHE_HOME,
no credentials and `HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1`. Run
`python benchmark_rasa.py --bundle ABSOLUTE_BUNDLE --output FRESH_BENCH`,
then `python asr_rasa.py --model ABSOLUTE_PINNED_ASR_FOLDER --takes FRESH_BENCH`.
The ASR analysis resamples only its local copy from 22.05 to 16 kHz, preserving
original outputs. See `results.json`, `asr-results.json` and
`integration-proof.json` for exact measured evidence. No human listening
review, new acoustic training or proprietary model parity is inferred.

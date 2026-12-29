# Acoustic fine-tuning readiness (Update 57)

A synthesis-provider audition is not training. The new acoustic corpus gate
in `speech_training.py` is separate from the existing creative decision corpus.
It accepts only exact hash-bound audio, operator-supplied local asset mappings,
speaker-consent and training-rights evidence, session and transcript split
isolation, and explicit human review on dryness, naturalness, pronunciation,
transcript accuracy and expressive fit. Review-only or failed listening
records must never become positives. PCM checks cover mono PCM16 WAV, 24/48
kHz, duration, clipping, peak and RMS; they do **not** infer room acoustics from
speech. Review perceived reverb/echo, noise, artifacts and pronunciation by ear.
The initial count threshold (80/10/10 accepted per language) only qualifies a
small pilot, not production acoustic training readiness or sufficient hours.

## Measured baseline, 29 December 2026

Indic Tiny TTS Tamil (revision `17681b67fe591d4594a9d2da2efe116ce49575fd`)
and Indian English (revision `c2b1dd7607a2198483a7373a4d861e6663cc1c7c`)
were downloaded from the official ungated model pages. Safetensors weight
sizes and sha256 checked against model metadata; weights not committed or
bundled. Cloud CPU, PyTorch 2.8 CPU, 3 threads, exact one-load-per-language
and seed 43. All eight original inputs generated finite 24 kHz samples.

| Mode | Female: seconds synthesis / audio | Male: seconds synthesis / audio |
| --- | ---: | ---: |
| Indian English | 2.108 / 8.525 | 1.335 / 8.002 |
| Tamil | 1.988 / 9.282 | 0.780 / 8.119 |
| Tanglish, Tamil + Latin | 1.864 / 7.053 | 0.778 / 6.370 |
| Tanglish, Romanized | 1.788 / 7.053 | 0.792 / 6.519 |

English takes had six/four samples hitting full scale. Tamil/Tanglish
had no clipped samples. Mixed script normalized English loanwords into
Tamil script. Fully Latin Tanglish had consonant deletion and warnings;
prefer human-reviewed mixed script. These are one-utterance timings, not
independent pronunciation accuracy, naturalness or deterministic latency
scores. User review reported reverb; no take is promoted to production.

The [Tamil model card](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-tamil)
states its 22.5M parameters include a ~8.9M Matcha-style acoustic model,
with Vocos weights and a trained read-style voice. The model card says
emotional samples were excluded. [English model](https://huggingface.co/sulabhkatiyar/indic-tiny-tts-english)
has separate two-speaker weights. They use CC BY 4.0; credit the respective
model author, AI4Bharat Rasa and IISc LIMMITS/SYSPIN. Respect voice rights
and do not impersonate the recorded speakers. Do not assume model licensing
alone grants rights to every voice recording or a hosted service output.

The official ungated Qwen3-TTS 1.7B CustomVoice checkpoint
(revision `0c0e3051f131929182e2c023b9537f8b1c68adfe`) was verified and
loaded on this CPU in 7.394 seconds. An attempted short Ryan expressive
English generation exceeded the 360-second attempt timeout, no take.
Do not imply Tamil support or GPU speed. The official [Qwen fine-tuning
README](https://github.com/QwenLM/Qwen3-TTS/tree/main/finetuning)
supports designated Base checkpoints, single-speaker SFT using paired audio,
text, reference audio and codec extraction, not general multilingual
emotion tuning of the CustomVoice checkpoint. Actual GPU training needed.

## Real fine-tuning plan

- [AI4Bharat Rasa](https://huggingface.co/datasets/ai4bharat/Rasa) is a strong
  expressive Tamil corpus candidate (29.94 female / 26.18 male hours total,
  including varied styles; not all emotional or dry). CC BY 4.0 is listed;
  actual source dataset is gated, and access conditions, voice rights and
  data custody must be verified before processing. Do not use mirrors as a
  workaround for the gate. The official Indic Parler checkpoint also
  required authenticated access; no model download or live inference there.
- Establish a genuinely dry, consented audio dataset with aligned transcript,
  speaker/session, spoken language/code-switch boundaries, expressive labels,
  recording conditions and training-use evidence. Collect original
  code-mixed speech rather than mechanically transliterating clean Tamil.
- A small fine-tuning experiment can freeze the vocoder and tune a
  supported acoustic network on vetted emotion-labelled, clean speech;
  verify style conditioning is trained, not just declared. The
  [Indic Tiny training checkpoint repo](https://huggingface.co/sulabhkatiyar/indic-tts-mini-train)
  documents the training artifacts, not a verified end-to-end fine-tuning
  runtime for this build. [Matcha-TTS](https://github.com/shivammehta25/Matcha-TTS)
  offers a training architecture; model-specific compatibility must be
  verified before adapting it. Never load arbitrary untrusted pickle files.
- Freeze test transcripts and recording sessions (and separate speakers
  for generalization experiments). Compare matched scripts and blinded
  listening with native listeners on pronunciation, expressive fit, dryness,
  naturalness and timing; check audio metrics and ASR transcript errors,
  plus CPU/GPU inference speed. No generated sample that the owner rejects
  becomes training-positive. Do not claim acoustic fine-tuning without
  checkpoint changes, training logs, and held-out results.
- GPU access and sufficient approved corpus remain pending. No weight updates
  were made. No paid service/account was opened.

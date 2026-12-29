# U91: per-grapheme alignment-supervised duration-head research

This is actual local training of the 257-parameter final duration projection,
not training of a complete speech model, emotion embedding, speaker or
pronunciation model. The U89 pretrained voice, decoder and vocoder remain
frozen and unchanged. Do not replace the supported voice checkpoint.

## Corpus and split

OpenSLR SLR65 Tamil neutral volunteer TTS speech, CC BY-SA 4.0
([official release](https://www.openslr.org/65/); [He et al., LREC 2020](https://aclanthology.org/2020.lrec-1.800.pdf),
section 5 documents signed consent forms and trained native-speaker QC).
The three female parquet mirrors are from
[ylacombe/google-tamil pinned revision](https://huggingface.co/datasets/ylacombe/google-tamil/tree/ebc2d745a2a2331b2c1458cce00dd0482eb82bbf).
All exact LFS SHA-256 values and source TSV hash are in source-qa-aggregate.json.
Do not infer individual volunteer identities. All selected anonymized IDs and
transcripts matched the official index. No raw corpus examples or speaker IDs
are published. Prior publisher QC is not a fresh human listening review.

A new deterministic, preregistered speaker split selected 150 train clips
(15 anonymous speaker groups), 40 validation clips (5 groups), and 40 test
clips (5 groups). All speakers and normalized transcripts disjoint across
this experiment. Test uses only the third, previously unobserved parquet
shard; train/validation use only the first two. Previous U90 results were
known when designing U91; although all U91 test utterances are from a fresh
shard and no test group appears in U91 training, this is not an entirely new
speaker population relative to all prior research. Exact objective quality
checks: 48 kHz mono PCM16, no clipping, RMS -40 to -8 dB, speech duration
1.5–12 seconds and exact supported graphemes. Edge trim uses 20 ms
RMS blocks and 100 ms margins. Only analysis copies resampled to 22.05 kHz.

## Method

The frozen Rasa v2 FastPitch aligner (original emotion condition happy ID 3;
neutral emotion checkpoint unavailable) generates monotonic per-grapheme
pseudo durations for each real recorded mel spectrogram. The original local
NumPy fallback required a mechanical np.bool → np.bool_ substitution in
the verified source copy. This does not repair or reinterpret the alignment.
All durations must be positive, match the mel frame total, average selected
attention >=0.25 and no ordinary grapheme assigned >50 frames (75 for
space/basic punctuation). These thresholds were fixed from the eight
training-only feasibility samples, not from final heldout performance.
They are confidence-filtering heuristics, not human-verified phoneme timings.

230 recordings passed initial metadata/audio QA. Alignment filter accepted
102/150 train (14 speaker groups), 30/40 validation (5), 24/40 test (5).
Attention confidence across all clips ranged 0.175962–0.599685. Use only
accepted training rows for optimization. Total duration evaluated on ALL
tokenizer-valid rows, not just high-confidence alignments. Per-token
MAE evaluated only against the accepted pseudo-labels.

Only the final Conv1d projection (257 weights/bias) is trainable. Smooth L1
on per-token log duration plus utterance log total duration loss and a
pretrained-logit regularization term; AdamW 1e-4, 30 epochs, best validation
composite epoch 22 including unchanged baseline. Actual learned projection
weight L2 change 0.12511443, bias change 0.00652140, candidate SHA
5be1afafd4edb52f104928ad3b9b7adf249c1ba4787aa60644a1c5fd06d5ff5b.
See research-proof.json for exact SHA (copy from file), history and aggregate.
Training plus feature extraction and six auditions completed in 86.901 s
on four cloud CPU threads. This is not laptop speed.

## Results: duration improves but transcription proxy regresses

| Evaluation | Baseline duration MAE s | Trained duration MAE s | Baseline token MAE frames | Trained token MAE frames |
|---|---:|---:|---:|---:|
| Train | 0.64861 | 0.58445 | 3.25283 | 3.21703 |
| Validation | 0.50561 | 0.40141 | 3.20401 | 3.19126 |
| Third-shard heldout | 0.82489 | 0.72417 | 3.14982 | 3.11731 |

The heldout duration MAE improved **12.21%** and pseudo-token MAE **1.03%**.
All 40 heldout clips (including low-confidence alignments) included in
total-duration evaluation; 1415 accepted pseudo token targets across 24
clips included in token metric. This is a real improvement on the defined
timing objective, not proof of linguistic accuracy or emotion quality.

Six actual synthetic auditions (the same two original U89 Tamil phrases,
happy/sad/surprise) were generated with the trained projection. Independent
pinned Whisper-small recognition proxy worsened from baseline **28/264**
to candidate **34/264** codepoint edits, particularly the sad retroflex
utterance (5→13 edits), while surprise retroflex improved 3→0. No human
perceived speech quality review. With duration improving but recognition
regressing, the candidate is **not accepted for deployment**. The fixed
production Rasa bundle remains unchanged; model hash pinning prevents
silent replacement. Actual learned head retained only in a private
research archive with conservative CC BY-SA attribution. No base model
weights or volunteer speech are redistributed here.

## Reproduction

Use separate trusted CPU Python environment and the exact U89 prepared
bundle. Download the three pinned HF parquet files and public original
OpenSLR TSV/LICENSE to an explicitly chosen data location. Use the scripts
in this directory, not any private manifest or audio from the development run:

    python qa_alignment.py --data DATA_DIR --config PREPARED/fastpitch-config.json --output FRESH_QA
    python train_alignment.py --bundle PREPARED --qa FRESH_QA --output FRESH_PILOT
    python ../rasa-voice-u89/asr_rasa.py --model PINNED_ASR --takes FRESH_PILOT

Set offline model environment flags and an isolated writable HOME. The
script retains local private QA rows/WAVs only for research, and publishes
no identities or data. The aggregate proofs here contain either anonymous
statistics or original synthetic audition text only. Use decision.json to
see the rejection reason. Do not train on the heldout third shard or
retune on this test result and then report it as a new independent test.

# ZONOS3-Mini Tamil acoustic adaptation pilot (review only)

This directory prepares a small, reproducible **candidate corpus**. It does not
run a trainer, approve recordings or produce voice weights.

## Authorized public source

- Original: [OpenSLR SLR65](https://www.openslr.org/65/), Google native-speaker
  volunteer recordings, CC BY-SA 4.0. Cite He et al., LREC 2020, *Open-source
  Multi-speaker Speech Corpora for Building Gujarati, Kannada, Malayalam,
  Marathi, Tamil and Telugu Speech Synthesis Systems*.
- [Parquet repack, exact revision](https://huggingface.co/datasets/ylacombe/google-tamil/tree/ebc2d745a2a2331b2c1458cce00dd0482eb82bbf).
  Download only the two filenames pinned in prepare.py, keeping the original
  license and attribution. Do not include recordings or any resulting weights
  in this MIT repository; the dataset's share-alike obligations and downstream
  model distribution must be reviewed before any release.
- This is read Tamil, not a spontaneous Tanglish or emotional corpus. Human
  consent/training-rights and actual listening review still must be evidenced.
  Rasa and IndicVoices are gated; do not obtain them through mirrors to avoid
  the gate or sign agreements without the account holder.

## CPU preparation

Use a disposable local environment with pyarrow and numpy (optional, no new
Freefall runtime dependencies). From the Freefall checkout:

```bash
PYTHONPATH=src python scripts/zonos-training-pilot/prepare.py \
  --female /selected/female.parquet --male /selected/male.parquet \
  --output /selected/new-review-directory
PYTHONPATH=src python scripts/zonos-training-pilot/test_prepare.py
```

The input SHA-256 values must match the pinned source; the tool never downloads
anything and refuses an existing output directory. It writes unmodified mono
PCM recordings and candidate review metadata with exact hashes and neutral
style. Speaker groups are partitioned before selection; identical transcripts
are normalized across all splits and deduplicated. A technical gate rejects
broken/short/long/silent/clipping/level-ineligible clips, without purporting
to measure reverb or pronunciation. It also runs the existing Freefall
speech_training preflight; review scores are unfavorably initialized placeholders,
not opinions, and all candidates remain ineligible until real listening review.

Actual source-shard run: 1,431 rows, 192 candidates (144 train/24 validation/24
test), 43 nonoverlapping source-speaker IDs, 1,104.811 seconds (18.41 minutes),
zero eligible/approved, zero training performed. 1,231 rows not selected because
of quotas, not quality failures. Five isolated preparation checks and three existing corpus-preflight checks passed. No raw data,
manifests containing transcripts, checkpoints or personal identifiers committed.

## Real next steps (requires native GPU)

Official [Zyphra trainer source](https://github.com/Zyphra/ZONOS3_finetuning/tree/95a7cf10ccf99411d9fee6f1524b41c5d1815243),
Apache-2.0, supports LoRA and full fine-tuning on the public ZONOS3 Mini weights.
Both the encoder preprocessing and optimizer entry point require CUDA/ROCm
GPU; a CPU-only dry run cannot stand in for a successful training step.
Its H100 measurements (rank-32 LoRA 2.7 GiB, four short examples per step)
are not a guarantee for the user's 6 GB RTX 4050; setup and preprocessing
download several GB of weights. The source's Linux shell/CUDA stack needs
verified native Windows/WSL compatibility; no driver/WSL install without approval.

After a real human review, export **only eligible** train records to the
publisher's compatible JSONL (`audio`, `text`, anonymized `speaker`).
Keep the held-out speaker validation/test manifests completely separate. Do
not use the stock random validation split as proof of speaker-disjoint
validation. For initial native GPU smoke test, use a low rank, batch one,
short sequence, pinned base, reference-prefix probability zero, and verify
actual allocator headroom before a larger run. Keep model files private.
Use the official trainer's actual CLI and verified parameters; do not
silently run a synthetic loss experiment in place of a real speech fine-tune.

Compare unmastered base and adapter inference on exactly the same unseen
Tamil, English and mixed-language lines; verify utterance completion, ASR
diagnostics plus independent listening pronunciation, rhythm, emotion,
dryness, and latency, then apply optional matched mastering. If expression
is still inadequate, obtain authorized expressive data (Rasa is an access
gate) rather than train on the rejected synthetic audio or falsely label
read recordings with emotions. No provider enablement without acceptance.

# Experimental CPU instruction-format pilot

This is **not** the human-approved professional creative corpus, the
production Freefall brain, or an acoustic/video/music-generating model.
It is a small open-weight instruction model with a separately trained LoRA
adapter. It learns the form of original visual-first planning exercises for
Director, Cutter, Animator, Voice Actor (text directions only), Composer
(score direction only), and Reviewer. No artifact acceptance is asserted.
Do not import these examples into the six approved training corpora.

The author-created generator makes 72 training records (12 projects),
18 validation records (3 separate projects), 18 holdout records (3 separate
projects). The exact training JSONL SHA256 is
`edb8309ee5db883bc257a705f89fd96ed749c793fef62318becc5a3d5b7bc77c`.
The UI and workflow samples are fictional or schematic descriptions,
not scraped footage, course transcripts, user-private recordings, or
copyrighted music. No human creative scores or rendered artifacts are
provided. The validation and holdout prompts are not read by the trainer.

## Reproduce separately from the application

1. Create an isolated Python 3.12 environment with CPU PyTorch 2.8.0,
   Transformers 4.57.3, PEFT 0.18.1, Accelerate 1.12.0, safetensors.
   Use the verified CPU torch package source for your platform.
2. Obtain metadata for the official Apache-2.0
   [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct)
   checkpoint from the official Hub API (`?blobs=true`) and save it as
   `model-meta.json`. This recipe binds revision
   `12fd25f77366fa6b3b4b768ec3050bf629380bac` and checks exact published
   asset sizes and hashes. `python download.py` downloads only the listed
   config/tokenizer/safetensors artifacts, not remote executable model code.
3. Run `python author_data.py`, compare the dataset hash, and keep the
   held-out projects out of the training inputs.
4. Set offline Hugging Face/Transformers environment flags after obtaining
   the pinned local assets. Run `python -u train.py` from this directory.
   CPU only: 6 threads, rank 8, alpha 16, q_proj/v_proj, 460,800
   trainable adapter parameters, batch size 2, AdamW LR 3e-4, two epochs
   (72 optimizer steps). It logs actual loss and writes safe adapter
   checkpoints every 18 steps. It masks the prompt tokens in the loss and
   leaves the base weights frozen. It refuses an existing output directory.
5. The training report hashes initial/final trainable tensors and final
   safetensors. The script does not benchmark creative output, test holdout
   accuracy, deploy weights, connect to hosted models or modify Freefall's
   runtime. A completed checkpoint can be reviewed separately. Resuming
   an interrupted run from an adapter without the original optimizer state
   is a new continuation experiment, not the uninterrupted prior run.

As of Update 61 authoring, the cloud CPU run is in progress; baseline and
held-out evaluation are explicitly deferred until after training at the
owner's request. Training loss is not a creative quality or frontier ranking.

# U90: actual research-only Tamil duration-head training

This is real parameter training, but only on Rasa's duration-predictor
projection. It is not a complete acoustic, emotion, pronunciation or voice
identity fine-tune and is not used by the pinned production provider.

## Rights and data

* [OpenSLR SLR65](https://www.openslr.org/65/), Google volunteer Tamil TTS
  corpus, CC BY-SA 4.0. Cite He et al.,
  [LREC 2020](https://aclanthology.org/2020.lrec-1.800.pdf), sections 5–6.
  The authors document written volunteer release consent and native-speaker
  human quality control of text/audio, and neutral recording delivery.
* Public [ylacombe/google-tamil](https://huggingface.co/datasets/ylacombe/google-tamil/tree/ebc2d745a2a2331b2c1458cce00dd0482eb82bbf)
  mirror, pinned revision ebc2d745a2a2331b2c1458cce00dd0482eb82bbf, CC BY-SA
  4.0, no login gate. The first and second female parquet files are pinned
  by exact LFS hashes in source-qa-aggregate.json. The original OpenSLR list
  of female transcripts was retrieved from its official mirror and every
  selected filename, anonymized speaker group and normalized transcript
  was cross-checked against it. No attempt to identify volunteers. No raw
  recordings, transcriptions, anonymous speaker IDs or learned weights
  are published in this repository.

The first shard has 779 records across 25 anonymous volunteer groups. We
selected 96 utterances across 24 groups after objective format/vocabulary,
clipping, RMS, duration and text-uniqueness checks: 56 train (14 groups),
20 validation (5 groups), 20 test (5 groups), no group or transcript leakage.
A further 20 NEW transcripts from the same 5 heldout groups in the
second shard were selected without training on them. A fixed 20 ms RMS
edge-trim with 100 ms margins defines recorded-duration targets. No
phoneme-level ground truth is present. Publisher QC is not a new human
listening review. Independent stratified ASR on 12 source clips had 150/692
codepoint edits (21.68%); this may reflect recognition errors or transcript
mismatches. The corpus is not approved as production acoustic-training
material by this proxy.

## Two actual training experiments

Base: U89 verified pretrained Rasa v2 Tamil FastPitch
ead8c1696795295eec9e6d2384d308abb6555f5ebfe0ae1d66cfb2429bc2fef5.
All acoustic decoder, pitch predictor, vocoder, speaker/language and
emotion embeddings are frozen. No identity adaptation/cloning. Since Rasa
has no neutral emotion checkpoint, encoder conditioning is fixed happy ID 3
while volunteer recordings are neutral; this is a deliberately limited
duration experiment, not an emotion match.

1. Train the 257-parameter final duration projection from precomputed frozen
   features on aggregate recorded duration, log-duration loss plus token-level
   prior drift regularization, AdamW 2e-4, 30 epochs, best validation epoch 28.
   Actual projection weight L2 change 0.14049524, bias change 0.00786161.
   Train loss first→last 0.037773→0.019383, ~22.883s CPU including load and
   feature preparation/auditions.
2. Smaller research variant: train just the duration projection's ONE bias
   parameter, smooth-L1 absolute duration seconds β0.5 and bias regularizer,
   40 epochs, validation-selected best epoch 13; bias +0.107177. The second
   experiment was devised after observing the first test, evaluated on new
   utterances from the same five heldout volunteers, not a new independent
   speaker population. Repeat produced bit-identical learned safetensors SHA.

### Heldout MAE in seconds (lower is better)

| Split | Pretrained baseline | Trained 257 param head | Trained one-bias head |
|---|---:|---:|---:|
| Train, 56 | 0.5521 | 0.3713 | 0.3750 |
| Validation, 20 | 0.8189 | 0.5805 | 0.5770 |
| Original heldout test, 20 | 0.4711 | 0.5618 | 0.5351 |
| Fresh utterances, same heldout groups, 20 | 0.7723 | 0.6991 | 0.6910 |

The 257-parameter head improved validation MAE 29.1% and fresh heldout MAE
9.5%, but worsened original heldout MAE 19.3%. The one-bias head improved
validation MAE 29.5% and fresh heldout MAE 10.5%, but worsened original
heldout MAE 13.6%. RMSE and bias metrics are in the two proof JSONs. The
existing checkpoint remains unchanged: neither candidate passes the
requirement for improvement on both heldout utterance groups.

For three original U89 matched emotion auditions (happy/sad/surprise),
recognition proxy codepoint edits were 20/123 baseline, 16/123 for the
257-parameter head and 21/123 for the one-bias head. This is a tiny
recognition/non-regression check, not a pronunciation or subjective quality
rating. No phoneme-level alignment improvement, naturalness, true emotion
or ElevenLabs-level speech is inferred. Both training weights remain strictly
research-only and are not an automatic provider fallback or replacement.
The assess_timing.py script records the failed promotion gate.

## Reproduction, private checkpoint

Run the code only on a separate trusted local environment with the U89
PyTorch CPU provider dependencies and exact official Rasa model bundle.
The research scripts expect this working layout (copy the scripts there):
slr65-u90/ next to rasa-u89/, with Rasa's prepared-verified/,
tamil/config.json, and exact asr/ model folder from U89. In slr65-u90/
place official line_index_female.tsv, LICENSE, the two pinned HF
parquet files and pinned hf-mirror.json public metadata. Set a private
writable HOME and offline flags before running:

1. python qa_corpus.py, verify the 96 selected private WAVs and split
   manifest, then python qa_asr.py.
2. python train_timing.py once, python qa_new_holdout.py,
   python robust_timing.py once, and python bias_audition.py. Run the
   U89 asr_rasa.py on each candidate's original-phrase audition folder.
3. Copy only aggregate review-safe proofs into this benchmark folder and
   run python assess_timing.py. Never publish private QA manifests or
   audio/transcripts from the volunteer corpus.

Experimental Safetensors heads have only two projection tensors (257
values); the bias variant changed just one value. Both weights are saved
separately to the project owner's private evaluation archive with source
attribution and the CC BY-SA 4.0 license conservatively retained for the
derived research artifacts. They are not accepted deployment weights. The
normal rasa-tamil provider rejects any modified model hash, so a research
head cannot silently enter production.

Next research should use credible per-token alignment supervision,
larger speaker-disjoint cohorts and separate untouched test speakers rather
than continue tuning on the same five test volunteers. Human listening
review and expressive consented corpus are still needed for emotion and
pronunciation training/approval.

### Alignment feasibility follow-up (U91 preflight)

A frozen pretrained FastPitch alignment network was exercised on eight
training-split neutral volunteer clips, with the same tokenizer and actual
recorded mel features (48 kHz→22.05 kHz analysis resample, original audio
configuration). The original NumPy monotonic-path fallback required the
local compatibility substitution np.bool→np.bool_ in the copied source.
All eight monotonic paths covered every grapheme and summed exactly to the
observed mel frame lengths. Mean soft probability along the selected path
ranged 0.204–0.379; maximum single-grapheme assigned length ranged 17–65
mel frames. This is a feasibility signal only, not verified per-token timing
ground truth. Some attention is weak or long, so confidence and extreme
duration filtering are required ahead of any pseudo-label training. No extra
weights were trained in this preflight. See alignment-probe.json and
alignment_probe.py. Only training-split rows were inspected.

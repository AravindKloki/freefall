# ruff: noqa: E402 -- install offline network audit hook before model imports
"""Research-only U91 per-grapheme duration pseudo-supervision.

Split and confidence criteria fixed before training. Leaves all other model
weights frozen. No human-alignment ground truth or production replacement.
"""

import argparse
import hashlib
import json
import math
import os
import random
import statistics
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from freefall.rasa_speech import _copy_verified, _extract_code, _deny_network
from freefall.rasa_runtime import load_runtime, infer, write_wav

p = argparse.ArgumentParser()
p.add_argument("--bundle", required=True, type=Path)
p.add_argument("--qa", required=True, type=Path)
p.add_argument("--output", required=True, type=Path)
a = p.parse_args()
bundle = a.bundle.resolve(strict=True)
qa = a.qa.resolve(strict=True)
out = a.output.resolve()
out.mkdir(exist_ok=False)
manifest = json.loads((qa / "qa-private.json").read_text())
rows = manifest["rows"]
assert manifest["all_selected_exact_official_tsv"] and manifest["third_shard_untouched_by_previous_pilots"]
assert len({r["text"] for r in rows}) == len(rows)
sp = {k: {r["speaker_id"] for r in rows if r["split"] == k} for k in ("train", "validation", "test")}
assert not (sp["train"] & sp["validation"] or sp["train"] & sp["test"] or sp["validation"] & sp["test"])
for r in rows:
    assert (r["shard"] == 2) == (r["split"] == "test")
    assert hashlib.sha256((qa / "clips" / (r["id"] + ".wav")).read_bytes()).hexdigest() == r["audio_sha256"]

sys.addaudithook(_deny_network)
import torch
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from safetensors.torch import save_file

seed = 20261231
random.seed(seed)
torch.manual_seed(seed)
# Preregistered from eight training-only feasibility rows; not calibrated
# confidence, just a conservative proxy. Punctuation/space can be longer.
threshold = 0.25
ordinary_max = 50
pause_max = 75
with TemporaryDirectory(prefix="u91-align-") as tmp:
    scratch = Path(tmp)
    previous = Path.cwd()
    os.chdir(scratch)
    try:
        t = time.monotonic()
        snap = _copy_verified(bundle, scratch / "bundle")
        code = _extract_code(snap / "source-v2.tar.gz", scratch / "source")
        helper = code / "TTS/tts/utils/helpers.py"
        source = helper.read_text()
        assert source.count("astype(np.bool)") >= 1
        helper.write_text(source.replace("astype(np.bool)", "astype(np.bool_)"))
        model, generator = load_runtime(snap, code, scratch)
        for v in model.parameters():
            v.requires_grad_(False)
        proj = model.duration_predictor.proj
        base_w = proj.weight.detach().clone()
        base_b = proj.bias.detach().clone()
        assert base_w.numel() + base_b.numel() == 257
        capture = []
        hook = proj.register_forward_pre_hook(lambda _m, inp: capture.append(inp[0].detach().clone()))
        aligned = []
        full = []
        qa_stats = []
        dropped = []
        with torch.no_grad():
            for i, r in enumerate(rows):
                text = r["text"]
                tokens = model.tokenizer.text_to_ids(text, language="ta")
                if not 1 <= len(tokens) <= 160 or model.tokenizer.decode(tokens) != " ".join(text.split()):
                    dropped.append(dict(split=r["split"], reason="tokenizer_changed"))
                    continue
                x = torch.LongTensor(tokens)[None]
                mask = torch.ones(1, 1, len(tokens))
                en, mask, _, _ = model._forward_encoder(
                    x, mask, torch.LongTensor([0]), torch.LongTensor([0]), torch.LongTensor([3])
                )
                capture.clear()
                old = model.duration_predictor(en, mask)
                assert (
                    len(capture) == 1 and capture[0].shape == (1, 256, len(tokens)) and old.shape == (1, 1, len(tokens))
                )
                pcm, sr = sf.read(qa / "clips" / (r["id"] + ".wav"), dtype="float32")
                assert sr == 48000 and pcm.ndim == 1
                pcm = pcm[r["trim_start"] : r["trim_end"]]
                mel = model.ap.melspectrogram(resample_poly(pcm, 147, 320).astype(np.float32))
                assert mel.shape[0] == 80 and np.isfinite(mel).all()
                y = torch.tensor(mel.T[None, :, :])
                ymask = torch.ones(1, 1, y.shape[1])
                d, soft, _, hard = model._forward_aligner(en.transpose(-1, 1), y, mask, ymask)
                assert d.shape == (1, len(tokens)) and torch.isfinite(soft).all()
                confidence = float((soft * hard).sum() / y.shape[1])
                graphemes = [model.tokenizer.decode([v]) for v in tokens]
                limits = torch.tensor([pause_max if c in " .,!?" else ordinary_max for c in graphemes])[None]
                valid = bool(
                    (d >= 1).all()
                    and int(d.sum()) == y.shape[1]
                    and int((d > limits).sum()) == 0
                    and confidence >= threshold
                )
                sample = dict(
                    split=r["split"],
                    speaker_id=r["speaker_id"],
                    feat=capture[0][0],
                    old=old[0],
                    token_target=d.float()[0],
                    total_target=float(y.shape[1]),
                    valid=valid,
                )
                full.append(sample)
                qa_stats.append(
                    dict(
                        split=r["split"],
                        token_count=len(tokens),
                        mel_frames=y.shape[1],
                        confidence=round(confidence, 6),
                        max_frames=int(d.max()),
                        all_positive=bool((d >= 1).all()),
                        valid=valid,
                    )
                )
                if valid:
                    aligned.append(sample)
                if i % 30 == 0:
                    print("alignment feature", i + 1, "of", len(rows), flush=True)
        hook.remove()
        groups = {k: [x for x in full if x["split"] == k] for k in sp}
        good = {k: [x for x in aligned if x["split"] == k] for k in sp}

        def cohort(v):
            return dict(count=len(v), speaker_count=len({x["speaker_id"] for x in v}))

        quality = dict(
            schema="u91-alignment-filter.v1",
            total={k: cohort(v) for k, v in groups.items()},
            accepted={k: cohort(v) for k, v in good.items()},
            threshold=threshold,
            ordinary_max=ordinary_max,
            pause_max=pause_max,
            paused_symbols="space .,!?",
            tokenizer_drops=dropped,
            confidence_range=[min(x["confidence"] for x in qa_stats), max(x["confidence"] for x in qa_stats)],
            rows=qa_stats,
            supervision="Frozen aligner pseudo-labels, not human alignments",
        )
        (out / "alignment-quality.json").write_text(json.dumps(quality, indent=2))
        print({k: quality[k] for k in ("total", "accepted", "confidence_range")}, flush=True)
        if (
            len(good["train"]) < 40
            or cohort(good["train"])["speaker_count"] < 10
            or len(good["validation"]) < 12
            or cohort(good["validation"])["speaker_count"] < 3
            or len(good["test"]) < 12
            or cohort(good["test"])["speaker_count"] < 3
        ):
            (out / "decision.json").write_text(
                json.dumps(
                    dict(
                        training_performed=False,
                        reason="Insufficient confidence-filtered speaker-disjoint pseudo-labels",
                        production=False,
                    ),
                    indent=2,
                )
            )
            sys.exit(0)
        head = torch.nn.Conv1d(256, 1, 1)
        with torch.no_grad():
            head.weight.copy_(base_w)
            head.bias.copy_(base_b)
        opt = torch.optim.AdamW(head.parameters(), lr=1e-4, weight_decay=0.0)

        def batch(items):
            n = max(x["feat"].shape[1] for x in items)
            f = torch.zeros(len(items), 256, n)
            old = torch.zeros(len(items), 1, n)
            m = torch.zeros(len(items), 1, n)
            target = torch.zeros(len(items), 1, n)
            for j, x in enumerate(items):
                q = x["feat"].shape[1]
                f[j, :, :q] = x["feat"]
                old[j, :, :q] = x["old"]
                m[j, :, :q] = 1
                target[j, 0, :q] = x["token_target"]
            return f, old, m, target, torch.tensor([x["total_target"] for x in items])

        def duration(log, mask, rounded):
            x = torch.clamp(torch.exp(log) - 1, min=1) * mask
            return torch.round(x) if rounded else x

        def measure(items, model_head=None):
            total = []
            token_errors = []
            with torch.no_grad():
                for off in range(0, len(items), 8):
                    group = items[off : off + 8]
                    f, old, m, y, total_y = batch(group)
                    pred = duration(old if model_head is None else model_head(f), m, True)
                    total.extend(((pred.sum(axis=(1, 2)) - total_y) * 256 / 22050).tolist())
                    for j, row in enumerate(group):
                        if row["valid"]:
                            n = int(m[j].sum())
                            err = (pred[j, 0, :n] - y[j, 0, :n]).abs()
                            token_errors.extend(err.tolist())
            return dict(
                count=len(total),
                mae_seconds=statistics.mean(abs(x) for x in total),
                rmse_seconds=math.sqrt(statistics.mean(x * x for x in total)),
                bias_seconds=statistics.mean(total),
                pseudo_token_mae_frames=statistics.mean(token_errors) if token_errors else None,
                pseudo_token_count=len(token_errors),
            )

        train0 = measure(groups["train"])
        val0 = measure(groups["validation"])
        best_score = 2.0
        best_epoch = 0
        best_state = {k: v.detach().clone() for k, v in head.state_dict().items()}
        history = []
        for epoch in range(1, 31):
            order = list(good["train"])
            random.Random(seed + epoch).shuffle(order)
            losses = []
            for off in range(0, len(order), 8):
                f, old, m, y, total_y = batch(order[off : off + 8])
                pred = head(f)
                pred_total = duration(pred, m, False).sum((1, 2))
                token_loss = (
                    torch.nn.functional.smooth_l1_loss(pred, torch.log1p(y), beta=0.35, reduction="none") * m
                ).sum() / m.sum()
                total_loss = ((torch.log1p(pred_total) - torch.log1p(total_y)) ** 2).mean()
                drift = ((pred - old).square() * m).sum() / m.sum()
                loss = token_loss + 0.35 * total_loss + 0.25 * drift
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0)
                opt.step()
                losses.append(float(loss.detach()))
            val = measure(groups["validation"], head)
            score = (
                val["mae_seconds"] / val0["mae_seconds"]
                + val["pseudo_token_mae_frames"] / val0["pseudo_token_mae_frames"]
            )
            history.append(dict(epoch=epoch, loss=statistics.mean(losses), validation=val, composite=score))
            if score < best_score:
                best_score = score
                best_epoch = epoch
                best_state = {k: v.detach().clone() for k, v in head.state_dict().items()}
            if epoch % 5 == 0:
                print("epoch", epoch, "score", score, "best", best_epoch, flush=True)
        # No heldout model-selection metrics evaluated until parameters fixed.
        head.load_state_dict(best_state)
        before = {"train": train0, "validation": val0, "test": measure(groups["test"])}
        after = {k: measure(v, head) for k, v in groups.items()}
        delta = float(torch.linalg.vector_norm(best_state["weight"] - base_w))
        bias_delta = float(best_state["bias"][0] - base_b[0])
        candidate = {
            "duration_predictor.proj.weight": best_state["weight"],
            "duration_predictor.proj.bias": best_state["bias"],
        }
        save_file(candidate, str(out / "candidate-alignment-head.safetensors"))
        with torch.no_grad():
            proj.weight.copy_(best_state["weight"])
            proj.bias.copy_(best_state["bias"])
        model.tokenizer.not_found_characters.clear()
        audit = []
        phrases = {
            "emotion-phrase": "நாம் இன்று ஒரு நல்ல செய்தியைக் கேள்விப்பட்டோம்.",
            "ta-retroflex": "பள்ளியில் பல பழங்கள் உள்ளன. வாழைப்பழம் மிகவும் இனிப்பு.",
        }
        for case, txt in phrases.items():
            for emotion, idx in (("happy", 3), ("sad", 4), ("surprise", 5)):
                pcm, meta = infer(model, generator, txt, idx)
                path = out / f"{case}-{emotion}.wav"
                write_wav(path, pcm)
                audit.append(
                    dict(
                        case=case,
                        text=txt,
                        emotion=emotion,
                        duration_s=len(pcm) / 22050,
                        wav_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                        **meta,
                    )
                )
        (out / "results.json").write_text(json.dumps(dict(rows=audit), indent=2, ensure_ascii=False))
        report = dict(
            schema="u91-aligned-duration-research.v1",
            actual_head_training=True,
            selected_epoch=best_epoch,
            selected_weights_changed=bool(delta or bias_delta),
            trainable_parameters=257,
            epochs=30,
            seed=seed,
            all_other_weights_frozen=True,
            holdout_third_shard_previously_unobserved=True,
            pseudo_targets_not_human=True,
            total_metrics_all_tokenizer_valid=True,
            validation_selection_only=True,
            weight_change_l2=delta,
            bias_change=bias_delta,
            before=before,
            after=after,
            history=history,
            candidate_sha256=hashlib.sha256((out / "candidate-alignment-head.safetensors").read_bytes()).hexdigest(),
            elapsed_seconds=round(time.monotonic() - t, 3),
            production_replacement=False,
        )
        (out / "research-proof.json").write_text(json.dumps(report, indent=2))
        print(
            json.dumps(
                {k: report[k] for k in ("selected_epoch", "weight_change_l2", "before", "after", "elapsed_seconds")},
                indent=2,
            ),
            flush=True,
        )
    finally:
        os.chdir(previous)

# ruff: noqa: E402 -- install the offline audit hook before third-party imports
"""Research-only weak-supervision fine-tuning of the frozen Rasa duration head.
Uses consented, publisher-QC'd CC BY-SA neutral recordings, not human-rated
emotion data or voice cloning. Only the 257-parameter duration projection is
trainable; never replaces the pinned production preview.
"""

import json
import hashlib
import random
import time
import statistics
import os
import sys
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from freefall.rasa_speech import _copy_verified, _extract_code, _deny_network
from freefall.rasa_runtime import load_runtime, infer, write_wav

root = Path(__file__).resolve().parent
bundle = (root.parent / "rasa-u89/prepared-verified").resolve(strict=True)
out = root / "timing-pilot"
out.mkdir(exist_ok=False)
sys.addaudithook(_deny_network)
import torch
from safetensors.torch import save_file

manifest = json.loads((root / "qa-private.json").read_text())
rows = manifest["rows"]
assert (
    manifest["publisher_signed_release_and_native_qc"] and manifest["all_selected_transcripts_matched_original_index"]
)
assert len({x["text"] for x in rows}) == len(rows)
speakers = {k: {r["speaker_id"] for r in rows if r["split"] == k} for k in ["train", "validation", "test"]}
assert not (
    speakers["train"] & speakers["validation"]
    or speakers["train"] & speakers["test"]
    or speakers["validation"] & speakers["test"]
)
for r in rows:
    f = root / "selected" / (r["id"] + ".wav")
    assert hashlib.sha256(f.read_bytes()).hexdigest() == r["audio_sha256"]
seed = 20261230
random.seed(seed)
torch.manual_seed(seed)
with TemporaryDirectory(prefix="u90-timing-") as tmp:
    scratch = Path(tmp)
    prev = Path.cwd()
    os.chdir(scratch)
    try:
        t = time.monotonic()
        snapshot = _copy_verified(bundle, scratch / "bundle")
        model, generator = load_runtime(
            snapshot, _extract_code(snapshot / "source-v2.tar.gz", scratch / "source"), scratch
        )
        for p in model.parameters():
            p.requires_grad_(False)
        proj = model.duration_predictor.proj
        baseline_weight = proj.weight.detach().clone()
        baseline_bias = proj.bias.detach().clone()
        assert baseline_weight.numel() + baseline_bias.numel() == 257
        capture = []
        hook = proj.register_forward_pre_hook(lambda m, inp: capture.append(inp[0].detach().clone()))
        samples = []
        discarded = []
        with torch.no_grad():
            for i, r in enumerate(rows):
                text = r["text"]
                ids = model.tokenizer.text_to_ids(text, language="ta")
                if not 1 <= len(ids) <= 160 or model.tokenizer.decode(ids) != " ".join(text.split()):
                    discarded.append(dict(split=r["split"], why="tokenizer_changed"))
                    continue
                x = torch.LongTensor(ids)[None]
                mask = torch.ones(1, 1, len(ids))
                en, mask, _, _ = model._forward_encoder(
                    x, mask, torch.LongTensor([0]), torch.LongTensor([0]), torch.LongTensor([3])
                )
                capture.clear()
                old = model.duration_predictor(en, mask)
                assert len(capture) == 1 and capture[0].shape == (1, 256, len(ids)) and old.shape == (1, 1, len(ids))
                samples.append(
                    dict(
                        split=r["split"], feat=capture[0][0], old=old[0], target=float(r["target_frames"]), row_index=i
                    )
                )
        hook.remove()
        print("feature preparation", len(samples), "seconds", time.monotonic() - t, "discarded", discarded, flush=True)
        groups = {k: [x for x in samples if x["split"] == k] for k in speakers}
        assert all(len(x) >= 12 for x in groups.values())
        head = torch.nn.Conv1d(256, 1, 1)
        with torch.no_grad():
            head.weight.copy_(baseline_weight)
            head.bias.copy_(baseline_bias)
        opt = torch.optim.AdamW(head.parameters(), lr=2e-4, weight_decay=0.0)

        def batch(items):
            n = max(x["feat"].shape[1] for x in items)
            feat = torch.zeros(len(items), 256, n)
            old = torch.zeros(len(items), 1, n)
            mask = torch.zeros(len(items), 1, n)
            for i, x in enumerate(items):
                m = x["feat"].shape[1]
                feat[i, :, :m] = x["feat"]
                old[i, :, :m] = x["old"]
                mask[i, :, :m] = 1
            return feat, old, mask, torch.tensor([x["target"] for x in items])

        def totals(log, mask, rounding):
            d = torch.clamp(torch.exp(log) - 1, min=1)
            if rounding:
                d = torch.round(d)
            return (d * mask).sum(dim=(1, 2))

        def estimate(items, head=None):
            metrics = []
            with torch.no_grad():
                for offset in range(0, len(items), 8):
                    feat, old, mask, target = batch(items[offset : offset + 8])
                    pred = totals(old if head is None else head(feat), mask, True)
                    err = (pred - target) * 256 / 22050
                    metrics.extend(zip(pred.tolist(), target.tolist(), err.tolist()))
            e = [x[2] for x in metrics]
            mae = statistics.mean(abs(x) for x in e)
            return dict(
                count=len(e),
                mae_seconds=mae,
                rmse_seconds=math.sqrt(statistics.mean(x * x for x in e)),
                bias_seconds=statistics.mean(e),
                mean_relative_error=statistics.mean(abs(p - t) / t for p, t, _ in metrics),
            )

        before = {k: estimate(v) for k, v in groups.items()}
        print("baseline val", before["validation"], flush=True)
        history = []
        best = None
        best_mae = float("inf")
        # No test metric accessed during model selection; only training+validation.
        for epoch in range(1, 31):
            order = list(groups["train"])
            random.Random(seed + epoch).shuffle(order)
            losses = []
            for i in range(0, len(order), 8):
                feat, old, mask, target = batch(order[i : i + 8])
                pred = head(feat)
                d = totals(pred, mask, False)
                loss = ((torch.log1p(d) - torch.log1p(target)) ** 2).mean() + 0.2 * (
                    ((pred - old) ** 2) * mask
                ).sum() / mask.sum()
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0)
                opt.step()
                losses.append(float(loss.detach()))
            val = estimate(groups["validation"], head)
            item = dict(epoch=epoch, train_loss=statistics.mean(losses), validation_mae_seconds=val["mae_seconds"])
            history.append(item)
            if val["mae_seconds"] < best_mae:
                best_mae = val["mae_seconds"]
                best = {k: v.detach().clone() for k, v in head.state_dict().items()}
                best_epoch = epoch
            if epoch % 5 == 0:
                print(item, flush=True)
        assert best is not None
        head.load_state_dict(best)
        after = {k: estimate(v, head) for k, v in groups.items()}
        candidate = {"duration_predictor.proj.weight": best["weight"], "duration_predictor.proj.bias": best["bias"]}
        delta = float(torch.linalg.vector_norm(best["weight"] - baseline_weight))
        bias_delta = float(best["bias"][0] - baseline_bias[0])
        assert delta > 0 or bias_delta != 0
        save_file(candidate, str(out / "experimental_duration_head.safetensors"))
        with torch.no_grad():
            proj.weight.copy_(best["weight"])
            proj.bias.copy_(best["bias"])
        audition = []
        original_text = "நாம் இன்று ஒரு நல்ல செய்தியைக் கேள்விப்பட்டோம்."
        for emotion, index in [("happy", 3), ("sad", 4), ("surprise", 5)]:
            samples_pcm, info = infer(model, generator, original_text, index)
            p = out / f"candidate-{emotion}.wav"
            write_wav(p, samples_pcm)
            audition.append(
                dict(
                    emotion=emotion,
                    **info,
                    duration_s=len(samples_pcm) / 22050,
                    wav_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                )
            )
        # Public result will contain aggregate metrics only, never volunteer audio/text/IDs.
        report = dict(
            schema="freefall.u90.duration-head-research.v1",
            source=manifest["source"],
            license=manifest["publisher_license"],
            paper=manifest["paper"],
            source_mirror_revision=manifest["mirror_revision"],
            parquet_sha256=manifest["parquet_sha256"],
            publisher_signed_release_and_native_qc=True,
            new_human_listening_review=False,
            all_selected_transcripts_matched_original_index=True,
            split_speaker_counts={k: len({rows[x["row_index"]]["speaker_id"] for x in v}) for k, v in groups.items()},
            split_counts={k: len(v) for k, v in groups.items()},
            rejection_reasons=manifest["rejection_reasons"],
            no_transcript_or_speaker_split_overlap=True,
            base_model_sha256="ead8c1696795295eec9e6d2384d308abb6555f5ebfe0ae1d66cfb2429bc2fef5",
            trainable_parameters=257,
            frozen_voice_and_emotion_embeddings=True,
            conditioning="happy ID 3, neutral volunteer timing targets only; not a matched emotion corpus",
            target="recorded speech duration after fixed energy edge trim; no phoneme-level alignment supervision",
            epochs=30,
            best_validation_epoch=best_epoch,
            seed=seed,
            history=history,
            before=before,
            after=after,
            projection_weight_change_l2=delta,
            projection_bias_change=bias_delta,
            adapter_sha256=hashlib.sha256((out / "experimental_duration_head.safetensors").read_bytes()).hexdigest(),
            candidate_audition=audition,
            production_replacement=False,
            full_acoustic_or_emotion_finetune=False,
            actual_timing_head_weights_trained=True,
            elapsed_seconds=round(time.monotonic() - t, 3),
        )
        (out / "research-proof.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print(
            json.dumps(
                {
                    k: report[k]
                    for k in [
                        "split_counts",
                        "split_speaker_counts",
                        "before",
                        "after",
                        "best_validation_epoch",
                        "projection_weight_change_l2",
                        "projection_bias_change",
                        "elapsed_seconds",
                    ]
                },
                indent=2,
            ),
            flush=True,
        )
    finally:
        os.chdir(prev)

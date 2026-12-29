# ruff: noqa: E402 -- install the offline audit hook before third-party imports
"""Second preregistered research experiment: one bias value, robust duration loss.
Select on original validation speakers only; evaluate frozen candidates on
new second-shard utterances from heldout speakers. No production replacement.
"""

import json
import hashlib
import statistics
import os
import sys
import time
import math
import random
from pathlib import Path
from tempfile import TemporaryDirectory
from freefall.rasa_speech import _copy_verified, _extract_code, _deny_network
from freefall.rasa_runtime import load_runtime

root = Path(__file__).resolve().parent
out = root / "robust-pilot"
out.mkdir(exist_ok=False)
base = json.loads((root / "qa-private.json").read_text())
new = json.loads((root / "new-heldout-private.json").read_text())
rows = base["rows"] + new["rows"]
assert len({r["text"] for r in rows}) == len(rows)
assert {r["speaker_id"] for r in new["rows"]} == set(base["speaker_split"]["test"])
for r in rows:
    p = root / ("new-heldout" if r["split"] == "new_test" else "selected") / (r["id"] + ".wav")
    assert hashlib.sha256(p.read_bytes()).hexdigest() == r["audio_sha256"]
sys.addaudithook(_deny_network)
import torch
from safetensors.torch import load_file, save_file

seed = 20261231
random.seed(seed)
torch.manual_seed(seed)
bundle = root.parent / "rasa-u89/prepared-verified"
with TemporaryDirectory(prefix="u90-bias-") as tmp:
    scratch = Path(tmp)
    previous_dir = Path.cwd()
    os.chdir(scratch)
    try:
        t = time.monotonic()
        snapshot = _copy_verified(bundle, scratch / "bundle")
        code = _extract_code(snapshot / "source-v2.tar.gz", scratch / "source")
        model, _ = load_runtime(snapshot, code, scratch)
        for p in model.parameters():
            p.requires_grad_(False)
        old_w = model.duration_predictor.proj.weight.detach().clone()
        old_b = model.duration_predictor.proj.bias.detach().clone()
        previous_head = load_file(str(root / "timing-pilot/experimental_duration_head.safetensors"))
        head = torch.nn.Conv1d(256, 1, 1)
        with torch.no_grad():
            head.weight.copy_(previous_head["duration_predictor.proj.weight"])
            head.bias.copy_(previous_head["duration_predictor.proj.bias"])
        capture = []
        hook = model.duration_predictor.proj.register_forward_pre_hook(
            lambda m, i: capture.append(i[0].detach().clone())
        )
        groups = {k: [] for k in ["train", "validation", "test", "new_test"]}
        with torch.no_grad():
            for r in rows:
                ids = model.tokenizer.text_to_ids(r["text"], language="ta")
                if model.tokenizer.decode(ids) != " ".join(r["text"].split()):
                    continue
                x = torch.LongTensor(ids)[None]
                mask = torch.ones(1, 1, len(ids))
                en, mask, _, _ = model._forward_encoder(
                    x, mask, torch.LongTensor([0]), torch.LongTensor([0]), torch.LongTensor([3])
                )
                capture.clear()
                old = model.duration_predictor(en, mask)
                prev_log = head(capture[0])
                groups[r["split"]].append(
                    dict(log=old.flatten(), previous_log=prev_log.flatten(), target=float(r["target_frames"]))
                )
        hook.remove()
        assert all(len(v) >= 12 for v in groups.values())

        def batch(items, key="log"):
            n = max(len(x[key]) for x in items)
            v = torch.zeros(len(items), n)
            mask = torch.zeros_like(v)
            for i, x in enumerate(items):
                v[i, : len(x[key])] = x[key]
                mask[i, : len(x[key])] = 1
            return v, mask, torch.tensor([x["target"] for x in items])

        def total(log, mask, rounded):
            v = torch.clamp(torch.exp(log) - 1, min=1)
            if rounded:
                v = torch.round(v)
            return (v * mask).sum(1)

        def evaluate(items, bias=0.0, key="log"):
            all_rows = []
            with torch.no_grad():
                for start in range(0, len(items), 8):
                    x, m, y = batch(items[start : start + 8], key)
                    pred = total(x + bias, m, True)
                    all_rows.extend(zip(pred.tolist(), y.tolist()))
            errors = [(p - y) * 256 / 22050 for p, y in all_rows]
            return dict(
                count=len(errors),
                mae_seconds=statistics.mean(abs(e) for e in errors),
                rmse_seconds=math.sqrt(statistics.mean(e * e for e in errors)),
                bias_seconds=statistics.mean(errors),
                mean_relative_error=statistics.mean(abs(p - y) / y for p, y in all_rows),
            )

        bias = torch.nn.Parameter(torch.zeros(()))
        opt = torch.optim.Adam([bias], lr=0.002)
        # Predefine robust smooth-L1 objective in seconds, beta=0.5, plus penalty.
        # Select based on original validation MAE, including unchanged baseline.
        best_bias = 0.0
        best_epoch = 0
        best_val = evaluate(groups["validation"])["mae_seconds"]
        history = []
        for epoch in range(1, 41):
            order = list(groups["train"])
            random.Random(seed + epoch).shuffle(order)
            losses = []
            for n in range(0, len(order), 8):
                x, m, y = batch(order[n : n + 8])
                pred = total(x + bias, m, False)
                loss = (
                    torch.nn.functional.smooth_l1_loss(pred * 256 / 22050, y * 256 / 22050, beta=0.5)
                    + 0.5 * bias.square()
                )
                opt.zero_grad()
                loss.backward()
                opt.step()
                with torch.no_grad():
                    bias.clamp_(-0.20, 0.20)
                losses.append(float(loss.detach()))
            b = float(bias.detach())
            val = evaluate(groups["validation"], b)["mae_seconds"]
            history.append(dict(epoch=epoch, bias=b, validation_mae_seconds=val, training_loss=statistics.mean(losses)))
            if val < best_val:
                best_val = val
                best_bias = b
                best_epoch = epoch
        # Only now access predictions/metrics for new holdout; no selection on it.
        before = {k: evaluate(v) for k, v in groups.items()}
        previous = {k: evaluate(v, key="previous_log") for k, v in groups.items()}
        after = {k: evaluate(v, best_bias) for k, v in groups.items()}
        print("before", before, "previous", previous, "bias", after, flush=True)
        adapter = out / "experimental_bias_head.safetensors"
        save_file(
            {"duration_predictor.proj.weight": old_w, "duration_predictor.proj.bias": old_b + best_bias}, str(adapter)
        )
        report = dict(
            schema="freefall.u90.robust-timing-proof.v1",
            previous_257_head_sha256=hashlib.sha256(
                (root / "timing-pilot/experimental_duration_head.safetensors").read_bytes()
            ).hexdigest(),
            actual_trainable_parameters=1,
            base_model_all_other_weights_frozen=True,
            seed=seed,
            epochs=40,
            best_validation_epoch=best_epoch,
            learned_log_duration_bias=best_bias,
            training_loss="smooth L1 duration seconds beta0.5 and 0.5*bias^2",
            new_holdout_parquet_sha256=new["parquet_sha256"],
            new_test_same_five_heldout_speakers_as_initial_test=True,
            new_test_all_unseen_transcripts=True,
            model_selection_used_original_validation_only=True,
            initial_heldout_result_already_observed_before_second_experiment=True,
            before=before,
            previous_257_head=previous,
            after_bias_head=after,
            history=history,
            adapter_sha256=hashlib.sha256(adapter.read_bytes()).hexdigest(),
            production_replacement=False,
            elapsed_seconds=round(time.monotonic() - t, 3),
        )
        (out / "research-proof.json").write_text(json.dumps(report, indent=2) + "\n")
        print(
            json.dumps(
                {
                    k: report[k]
                    for k in [
                        "best_validation_epoch",
                        "learned_log_duration_bias",
                        "before",
                        "previous_257_head",
                        "after_bias_head",
                        "elapsed_seconds",
                    ]
                },
                indent=2,
            )
        )
    finally:
        os.chdir(previous_dir)

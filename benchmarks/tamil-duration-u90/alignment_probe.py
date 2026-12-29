# ruff: noqa: E402 -- install network audit hook before neural imports
"""Research-only feasibility of per-grapheme pseudo-duration targets."""

from pathlib import Path
import json
import os
import sys
import hashlib
from tempfile import TemporaryDirectory
from freefall.rasa_speech import _copy_verified, _extract_code, _deny_network
from freefall.rasa_runtime import load_runtime

root = Path(__file__).resolve().parent
rows = [x for x in json.loads((root / "qa-private.json").read_text())["rows"] if x["split"] == "train"][:8]
sys.addaudithook(_deny_network)
import torch
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

bundle = root.parent / "rasa-u89/prepared-verified"
with TemporaryDirectory(prefix="u91-alignment-probe-") as tmp:
    scratch = Path(tmp)
    old = Path.cwd()
    os.chdir(scratch)
    try:
        snap = _copy_verified(bundle, scratch / "bundle")
        code = _extract_code(snap / "source-v2.tar.gz", scratch / "source")
        helper = code / "TTS/tts/utils/helpers.py"
        s = helper.read_text()
        assert s.count("astype(np.bool)") >= 1
        helper.write_text(s.replace("astype(np.bool)", "astype(np.bool_)"))
        model, _ = load_runtime(snap, code, scratch)
        result = []
        with torch.inference_mode():
            for r in rows:
                path = root / "selected" / (r["id"] + ".wav")
                assert hashlib.sha256(path.read_bytes()).hexdigest() == r["audio_sha256"]
                audio, rate = sf.read(path, dtype="float32")
                assert rate == 48000
                audio = audio[r["edge_trim_start_samples"] : r["edge_trim_end_samples"]]
                mel = model.ap.melspectrogram(resample_poly(audio, 147, 320).astype(np.float32))
                assert mel.shape[0] == 80 and np.isfinite(mel).all()
                y = torch.tensor(mel.T[None, :, :])
                ids = model.tokenizer.text_to_ids(r["text"], language="ta")
                assert model.tokenizer.decode(ids) == " ".join(r["text"].split())
                x = torch.LongTensor(ids)[None]
                mask = torch.ones(1, 1, len(ids))
                ymask = torch.ones(1, 1, y.shape[1])
                en, mask, _, emb = model._forward_encoder(
                    x, mask, torch.LongTensor([0]), torch.LongTensor([0]), torch.LongTensor([3])
                )
                d, soft, logprob, hard = model._forward_aligner(en.transpose(-1, 1), y, mask, ymask)
                assert d.shape == (1, len(ids)) and int(d.sum()) == y.shape[1] and torch.isfinite(soft).all()
                result.append(
                    dict(
                        token_count=len(ids),
                        mel_frames=int(y.shape[1]),
                        min_token_frames=int(d.min()),
                        max_token_frames=int(d.max()),
                        mean_assigned_attention=float((soft * hard).sum() / y.shape[1]),
                        all_tokens_aligned=bool((d >= 1).all()),
                    )
                )
                print(result[-1], flush=True)
        (root / "alignment-probe.json").write_text(
            json.dumps(
                dict(
                    count=len(result),
                    rows=result,
                    note="Frozen pretrained aligner pseudo labels only; not phoneme ground truth, not human forced alignment, training subset only",
                ),
                indent=2,
            )
        )
    finally:
        os.chdir(old)

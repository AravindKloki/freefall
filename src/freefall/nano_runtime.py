"""Owned-process runtime for verified Nano and official Perth watermark."""

from pathlib import Path

from .narration_speech import SpeechError


def render(bundle: Path, output: Path, text: str):
    import numpy as np
    import soundfile as sf
    import torch
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    from perth import PerthImplicitWatermarker

    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    model = ChatterboxTurboTTS.from_local(bundle, device="cpu", nano=True)
    if (
        model.conds is None
        or PerthImplicitWatermarker is None
        or not isinstance(model.watermarker, PerthImplicitWatermarker)
    ):
        raise SpeechError("Missing official built-in conditioning or watermark")
    if model.sr != 24000:
        raise SpeechError("Unexpected native voice sample rate")
    torch.manual_seed(155)
    with torch.inference_mode():
        audio = model.generate(text).detach().cpu().numpy().squeeze()
        if (
            audio.ndim != 1
            or not np.isfinite(audio).all()
            or not 0.25 <= len(audio) / model.sr <= 30
            or not 1e-4 < float(np.abs(audio).max()) < 32759 / 32768
        ):
            raise SpeechError("Silent, clipped, non-finite or unexpected voice output")
        sf.write(output, audio, model.sr, subtype="PCM_16")
        pcm, rate = sf.read(output, dtype="float32")
        detected = np.asarray(model.watermarker.get_watermark(pcm, sample_rate=rate, round=False))
        if detected.size != 1 or not np.isfinite(detected).all() or float(detected.item()) < 0.5:
            output.unlink()
            raise SpeechError("Official watermark not detected on the generated PCM")

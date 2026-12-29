"""Local unit checks; no network, weights, real person audio, or trainability claim."""
import importlib.util
import io
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

spec = importlib.util.spec_from_file_location("zonos_prep", Path(__file__).with_name("prepare.py"))
prep = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prep)


def make_pcm(amplitude=3000, seconds=3, rate=48000, channels=1):
    x = np.round(amplitude * np.sin(np.arange(rate * seconds) * 2 * np.pi * 300 / rate)).astype("<i2")
    raw = io.BytesIO()
    with wave.open(raw, "wb") as w:
        w.setparams((channels, 2, rate, 0, "NONE", ""))
        w.writeframes(np.repeat(x, channels).tobytes())
    return raw.getvalue()


class PrepareTests(unittest.TestCase):
    def test_speaker_pools_independent_and_stable(self):
        speakers = set(range(25))
        a = prep.assign_speakers(speakers)
        self.assertEqual(a, prep.assign_speakers(set(reversed(range(25)))))
        self.assertEqual(set(a.values()), {"train", "validation", "test"})
        self.assertEqual(sum(v == "test" for v in a.values()), 5)
        self.assertEqual(sum(v == "validation" for v in a.values()), 5)

    def test_small_pool_rejected(self):
        with self.assertRaises(ValueError):
            prep.assign_speakers({1, 2, 3, 4})

    def test_equivalent_text(self):
        self.assertEqual(prep.transcript_key("வணக்கம்! Hello."), prep.transcript_key("வணக்கம் hello"))
        self.assertNotEqual(prep.transcript_key("வணக்கம்"), prep.transcript_key("வாழ்க்கை"))

    def test_audio_quality_prefilter(self):
        self.assertEqual(prep.technical_check(make_pcm())["duration"], 3)
        for kw in ({"amplitude": 0}, {"seconds": 1}, {"channels": 2}, {"amplitude": 32767}, {"rate": 16000}):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                prep.technical_check(make_pcm(**kw))

    def test_pinned_input_and_existing_output(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / "fake.parquet"
            source.write_bytes(b"not the pinned shard")
            existing = root / "existing"
            existing.mkdir()
            with self.assertRaises(FileExistsError):
                prep.collect({"female": source}, existing)
            with self.assertRaises(ValueError):
                prep.collect({"female": source}, root / "never-created")
            self.assertFalse((root / "never-created").exists())


if __name__ == "__main__":
    unittest.main()

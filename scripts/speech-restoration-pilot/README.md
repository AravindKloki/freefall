# FRIDAY experimental speech-restoration pilot (U64)

This is a trained audio-processing model for reducing simulated reverberation on speech. It is NOT text-to-speech, a voice clone, or a professional voice model. It does not generate a speaker identity, words, music, or emotion. Real-room listening, input preservation and genuine Tanglish quality remain unverified.

## License and provenance
- English: Mini LibriSpeech, OpenSLR SLR31, https://www.openslr.org/31/ (CC BY 4.0). Archive dev-clean-2.tar.gz MD5 6d7ab67ac6a1d2c993d050e16d61080d matches official https://openslr.trmal.net/resources/31/md5sum.txt. Original LibriSpeech: Panayotov, Chen, Povey, Khudanpur, ICASSP 2015.
- Tamil: Google volunteer multi-speaker dataset SLR65, https://openslr.org/65/ (CC BY-SA 4.0, copyright 2018–2019 Google Inc.). He et al., LREC 2020, https://aclanthology.org/2020.lrec-1.800/. Source recordings accessed via https://huggingface.co/datasets/ylacombe/google-tamil, first-rows API pinned revision ebc2d745a2a2331b2c1458cce00dd0482eb82bbf. Anonymous speaker grouping used only to separate data; no speaker cloning.
- Code and report are original work. The standalone model artifact is shared under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/), with the above attribution, conservatively honoring the source share-alike license; no change to the parent project's licensing. No source recordings or transcript contents are included.

## Actual training and validation
168 source utterances, 94,144 training frames, 14 epochs, plus 48 held-out source utterances (24 English, 24 Tamil). Synthetic reverberation only, not a real-room benchmark. Train/test speakers separated within supplied dataset groups. Mean SI-SDR improvement +0.366 dB English, +0.346 dB Tamil. All 48 improved in this controlled simulation, but improvement is modest and no listener has approved naturalness. Identity checks on clean source measure mean 25.39/26.44 dB (not perfectly unchanged). Do not enable by default; prioritize dry original TTS takes. A practical engineering target for later testing is at least +1 dB with reliable listening and no audible speech damage. No Tanglish claim.

## Opt-in use
Python 3.12; NumPy 2.3.5, SciPy 1.17.0, scikit-learn 1.8.0 for training, FFmpeg for source decode. Runtime only needs NumPy/SciPy. This bounded pilot accepts mono 16 kHz PCM16 WAV (up to 120 s), output must be a new file. It does not silently downsample production audio. Never use for music. The real production voice system must use a dry expressive TTS provider, language-native review and separate acoustic fine-tuning data.

```
python restore_voice.py --model dereverb_model.npz --receipt report.json --input speech.wav --output speech-restored.wav --confirm-speech-only
```

Training scripts are supplied for reproduction; the two dataset-server metadata JSON files must be retrieved from the stated mirror's male/female first-rows endpoints. Raw speech stays outside Git; use the data manifest and hashes for traceability. 

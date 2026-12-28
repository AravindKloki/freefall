# Native music-score workflow

Create a small original underscore in editable note data, validate it, render
it locally, and pass its WAV to the existing narration mixer. This is an
original procedural instrument engine for offline video production, not a
commercial music generator, song-reconstruction system, DAW replacement or
license validator. Only original compositions or exact user-supplied notes
are accepted. Do not use it to reconstruct protected musical works or fetch
recordings/assets from third parties.

## Use

- The Freefall MCP `freefall_review_music_score` accepts inline `score_json`
  text, validates the same schema and returns the exact UTF-8 SHA-256, timing,
  instrument list and note count. It cannot open files, synthesize audio,
  publish, download or certify rights. Save exactly the reviewed JSON text.
- Windows menu **13** previews the local JSON and duration, asks for `RENDER`,
  binds the approved file hash, and writes a fresh local output directory.
  Or use:
  ```sh
  python -m freefall.music_score docs/music-score-example.json NEW_OUTPUT --confirm RENDER
  ```
- Outputs: `music.wav`, one full-timeline PCM WAV stem per instrument,
  `score.mid` (Standard MIDI File type 1, one independent MIDI channel per
  track), and `review.json` (manifest/output hashes, measured peak/RMS,
  actual sample counts and execution time). No overwrite or automatic upload.
- The original example **Quiet signal** is a 12-second sparse electronic
  underscore, with separate pad, bass, keys and pluck. It is intentionally
  low-level so it may sit under narration. It is not a reference-song cover.

## Contract

Exact top-level fields: `version:1`, `title`, `origin` (original or
exact-user-supplied), `rights_note` (the operator's material declaration),
`bpm` (60–180 integer), `fps` (30/60), `frames` (one to 120 seconds)
and `tracks` (one to four). Each track is
`{"instrument":"soft-keys","gain_db":-6,"notes":[{"tick":0,"duration":240,"pitch":60,"velocity":73}]}`.
The other local instruments are `warm-pad`, `bass`, `pluck`.

Ticks are 480 per quarter note; duration is in ticks, pitch is MIDI integer
28–84, velocity 1–127. A constant tempo is encoded as integer microseconds
per quarter in the MIDI file and used in the rational sample conversion.
Sorted notes only; no same-pitch overlap on one track, max 8 voices per track,
max 16 overall, max 1,200 notes and 24 million active voice samples. All notes
must fit the approved video duration. No arbitrary URLs, paths, plugin calls,
custom waveforms, external sample files or scripts in the score.

WAV output is mono 48 kHz signed PCM16, with exactly 800 samples per frame at
60 fps or 1,600 at 30 fps. Each synthesized note has a short smooth entry and
exit and cannot extend beyond the declared note. A shared peak attenuation
(up to -6 dBFS sample peak) preserves gain across stems/master, not perceptual
loudness normalization. MIDI note starts, stops, velocities and channel/program
metadata are editable; the MIDI end-of-track includes the trailing silence to
the nearest tick. Its General MIDI program numbers are **approximations** for
DAW import, not identical sounds. No external DAW import or plugin tested here.

To use the score in `freefall.narration_mix`, copy the approved
`music.wav` alongside the narration manifest, declare its exact SHA-256 and
your rights note, then reference it under `music.asset` with `gain_db` and
`duck_db`. The existing mixer aligns the WAV to the video and ducks it under
actual voice signal. Listen to the combined mix; this engine's simple sounds
do not guarantee a professional mix or musical quality.

## Source review and actual cloud verification

Inspiration: [gmoddev/MusicMCP](https://github.com/gmoddev/MusicMCP/tree/146c46a75031bffacb1cf58ac032b803f353cc10)
(MIT, pinned README, LICENSE and earlier MidiExporter review); structured
song data, separable stems, editable MIDI and render receipts. Freefall's
implementation is original standard-library synthesis and MIDI writing,
not a copied .NET engine, VST install or third-party sound library. Direct
Music Studio MCP remains separate for approved harmony/ABC conversion;
this native score does not execute returned Strudel code.

Update 45, 28 December 2026: actual Windows-menu function on cloud rendered
12.0 seconds at 48 kHz, 576,000 samples, 63 original notes, four stems and 4
MIDI channels, 11,520 final ticks. Independently parsed all MIDI note-on/off
events (exact ticks/pitches/velocities), and sample-aligned stem sum matched
master within 2 integer PCM units. FFmpeg decoded and measured final music:
-25.4 LUFS integrated, -11.3 dBTP, RMS -24.131 dBFS, peak 0.271667.
5.739 s local render on this fixture, not target laptop performance.
An earlier balancing pass measured -28.0 LUFS; the final mix has clearer
instrument levels with room for speech, but listening acceptance remains
pending.

Manifest SHA-256:
`3d827e06df583c9d29bb5ca2ecc10b8a201973856ba2457dedeb84fbb428079c`.
Final WAV SHA-256:
`af8d0706bbfeb3fa29057c2260f608a183a85d688a309813c86d7042baa6b761`.
MIDI SHA-256:
`8ae727f394ce1d93f4ab12dc4d38fbdfc278441086dc879c31f6d35f34d8b7ac`.
The actual rendered music fed the existing mixer with a **synthetic signal
fixture (not speech)**, exact 720-frame timeline and 72,000-sample cue,
576,000 mixed samples, peak 0.241037; music hash matched. No claim of
expressive TTS, commercial quality, or independent news-video completion.

Final scoped regression: 69 passed, one skipped (optional separately installed
Music Studio release absent in this cloud wake), plus nine passing subtests.
The actual in-memory Freefall MCP review was tested and rejects duplicate
keys/file requests. Native rendering and mixer tests passed without external
instruments or any music plugin install.

# Video narration: voice-agent integration boundary

This stage applies voice-agent architecture to the editor, not to real phone
calls. The three requested topic indexes were screened on 28 December 2026:
[calling-agent](https://github.com/topics/calling-agent),
[voice-agent-framework](https://github.com/topics/voice-agent-framework), and
[ai-voice-assistant](https://github.com/topics/ai-voice-assistant).

Selected reference projects, README and stated repository licenses reviewed:
- [Pipecat](https://github.com/pipecat-ai/pipecat), BSD-2-Clause: separate STT,
  model and expressive TTS processing stages, including provider-specific
  expressive delivery. This is a candidate for a future optional adapter.
- [Voice-Agents](https://github.com/The-Swarm-Corporation/Voice-Agents),
  Apache-2.0: provider-neutral TTS/STT and audio conversion.
- [Universal Calling Agent Toolkit](https://github.com/vasikmansuri/universal-calling-agent-toolkit),
  Apache-2.0: explicit media contracts, one audio processing chain and honest
  processing status. No telephone or contact features were imported.
- [Unmute](https://github.com/slng-ai/unmute), MIT: declarative voice pipelines
  and selectable runtime. No compiler or calling service was added.

No external code, model, service credential, private audio, API key or payment
configuration was copied. The new mixer is an original local implementation
with no new dependencies. A reviewed local WAV take may come from an authorized
provider, local speech model or human performer. The source is explicit; this
module does not claim it synthesizes speech, understands the words, or
guarantees the desired emotion.

## Local workflow

1. Draft a source-checked script and select a voice profile/language; break into
   cues with exact video frame windows and delivery directions. Use a trusted
   selected TTS provider to make one take per cue; no silent provider switching.
2. Listen to takes, review pronunciation and permission. Convert to mono,
   48 kHz, signed PCM16 WAV with a trusted local tool. Preserve originals.
3. Create a local JSON manifest with direct regular filenames, SHA-256 and
   rights for every cue, optional music and effects. A 60fps frame is exactly
   800 samples at 48 kHz; 30fps is 1,600.
4. Invoke `python -m freefall.narration_mix plan.json NEW_OUTPUT_DIRECTORY`.
   The mixer verifies bytes, sample format, actual duration, non-overlapping
   cue windows, and bounded gains. It rejects a take that cannot fit instead
   of trimming words. Music ducks with a short RMS envelope around the voice;
   effects are mixed separately. The mix sample peak is bounded.
5. Review `narration.wav` and `review.json` (exact frame/sample count,
   input and output SHA-256, timing and peak). Provide the mixed WAV to the
   existing local editorial timeline's narration input. Its independent
   measured loudness and actual visual review remain required.

Example manifest (replace hashes, use real authorized local files):

```json
{
  "version": 1, "fps": 60, "frames": 600,
  "language": "en", "voice_profile": "Reviewed built-in voice",
  "cues": [{
    "start_frame": 15, "end_frame": 300,
    "text": "Explain the result clearly.", "direction": "excited",
    "asset": {"file":"take.wav","sha256":"HASH","rights":"owned","rights_note":"Original voice take"}
  }],
  "music": {"asset":{"file":"music.wav","sha256":"HASH","rights":"owned","rights_note":"Original music"},"gain_db":-6,"duck_db":-8},
  "effects": null
}
```

Directions retain neutral, warm, energetic, confident, calm and dramatic, plus
excited, tense, triumphant and empathetic. Directions are metadata about
intent, not a claim the performer achieved it. Each cue is a bounded local
audio asset; the render path does not accept code, URLs, model credentials,
untrusted shell options, or direct remote requests.

Next: add explicit provider selection and a verified synthesis adapter with
structured per-cue emotion/language capabilities, maximum duration and cost,
timeout/cancellation, actual response bytes and optional transcription check.
Integrate with the existing companion approval flow only after those contract
tests pass. No automatic outbound calls or paid account actions.

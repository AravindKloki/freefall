# Local cinematic editorial timeline

The earlier captioned slideshow demonstrated export correctness, not professional editorial quality. The native timeline provides frame-indexed multi-shot sequencing (hard cuts and bounded native transitions), deliberate framing/grade, and a rights-reviewed narration track. It is not an automatic cinematographer or an emotion-generating TTS engine.

Use Windows menu **11** with a local JSON manifest, two to twelve original or authorized video shots, and an optional separate narration recording. The legacy 30fps sequence supports 720×1280 vertical and 1280×720 landscape output. New vertical-hd and landscape-hd profiles output true 1080×1920 or 1920×1080 at 60fps. HD sources must be at least the target resolution with actual regular 60fps timestamps (up to 60s each); lower-resolution or lower-rate clips are refused instead of upscaled or frame-duplicated. Each shot may be trimmed, fit or center-cropped (preview to ensure subjects remain in frame), and given a restrained neutral, studio or cinematic grade. Source audio is explicitly discarded by this initial film mode; it is not a replacement for the regular Shorts editor. Narration is targeted at -16 LUFS by FFmpeg's loudnorm filter; this target is not an independent measured loudness certification. Longer narration is rejected rather than cut off.

```json
{
  "version": 1,
  "format": "vertical",
  "shots": [
    {
      "asset": {"file": "hero.mp4", "sha256": "REPLACE_WITH_SHA256", "rights": "owned", "rights_note": "Original footage"},
      "start_frame": 0,
      "frames": 90,
      "transition_frames": 0,
      "framing": "center-crop",
      "grade": "cinematic",
      "purpose": "Open with a moving hero view"
    },
    {
      "asset": {"file": "detail.mp4", "sha256": "REPLACE_WITH_SHA256", "rights": "owned", "rights_note": "Original footage"},
      "start_frame": 15,
      "frames": 90,
      "transition_frames": 9,
      "transition_style": "diagonal",
      "framing": "fit",
      "grade": "studio",
      "purpose": "Reveal the actual feature"
    }
  ],
  "narration": null
}
```

Narration can instead be an object with `asset` (same rights/hash declaration, local WAV/FLAC/MP3/M4A), `direction` (neutral, warm, energetic, confident, calm, dramatic) and `language` (e.g. en or ta). The direction is a **review record for the voice performance**, not a synthesis command. Review pronunciation, natural pauses and emotional appropriateness before importing the recorded take. Do not clone or impersonate a real person's voice without authorization.

Output goes to a new directory: film.mp4, review.json (actual frame count, stream layout, shot positions, verified artifact and input hashes), and contact.png for vertical films. The renderer checks exact frame count, frame rate and duration, decodes the complete encoded file, refuses unapproved hashes and does not overwrite any source or output. No downloads, arbitrary filters, publishing or external account operations.

## Production quality gate

1. Start with an editorial brief and an audience-specific emotional arc, not text cards. Gather actual moving footage that demonstrates the product (hero, detail, functionality, final reveal), not just a collection of stills.
2. Script and perform the narration before choosing cut lengths. Use purposeful silence, varied delivery and relevant evidence rather than constant effects. Preserve natural wording and the user's preferred language.
3. Use hard cuts for changes of thought; use dissolves, wipes, slides, apertures, diagonal transitions or dips sparingly. See [local keyframed motion design](motion-graphics.md). Match motion direction, shot scale and focal point. Choose deliberate framing and a coherent restrained color palette.
4. Inspect the actual frames and listen through the complete output, especially shot boundaries, pronunciation, narration clarity and clipping. Reject unreadable text, visibly mismatched grades, cut-off words and unjustified claims. Technical verification cannot substitute for aesthetic approval.
5. Keep source files and edit manifest for revision. No upload before user review.

References: [FFmpeg filter documentation](https://ffmpeg.org/ffmpeg-filters.html) (fps, trim, xfade, concat, loudnorm); reviewed motion design and audio repository survey in motion-graphics-integration-survey.md. Initial native tests exposed an xfade frame-rate configuration error when intermediate grade/concat filters dropped frame rate metadata. Explicit constant-frame-rate normalization at each splice fixes the observed issue; regression tests exercise real encoded cuts and dissolves rather than checking strings alone.

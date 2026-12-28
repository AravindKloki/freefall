# Local Shorts production

Open Windows menu option 8. Select a trusted local source in a folder, a JSON manifest next to it, the installed FFmpeg and FFprobe executables, and a **new** output directory. No internet download or account connection occurs. Check the source video and any audio rights before affirming the corresponding fields. The rights declaration records your review; it is not an automated legal determination.

Example manifest for a 90-second original recording:

```json
{
  "source": "my-recording.mp4",
  "rights": "owned",
  "rights_note": "Original recording; creator controls video and audio rights.",
  "audio_rights_confirmed": true,
  "made_for_kids": false,
  "contains_synthetic_media": false,
  "auto_split": {
    "seconds": 30,
    "title": "Project update",
    "description": "Original footage, part of a project update."
  }
}
```

Alternatively replace auto_split with `"clips": [{"start": 5, "duration": 12, "title": "A highlight", "description": "Context and attribution"}]`. Optional `source_url` records provenance only. Use exactly one selection method. An automatic split retains a subsecond tail in the previous clip; manual ranges support up to 180 seconds. Both are capped at 20 clips per batch, source size 2 GiB and runtime 24 hours. This version uses 720x1280 at 30 fps, software encoding with two threads, letterboxing, H.264 and optional AAC; unsupported anamorphic sources stop rather than distort. Review JSON contains source/output SHA-256, technical metadata and **private** API metadata drafts. These are not remotely uploaded drafts.

## Verification and limitations

The pipeline copies the source into a temporary local staging area, rejects invalid ranges before encoding, does not overwrite existing output directories, runs fixed argument arrays with timeouts and file-only media protocols, probes each output and decodes every video/audio stream. A normal failure removes the partial output package. Review each clip for framing, audio and content before sharing. Clip selection currently uses explicit timestamps or uniform segmentation, not AI highlight detection. Captions, thumbnails, authorized URL import, OAuth, resumable upload, scheduling, analytics and MGC remote task integration are separate future steps. Windows execution still requires actual device testing; the native FFmpeg test runs on the cloud development host.

## Primary references

- [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html) and [FFprobe](https://ffmpeg.org/ffprobe.html).
- [YouTube Shorts upload guidance](https://support.google.com/youtube/answer/12779649) and [three-minute Shorts](https://support.google.com/youtube/answer/15424877).
- [Videos.insert documentation](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert), [upload guide](https://developers.google.com/youtube/data/guides/uploading_a_video), [resumable uploads](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol).
- [YouTube API samples](https://github.com/youtube/api-samples) (archived legacy scripts; do not run blindly), official provider docs and staged MCP Builder reference for future integration.

No additional third-party skill execution or credential dependencies are installed.

## Scene-aware cutting

Set `"scene_aware": true` inside `auto_split` to prefer a detected hard edit near each intended cut. The local FFmpeg analysis samples 12 frames/second scaled to at most 320x320, scans up to 30 minutes, and seeks nearby cuts within a bounded window. It never removes footage and does not claim to detect interesting dialogue or highlights. Each final range remains within 1–180 seconds; the 20-clip cap still applies. If no appropriate cut is found, the uniform boundary is retained. Review JSON now records detected timestamps and each output's source range. The actual native regression uses a four-second two-scene synthetic clip, verifies the two-second cut, and decodes both results.

See [video editing integration references](video-editor-integrations.md) for the editor and skill survey.

## Caption and release-review package

For an explicit clip, add `"captions": [{"start_ms": 400, "end_ms": 3200, "text": "A short opening hook"}]` with millisecond times relative to the clip. Optional `"burn_captions": true` renders the text into the video in the mobile-view safe area using the installed FFmpeg libass subtitles filter. The UTF-8 SRT sidecar is saved either way. Captions must be short plain text, in chronological non-overlapping ranges. No user text or path is interpolated into a filter command; the filter reads a generated basename in the private staging directory. Actual text shaping depends on installed fonts; manually review Tamil and other scripts. The current feature does not automatically transcribe speech or animate word-level captions.

The review receipt records the exact source ranges, media and caption SHA-256, caption count, whether captions were burned, technical verification, and private metadata. It remains a local review package, not approval or a YouTube upload. The companion worker includes caption filenames and hashes in its typed result. The existing Freefall MCP server now exposes `freefall_validate_short_captions` for inline validation and SRT text generation only, without PC access, writing files or publishing.

## Additional automation workflow references

- [YouTube Automation Agent skill](https://github.com/darkzOGx/youtube-automation-agent/blob/81e0d5474d734f2fca85d297756c4b9db259d3a7/skills/youtube-automation-agent/SKILL.md), MIT, reviewed source SHA-256 `8757cb717c03e7075b6507a7bc83069e911371e9d6e11a71253f4feca7510f06`. Adopt its separation of source checking, draft/script approval, rendering, review/export packaging and verifiable receipts; do not deploy its Node dashboard or connect accounts automatically.
- [Kinocut](https://github.com/KyaniteLabs/kinocut/tree/3c836c8578aeeca30e5c860db337805e6994a754), Apache-2.0: useful typed local editing operations and media quality checks.
- [Clips Kitty](https://github.com/ColinGPT9/clips-studio/tree/4fd0e37228479eccad1f1340238872aa60059694), Apache-2.0 app / MIT SDK: evaluate transcript and scene-based candidate scoring on our own footage; do not ingest other creators' streams without authorized media.
- [Purffle Shorts](https://github.com/Chamanrajragu/purffle-shorts/tree/a9a82460ab2f2612f94b15cc9e3badc44b2233e8), MIT: reference for short-form caption layout and optional local transcription.
- [Claude YouTube Editor](https://github.com/hassancs91/claude-youtube-editor/tree/d490d718a1204114d562919229c772cc787c2fca), MIT: transcript-linked cuts and audio/video quality checks; no reuse of bundled media or branded visuals.
- [YouTube Marketing Skills](https://github.com/adityaarsharma/youtube-marketing-skills/tree/ccf3985b05f5a5b48c1c593658501bce88ed4aa4), MIT: analytics and metadata suggestions, with explicit channel identity and separately authorized write operations. [YouTube Studio Trends](https://support.google.com/youtube/answer/11962757) is the primary source for channel-relevant trends; do not label an editing template as a verified live trend.
- [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo/tree/932a990aa65378e9929ca6e7ebb8770c01ef170d) and [Orkas VideoStudio](https://github.com/Orkas-AI/Orkas-VideoStudio/tree/e643d7d1128f333f0898e730a72e788b97362f8b), MIT: optional original storyboard production and local video editing. Avoid paid dependencies or arbitrary downloaded scripts in the core.

All are reviewed references, not activated plugins. No third-party code, credentials, or media were imported.

## Direct local video path (menu 9)

If the source is already on your PC, choose **Quick Shorts from a local video file**. Enter its absolute local video path, a fresh output folder, the trusted FFmpeg and FFprobe paths, target clip duration, base title/description, and the actual rights and audience declarations. Uniform or scene-aware splits are supported. The operator explicitly confirms creation; Freefall makes one bounded private source copy for rendering and leaves the original and its folder untouched. URLs and UNC network shares are not accepted by this local path entry point. No custom manifest needs to be written by hand. The phone-facing companion still accepts only approved workspace jobs, not arbitrary paths received over a remote interface.

For offline multilingual draft captions and audio model evaluation, see [multilingual media and voice integration](multilingual-media.md). Auto-caption timing is estimated and always requires review. Recent trend discovery and creator comment replies are not equivalent to media rights or publishing approval.

## Channel operator review

From the creator's supplied automation-kit guidance, the task router recognizes
`/channel-setup`, `/ideate`, `/script`, `/edit`, `/publish`, `/reply`,
`/maintain`, `/repurpose` and `/copyright-check` as channel planning intents.
These route guidance to the assistant, not executable account commands. Begin with
an accurate viewer promise and original contribution, then align narration and
production cues; use real analytics and current evidence rather than universal
CTR thresholds or fabricated trend claims.

Two offline MCP tools support the review stage:

- `freefall_review_youtube_package`: supply an object with format (short or
  long), duration_seconds, title, description, tags (list), chapters (list of
  timestamp/label objects; empty if not used), assets (list of name, kind,
  rights, evidence and attribution objects), made_for_kids and
  contains_synthetic_media. Asset kinds are video/image/audio/font/other;
  rights are owned/licensed/public-domain/permission. Include actual source
  video. The validator checks bounds, title character count, description
  bytes, tag lengths, chapter ordering/spacing and explicit declarations.
  Returns private metadata, proposed chapter lines and review warnings;
  it does not certify licenses or alter the submitted description.
- `freefall_review_youtube_reply`: supply comment, draft and language.
  Returns an individual draft for review, not a posted comment. The assistant
  should respond to the substance and language (including Tamil or Tanglish),
  without impersonation, fabricated facts or repetitive engagement.

Neither tool reaches the PC bridge, files or the internet; neither uploads
or replies to a live account. Review actual media and licenses separately.
See [video metadata](https://developers.google.com/youtube/data/reference/rest/v3/videos),
[chapters](https://support.google.com/youtube/answer/9884579) and
[API developer policies](https://developers.google.com/youtube/terms/developer-policies).
The creator's private skill archive is not redistributed, and its bundled
script was not executed.

## Authorized local background audio

A manifest next to the user's video may contain:

```json
"background_audio": {
  "file": "my-authorized-audio.wav",
  "sha256": "<64 lowercase hexadecimal characters for this exact file>",
  "rights": "owned",
  "rights_note": "Original recording, with rights for the intended video.",
  "gain_db": -22
}
```

Use only user-supplied material with documented permission, original audio, or
clearly public-domain material. No downloader or commercial music fetch is
provided. The file must be adjacent to the manifest, not a link, and a
WAV/FLAC/MP3/M4A under 128 MiB. The exact file hash is checked on the privately
staged copy; companion approval of the manifest thereby also binds the audio
bytes. Incorrect hashes, missing files, unsupported formats and invalid gain
fail before output. The fixed low-level mix retains source audio, pads a short
bed with silence, applies short fades and a peak limiter. This is static
background gain, not measured loudness normalization or dynamic voice ducking.
Review the result for dialogue intelligibility, timing and rights; the report
records the declared provenance and hash. No account or network is used.

## Private upload transaction review (Windows menu 10)

Select the verified local MP4, publishing package JSON described above, the
intended channel ID and category ID, and the exact clip SHA-256 reported by
review.json. This read-only menu rehashes the selected bytes and displays
a deterministic approval receipt binding the media, channel, category,
metadata and complete package (including rights declarations). The receipt
does not certify the media or rights itself. It does not prompt for credentials,
contact YouTube or publish.

The upload transaction engine now has a narrow adapter interface for an
eventual owner-authorized official API connection. Tests use only a mocked
adapter, not real YouTube. Before beginning it checks the approval hash,
snapshots and rehashes the media, and requires exactly the intended
authenticated channel. The private metadata includes explicit audience and
synthetic-media declarations. The transaction reserves a local journal entry
per channel and media digest before making a write, so an uncertain response
or second attempt cannot silently start a duplicate. It transfers bounded
chunks, validates acknowledged progress and requires a completion response
with the expected channel, private visibility and video ID. Errors after
reservation require reconciliation; it does not automatically initiate
another session or log a session URI or token.

Next: implement and test the separately authorized OAuth/network adapter
against [channels.list](https://developers.google.com/youtube/data/reference/rest/v3/channels/list),
[videos.insert](https://developers.google.com/youtube/data/reference/rest/v3/videos/insert)
and the [resumable protocol](https://developers.google.com/youtube/data/guides/using_resumable_upload_protocol).
Use an owner-approved separate test channel, least-privilege scopes, protected
local token storage, official endpoint allowlisting and explicit review before
any actual upload. No live adapter or credential handling ships in this step.

### Visual review contact sheet

Set `"contact_sheet": true` in the local Shorts manifest. Each encoded clip gets
a 3-by-2 PNG (540 × 640) sampling six frames from the rendered 30fps output.
Freefall records the image filename and SHA-256 in the review receipt and
companion result; the original video is untouched. This is a post-render
visual review aid, not automated subjective quality approval. It does not
prove caption reading speed or detect every problem between sampled frames.
See the [motion and audio source survey](motion-graphics-integration-survey.md)
for future deterministic title, transition and visual-review improvements.

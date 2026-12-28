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

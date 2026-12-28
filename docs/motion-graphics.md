# Local keyframed motion design

Windows menu **12** renders an original silent 2D graphics scene from a local JSON
manifest; menu **11** sequences the results with live footage and reviewed narration.
No JavaScript/Python snippets, downloads, account operations, or arbitrary FFmpeg
expressions are accepted by the manifest. Existing user files are never overwritten.
The core commences from a source-declared content brief and deliberately separates
facts, visual design, production, and review.

## Scene manifest

```json
{
  "version": 1, "format": "landscape", "frames": 90, "background": "#102534",
  "layers": [
    {
      "kind": "rect", "width": 560, "height": 220, "radius": 22, "color": "#24576B",
      "keyframes": [
        {"frame": 0, "x": 350, "y": 360, "scale": 0.7, "rotation": -12, "opacity": 0, "ease": "linear"},
        {"frame": 22, "x": 640, "y": 360, "scale": 1, "rotation": 0, "opacity": 1, "ease": "ease-out"},
        {"frame": 89, "x": 640, "y": 360, "scale": 1, "rotation": 0, "opacity": 1, "ease": "hold"}
      ]
    },
    {
      "kind": "text", "text": "DESIGN IN MOTION", "size": 48, "color": "#FFFFFF", "font": null,
      "keyframes": [
        {"frame": 0, "x": 640, "y": 470, "scale": 1, "rotation": 0, "opacity": 0, "ease": "linear"},
        {"frame": 25, "x": 640, "y": 360, "scale": 1, "rotation": 0, "opacity": 1, "ease": "smooth"},
        {"frame": 89, "x": 640, "y": 360, "scale": 1, "rotation": 0, "opacity": 1, "ease": "hold"}
      ]
    }
  ]
}
```

- Canvas: landscape 1280×720 or vertical 720×1280 at 30 fps; landscape-hd 1920×1080 or vertical-hd 1080×1920 at native 60 fps. 30–360 or 60–720 frames
  (one to twelve seconds). Compose longer films with the timeline.
- Back-to-front layer order, pixel coordinates of layer centers, scale 0.05–2,
  clockwise rotation, opacity 0–1. Each keyframe list spans frame 0 to last frame.
  The destination keyframe determines linear, smooth, ease-in, ease-out or hold interpolation.
- Rectangles: width, height, color and radius; ellipses: width, height and color.
  Text: single line, size, color and font. Counter: start/end integers, prefix/suffix,
  size, color and font; values animate smoothly across the scene. Images: asset,
  width and height (fit inside box, preserving aspect ratio).
- A local PNG/JPEG image or explicitly chosen TTF/OTF font uses an asset declaration
  `{"file":"name.ext","sha256":"...","rights":"owned","rights_note":"Original artwork or licensed font"}`.
  Font may be null for the bundled default. Select appropriate font coverage for the
  desired language; complex multilingual typography requires visual verification.
  Hashes are rechecked before reading; no URLs, linked paths or directories.
- Output: motion.mp4 (silent), contact.png (six labelled frames for visual review) and
  review.json (actual decoded frame count, duration, output and contact hashes,
  measured frame/composition, encoding and review durations, temporary frame bytes and streamed RGB bytes).
  Frames, assets, layer count, render time and disk use are bounded. No new dependencies. Full-HD scenes are independently composed per frame and streamed directly to the local encoder without a full PNG sequence; legacy 720p scenes retain tested staged PNG encoding and reuse unchanged layer surfaces.

Use the generated clip as a rights-reviewed input to menu 11. A shot can now
optionally select transition_style from `dissolve`, `wipe`, `slide`, `aperture`,
`diagonal`, `dip`, with 1–15 transition frames. Without overlap, use `cut`;
legacy manifests keep their previous cut/dissolve behavior.

## Quality benchmark and loop

A professional motion film needs a story with meaningful information, coordinated
movement, a consistent visual system, lighting and shot design, purposeful pacing,
and clear narration. The first reusable engine supports 2D motion and native
transitions, not arbitrary 3D composition. It does not replicate a third-party
reference or its soundtrack. Use original or rights-reviewed assets only.

1. A source-declared script/shot list describes hook, detail and payoff with evidence.
2. Plan a focal element per beat, stagger secondary motion, choose purposeful
   easing, limit competing text, align changes of scene to the narrative.
3. Inspect the six-frame review; check crop, readable type, data accuracy, contrast
   and visual continuity. Examine the actual moving clip and transitions, not only
   the contact sheet.
4. Record frame-render and encode-review timings on a fixed benchmark scene with
   the actual device/environment, version and input hashes. Compare identical inputs
   between changes, verify output decode, fix regressions and rerun. Do not compare
   timing across different workloads as if it demonstrated a speedup.
5. Test negative, off-canvas and cancellation cases; preserve original source and
   require explicit local rendering. Genuine native Windows and 3D workflow tests
   remain separate acceptance gates.

Next enhancements: keyframed masks, path motion, coordinated scene cameras, real
native Blender 3D animation sequences, richer text/shape layout, waveform/voice
alignment and independent visual review. No claim of professional parity solely
from passing technical checks.

## Render performance checkpoint

A fixed 90-frame 720p scene was rerendered with identical manifest and asset
hashes. Staged compressed PNG, streamed RGB and staged uncompressed PNG all
produced the same MP4 SHA-256 and matching decoded frames. On this specific
cloud fixture the compressed PNG baseline was faster than the other candidates;
uncompressed staging also used much more temporary disk. It was rejected.
Legacy 720p keeps the verified compressed staging path. The Full-HD path
streams native RGB frames directly to the encoder and uses zero intermediate
PNG frame bytes, avoiding a potentially multi-gigabyte staging sequence.
This is a bounded storage/resource improvement, not a claimed universal
wall-clock speedup. Record comparable timings on the intended hardware.

## Trusted frame compositing primitive

Local in-process callers can supply an already decoded, exact-size RGB frame
through the keyword-only `compose(..., backdrop=frame)` API. The compositor
retains its keyframed layers and cache while using the supplied frame instead
of a solid background. The supplied frame is not mutated, and size/mode
mismatches are refused. The in-process caller remains responsible for source rights and frame timing.

## Version 2: reviewed moving footage backgrounds

The same Windows motion menu and existing local companion review/render actions
now accept a version 2 scene. Change `version` to 2 and add exactly this
`backdrop` object to the version 1 example (replace the placeholder with the
actual SHA-256 of your local footage):

```json
"backdrop": {
  "asset": {
    "file": "footage.mp4",
    "sha256": "<64 lowercase hex characters>",
    "rights": "licensed",
    "rights_note": "Reviewed footage license and attribution"
  },
  "start_frame": 0,
  "framing": "center-crop",
  "playback": "frame-for-frame"
}
```

All other fields and keyframes are unchanged. A single supported local video
up to 128 MiB, 60 seconds, square pixels, at most 16 million coded pixels/frame
is copied and hash checked, including in the existing approval digest.
The in-point is a zero-based decoded-frame count (maximum 3600). Each selected
source frame maps once to an output frame, without automatic duplicate frames
or interpolation; a 30 fps source authored into a 60 fps scene plays roughly
twice as fast. This is explicit retiming, not native 60 fps camera capture.
Fit pads the canvas; center-crop trims to near-target aspect before scaling
(even source dimensions for chroma alignment). Pre-normalize phone rotation;
the decoder uses coded orientation. Source audio is discarded. This remains
a silent motion scene; mix narration separately with the existing editor.

A short/malformed source aborts, rather than filling with black/duplicated
frames. There is no external URL, arbitrary filter, code, or publication.
Output is independently decoded and checked, and retains the source declaration
in local review.json. The companion requires the existing expiring single-use
approval bound to both the manifest and all source bytes.

Source review: OpenShot/libopenshot at
[fc556444cdf8c28c9bee6698a5fcaee1a4ab3375](https://github.com/OpenShot/libopenshot/tree/fc556444cdf8c28c9bee6698a5fcaee1a4ab3375)
(LGPL-3.0-or-later), README, COPYING, Timeline.h, Timeline.cpp:
separate readers, ordered layers and frame-range timing were reviewed as
architectural reference. The implementation is original Python on the existing
Pillow/FFmpeg path; no OpenShot code, binary or additional dependency is bundled.
FFmpeg's [filter documentation](https://ffmpeg.org/ffmpeg-filters.html) and
[command documentation](https://ffmpeg.org/ffmpeg.html) specify frame-range trim,
crop, scale and passthrough semantics.

The 28 December cloud FFmpeg 7.1.6 check compared the same original
4096×2160 source frames 30–59, converted to 1080×1920 RGB with two decoder,
filter and encoder threads, serial ABBA order. Resize-then-crop took
16.797/9.488 seconds; crop-then-resize took 5.969/5.380 seconds (medians
13.143 vs 5.675 seconds, approximately 57% less time in this decoder-only
workload). Each run yielded 30 different frames. The first corresponding
RGB frames were close but not byte-identical (PSNR 38.19 dB; mean absolute
channel difference 2.32/255), as the resize sampling/edge rounding differs.
This is not a full film render or Windows GPU benchmark. The source media
and sampled pixels are not distributed with this project.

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

## Native animated data comparison

A `bar-chart` layer can be used inside either scene version (including a
reviewed local moving backdrop). It takes exactly these additional fields:

- `width`, `height`: panel dimensions, minimum 580×360, maximum two million
  panel pixels. Provide enough height for each row and its value.
- `title`, `unit`, `source`: short printable ASCII labels, including a visible
  source attribution. This first chart template uses the default font; use
  separate existing text layers and reviewed fonts for other scripts.
- `rows`: two to six unique labels with exact nonnegative integer values up to
  999,999,999; at least one positive value. Ordering is the declared ordering.
  Every bar uses the same scale from zero to the largest value. No fabricated
  intermediate numeric values, aggregation, automatic ranking or truncated axes.
- `reveal_start`, `reveal_end`: absolute frame indices for staggered eased
  reveal. The panel itself uses ordinary layer keyframes. Numeric labels appear
  at completion of each reveal, and the ending frame holds the exact comparisons.
- Oversized text, colliding labels, insufficient row height, duplicate labels,
  non-finite/negative data and unknown fields are rejected before rendering.

Use [motion-chart-example.json](motion-chart-example.json) in Windows menu 12
(or the existing local companion motion workflow) for an original 3-second
vertical-HD illustration. It includes a headline, source-labelled comparison,
staggered bars and closing line; the numbers are explicitly synthetic, **not**
actual benchmark or live news data. A reviewed source and matching units are
the operator's responsibility. Source labels are not automated fact verification.

Inspiration: [Vizzu](https://github.com/vizzuhq/vizzu-lib/tree/d81a7e9abf32830093c7b37101dc89898c700f7c)
(Apache-2.0, pinned README's data-series and chart-animation interface reviewed).
This is an original bounded Pillow implementation, not the Vizzu JS/WASM
engine, no CDN/browser, third-party source or runtime installation. Static
panel/label surfaces are prepared once; the existing one-surface-per-layer
cache also reuses the held first/final chart states.

### Cloud verification, 28 December 2026 (update 44)

The example was rendered through the actual motion menu with explicit
`CREATE`: H.264 video verified by decoding 180 frames at 1080×1920, 60 fps,
3.0 seconds, silent, no staged PNG frame files. The decoded frames had 155
distinct frame hashes, including intended holds. The six-frame contact sheet
was visually checked; a default-font scale-dash glyph issue was caught and
corrected before the final render. Final MP4 SHA-256:
`0e94d8299f3d6d25583930d449968c900218e6f946182497f9df22f953884445`.
Cloud render wall time 37.061 s with other tests running; not a real-time
render throughput claim. The exact manifest SHA-256 is
`c4702b529e94b761282b394ef60311668cbf9650161a6b0bcf1fd4e659f526c5`.

On the same scene, compose-only frames 136–179 inclusive, three alternating
runs per mode, median was 2.709 s without the existing surface cache and
1.919 s with it (29% lower for this observed subset). All six raw frame
sequences had identical SHA-256
`b22471b4f71dfc457c68b1f35ef8432d8394cfa32019f621b199ea20b6100cbb`.
This is a held-state/layer composition measurement, not overall encode,
other scenes, GPU or laptop performance. 36 scoped chart/motion/companion/HD
regression tests passed; 15 chart layout/security/receipt tests rerun after
the glyph correction passed, and the final menu rendered and verified again.

### Gradient, directional reveal, squash and stretch (update 56)

Original native scene layers now support a two-color `gradient` with
`direction` (`horizontal`, `vertical`, or `radial`), using the same bounded
width, height and keyframes. Every layer can optionally provide a
`reveal` object with `direction` (`left`, `right`, `top`, `bottom`,
or `center`), inclusive `start_frame` and `end_frame`, and an existing
supported easing value. It reveals pixels without changing underlying
asset alpha. Optional keyframe `stretch_x` and `stretch_y` in [0.25, 2]
default to 1 and interpolate with the existing timing/ease. Combined
transformed dimensions remain bounded. Held reveal/stretch states may reuse
the layer cache; cache equivalence and source-alpha preservation are tested.

These primitives support self-authored visual rhythm, masked typography,
layered backgrounds and elastic entrance motion. They do not by themselves
establish professional design quality. Evaluate original renders against
human-reviewed pacing, legibility, alignment, transitions and composition.

### Native gear diagram layer (update 59)

For technical explainers the `gear` layer creates an original diagrammatic
spur gear with 8–72 teeth, bounded `pitch_radius` in pixels, `color`,
`hub_color`, and a transparent `bore_ratio` (0.12–0.5). Existing motion
keyframes control rotation, scale, opacity, placement and directional reveal.
A fixed asymmetrical witness mark makes rotation direction and speed visible.
Specify matching module (2 × pitch radius / tooth count), pitch centers and
opposite angular displacements through the scene brief; e.g. a 12:36 tooth
pair illustrates a 3:1 reduction. These are schematic graphics, not involute
machining profiles, gear-strength calculations, or engineering design files.
The Animator contract allows the bounded asset-free gear primitive. Renderer
and invalid-geometry tests exercise the real layer.

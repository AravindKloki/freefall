# U73: First-frame subject-class detection and optional crop proposal

An explicit local detector can suggest the source bounding box required by
the seeded tracker. A unique, sufficiently scored candidate for the requested
generic object class can optionally flow to the existing CSRT proposal.
Nothing is auto-applied: only a separately reviewed edit plan can render.

## Setup, source and scope

- [OpenCV Zoo YOLOX-S, exact source revision](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/object_detection_yolox).
  The model directory (including weights) declares Apache-2.0.
- Pinned publisher model `object_detection_yolox_2022nov.onnx`: 35,858,002
  bytes, SHA-256
  `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`
  from that revision's LFS pointer and verified original bytes.
- Optional OpenCV contrib headless 4.13.0.92; runtime 4.13.0. Neither model
  nor optional dependency is bundled or globally installed. No camera, facial recognition,
  identity matching, surveillance, external model endpoint or network use.
  Model pin and exact source hash are verified before use. Python native DNN
  buffer overload crashed in a probe, so the verified local scratch copy is
  loaded by filename inside a separately timeout-bound native subprocess.
  Failure does not change the timeline or terminate the main editor.

From a Freefall install with the optional dependencies and explicitly
downloaded verified ONNX model, choose Windows menu 20 or use:

```bash
python -m freefall.subject_detection timeline.json --shot 0 --category car \
  --model /selected/object_detection_yolox_2022nov.onnx \
  --ffmpeg /trusted/ffmpeg --ffprobe /trusted/ffprobe --follow
```

Classes include common street vehicles, generic person, and several sports
objects. Source dimensions, exact in-point and FPS align with the
existing renderer. Letterbox coordinates map to the original source box,
not the output crop. The detector reports all requested-class candidates
at score >=0.35 after suppression; only one score >=0.60, big enough for
tracking, can suggest a box. These are heuristic detector scores, not
calibrated probability or accuracy. Multiple, missing, tiny or low-score
subjects need explicit review. It does not claim every object was detected.
The optional follow stage reuses U72 and binds exact manifest, asset and
shot; if tracking is unstable or the object doesn't fit, withhold keys.
The original approval, native HD and output safeguards are unchanged.

## Verified technical fixtures

CC0 image [Car (54781011162).jpg](https://commons.wikimedia.org/wiki/File:Car_(54781011162).jpg)
by OwlCacone, original SHA-256
`38f8fc2878f59c13f3f16da8dc449a1239591ece8c056da56ea3a4a128d412d1`.
Translated/subsampled stills over an original neutral background; these
are deliberately synthetic moving-photo test clips, not filmed motion
or a creative quality benchmark. Regenerate them using
`scripts/subject-detector-pilot/make_fixture.py` with the exact local
photograph, trusted ffmpeg path and a fresh output directory. The rebuilt
three fixture video SHA-256 values matched the original fixtures.

- Single car: real model produced score 0.924484, source box
  [106,201,200,89] at source frame 5 (placed rectangle [105,200,200,91]).
  Native CSRT then tracked 25/25 frames and proposed two guide keys.
  A separately reviewed plan created a verified 50-frame 30 fps vertical
  film (original guided and fixed crop comparison) via native renderer.
- Two cars: real scores 0.928319 and 0.917473; two candidate boxes and
  no seed or tracker run. Empty scene: zero car candidates, no seed or
  tracker run.
- Separately a real street-scene **still** from Teojincheng, [Car traveling
  along road in Singapore](https://commons.wikimedia.org/wiki/File:Car_traveling_along_road_in_Singapore.jpg)
  CC0, original SHA-256
  `a837861a2ad79e256831de7a32c0f680bf1029cc8c592a750b1797266e5b39f5`.
  Resized still into a local 30 fps test video; the blurred large foreground
  car was proposed at score 0.945853 and box [448,305,512,231]. Detection
  only: not a claim of successfully tracking moving traffic or a suitable
  vertical crop of that large car.

No new local source/license data or raw model assets committed. Independent
real moving camera, occlusion, varied objects, multi-shot detection,
native GPU/Windows and human acceptance remain outstanding.

27 focused tests passed, including all three actual pinned-model fixtures
and previous tracker/timeline regressions; Ruff and diff checks passed.

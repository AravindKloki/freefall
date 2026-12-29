# First-box-seeded subject tracking and crop proposals

An optional local review stage uses the actual OpenCV CSRT tracker to convert
one selected source-pixel subject box on the first frame of one existing
timeline shot into the existing bounded guided-crop keyframe format.

## Run

The user's timeline already declares the authorized local asset, SHA-256,
rights and target profile. Select the source box on the first **trimmed**
shot frame (not on a pre-scaled vertical output). Use Windows launcher
option 19 or the local CLI:

```bash
python -m freefall.subject_tracking timeline.json --shot 0 --box 63 146 72 48 \
  --ffmpeg /path/to/ffmpeg --ffprobe /path/to/ffprobe
```

Optional dependency tested in isolation: opencv-contrib-python-headless
4.13.0.92, OpenCV runtime 4.13.0. [Official tracker API](https://docs.opencv.org/4.13.0/d2/da2/classcv_1_1TrackerCSRT.html),
[OpenCV contrib Apache-2.0 license](https://github.com/opencv/opencv_contrib/blob/4.13.0/LICENSE).
No copied third-party code, model weights, global install, new mandatory
runtime dependency or service. OpenCV's optional wheel has bundled component
licenses; review before distribution. Missing contrib support stops explicitly.

The proposal is read-only and hash-bound to the existing plan and source;
it does not write, render, upload, approve, or edit the plan. Review the
candidate shot and place only the proposed keys in a fresh guided-crop plan
before running option 11 with its separate render confirmation. Any source
or manifest change requires a fresh review. No change to the companion
approval/receipt protocol.

The local analysis decodes the exact renderer FPS and trim grid with
passthrough timestamps, square pixels and orientation validation, downscaled
to a bounded maximum side 384. It preserves verified native 60 fps and
resolution constraints for HD plans. It refuses undersized selected boxes,
incomplete frames, out-of-frame boxes, large motion/scale discontinuities,
substantial appearance changes, possible hard cuts, tracker loss, excessive
time and keyframe complexity, or a trajectory that cannot keep the tracked
rectangle within the crop. It adaptively fits at most twelve validated
integer keyframes and checks containment for every tracked frame. CSRT's
boxes and coarse appearance checks are not ground truth, nor general object
recognition or identity matching. Occlusion, difficult motion/cuts and
drift can still fool trackers; review playback, manually re-seed or split
as needed. No implicit fallback or auto-apply.

## Actual test

One original synthetic textured subject moved across a 640x360 source.
The first manually selected box was on source frame 5; the shot had 45
native 30 fps frames. Actual CSRT tracked all 45, produced 2 crop guides
(0: x=0, 44: x=683; y=0); the existing renderer produced a 90-frame
comparison with the same subject motion and both crops. The decoded green
target survived in all 45 tracked frames with >=90% of its tracked median
area; the fixed crop reached that fraction on only 20/45 and entirely lost
the target in 12 frames. The generated output was inspected at frames 0,
22, 44. On separate raw fixtures, subject disappearance and a hard cut
both withheld keys for manual review. Negative tests cover invalid seed,
invalid shot, changed source hash, too-wide/unstable crop, and menu cancel.
This is a technical test, not a professional creative-video benchmark or
proof of arbitrary real-world scene tracking.

Native HD gate: a second original 2160x2160 source had 45 decoded 60 fps
frames. Tracking a 30-frame trimmed shot from frame 5 generated 3 keys.
The existing renderer produced a 1080x1920, 60 fps, 60-frame film from the
reviewed guided and fixed crops; the contact sheet was independently
inspected. Shared cloud CPU elapsed was 60.73 s proposal and 47.85 s render,
so this is offline editing, not real-time tracking performance.

19 focused checks passed (6 new tracking/menu checks and 13 existing
timeline checks); Ruff and staged diff validation passed.

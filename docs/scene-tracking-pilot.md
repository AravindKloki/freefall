# U74: Independent per-cut subject tracking

A shot can contain an unnoticed hard cut. Instead of carrying one tracker
through it, option 21 (or `python -m freefall.scene_tracking`) scans the
existing timeline shot on its exact trimmed/fps frame grid, proposes bounded
cut positions, and runs an independent pinned YOLOX/CSRT proposal at the
start of each resulting segment. It is an optional offline editorial draft,
not cross-cut object identity matching or an automatic final edit.

```bash
python -m freefall.scene_tracking timeline.json --shot 0 --category car \
  --model /selected/object_detection_yolox_2022nov.onnx \
  --ffmpeg /trusted/ffmpeg --ffprobe /trusted/ffprobe
```

See [the detector](subject-detection-pilot.md) for the exact model, credits,
optional dependency and source SHA pin. The scanner uses a downsampled 64x64
color pixel-difference and coarse histogram-distribution shift heuristic, not
semantic scene recognition. It refuses more than four spans, short segments
below the existing 0.5-second cut grid, any shot-count or neighboring
transition incompatibility, incomplete scans, source hash change, unverified
HD constraints or orientation mismatch. Generated scratch manifests include
the exact verified local asset, and detector and tracking receipts must match
the scratch manifest, asset, shot index, start and duration. No model or
source downloads are performed.

Each candidate segment displays its new source box, candidates, tracked
frame count and validated crop keys. The user-selected generic class applies
separately to each new segment, not the same individual subject across
scenes. A missing/competing/too-small subject or poor tracker result in any
segment withholds the complete replacement; no arbitrary center-crop
fallback. If all segments qualify, a hash-bound replacement shot list retains
the original incoming transition, uses hard cuts at internal boundaries,
and leaves the neighboring shots and source media unchanged. Review cuts
and crop playback, then apply the replacement only in a fresh approved
timeline. No blind application, final renderer bypass, upload or MGC change.

## Actual test

Use the same pinned CC0 OwlCacone car photograph from U73 and generated
two-color background with synthetic translated stills. The fixture generator
now supports `--scene-cuts` to rebuild the exact source videos without
fetching data. This is a technical simulation, not filmed road traffic.

- Nonzero source trim at frame 2, total 50 frames, actual hard cut at source
  frame 25: the real 64x64 scan marked shot-relative frame 23 (pixel change
  0.437539, histogram change 0.93335), exactly the generated boundary.
- Segment one tracked 23/23 frames from a new detected box [75,202,198,88];
  segment two freshly detected [668,221,197,88] and tracked 27/27. Both produced
  separate 2-key crop trajectories with no cross-cut interpolation. Separate
  reviewed plan used two replacement segments and preserved one 15-frame
  neighboring shot. Native FFmpeg rendered the verified 65-frame 30fps film.
- On the same generated cut to an empty scene, the first proposal survived
  but the second detector found no car; no full replacement was returned.
- A rapid cut leaving 3 frames before the boundary was reported for manual
  review and did not start model tracking. Synthetic unit checks cover static
  motion vs cut, bounds, transition and shot-count safeguards, and menu cancel.

The scan is intentionally conservative. Fades, fast camera motion, flashes
and similar-color hard cuts can fool it. Complex natural footage, 60fps
multi-scene detection, per-segment class choice and native Windows/GPU
acceptance remain unverified. No claim of automatic storytelling or final
creative quality.

All eight focused scene tests passed on the final implementation; Ruff and
diff checks passed. The three cut fixture videos rebuilt byte-for-byte.

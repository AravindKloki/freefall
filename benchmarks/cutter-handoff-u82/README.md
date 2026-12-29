# U82 measured source binding and isolated native render

Dec 30 2026, Linux CPU cloud. The exact U81 selected Qwen candidate, reviewed
input and independent U78 receipt were reused, unchanged. Synthetic source
clips were regenerated with the same FFmpeg command as U81: 35 red and 36 blue
frames at 30 fps, 320×180, H.264, no audio. Both regenerated hashes exactly
matched the [U81 inventory](../cutter-council-u81/input.json).

A local operator-supplied [asset map](asset-map.json), exact input/pair/map
hashes and independent receipt were passed to `freefall cutter-handoff`.
The actual FFprobe frame/timestamp inventory matched 35/36 native 30 fps
frames, and the source bytes were rehashed unchanged. It prepared the
[exact silent timeline manifest](prepared-timeline.json) and returned the
[handoff receipt](handoff.json) with manifest and existing companion asset-set
hashes. **No execution or render approval was issued by the handoff.**

A separate synthetic-only development test independently inspected the
manifest (red then blue, 30+30 frames, hard cut, no narration), recreated its
private companion snapshot, and matched both hashes. The existing approval
mechanism refused a missing approval, refused altered hash, then consumed a
separate test-only permit explicitly issued by the development harness. A
replay was refused. This permit is not a user's human approval and is not a
new production approval route. The existing native editor rendered the isolated
fixture in 2.767 seconds. Independent FFprobe and decoded RGB samples verified:

- 1280×720, 30 fps, exactly 60 decoded frames, 2.0 seconds, no audio stream.
- All first 30 decoded frames red and all last 30 blue; hard cut at frame 30.
- Both original source hashes unchanged, output SHA-256
  `70ab658d5f871bfb95a8fc35341bb73396fb6dae59d1cd1a7c6fafb17fcf0c43`.
- [Exact fixture proof](fixture-render-proof.json) and
  [existing native render review](render-review.json). No media file uploaded.

This is an independently reviewed test on a tiny original synthetic fixture,
not proof of professional editing quality, a live Windows run, a user's
approved render, or a model's authority to execute. The product handoff has
no rendering or approval issuance entry point.

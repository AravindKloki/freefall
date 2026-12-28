# Native Blender animation and render

The fixed native Blender worker now supports two general operations, independent
of desktop clicks, and does not run arbitrary user/model Python.

In Windows menu **6 → 12**, specify a trusted existing local .blend, an explicit
transform JSON plan, and a new .blend destination. Confirm CREATE. For example:

```json
{
  "version": 1,
  "object": "Camera",
  "interpolation": "LINEAR",
  "keys": [
    {"frame": 1, "location": [6,-6,3], "rotation_degrees": [67,0,45], "scale": [1,1,1]},
    {"frame": 25, "location": [5,-5,2.5], "rotation_degrees": [67,0,45], "scale": [1,1,1]}
  ]
}
```

Select an exact local mesh, camera, light, empty or curve in the active scene,
with no existing animation or constraint. Supply 2–12 ordered frame indices
within the source scene's frame range, finite local position, Euler rotation
in degrees, and positive local scale. Choose LINEAR or BEZIER interpolation.
Review the plan before rendering; a changed reviewed plan is rejected. The worker
inserts keyframes in a new verified copy, reopens it, checks all requested
transforms and (for linear interpolation) a midpoint, and verifies the original
hash did not change. It does not overwrite an animation, rewrite a rig, or
author scene-specific production choreography automatically.

In menu **6 → 13**, select a trusted .blend, exact camera, 1–90 consecutive
source frames within the active scene, draft (320×180), preview (640×360),
landscape (1280×720), vertical-preview (360×640), or vertical (720×1280), landscape-hd (1920×1080) or vertical-hd (1080×1920), 4–64
Cycles CPU samples, installed FFmpeg/FFprobe and a new output directory. Confirm
CREATE. Full-HD requires an existing authored 60 fps Blender scene and up to 180 consecutive frames; no lower-rate duplication or upscaled render. Native evaluated camera animation and object/armature animation in
trusted projects can be rendered at the source frame rate (12–60 fps) without
saving the source. It does not fabricate a 30fps animation from sparse
keyframes or change playback speed. The edit timeline can resample the verified
clip for its own output fps.

The worker disables automatic execution, sequencer, compositing/file-output
nodes, persistent render cache, stamps and multiview. Simulation-dependent
scenes (including Geometry Nodes, fluids, cloth, particles and rigid bodies)
require a separate reviewed workflow. This is not a general sandbox for hostile
project files; open only trusted selected projects. CPU denoising is enabled
only when the installed Cycles build explicitly reports OpenImageDenoise.
The initial cloud run found a build without it; feature detection avoids the
observed error and reports the real setting instead of pretending it denoised.
Use a higher reviewed sample count or a suitable renderer when noise remains.

Outputs are animation.mp4 (silent native camera render), review.json (source
hash, frame count, duration, source-rate rational, render timing, distinct
decoded pixel hashes count, uniform-frame indices, verified clip hash) and
contact.png with six actual frame samples. Exact image dimensions, consecutive
frame names, decoded pixel variation, output duration/count and whole-file
decode are checked. An entirely uniform image sequence is rejected. A static
nonuniform sequence is not claimed to be active animation. The rendered
sequence is bounded in time and disk use; failures remove partial new output.
The source and previously existing output are never overwritten.

## Reference and quality loop

Reviewed the public [bpy_skill](https://github.com/mattjamo/bpy_skill/blob/main/SKILL.md)
and [blender-agent Blender skill](https://github.com/ptrthomas/blender-agent/blob/main/.claude/skills/blender-3d/SKILL.md)
for native animation, camera and verification concepts. We use the observed
ideas of checking native geometry and image output, not their arbitrary-code
live bridges or network listener. No third-party code is vendored. The Blender
[command-line manual](https://docs.blender.org/manual/en/4.4/advanced/command_line/arguments.html)
and [Python RenderSettings reference](https://docs.blender.org/api/current/bpy.types.RenderSettings.html)
document the fixed local worker's rendering controls.

Plan independently reviewed cinematic beats, use one purposeful subject motion
and natural camera framing, render a small test to check visibility, lighting,
motion and visual quality, then render the final exact frame interval. Maintain
separate narration/audio rights and verified editorial timeline. A mechanically
valid clip is not a guarantee of professional appearance. Test real Windows
Blender installation and GPU workflow separately.

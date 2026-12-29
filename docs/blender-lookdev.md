# Native look-development copy: materials, lighting and camera

The Blender submenu **6 → 14** adds a bounded look-development recipe to a
trusted local project and produces a new verified `.blend` file. It is a
native Blender operation, not screen automation, downloaded Blender addon,
arbitrary Python or an edit to the original. The project and recipe hashes
are bound to the explicit `CREATE` approval. The existing camera-clip
workflow (6 → 13) can render the newly created camera.

Use [blender-lookdev-example.json](blender-lookdev-example.json) as a recipe
for the original **Ardent GT** template in this project (6 → 9).
From a CLI with an explicitly selected trusted Blender installation:

```sh
python -m freefall.blender_lookdev --blender BLENDER_EXE --source ORIGINAL.blend --plan docs/blender-lookdev-example.json --output NEW.blend --confirm CREATE
```

## Recipe contract

Exact root keys: `version:1`, `materials`, `lights`, `camera`, `world`.
At least one operation; camera and world can be null. No code, remote
resources, shader URLs, arbitrary node graphs or file paths. Each new
name must be distinct (maximum 60 UTF-8 bytes), and may not replace an
existing object or datablock.

- **Materials:** at most eight records, each
  `{"object":"Hero","name":"FF Copper","color":[0.35,0.075,0.025],"metallic":0.78,"roughness":0.24}`.
  The operation deliberately replaces **all material slots of the explicitly
  selected whole mesh** in the copy, with one original connected Principled
  BSDF, linear RGB, metallic/roughness controls. It copies the mesh data
  first to isolate shared meshes. Do not select a detailed multi-material
  object if you want its individual material assignments retained. No
  linked/overridden meshes, objects in multiple scenes, shape-key meshes,
  mesh animation or geometry-node modifiers. Geometry and UV metrics are
  bounded before applying the recipe; no destructive transformation.
- **Area lights:** at most four new disk area lights with exact
  `name`, `location`, `target` (world coordinates), `color` (linear RGB),
  `power` (Blender W), `size` (scene units). Existing lights are never
  silently removed or modified. Choose values appropriate to scene scale.
- **Camera:** an optional new perspective camera with exact `name`,
  `location`, `target`, `lens_mm` (18–200 mm). It becomes the active
  scene camera in the copy. Local forward axis -Z is aimed at the declared
  world-space target (not automatic subject framing or scene camera
  marker/keyframe editing).
- **World:** an optional new connected Background world with `name`,
  `color`, `strength` (0–5). The old world's data is not edited.
  Existing environment maps are not automatically recreated.
- Refuses name collisions, unknown fields, over-limit coordinates (±10,000),
  coincident camera/light targets, and nonfinite/out-of-range values. Source
  scene maximum 1,000 objects/2,048 material slots. Per-target geometry hashing
  is capped (400k vertices/faces, 1.6M edges/loops, eight UV layers).

## Verification

A fixed native Blender process starts with factory settings and scripts
disabled, reads the trusted source, records existing object identity,
transforms, material-slot names and targeted mesh positions/topology/UV data,
isolates the selected mesh data, saves an exclusively staged copy and
reopens it in a second native process. Output is only published if the
verified source hash is unchanged; all old object transforms/render visibility
and all unselected data/slot assignments match; targets' geometry/UV
fingerprints match; the new shader output links, material values, light
settings and camera/world/aim values match. No replace of existing output,
no network, no execution of third-party or model-provided scripts.

This is a **stored geometry and declared look audit**, not verification of
all evaluated modifier, animation, normal/color attributes, external asset,
material visual, physics, target-engine or professional production quality.

Reference: [Blender Native Material API](https://docs.blender.org/api/4.3/bpy.types.Material.html),
[AreaLight API](https://docs.blender.org/api/4.3/bpy.types.AreaLight.html),
[Mathutils orientation](https://docs.blender.org/api/4.3/mathutils.html).
The community [MCP for Blender](https://github.com/ahujasid/mcp-for-blender/tree/ed60f22a78d1a30e57178622092dcb6bda0fa9e6)
GPL-3.0 README was reviewed for the concept of native scene creation and
manipulation; no addon, installer, source code or arbitrary execution
endpoint imported. These fixed operations use Blender's own API.

Cloud Blender 4.3.2 update 46: actual approved example against the previously
built original Ardent GT (174 scene objects), five separate metallic paint
replacements, two new area lights, one new 52 mm camera and a new solid
world. Reopened actual 177-object copy; verified all five targeted geometry
and UV hashes and 169 other object data/material/transform receipts,
camera/light alignment dot > 0.99999. Shared-mesh fixture also proved that
an unselected object retains its original material and data when another
instance is recolored; existing occupied target and collision rejected.

Original SHA-256:
`2ca01055e07081d6d35dd40881f061dd1851cae10495b8e28b4bfde476dd738a`.
Plan SHA-256:
`ef4ea915b9c4fcfc564e48f0699688961c42145ed6b3215f70880703eb439bf6`.
Copy SHA-256:
`753bd95e6ede1f7eb62ec36745b47f67e94ed7fb492ea3259521e515ea58812b`.
Actual 640×360 Cycles CPU frame, 16 samples, 12.743 s cloud with concurrent
tests; a visibly noisy preview due to this Blender build lacking CPU
denoising. A visual refinement render is separately measured. Native
Windows Blender 5.x and Unreal/Unity import are not certified by this.

Refinement: the same saved copy and camera rendered at 64 samples and
640×360 in 44.078 s. Final frame SHA-256:
`2d7c99978c3304d35a41dc784aab64f1f772cff0c9276ea32bff917c15537c4a`.
Visual contact check shows reduced noise and correct teal body panels,
although bright hood and glass highlights remain; not a final production
render. A localized high-frequency luminance proxy (RMS residual to a 5×5
box blur, floor rectangle x=525..619, y=260..329) dropped from 2.493 to
1.069 on the same view, not a general image-quality score. Cloud timings
were under different concurrent load; the higher sample count is a quality
choice, not a claimed wall-clock optimization.

56 distinct scoped tests passed (54 look-development/Windows workflow/native
animation regressions, nine passing subtests, plus source-hash/cancel and
actual same-object-in-multiple-scenes rejection tests). Original hashes
remained unchanged. Ruff and staged diff review passed.

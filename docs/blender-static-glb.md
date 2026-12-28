# Native verified static GLB handoff

Use Blender submenu **6 → 15** to select a trusted local project and a
reviewed static export recipe. The existing project is never saved or
overwritten. The program invokes Blender's native GLB exporter in a
temporary isolated process, checks the generated GLB's metadata and independently
reimports it in a second factory-startup Blender process before publishing
a fresh output file. This is an asset handoff, not proof of runtime readiness
in Unreal Engine, Unity, Chaos or any renderer.

## Use

A recipe has exactly `version:1`, `objects` (1–16 unique names of local
visible mesh objects) and `metres_per_unit` (explicit scale, 0.0001–100).
For a Blender scene with metric/imperial units the declaration must match its
scale length; for a unitless scene the operator explicitly declares the
conversion. Blender world transforms are flattened to independent objects
and converted to metre units, retaining world-space pivots and dimensions.
Names must be exact. Parent hierarchy, rigs, animation, simulation and
arbitrary modifiers are not exported by this first static workflow.

`docs/blender-static-glb-example.json` selects **only four** outer panels
(Hood, Trunk, Door_L, Door_R) in the original Ardent Ocean look-development
copy from update 46, not the complete vehicle (body Boolean recess and
other parts deliberately excluded). From a machine with trusted Blender:

```sh
python -m freefall.blender_glb --blender BLENDER_EXE --source SOURCE.blend --plan docs/blender-static-glb-example.json --output NEW.glb --confirm EXPORT
```

The Windows submenu binds both reviewed source and recipe SHA-256 to the
explicit `EXPORT` action. The CLI uses the explicitly selected current
files. No arbitrary scripts or external file paths are accepted by the
recipe. Native Blender preferences are isolated and automatic scripts are
disabled. Use trusted original projects; native parsing is not a sandbox for
untrusted files.

## Supported boundaries

- Local static geometry only; maximum 200k source vertices/600k loops per
  mesh, 400k total evaluated triangles, maximum two UV sets. Only
  Triangulate and Weighted Normal modifiers (maximum two) can be evaluated.
  Reject linked/overridden objects, animated/constrained ancestors, shape
  keys, mirrored/singular/sheared transforms, hidden or loose geometry,
  degenerate faces, simulation/armatures/Boolean/geometry nodes. The existing
  fixed car-rig preparation workflow is separate.
- Every triangle needs a local Principled PBR material with connected active
  output. Constant base color/metallic/roughness, or a single directly
  connected **packed sRGB PNG/JPEG base-color texture** with implicit UV,
  max 2048×2048 and 8 MiB each, 32 MiB aggregate. Reject external images,
  animated/layered/transparent/emissive materials, object-level material
  overrides, linked non-base-color sockets and unsupported shader graphs.
  No texture downloads or automatic baking. Other material features require
  separate review.
- Explicit selected objects only. No cameras, lights, parent nodes,
  skins/animations, external resource URIs, missing names, unexpected nodes,
  nontriangle primitives, required extensions or custom properties. The
  uncompressed binary GLB embeds its buffers and images. No network operation.
- Roundtrip checks: per-object triangle counts, UV set count and UV min/max
  and mean across triangle corners, metre-space bounds and pivots, surface
  area and mean triangle centroid, per-material triangle assignment counts,
  used PBR material values and packed image dimensions. Metadata triangle
  counts agree with native geometry. These are aggregate equivalence checks,
  **not exact per-vertex/UV/normal or texture-pixel fidelity**, artistic
  approval, performance or collision/physics checks.

Source references: [Blender 4.3 glTF export/import](https://docs.blender.org/manual/en/4.3/addons/import_export/scene_gltf2.html),
[Khronos glTF 2.0 specification](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html)
(metre units and GLB container). Reviewed [glTF Transform](https://github.com/donmccurdy/glTF-Transform/tree/c5cfdeb0d57162b4d920104d2e8c203331f2810b)
README and LICENSE.md (MIT), reproducible offline model processing concept.
No glTF Transform runtime/source or compression imported. Actual native
export uses Blender's own exporter and importer, not a fabricated file.

## Actual cloud check

Update 47, 29 December 2026, Blender 4.3.2: actual four named metallic
Ardent Ocean panels exported and independently reimported: 5,388 triangles,
four instances/meshes, four materials/primitives, normals and UV0, no
images in this untextured panel example, zero external resources, skins or
animations. File 123,436 bytes. Two initial identical exports (9.246 s for
the repeat including native reimport), followed by the added UV aggregate
verification in the final pass. Source not replaced. This is not whole-car
optimization or a target-engine test.

Source SHA-256:
`753bd95e6ede1f7eb62ec36745b47f67e94ed7fb492ea3259521e515ea58812b`.
Plan SHA-256:
`97efe8c8571a628ec0fe72644ebcdff1638a6ec182751510470e550136fcc804`.
GLB SHA-256:
`7f46ab41019c0cb801f046217c2da502ae7a72b6fe5f626d542c23ea13b01827`.

A separate real Blender fixture exported two textured/solid cubes, with a
static parent and centimetre-scale project, explicit conversion to metres,
triangulation modifier, 24 triangles, discarded parent and camera, and
an original packed 8×8 PNG texture whose external file was removed. The
imported pivot is (1.5, 2, 0) metres, image dimensions and declared
material values matched, and all selected aggregate geometry checks passed.
No native Windows Blender 5.x or actual game-engine import completed.

Final UV-aggregate-verified export remained byte-identical to both initial
exports. 43 scoped native GLB/metadata/Windows workflow tests and nine
subtests passed; actual unsupported subdivision modifier, unpacked external
texture and mismatched scene unit declarations were refused without
publishing an output. Hash-bound source/recipe changes, cancel, existing
destination and unexpected container nodes/URIs tested. Ruff and diff checks
passed.

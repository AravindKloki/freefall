# Surface and asset quality gates

Do not equate greater triangle count with a better vehicle.

## Surface and visual inspection

1. Freeze package dimensions. Establish wheel arcs, beltline, hood crown,
   shoulder, roof and DLO in same-scale orthographic views. Compare reference
   and original silhouette at matching wheelbase and camera.
2. Construct editable longitudinal and cross-car sections before trim. Check
   crown, arch transitions, roof, fascia and shoulder for pinching, unwanted
   facets or lumpy curvature. Preserve deliberate creases and shutlines.
3. Inspect neutral studio material with long reflected light strips, rotating
   camera and lights. Unwanted reflection kinks reveal potential curvature
   issues; visual smoothness does not certify mathematical continuity.
   Improve base section shape and edge flow before adding subdivisions.
4. Verify independent hood, doors, boot, glazing, wheel arches and believable
   panel gaps in closed and open poses. Inspect interior and underside;
   don't hide geometry holes behind dark materials.
5. Keep an editable high-detail master and separate game mesh. Retain
   silhouette/feature edges, bake small detail where appropriate, and use
   original or licensed textures. Inspect texture seams, texel density,
   shading normals and UV overlap where prohibited.

## Technical regression

Windows menu 6 → 11 audits an exact named mesh (e.g. ArdentGT_LOD0);
blank input includes all active-scene mesh objects, including hidden LODs,
studio and collision meshes. Counts refer to stored geometry before
modifiers, not render instances or draw calls. Original SHA-256 is checked.

Record baseline scope and triangle count, shared geometry, edge incidence,
collapsed and very thin triangles, material assignment, degeneracy in each
UV layer, and vertex-group weights for a single armature. Boundary edges can
be intentional. A nonzero UV area doesn't ensure correct textures. Inspect
the affected region; repair only demonstrated defects in a new copy. Re-run
the same audit and render views; check for previously passing regressions.
For Ardent, the UV0 fallback copies valid packed UV1 onto collapsed triangles
without changing valid original UVs; new seams still need visual review.
Screen for float32 V-axis inversion collapse and verify an actual GLB
export/reimport; Blender alone can miss a two-way conversion defect.

## Unreal acceptance

1. Import skeletal FBX and each LOD into a scratch Unreal project. Compare
   units, orientation, wheel/panel bone positions, materials, UVs, normals
   and skeleton to the Blender report. Check importer warnings and rebind
   materials that don't transfer.
2. Configure Physics Asset, wheel classes, bone names, radius in centimeters,
   width, suspension, drive/steer/brake assignments and animation Blueprint
   for the chosen Chaos vehicle system. Collision reference geometry alone
   isn't an accepted Physics Asset.
3. Drive a controlled test course. Observe suspension, steering, braking,
   collisions, spin, panels and LOD switching. Profile CPU/GPU frame timing,
   memory and draw calls in representative traffic, not just a studio scene.
   Set separate hero and traffic budgets for the target hardware; never infer
   FPS from triangles alone.
4. Record engine/build version, machine, scene, settings and failures. Do not
   report Windows/Unreal success until it actually runs there.

## Sources reviewed

- [Blender mesh API](https://docs.blender.org/api/current/bpy.types.Mesh.html) — face corners, UV layers and triangle tessellation for auditing.
- [Blender mesh structure](https://docs.blender.org/manual/en/4.2/modeling/meshes/structure.html) — topology, edge loops, smooth and custom normals.
- [Blender 4.3 lighting](https://docs.blender.org/manual/en/4.3/editors/preferences/lights.html) — studio, MatCap and HDRI lighting options.
- [Epic skeletal mesh FBX pipeline](https://dev.epicgames.com/documentation/unreal-engine/fbx-skeletal-mesh-pipeline-in-unreal-engine) — rig, material, UV and LOD import.
- [Epic vehicle art setup](https://dev.epicgames.com/documentation/en-us/unreal-engine/vehicle-art-setup-in-unreal-engine) and [Chaos setup](https://dev.epicgames.com/documentation/en-us/unreal-engine/how-to-set-up-vehicles-in-unreal-engine) — physics asset, wheel config and animation.

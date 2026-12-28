# Sora 98 | Native Blender vehicle pipeline benchmark

This is an original 1990s-inspired OEM coupe with silver metallic paint, recessed headlamp housings, separately modeled transmissive glass, a visible basic RHD interior, matching wheel wells, five-spoke alloy wheels and brake rotors.

The Windows workflow menu has two fixed, local operations:

- 6 → 4, CREATE: create Sora 98 in a new Blender project.
- 6 → 5, PREPARE: select that trusted Sora 98 source and a new output .blend. Prepare a separate production candidate, verify the source hash and reopen the result. No overwrite, no arbitrary user/model Python, no hosted service, and no edits to the existing source.

Preparation evaluates and triangulates the asset, removes zero-area geometry, packs UV0, creates progressively simplified LODs, rigidly binds parts to one root and four wheel bones, then checks finite coordinates, in-range UVs, nonzero triangle area, single normalized vertex weights, descending LOD counts and six collision reference meshes. A real pose test rotates/steers the left front wheel and checks the other geometry does not move. The prepared mesh faces +X and is Z-up, in meters.

Observed Blender 4.3.2 result, after refinement:
- 98,766 / 54,320 / 24,690 triangles for LOD0/1/2.
- Zero detected degenerate geometry and UV triangles on all three LODs.
- Five bones, 16 material slots, six collision references.
- 4.476 x 1.969 x 1.341 m including mirrors, 2.61 m wheelbase, 0.316 m tire radius.
- Pose test: 0.216633 m maximum motion of the selected wheel, 0.000000 m maximum motion of other vertices.
- Skeletal FBX LODs reimported independently into factory-empty Blender scenes with matching triangle counts and normalized weights. Uncompressed skeletal GLB also reimported with matching triangle count after ignoring the importer's bone-display mesh; GLB JSON includes transmission material extension. Collision FBX reimported as six meshes. Exports and renders used native Blender API directly, not yet a dedicated Freefall export menu.

Guidance: pinned Blender Python, game-asset pipeline, realistic graphics, design concepts, verification and debugging references in the assistant skill catalog. No downloaded brand or geometry, no paid service, no external provider. Use a real Unreal import and Chaos vehicle test before calling it production-ready in Unreal. The supplied collision reference meshes are not a configured Unreal Physics Asset. UVs are automatically packed (LOD-specific repacking if simplification damages UVs), not a hand-authored shared texture atlas; PBR base materials are editable. No Unreal material graph, Chaos setup, in-engine frame-rate measurement or artist acceptance is claimed. Keep this model isolated from the user's existing racing project until approved.

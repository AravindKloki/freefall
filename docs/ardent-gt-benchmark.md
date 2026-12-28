# Ardent GT | package-led original vehicle benchmark

Ardent GT is the next original FR near-production-style design from the automotive workflow, using the fixed metric hard-point example rather than the earlier Sora body. Broad real-world GT design principles inform the silhouette; no uploaded commercial model geometry, texture or badge is used.

## Native Freefall entry points

- Windows menu 6 → 9: CREATE in a fresh Blender project. Fixed package is validated before model generation. The model is reopened, wheel centers are checked against package coordinates, and the main-shell/tire surface intersections are checked at sixteen sample poses before publishing.
- Windows menu 6 → 10: PREPARE into a new project from the trusted original Ardent source. Source hash is preserved. Evaluated geometry is optimized by component, joined per LOD, and rigidly skinned to root, four wheel bones and hood/trunk/two door bones. The four authored texture maps retain their texture UVs, and a separate auto-packed UV layer is generated for each LOD. Six chassis/cabin/wheel collision reference meshes are included. Actual rigid wheel/panel pose tests, descending LOD counts, finite coordinates, zero degenerate geometry and packed UV triangles are checked after reopening.

## Observed cloud Blender 4.3.2 benchmark

- Nominal body package 4800 mm length, 1880 mm body width excluding mirrors, 1370 mm roof. 2760 mm wheelbase, 1620/1610 mm tracks, 678.6/668.1 mm tire diameters, actual wheel positions matched within numerical precision. Prepared exterior includes mirrors and projected lip, measured overall 4.8025 × 2.1994 × 1.3701 m; do not conflate overall extremities with nominal envelope.
- Original formed hood with twin power ridges and actual extractor apertures; separate door/trunk/hood, door glass and mounted mirrors, original recessed projector lamps, grille and tail pattern, wheel/brake details, basic cabin and engine bay. Four original embedded texture images.
- Prepared LODs 34,950 / 20,270 / 10,134 triangles, 17 material slots, zero detected zero-area geometry and packed UV triangles; all vertices rigidly bound. Nine bones and six collision reference meshes. Wheel, bonnet, trunk and left door pose tests move only their assigned vertices.
- At zero/±30-degree front steer and 0/50 mm jounce samples, the source main shell and tire surfaces have zero detected intersections; rear straight/jounce samples also passed. The bounding package still flags possible lateral outer-envelope projection; no continuous steering/suspension, clearance to all parts or Chaos physics is certified.
- The model is an original game asset candidate, not an actual engineered or homologated vehicle. Exact visual likeness is not claimed. Actual Unreal import, Chaos setup, real-time frame-rate checks, texture/UV art direction and project acceptance remain pending.

Native Freefall creation/preparation are fixed supported workflows, not a generic arbitrary CAD model generator. Render/export verification can use Blender's native API separately, with actual evidence.

Final visual QA corrected the rear number-plate pocket, trimmed the front lip and corrected glazing/roof outward normals. Reopening the final source and prepared project validated the revised geometry and position checks. Source model and prepared output remain separately editable; no user's existing project is changed.

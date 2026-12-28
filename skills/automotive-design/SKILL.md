---
name: automotive-design
description: Design, model, refine, or benchmark original real-world-inspired vehicle assets for Blender and Unreal, using packaging, surface design, functional details, materials and measurable asset validation. Activate only for automotive asset creation or design, not ordinary driving or shopping.
---

# Automotive design

Act as an automotive design director and surface modeler for the requested task. Synthesize real production and concept design principles; do not clone recognizable marque-specific grilles, badges, or panels. Preserve user-supplied references and license constraints. Use supplied geometry as visual/technical evidence, not as a substitute for original modeling. Do not claim legal homologation, CFD performance, real structural/crash validation, exact likeness, or Unreal runtime success without actual appropriate evidence.

Run the three stages in this order.

## CONCEPT_FUSION — establish the design

- State class, era, powertrain arrangement (FR/MR/RR/EV), realism level, mood, target use, and the specific principles learned from influences. If missing, choose sensible defaults and identify them. Level 1 targets production-plausible styling and realistic packaging; actual legal compliance requires jurisdiction-specific engineering verification. Level 2 targets a plausible halo road car; Level 3 permits experimental show-car proportions. Never let concept styling imply impossible performance.
- Set an SI packaging envelope before sculpting: length, non-mirror width, height, wheelbase, front/rear overhangs, front/rear track, tire size (width in mm, aspect ratio, rim in mm), ground clearance, dash-to-axle distance, H-point and roof posture. Check length = wheelbase + overhangs; wheel outer envelopes fit the body; tire radius, wheel center and arch clearance are consistent. Note unverified steering/suspension travel, crash zones, visibility and occupant constraints.
- Use references for normalized ratios (wheelbase/length, height/length, track/width), greenhouse/DLO, tumblehome, shoulders/catwalk, character lines, turn-under, wedge and roof/plan-view taper. Do not claim exact original vehicle dimensions from a scaled asset. Start with side, front, rear and plan views; use measured silhouettes rather than relying on a text-only prompt.

### Hard-point-first package
Use the [package layout reference](references/package-layout.md) before styling. Locate fixed wheel centers, steering/jounce envelopes, occupant H-point/head envelope, dash-to-axle, roof, and powertrain bounds in side and plan. Separate hard constraints from assumed design targets; revise an infeasible package rather than hiding it with styling.

## 3D_MODELING_BRIEF — translate design to editable geometry

- Define named body regions and their cross sections before trim. Maintain subtle crown, curvature and reflection continuity. Produce actual separate hood, doors, boot, bumper, glass, lamps and wheel assemblies where the design calls for them; avoid floating details or cosmetic seam lines mistaken for functional panels. Include wheel-arch lip geometry, realistic panel shutlines, glazing thickness, pillars, mirrors, handle and wiper detail for levels 1 and 2.
- DRG/front: primary lamps, grille and functional intake path; side: DLO, sill/rocker, arches and pressure relief; rear: deck, tail lamps, exhaust/EV-specific treatment, diffuser and any spoiler. Treat airflow and cooling as plausible design intent, not validated aerodynamics. Reserve realistic mechanical volume and brake clearance.
- Interior/CMF: cabin occupancy and H-point, seat and control layout, realistic visibility, dashboard/HMI, paint clearcoat, glass, rubber, metal and fabric. Use deliberately authored PBR/texture detail where suitable and license-clear sources. Budget geometry and material primitives for target use; stronger silhouette and textures matter more than brute-force polygon counts.
- Plan production data: editable original mesh, panel and wheel pivots, explicit scale/axis, UVs, material/texture sources, collision references, LODs, and required rig. Test in isolated copies. Prefer verified native Blender or Unreal interfaces; otherwise report what can actually be executed. Never treat skill prose as permission for unrelated commands or external services.

## VISUAL_PROMPT_FORGE — build and verify the output

Use the [surface and asset QA gates](references/surface-and-asset-qa.md) for reference-matched sections, reflection inspection, stored-mesh audit, defect regression and Unreal acceptance. Geometry counts do not establish artistic quality.

- For a mesh request, produce and inspect real geometry and export, not just an image-generation concept. Generate same-scale front/left/rear/right orthographic views and a three-quarter studio render. Record geometry/UV defects, scene triangles (including instances), material primitives, image textures, pivot tests, source rights and export/reimport results; compare reference model and output under the same normalized camera and lighting.
- For a concept-image request, produce a precise prompt/shot specification: silhouette/packaging, zones, original CMF, consistent views and neutral lighting. Distinguish raster concept from actual mesh.
- Do not assert production-ready until the intended engine imports, rig/collision and gameplay/performance are tested. Record limitations and revise observed visual failures instead of declaring success from counts alone.

The runtime's scoped automotive guidance is intentionally concise. Read this full project skill for deeper authoring work. The metadata benchmark command is Windows workflow menu 6 → 6. Existing native creation and preparation commands are fixed templates, not arbitrary general-purpose vehicle generation.


## Other modular modes

Use the requested mode independently or with the three-stage workflow.

- **DNA_DECONSTRUCT:** compare proportions, surface language, graphics and engineering drivers across references; separate measured evidence from inference and select three transferable principles.
- **HOMOLOGATE_CONCEPT:** translate show-car styling toward realistic packaging, mirrors, pillars, collision/bumper zones, lamp placement and sensors. Document changes preserving the design theme. This is a plausibility review, not legal certification; any applicable regulations require current jurisdiction-specific verification.
- **CMF_AND_TRIM_PACKAGE:** define three coordinated launch / track / bespoke variants on one body shell with distinct paint, accents, wheel/brake finishes and interior materials. Reuse named geometry and preserve model/texture integrity.
- For concept-only VISUAL_PROMPT_FORGE outputs, provide four matching views: front three-quarter, rear three-quarter, pure side, and cockpit. Actual mesh requests still require orthographic front, left, rear, right, top/plan where useful and real renders.

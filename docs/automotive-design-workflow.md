# Automotive design workflow for Freefall

The project-specific [automotive-design skill](../skills/automotive-design/SKILL.md) encodes the design methodology supplied for this build. The planner's context receives concise scoped instructions from the **current user task only**, not from a screenshot, web page, app text or downloaded skill. Use the explicit prefix `automotive-design:` or a recognizable automotive mesh/concept request. This is instruction routing, not neural model training and not a generic arbitrary 3D generator. No existing app safety/consent gate is changed.

Use Windows menu 6 → 7 to validate a bounded local metric packaging JSON (read-only). The validator checks length, wheelbase and overhang consistency, body envelope and tire diameters, and reports ratios. These are basic design-envelope checks, not mechanical engineering, suspension travel, homologation or collision certification.

## Example design brief: Ardent GT (original design target, not yet a modeled vehicle)

### CONCEPT_FUSION
- Class: front-engine rear-drive GT sports coupe. Level 2: near-production / halo. Contemporary interpretation of the early-2010s muscular GT stance, designed for a racing game. Reference principles: long hood and cab-rearward stance, pronounced rear haunch, separate OEM body panels, dark window surround, shared wheel design and texture-led detail. Original DRG and tail graphics; no copied badges or grille.
- Packaging: [metric envelope JSON](vehicle-packaging-example.json), all dimensions design assumptions, not measured real-car specs. Length 4800 mm, width 1880 mm excluding mirrors, height 1370 mm, wheelbase 2760 mm, 1000/1040 mm front/rear overhang, 1620/1610 mm tracks. Front 245/40 on 482.6 mm rim = 678.6 mm OD; rear 265/35 on 482.6 mm rim = 668.1 mm OD; 120 mm ground clearance. Target dash-to-axle 640 mm, subject to engine and occupant packaging checks. Three-box cab-rearward posture.

### 3D_MODELING_BRIEF
- Front: crowned hood with paired shallow power bulges, original horizontally split lamp signature with recessed housings, radiator inlet below bumper beam zone, brake duct apertures. Center grille geometry original; use licensed or authored mesh texture detail.
- Side: tapered DLO and realistic A/B/C pillars, controlled tumblehome, shoulder/catwalk above flush arch lips, single character line into muscular rear haunch; rocker turn-under and physical panel shutlines. Hood, front/rear bumper, doors, trunk, glazing and wheel assemblies distinct with modeled pivot centers. Allow wheel steering/suspension envelopes; verify using actual mesh.
- Rear: broad deck and subtle integrated ducktail, original three-segment horizontal lamp motif, underbody/diffuser appearance around exhaust apertures. Plan roof crown and plan-view taper, visibility, glass thickness and seals.
- Mechanicals: plausible grille-to-radiator path, brake cooling and underfloor clearance. Do not quote drag coefficient or downforce without CFD/testing. Interior: 2+2 seats, low H-point, visible analog/digital cluster, wheel, center console, seat fabric and controls. Original silver-gray metallic clearcoat, smoked clear glazing, satin dark trim, machined wheel alloy.
- Game asset: UV/texture authored detail, original geometry, separate pivots for body panels and wheels, targeted traffic/hero budgets, clean geometry and collision/LOD/rig checks. Reference triangle budget is a comparison metric, not a guarantee of frame rate.

### VISUAL_PROMPT_FORGE
Original unbranded near-production FR GT coupe, three-box cab-rearward, 4800 x 1880 x 1370 mm, 2760 mm wheelbase, muscular rear shoulders and subtle crown, original horizontal lamp graphics, recessed headlamp housing, restrained ducktail, separate bumper/hood/door/trunk seams, realistic glazing and flush wheel arches, satin charcoal trims, metallic silver finish. Orthographic front/left/rear/right same scale, slightly elevated neutral studio plus three-quarter perspective, soft lighting that shows surface curvature, no distorted reflections. Mesh request requires actual geometry and visual validation, not just this prompt.

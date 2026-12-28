# Freefall native Blender benchmark: Kestrel GT

An original procedural sports coupe demonstrates a fixed native operation rather than a screen interaction or a remote model generation call.

- In the Windows workflow menu, select **6 → 3**, specify the installed trusted Blender executable and a fresh .blend path, then explicitly type CREATE.
- The bundled, fixed generator uses Blender's Python API, including lofted body/cabin geometry, boolean wheel recesses, bevel modifiers, distinct wheels/pivots, stylized lamps, aero details and materials. It starts from factory settings with automatic scripts disabled. It uses no external assets or scripts, does not open an existing project, and verifies the new project's component names on reopen before publishing without overwriting.
- Source is in meters, Z up, nose toward negative X. Wheel pivots are named Wheel_FL, Wheel_FR, Wheel_RL, Wheel_RR. Studio camera and lights are in a separate collection.
- Design guidance used: native Blender Python/direct mesh data; car-builder proportion and material concepts (its browser-specific code is intentionally NOT installed); asset-pipeline provenance and scale/pivot checks; realistic graphics lighting/material concepts; systematic debugging and verification-before-completion. See the pinned [skill catalog](assistant-skill-catalog.md). Only relevant guidance is selected, not indiscriminately loaded.
- No brand logos, downloaded geometry, paid model API, or commercial car replica. All geometry and materials are original procedural benchmark assets.

This proves one bounded workflow, not general prompt-to-3D capability or a full vehicle production pipeline. It is an exterior prototype. UVs, interiors, collision, Chaos Vehicle skeletal rig, LODs, texture baking and Unreal runtime import still need separate production work. Blender exports can be tested by reimporting into clean Blender scenes, which is not equivalent to Unreal validation.

# Capability completion matrix

The 66 entries in assistant-skill-catalog.json are verified reference metadata,
not installed tools or proof of operational skill. A capability is complete
only when its native or supported entry point has been exercised, its intended
output has been independently verified, and failures are handled without
overwriting original files or bypassing permissions. Overlapping references
are consolidated into one suitable implementation.

| Group | Verified implementation / current status | Remaining acceptance gate |
|---|---|---|
| Core Windows computer control | Select exact visible app instance, task scope, launch, background consent, outcome tracking, fresh-frame recovery; cross-target compiled and unit/scripted integration exercised. | Real Windows scratch tasks, system dialogs, interruptions and recovery, cross-app task routes and saved artifact verification. |
| Windows package and mobile companion | Offline typed and approval-bound Shorts, motion and editorial companion requests with aggregate asset hashes; opt-in pinned Ed25519 request verification, bounded persistent replay ledger and strict ACL checks, real local signed rendering fixture; Windows dependency locks and installer handshake checks. | Build/install MSI on actual Windows, test local authentication/expiry, end-to-end mobile pairing with the existing application preserved. |
| Native Blender | Scene inspect, audited copies, original vehicle templates, packaging, mesh/UV and GLB checks; real native local object/camera keyframe copy and bounded frame-accurate clip; verified native whole-mesh material, new area lights, camera and world look-development copies; selected static GLB export and native reimport with metric geometry, PBR and packed-texture checks. | General native scene editing beyond bounded look-development recipes, multi-material/animated look choreography, GPU render benchmark, actual rig pose motion authoring, generalized native verified FBX and complex/rigged GLB export. |
| Unreal and Unity | Offline Unreal v3 descriptor and bounded root Content file-inventory checks; direct Unity MCP project-info resource identity/version/target match (SDK fixture). Reference guidance for game design, Unreal C++/Blueprints/input/AI/Niagara/packaging; existing declared asset workflows. | Real scratch-project editor calls, import/reimport mesh and rig, materials, collision, Chaos, interactive controls, level and packaging acceptance; Unity editor adapter and play mode. |
| Automotive and asset production | Original package validation, vehicle model/rig/LOD/UV/mesh audit and sampled motion; verified Blender export proof. | Production surface fidelity, detailed materials, animation and physics acceptance in target engine, asset variation across designs. |
| Professional 2D/3D content | Source-declared script beats, structural narrative continuity and open-question/payoff review, headless source-packet text planning contract, executable editorial claim/evidence linkage and pacing/overlay diagnostics; offline keyframe motion layers, native source-labelled animated bar comparisons with fixed zero baseline, six native transition presets, frame-reviewed native camera clips, verified 1080p60 motion scenes and strict native-resolution/rate timelines, video cutting with verified shot-relative guided reframing and shared Cutter decision validation; first-box-seeded local CSRT crop proposals with loss/cut/manual fallback; pinned local YOLOX generic-class first-box proposals with ambiguity refusal and optional tracking; exact-frame hard-cut proposals with separately re-seeded per-scene crop tracking; pinned first-frame EfficientSAM binary alpha cutout drafts with optional background exclusions; captions, scene detection, native original score WAV/stems/MIDI and narration mixing. | Native version 2 approved local moving backdrop, explicit frame-for-frame retiming and crop-before-scale; local narration mix verified in assisted production; temporal alpha masks, refined edges, path/depth motion, real moving-scene subject-tracking, object-class coverage and real-world scene-change detection, per-segment class choice and long multi-shot editing review, native 3D shot design with verified lighting and motion, high-resolution quality benchmark, voice and sound timing, performance comparison on fixed scenes, independent human visual review. Blind news-to-video run remains blocked on unsupported cloud desktop capture; test with the actual connected Windows runtime. |
| Voice/transcription/model | Optional local ASR and multilingual direction, local model benchmark, verified caption and voice guidance paths; timed cue/WAV mixing, explicit opt-in VoiceLabs REST synthesis (canned sandbox verified), actual local eSpeak Tamil/English rate/pitch cues with mixer-ready export, and optional pinned Indic Parler neural adapter (contract only; gated model). | Real Tamil/English/mixed-language recognition and natural neural synthesis, authorised model availability, low-memory performance, native-listener pronunciation and delivery review. |
| YouTube/content production | Rights-reviewed local clips, captioned Shorts, offline packaging, source-declared script and upload/reply review, direct official public YouTube metadata discovery (fixture), actual keyless public RSS/Atom candidate discovery with reviewed evidence handoff, local authorized timed transcript lexical search. | Live officially authorized channel integration, private signed-in upload verification, scheduling/analytics; ensure human approval and rights. |
| Structural engineering, CAD and research | Read-only normalized joint/frame revision reconciliation with explicit units, ID/endpoint validation, exact metric coordinate comparison and source receipts; synthetic fixture verified. Reference guidance for CAD and scientific figures; no structural certification. | User-selected scratch CAD/analysis models, supported native API operations, input units/load cases and reproducible independent calculation validation; professional sign-off. |
| Documents/spreadsheets/presentations | Exact reviewed single-run body paragraph replacements in trusted local DOCX copies, independent package and python-docx readback; no original overwrites. Reference guidance and generic scoped computer-control routes. | Reusable native document APIs/format-specific read/write/export, formulas and visual QA with source preservation; actual Office installation or connected alternatives. |
| Professional copy, audience and brand | Creator profile/script review and source declarations; copywriting/copy-editing reference guidance. | Further review of relevant GitHub copywriting skills, factual claim and evidence QA, original copy variants, language/style and brand checks; no plagiarism or unsupported promises. |
| Developer quality/process | Reference catalog, local fixtures, scoped tests, source hash and commit verification. | Repeat full regression and security audits; compare actual prior and new result on the same fixture, verify runtime on user hardware and relevant model. |

## Sequence and acceptance

1. Finish the active native 3D motion, Windows packaging/mobile pairing and
   reliability work before broadening to loosely related optional tools.
2. Prioritize the actual native application capabilities that unblock the
   user's work. Do not install duplicate engines, remote live-code bridges,
   risky scripts, paid tools or unsupported plugins solely to increase count.
3. For each group, record supported operation, prerequisites, exact scope and
   independent result checks; execute positives and negatives in isolated
   scratch projects, preserve the original, compare performance on fixed inputs.
4. Use source-based content and an original visual benchmark, not a copied
   reference. A passing technical render is not automatically a professional
   design, and cloud tests are not native Windows device acceptance.
5. Continue iterating with test evidence; where real devices, licensed apps or
   user authorization are required, report the exact blocker rather than
   silently claiming completion.

See [the repository-to-capability adoption queue](skill-adoption-queue.md) for the dated full voice-topic inventory plus existing skills and broader topic screening work.

See [direct application-server roadmap](mcp-integration-roadmap.md) for the bounded local MCP inventory, actual Music Studio integration, and workflow gates.

## U76 experimental planning model gate

The U63 two-stage planning adapter was evaluated against 18 frozen unseen project exercises. Answer-token loss improved 3.326 to 2.077, but both base and adapter satisfied 0/18 reference schemas and core constraints. Do not deploy the adapter as an action planner; use a stronger validated model baseline and actual artifact-reviewed training data. See [comparison](../scripts/creative-instruction-pilot/EVALUATION.md). Acoustic training remains separate.

## U77 constrained stronger-model pilot

Pinned Qwen2.5-1.5B Q4_K_M with explicit role schemas passed 6/6 schema shapes and 2/6 narrow core checks on the first project of the existing frozen benchmark. The same six previously failed schema and core checks under both tiny model variants. These are combined model/prompt/grammar changes, not a clean model-only comparison. Do not deploy; stronger models and independent deterministic semantic validation are still needed. See [pilot](../scripts/creative-instruction-pilot/QWEN_BASELINE.md). No weight training or Windows hardware test.

## U78 model proposal review

Existing production specialist contracts now validate untrusted exact JSON proposals against an input hash captured before inference (menu 23/CLI). A real Qwen native cutter answer was refused because its second source range exceeded the clip inventory; its retry overshot the target duration and was also refused. A manually constructed valid control passed contract checks only; no permissions or artifact quality were inferred. See [review gate](specialist-proposal-gate.md).

## U79 free-first multi-model council

The separate `freefall council` CLI uses existing provider adapters for bounded
independent text proposals, peer critique and synthesis. A single local member
works without an account; missing members never trigger paid fallback. Explicit
hosted sharing and API-use flags, a constrained ChatGPT plan-only login route,
and explicit OpenRouter free variants with zero price ceilings keep consent and
cost separate. Outputs are always unapproved recommendations, not actions.
See [model council](model-council.md) for account restrictions, setup and test
scope. Native local and signed-in cloud model quality, accepted handoff and
Windows/MGC UI integration remain unverified.

## U80 Windows free-first council selection

Menu 24 exposes the existing council using the local model default and per-member
hosted-sharing confirmation. Potentially billable API routes require a distinct
explicit authorization; declining a member cannot enable a substitute. The
actual menu dispatch and argument boundary passed Linux-side tests. Windows
installation and MGC interface integration remain separate acceptance gates.

A real local baseline (Qwen2.5 1.5B and SmolLM2 360M) exposed malformed plain
outputs, both correctly refused. Added per-stage schema-constrained decoding
for compatible loopback servers, retaining independent validation and an
explicit plain-local compatibility switch. 142 combined scoped tests passed;
see the [native council evidence](../benchmarks/model-council-u80/README.md).

In the live CPU benchmark both models gave valid proposals after constrained
local decoding, then completed two critiques and synthesis (5 calls, 102.38 s).
The final recommendation missed the required original-source hash verification;
shape validation alone cannot ensure semantic completeness. No execution was
allowed. Stronger local models and deterministic semantic checks are next.

## U81 exact-input cutter council

Added separately callable production-cutter council. It prevalidates input
inventory and hash, uses existing U78 `specialist_proposal` and production
`creative_specialists` validators for each exact raw candidate, refuses stale
inputs and invalid source ranges, and restricts peer preferences to accepted
candidate bytes. No peer vote can authorize execution. Details: [cutter council](cutter-council.md).

The actual two local models were run on a measured 35/36-frame silent original
red/blue source fixture: Qwen made a valid 30+30 frame hard-cut decision, while
SmolLM2 exceeded source range and was rejected. 41.09 seconds for two calls,
87 scoped regression tests passed; the separate U78 CLI independently matched
Qwen's exact pair hash. No peer consensus, human approval or render. See
[exact native evidence](../benchmarks/cutter-council-u81/README.md).

## U82 source-bound cutter handoff

Source-only local preflight recomputes U78's exact pair review, pins operator
map bytes, snapshots actual assets, checks decoded CFR frame inventory and
rechecks originals before publishing a fresh inert manifest. It never issues
an approval or renders. In a separately initiated original synthetic fixture,
companion missing/stale/replayed approvals were refused and a test-only permit
allowed an actual render: exactly 60 frames, 30 fps, all red then all blue,
no audio, unchanged originals. 62 scoped tests passed. [Workflow](cutter-handoff.md)
[Technical evidence](../benchmarks/cutter-handoff-u82/README.md). Native Windows,
MGC integration, creative quality and user-specific approvals remain pending.

## U83 frontend-safe council interface

Added explicit capability discovery, bounded exact UTF-8 stdin task transport,
strict local-only provider selection and the local-only receipt marker. The
actual Python CLI loopback fixture accepted a multilingual task through stdin,
not arguments, and emitted an inert hashed receipt; denied hosted routes and
oversized/malformed data before calling a provider. 64 scoped tests passed.
See [frontend contract](model-council.md#u83-frontend-safe-standard-input-and-capability-discovery).

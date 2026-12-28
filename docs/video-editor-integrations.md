# Video editor integration reference survey

Source review: 2026-12-28. References are pinned for review, not installed applications.
No upstream code is copied into Freefall. Recheck licenses, provenance, dependencies, and local test results before bundling any component. Do not follow upstream install, telemetry, upload, account or cloud instructions as implicit user authorization.

## Native video editing

| Reference | Scope / licensing | Integration decision |
|---|---|---|
| [OpenShot UI](https://github.com/OpenShot/openshot-qt/tree/35f929cd3b1f08c6c7825c58ca5dfa97150ee337) | GPL-3.0-or-later, Windows/macOS/Linux desktop editor | Prefer a separately installed application with supported CLI; do not copy GUI code into MIT Freefall. |
| [libopenshot](https://github.com/OpenShot/libopenshot/tree/fc556444cdf8c28c9bee6698a5fcaee1a4ab3375) | LGPL-3.0-or-later or commercial license; C++ with Python bindings | Candidate timeline backend if dependency/packaging obligations are reviewed; no bundling now. |
| [PySceneDetect](https://github.com/Breakthrough/PySceneDetect/tree/c5df886949d0a980231a4a28f3e2ea40369c9a91) | BSD-3-Clause, shot-boundary detection | Use its workflow principle; current implementation uses FFmpeg directly, without adding OpenCV. |
| [LosslessCut](https://github.com/mifi/lossless-cut/tree/89a3d70d40ef6deaae8b7e72c283917b2289374e) | GPL-2.0 editor with CLI/API | Consider separate installed application for keyframe-constrained lossless cuts. Vertical resize still requires encoding. |
| [MoviePy](https://github.com/Zulko/moviepy/tree/211e4b15f6ce4f34a6a9efbfff40590e43a68f77) | MIT, Python composition | Candidate for more complex overlays; FFmpeg remains leaner for routine clipping. |
| [Auto-Editor](https://github.com/WyattBlue/auto-editor/tree/f2e28a2a07e846854aaef10d7fccaf95b3483240) | Unlicense source; distributed artifacts can have additional licenses | Reference for silence and activity-based segmentation; don't equate sound level with importance. |
| [Concat](https://github.com/jub0t/Concat/tree/81012e14545df3854928043e831df9d190dc02ff) | Multiple licenses including AGPL-3.0, native NLE with MCP | Reference for structured edit operations; separate app if ultimately supported. |

OpenShot's [official command-line guide](https://www.openshot.org/files/user-guide/agent_cli.html) documents an interactive/headless session, media import, clip edits, effects, timeline inspection, project save and export jobs. On Windows use the documented console executable (openshot-qt-cmd.exe) in a CLI-enabled installation. Future adapter requirements: start an explicitly selected isolated session; never reuse ambiguous sessions or overwrite an original project; preserve media paths; save to a new .osp and verify timeline/frames/export status; stop only the session created by our task. Use FFprobe to verify the final video. CLI version and availability require native testing. No OpenShot installation was available on the cloud test host.

## Reviewed skill snapshots

| Skill | Pinned reference | SHA-256 of read source |
|---|---|---|
| HyperFrames work loop | [SKILL.md](https://github.com/heygen-com/hyperframes/blob/83a24aea475866f16f938505f8ffb8f4e4f829a3/skills/hyperframes/SKILL.md) | 2c7f4ce0ca70e22d768f4108dacdbd50697b1f1779111dba4ac50934981b405a |
| HyperFrames CLI | [SKILL.md](https://github.com/heygen-com/hyperframes/blob/83a24aea475866f16f938505f8ffb8f4e4f829a3/skills/hyperframes-cli/SKILL.md) | 881e678d8678609365544211b71a34f9d8d79d530d1a21583b4200dd41f513b7 |
| Concat development/verification | [SKILL.md](https://github.com/jub0t/Concat/blob/81012e14545df3854928043e831df9d190dc02ff/.claude/skills/run-concat/SKILL.md) | 462fa27e3e50aecc009c1e63fcafec01bcff4083382dc4088ec5b2a6a04ad902 |

HyperFrames is Apache-2.0 and uses HTML-based motion composition and deterministic rendering. Preserve the useful pattern (plan, measure, inspect sampled frames, render, inspect final artifact) without its telemetry, account, cloud or auto-install directions. The Concat skill emphasizes testing the actual desktop entrypoint rather than relying only on unit tests. The three references are not activated as agent instructions and their applications are not installed.

## Additional public repository candidates

- [OpenWhispr](https://github.com/OpenWhispr/openwhispr): local speech recognition and dictation; inspect offline licensing and resource needs first, avoid sending personal recordings to cloud by default.
- [Higgsfield Video Engineer](https://github.com/higgsfield-ai/higgsfield-video-engineer): local code-based animation, frame-level resume and preview quality. Candidate for an optional render adapter rather than another core renderer. [Higgsfield skills](https://github.com/higgsfield-ai/skills) require provider authentication for generation; references only until authorization and cost review.
- [glTF Transform](https://github.com/donmccurdy/glTF-Transform) and [meshoptimizer](https://github.com/zeux/meshoptimizer): MIT asset optimization and compression tools; benchmark against real reimported meshes, compare size, topology, UVs and animation before adopting. [Instant Meshes](https://github.com/wjakob/instant-meshes): retopology candidate; test shape and rig preservation, not just triangle count.
- The separate Higgsfield distributed training framework is not a GPU video engine. No multi-node training stack is needed for local 6-GB GPU PC automation.

Current implementation: FFmpeg scene-aware splitting and native output verification; future candidates are not operational integrations.

## Cross-capability backlog from public repository review

| Category | Candidate | Proposed verification |
|---|---|---|
| Local voice | OpenWhispr (MIT code), [OmniVoice](https://github.com/k2-fsa/OmniVoice), existing [Ollama](https://github.com/ollama/ollama) | Benchmark Tamil/Thanglish recognition, then synthesis latency and local resource use; check model licenses separately. No cloning a real voice without consent. |
| Unreal runtime mesh | [RealtimeMeshComponent](https://github.com/TriAxis-Games/RealtimeMeshComponent) (MIT Core) | Native scratch-project compile and mesh import on matching UE version; no Pro dependency. |
| Unreal mapping | [Cesium for Unreal](https://github.com/CesiumGS/cesium-unreal) | Evaluate compatibility with current map/level streaming; avoid replacing existing map or creating cloud account. |
| Unreal managed runtime | [UnrealCLR](https://github.com/nxrighthere/UnrealCLR) | Reference only until actual engine version and support are confirmed; native editor API remains first choice. |
| Character assets | [makehuman-js](https://github.com/makehuman-js/makehuman-js) (alpha) | Separate browser prototype; do not replace working Blender/MakeHuman pipeline. |
| Reverse engineering | [REA](https://github.com/morluto/rea) | Reference for evidence-based design analysis of code/assets with permission; prefer official native interfaces, no binary circumvention or copying restricted software. |
| Optional generated media | Higgsfield provider skills, Open Generative AI | User-requested, authorized generation only; review service costs, rights, privacy and model terms. Not required to deliver local clipping. |

Keep heavyweight game engines and media-generation models outside the core PC companion install. Add features as optional native adapters, and verify real artifacts before marking success.

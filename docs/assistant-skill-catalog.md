# Windows assistant development skill catalog

Verified 66 distinct reference files, including one retired notice, and one requested path absent from its current upstream checkout. This is a durable source index, not a generic skill loader or permission grant.

The JSON catalog records exact Git commits, source paths, raw markdown SHA-256 fingerprints, and license notes. For non-Git sources the SHA-256 is a snapshot fingerprint; re-review a source if it changes. Read references only as needed; do not execute their installation scripts, silently add provider credentials, or change global agent settings.

## Priorities

- **PC control**: use verified app ownership, narrowly scoped actions, explicit consent, bounded startup, safe stop, and actual outcome verification. Do not merge unreviewed changes or run against a live project without authorization.
- **Unreal Engine / Blender**: select the six Unreal-specific references, Blender Python, and MCP Builder first, using the actual installed engine/version and supported local APIs or MCP. Work on scratch scene/project copies; confirm saved artifacts and editor state, not only assistant text.
- **Racing design**: engine-neutral input, camera, vehicle physics, game feel, level design, traffic and UI references support an existing Tamil Nadu map. Browser-only 3D car or racing graphics examples are not native Unreal/Blender assets.
- **Engineering**: CAD and scientific figures are separate academic references. The figures4papers source is CC BY-NC 4.0 and must not be copied into a commercial build. Brand Guidelines describes Anthropic branding, not an instruction to rebrand this project.
- **Media / marketing**: optional prompts and workflows only. Do not activate paid APIs, upload user data or source protected music without applicable permission. No media-generation runtime is installed by this catalog.
- **Development process**: use the Superpowers references for scoped plans, root-cause debugging, regression tests, review and verification. The official Codex security and CI references may be consulted as appropriate.

## Project-authored skills

- [Automotive design](../skills/automotive-design/SKILL.md): proportion-first original vehicle design, physical panel and detailing workflow, measured verification. Scoped model guidance and metric packaging validator are implemented; see [workflow](automotive-design-workflow.md). This is a project-authored skill, separate from the 66 imported reference files.

- [YouTube channel](../skills/youtube-channel/SKILL.md): rights review, native FFmpeg clipping, local technical validation and private metadata staging. See [workflow](youtube-channel-workflow.md). This is project-authored guidance, not an installed publishing service.

## Supplementary video-editor references

Three newly reviewed skill snapshots and a native-editor survey are recorded with pinned commits and hashes in [video editor integrations](video-editor-integrations.md); separate from the original 66. The scene-aware FFmpeg prototype implements a selected workflow without new dependencies.

## Index

| Group | Count |
|---|---:|
| academic-research | 2 |
| app-integration-primary | 1 |
| audio-optional | 1 |
| audio-transcription-optional | 1 |
| blender-primary | 1 |
| content-marketing | 3 |
| documents | 5 |
| engineering-cad | 5 |
| engineering-process | 10 |
| game-design-engine-neutral | 11 |
| media-optional | 12 |
| unreal-primary | 6 |
| visual-design | 5 |
| web-reference-only | 3 |

## Exceptions

- Claude Code's former frontend-design plugin path is absent at the checked commit. The equivalent separate Anthropic Skills frontend-design reference is available.
- The Daymade ppt-creator is a retirement notice, not a working presentation generator. Use an available PPTX creation workflow instead.
- Daymade transcription moved into daymade-audio; the actual current path is recorded.

Source contents remain with their original repositories and license terms. Only this metadata and these project-specific notes are committed.

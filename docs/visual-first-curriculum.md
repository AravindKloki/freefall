# Visual-first filmmaking and training curriculum (Update 61)

The owner's review: the U59 gear video and U60 template contact sheet looked
too much like basic scorecards. Ten layout variants are useful for supporting
graphics, **not** a reason to create every film as a title-card sequence.
The actual subject, movement, camera, action and relevant footage must carry
the narrative; type, charts and captions are supporting components. Keep
source rights/accuracy checks, original music, exact speech, and real native
60 fps verification separate. Do not train on rejected outputs.

## Owner-supplied references and what was actually inspected

| Reference | Verified scope and adaptation |
| --- | --- |
| [Tamil Blender/Seedance tutorial](https://www.youtube.com/watch?v=W7DkPHiHQvg) | Tamil auto-generated transcript examined; not the creator's actual video frames. Use editable low-complexity camera/subject blocking, timed camera route and original subject/style reference assets; distinguish spatial previs from final visual performance, verify generated motion against the plan. |
| [Tech With Tim local fine-tuning](https://www.youtube.com/watch?v=4JofSJIrjwU) | Official description/chapters recovered; transcript extraction timed out. Compare instruction tuning, LoRA/QLoRA, hardware, curated dataset, model comparison and export. Use [Unsloth official guide](https://unsloth.ai/docs/get-started/fine-tuning-llms-guide) and [PEFT LoRA](https://huggingface.co/docs/peft/package_reference/lora) as technical sources; do not mistake RAG or prompts for weight training. |
| [freeCodeCamp LLM training](https://www.youtube.com/watch?v=9Ge0sMm65jo) | [Official course overview](https://www.freecodecamp.org/news/train-your-own-llm) and [Imad's original course repository](https://github.com/ImadSaddik/Train_Your_Language_Model_Course) inspected. Distinguish tokenizer, pretraining, instruction examples and adapter tuning; don't import private chats or reuse their training data by default. |
| [Premiere Pro Tamil CLS 1–38](https://www.youtube.com/watch?v=49AgTjzK-qI) | Official chapter/description metadata reviewed, not the entire 11-hour recording. Train on edit intent, audience, organizing original assets, sequence/timebase, source selection, trims/ripple/slip, cut rhythm, transition handles, sound, color, masks and speed changes. [Premiere transition handles](https://helpx.adobe.com/premiere/desktop/add-video-effects/apply-video-transitions/video-transitions-using-clip-handles.html) and [keyframes](https://helpx.adobe.com/ca/premiere/desktop/add-video-effects/control-effects-and-transitions-using-keyframes/add-keyframes.html) verify core concepts. |
| [GFXMentor content creation playlist](https://www.youtube.com/playlist?list=PLW-zSkCnZ-gDgc_YNSC7uCaYNLoMwLPp8) | Playlist topic confirmed from public episode descriptions: audience/niche, exposure, shutter, aperture, white balance, practical light, camera presence, planning. Do not claim every episode watched. |
| [Philipp Humm storytelling playlist](https://www.youtube.com/playlist?list=PLTDvPohSybx64TpVFD6V4gz16Z36SbEJd) | Playlist identity from public descriptions. Practice concrete hooks, stakes, visual action, anticipation, change and payoff, not copying a specific speaker's stories or expressions. |
| [Motion graphics reel tutorial](https://www.youtube.com/watch?v=gU3lf2oAXRc) | Title/description confirmed; use original asset creation before composition and purposeful motion. No complete video review asserted. |
| [Dope Motions After Effects playlist](https://www.youtube.com/playlist?list=PLpWEtUjzDQ2PJtxONnqYMEnJ_au6H4aIK) | Actual playlist page titled Motion Graphics Tutorials in After Effects; item list was incompletely loaded. Study native layered motion rather than copying template designs. Adobe's [animation/keyframe curves](https://helpx.adobe.com/after-effects/desktop/animate-in-after-effects/animation-basics/animation-basics.html) and [tracked masks](https://helpx.adobe.com/after-effects/desktop/animate-in-after-effects/track-mask/rigid-mask-tracking.html) confirm relevant techniques. |

The links are curriculum/benchmark references, not a licence to scrape or
train on the creators' videos, transcripts, course files or music. Source
transcript is not committed or included in the current model dataset.
Create entirely original rights-reviewed practice materials and review actual
results. The additional resources arrived after the fixed first LoRA run
started, so they cannot be claimed as its training examples.

## New original visual-first exercises for next iteration

1. Product opening action in macro, pull-back establishing shot, matched
   moving detail, final hero reveal. One small callout at a time.
2. Fictional sports sequence: establish action before score graphic; use
   angle, match-on-action and expressive Tamil commentary.
3. Technical explanation: original low-poly previs with fixed camera IDs,
   subject blocking, lens, movement and exact intervals; then render the
   native source or use an explicitly authorized reference video model.
4. Storytelling: familiar setting, visible change, emotional payoff and a
   deliberately quiet beat; show the change rather than explain in cards.
5. Motion design: foreground/background masks, track subject motion,
   independently eased layer transforms, timing based on visual beats,
   typographic hierarchy and controlled choreography.
6. Editing/voice/music: coherent audio cues over relevant B-roll, source
   speech and factual claims preserved, dry voice, original supporting
   score, no music masking narration, exact timing, native 1080p60 output.
7. Reviewer: compare shots against intent, check if captions obscure the
   subject, flag repetitive card shots, irrelevant B-roll, poor masking,
   reverb, weak pacing, axis/continuity or unsupported claims. Record
   real human judgments; no scores derived only from prompts.

## Integration status and boundaries

- The [official Blender MCP server](https://www.blender.org/lab/mcp-server/)
  allows arbitrary generated Python execution and explicitly warns about
  data loss/exfiltration. Setup references Blender 5.1+; the cloud has 4.3.2
  and the owner's 5.3.1 laptop is offline. Do not blindly enable its
  arbitrary-code tool or access the original project. Use existing scoped
  Blender copy/animation workers. A new inert camera-plan review compiles
  transform manifests for the existing worker, with lens/marker handoff;
  actual Blender project application/render remains separately approved.
- [Seedance 2.5 official capabilities](https://seed.bytedance.com/en/seedance2_5)
  confirm reference-based generation and spatial/camera-control workflow.
  Actual authenticated Higgsfield connector model catalog inspected:
  `seedance_2_5`, omni-reference mode, video role, 4–30 s duration and
  portrait/landscape 1080p option. Native 60fps and exact camera trajectory
  are not certified by the catalog. [Official Higgsfield MCP](https://higgsfield.ai/creator-hub/help-center/integrations/what-is-higgsfield-mcp)
  uses its own account/credits and auth; standalone Freefall does not inherit
  the connected assistant's credentials. No paid generation or uploads made.
  New handoff is an inert plan, not remote API integration or generation.
- Four native Freefall MCP tools: template catalog, content/scene-aware
  template recommendation, camera-previs review and reference-video
  handoff preparation. No arbitrary executable content, local-path reading,
  publishing, credentials or charge. Existing local Music Studio verified
  direct integration and YouTube metadata interface remain unchanged.
  External video/voice/asset/train services must be separately configured,
  authorized and scoped. Unsloth UI/GPU training remains optional; no paid
  GPU rental or account setup. See the separate original CPU instruction
  pilot in scripts/creative-instruction-pilot.
- Pending: approved original creative and speech corpus, per-role actual
  weight fine-tuning/held-out evaluation, visual-first art/footage/matte
  compositor, live Blender/Windows app tests and Windows/MGC integration.
  User requested training before more creative-video demos.

### Additional actual MCP catalog checks

OpenArt's connected read-only catalog lists Seedance 2.5
(`byte-plus-seedance-2-5`) with `element2video` image/video/audio
references. Atlabs' motion-control catalog lists Kling 3 Standard/Pro
with source-image and bounded motion-video inputs; that is character
motion control, not necessarily camera trajectory control. Both are
credentialed external generation services; no submissions or credits spent.
These catalogs establish interfaces and prerequisites, not standalone
Freefall host authorization or rendered output. A reviewed explicit
provider adapter is needed before direct operational integration.
Reviewable owner-original camera blocking exercises now live in
`previs-exercises/` (8 projects, 24 camera transform plans, schema validation
only). They are intentionally not used in the frozen current instruction
pilot or treated as approved professional training examples.

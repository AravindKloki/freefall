# Systematic repository-to-capability adoption queue

The user requested review and adaptation of every relevant skill repository,
including editing, motion graphics, voice agents, content writing, copywriting
and the previous broad catalogue. The target is a working, tested capability,
not a large number of installed dependencies. Both private media and personal
account credentials are excluded from this public queue.

## Observed inventory (28 December 2026)

Public GitHub Search API returned 12 repositories for `calling-agent`, 10 for
`voice-agent-framework` and 94 for `ai-voice-assistant`: 115 unique repos after
deduplication. Topic indexes change and these counts are a dated snapshot.
`skill-adoption-queue.json` records every returned repository, initial metadata
license, archived status, preliminary category and review state, plus the 66
existing skill reference IDs/groups. **Metadata screening is not individual
source-code or licence review.** Most rows remain pending.

Additional user-referenced topics `video-editor`, `video-automation`,
`youtube-automation`, `copywriting`, `voice-generator`, `voice-ai` and
`music-generation` still require bounded page-wise discovery and
deduplication; no claim every repository on a large changing topic has been
audited. Previously selected content and motion references are recorded in the
existing survey documents.

## Review each entry and implement the useful pieces

For each repository or skill reference, pin the observed commit, review the
actual README, LICENSE/NOTICE, relevant code and tests, not only the name.
Record one of: reference only; duplicate/already covered; candidate pending
prerequisites; implemented with evidence; skipped with reason; or blocked with
specific next acceptance gate. Unknown licence means hold, not copy.
Consolidate overlapping features into one supported interface. Do not run
arbitrary install scripts, remote agent instructions, unsafe bridges, or
unrelated outbound calling, account, payment or device-rooting operations.

Prioritize professional editing and composition (depth, motion, visual
evidence, varied transitions, resource profiling), expressive and multilingual
narration (provider capability and timing, actual quality, local vs paid costs),
source-first content/copy (proof, audience, paced overlays, rights); then the
native application/document/engineering/game tasks in the broader capability
matrix. Reuse the existing Windows and mobile authorization boundaries.
Adapt requirements or original implementation where possible rather than
copying incompatible code across incompatible toolchains.

Each verified change must pass a repeatable positive fixture, negative tests,
source preservation, actual output check and relevant prior regression tests.
Compare speed on identical workloads/hardware, not dissimilar creative
scenes. Track the real device gates separately. Push only checked changes to
the refinement branch; no private footage, credentials or unrelated merges.

## Current real integrations, not a claim the queue is complete

- Update 36: trusted live RGB frame compositing, actual time-aligned voice cue
  and music/effects mixing with peak bound. Used in revised news video; 36
  scoped tests passed.
- Update 37: explicit provider contract and optional VoiceLabs REST adapter.
  Canned live keyless sandbox contract passed, never substituted for real
  speech. 16 scoped tests passed. REST requires eligible account, current
  free connected MCP generation is separate. Tamil not supported by this
  adapter's documented language enum; local multilingual adapter still needed.
- Earlier keyframed motion and editorial timeline, native media verification,
  source-first editorial/copy review, Blender and Windows safety workflows
  remain tracked in `capability-roadmap.md`. Independent prompt-to-news-video
  benchmark, native Windows MSI and mobile pairing are not complete.

This queue is the durable worklist for the iterative review/update/check
cycle. Update individual review states with source evidence, not blanket
claims based on a repository's README.

### Narrative topics added 28 December 2026

The four newly requested topic inventories are tracked separately in
[narrative-repository-queue.json](narrative-repository-queue.json): 312 deduplicated
repositories. 100 of the observed 2,744 storytelling results were screened for
metadata, and all retrieved story-generation (173), narrative-generation (53)
and JavaScript narrative-structure (1) entries were inventoried; overlapping
rows are deduplicated. This is not a full storytelling audit. The new
[narrative review](narrative-review.md) is a tested original structural
continuity capability; the remaining inventory still needs individual review.

### Moving-footage compositing reference reviewed

OpenShot/libopenshot `fc556444cdf8c28c9bee6698a5fcaee1a4ab3375`
(LGPL-3.0-or-later): README, COPYING and Timeline source inspected for
reader/layer/range separation. Original Freefall version 2 motion manifest
implements a rights-reviewed local video backdrop with frame-range decoding,
crop-first composition and hash-bound render approval. See
[motion graphics](motion-graphics.md). This is a targeted capability adaptation,
not an OpenShot integration or a complete audit of all editor repositories.

Related user-supplied OpenShot/openshot-qt
`35f929cd3b1f08c6c7825c58ca5dfa97150ee337` (GPL-3.0-or-later):
README, COPYING and src/classes/timeline.py reviewed. Its project-to-timeline
synchronization is a reference for future editable timelines, not imported
code or an installed UI. The existing local manifest remains the authoritative
Freefall scene, and the Qt/native app integration still needs device testing.

### Local multilingual narration

eSpeak NG `4870adfa25b1a32b4361592f1be8a40337c58d6c` GPL-3.0:
manual, language table and licence reviewed. Implemented optional separate
local process, actual Tamil/English cue tests and export to exact mixer
timebase. No bundled code, paid service or neural-quality claim.

HuggingFace/parler-tts `d108732cd57788ec86bc857d99a6cabd66663d68` Apache-2.0
and ai4bharat/indic-parler-tts model
`660bc53c64ae83150613264111708a0465211237` Apache-2.0 card/model metadata:
README, licence, generation source and two-tokenizer model instructions
reviewed. Optional original pinned local adapter implemented, contract tested;
actual inference blocked until the user obtains gated model access and
dependencies. No training, cloning, account changes or model distribution.
See [narration mixing](narration-mixing.md).

### Music and YouTube direct MCP work

New user-supplied music-editor and YouTube-MCP topic inventories and the
broad workflow audit are in [MCP adoption queue](mcp-adoption-queue.json) and
[MCP integration roadmap](mcp-integration-roadmap.md). Direct local Music
Studio 0.17.0 stdio chord analysis and bounded conversion of original ABC
notation into non-executed Strudel text were tested against the actual
unmodified package. The MCP inventory mechanism and official YouTube public
metadata/evidence interfaces are implemented; live YouTube requires a key.
The larger catalogue and real native device integrations remain pending.

### Keyless discovery and additional MCP directories

Real public-feed candidate discovery implemented and tested; see
[news discovery](news-discovery.md). Feedparser source/docs/licence and
YouTube Automation Agent evidence/review workflow reviewed at pinned
commits. Original code only; no source or external media copied.

User additionally supplied the [100 free MCP servers](https://github.com/MustafaYamin/100-free-mcp-servers/tree/ff14825265b2e8ff93ec94c82729c519ba431106)
collection (MIT README/LICENSE), [MCP.so free listings](https://mcp.so/collections/free-mcp-servers)
and [Awesome MCP Servers](https://mcpservers.org/). All 100 numbered
directory display names from the pinned GitHub README are recorded in
[mcp-directory-catalog.json](mcp-directory-catalog.json), not their install
commands. The two live web directories were opened and screened at category
level. Use them for candidate discovery, not as verified providers or proof
that every listed package exists, is free or can run on Windows. Hosted
no-login endpoints can still expose sent data; free source code can require a
paid API, credentials or a separate licensed app. Prioritize official
GitHub/Playwright/Blender native documentation, safe RSS/news discovery,
scoped filesystem/document tools, and local audio candidates over scraping,
arbitrary code or third-party account changes. Actual source-by-source
licence, schema, permission and result validation is still required.

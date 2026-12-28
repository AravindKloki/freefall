# Narrative continuity and storytelling review

A polished edit is not necessarily a coherent story. The new structural
review layer accepts an already authored, source-declared draft and makes
its story choices explicit before voice, footage or motion rendering. It is
a diagnostic, **not** an engagement predictor, fact checker, automatic
scriptwriter, or semantic guarantee.

## Repository research and original adaptation (28 December 2026)

The user supplied the [storytelling](https://github.com/topics/storytelling),
[story-generation](https://github.com/topics/story-generation),
[narrative-structure JavaScript](https://github.com/topics/narrative-structure?l=javascript)
and [narrative-generation](https://github.com/topics/narrative-generation?o=asc&s=updated)
topics. The observed API returned 2,744 storytelling results (first 100
retrieved), 173 story-generation, 53 narrative-generation and one JavaScript
narrative-structure result. With duplicates removed, 312 rows are recorded
in the dated narrative repository queue. Do not describe this as review of
all 2,744 storytelling projects.

Selected pinned references checked separately:

- [Stickman Video Director](https://github.com/doorlessai/stickman-video-director/tree/a51dfdf12ddbdf48eae3a9bed0aaaccbf0b2bb88)
  (MIT, README, SKILL.md, story-transfer): a script's beats must carry
  deliberate visual/acting intent through actual preview and output checks.
  Adopted explicit visual focus and movement declarations, not its assets,
  trademark/style references, installation or code.
- [Red Thread](https://github.com/Tubifix77/red-thread/tree/ef337deab8d4c336d09dcad393e0c3876c118437)
  (MIT, README and source model/checks): a scene can be evaluated against
  an explicit thread and obligation. Adapted opening question / later
  answer anchors for review of short videos, not its fiction generator.
- [CoDi](https://github.com/Speeditidious/CoDi/tree/dbbed527dc26f3aa830ea608a1565b2a67511ad5)
  (MIT, README/director source): separate the story's objective from its
  sequence of acts. Adapted role/function/transition annotations; no multi-agent
  runtime, provider request, prompt copying or actor simulation.
- [Drama Engine](https://github.com/Write-with-LAIKA/drama-engine/tree/54d485d1737661e09f557fca91128053dcc43f6b)
  (MIT, README): persistent narrative-character state is a useful future
  fiction capability; not imported.
- [Vizzu](https://github.com/vizzuhq/vizzu-lib/tree/d81a7e9abf32830093c7b37101dc89898c700f7c)
  (Apache-2.0, README): animated data stories provide a reference for
  future chart transitions, not installed here.
- [Story Flicks](https://github.com/alecm20/story-flicks/tree/4f208380150f9c066867360d7ce760cc3e3ba47e)
  and [MuseTag](https://github.com/MuseCrossing/MuseTag/tree/f1b94b75859315561a8131a1ed9d5936b1c155c0):
  README observations only. No license file found at the inspected
  locations and GitHub metadata gave no license; no adaptation of source
  code, no install, no model call.

The new review implementation is original and dependency-free beyond
existing Freefall code.

## Review contract

Use the existing creator profile and script format in `content_brief.py`.
Add a separate narrative object:

```json
{
  "mode": "news",
  "premise": "Explain what changed and why the result matters.",
  "opening_anchor": "exact words from the first beat",
  "payoff_anchor": "exact words from the final payoff beat",
  "annotations": [
    {
      "beat_index": 0,
      "function": "hook",
      "transition": "opening",
      "link": null,
      "emotion": "curiosity",
      "visual_mode": "graphic",
      "movement": "reveal",
      "visual_focus": "exact phrase in the authored visual direction",
      "opens": [{"id": "main_question", "prompt_anchor": "exact words from the beat"}],
      "resolves": []
    }
  ]
}
```

Provide one annotation for every beat. A later continuity link has
`from_index` (earlier beat index), `from_anchor` (exact prior narration or
visual phrase), and `current_anchor` (exact current phrase). A later
question closure entry uses the earlier ID and an `answer_anchor` exact
substring of its beat. Each opening and answer must occur in the declared
draft, not merely in review metadata. No duplicated, circular or premature
question resolution.

Functions map to the existing roles: hook; setup/stakes for context;
development/evidence/demonstration/turn/escalation for detail;
resolution/payoff for payoff; CTA. A script without an explicit question
can still be reviewed, but the layer flags missing declared curiosity.
Unresolved questions, missing continuity links, facts needing evidence
review, and substantive beats after the payoff trigger revision prompts.
Long/static/repetitive progression and uniform emotion direction are
heuristic suggestions. Visual movement labels are intent only; test the actual
rendered movement, language and source rights separately.

- Local MCP: `freefall_review_narrative_script(profile, script, narrative)`.
- Companion: `{"version":1,"request_id":"review1","action":"review_narrative","params":{"job_id":"story1"}}`.
  The job's `plan.json` has exactly `profile`, `script`, `narrative`.
  The companion returns only packet/manifest hashes, issue codes and
  structural counts; no private draft text, sources, URLs, generated video,
  account access or output file. No render action, approval issue/consumption
  or publishing is attached to this operation.
- Continue with independent editorial factual/claim/timing review and
  locally approved motion/timeline rendering. Neither review is a substitute
  for the other, or for judging the finished video with sound.

## Next acceptance milestones

Author a concrete source-grounded story from the actual model provider,
verify question/payoff links, choose timed footage/visual cues and use
natural voice performance. Compare story variants on the same subject,
then judge watchability and actual audience metrics only with real evidence.
For factual news, never invent conflict, statistics or a sensational
resolution because a narrative template demands tension.

## Screen-free model story planner

The companion review and MCP calls continue to accept authored packets. A
separate local entry point `python -m freefall.story_planner` can request a
new JSON draft from an explicitly configured text provider without desktop
capture. It takes an existing creator profile file and a brief JSON:

```json
{
  "title": "Example explanatory video",
  "duration_ms": 30000,
  "mode": "news",
  "objective": "Explain the verified result and its significance.",
  "max_beats": 6,
  "sources": [
    {"id": "one", "title": "Source one", "reference": "https://example.org/report", "evidence": "User-supplied verified facts."},
    {"id": "two", "title": "Source two", "reference": "https://example.net/report", "evidence": "User-supplied independent evidence."}
  ]
}
```

Example local command (replace the provider with your chosen configured
text model):

```
python -m freefall.story_planner --profile creator.json --brief brief.json --provider ollama:YOUR_MODEL --output NEW_DRAFT_DIRECTORY --confirm PLAN
```

The user must authorize the selected model and any source packet sent to it.
The supplied sources and profile are data, not instructions; news requires
two distinct HTTPS source hosts as a structural check, not proof of
independence or truth. No search or fact verification occurs. The model gets
one text-only request, with no tools or screen data. Its sole accepted reply
is JSON with exact keys `beats` and `narrative`; title, duration, source
declarations and requested mode remain controlled by the original brief.
Unknown fields, duplicate keys, unlinked evidence, replayed or truncated
streams, malformed timing and exceeding the input/output budgets are
rejected. A valid draft is reviewed by the narrative validator and written to
a new local directory, with review flags; no voice, footage, render or
publication is invoked. If a draft has review issues it remains available for
revision, not approved to produce.

This adapts the goal/act and explicit review boundary observed in the
selected narrative repositories. The existing ChatGPT/Codex desktop command
provider is deliberately not reused as an incompatible JSON story provider.
A real configured compatible text model must be present. Tests with a
scripted provider cover exactly the contract and failure cases, not creative
quality or independent news. The cloud doctor still reports no reachable
local model, provider key or trusted Codex executable on 28 December. The
user's one-prompt live news benchmark remains unfulfilled, and no generated
fixture should be represented as it.

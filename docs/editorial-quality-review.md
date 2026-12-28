# Editorial quality review: source-first short-form copy

The copywriting topic is a repository discovery index, not a claim that all
projects have been audited. This implementation reviewed the relevant original
skills and repository licenses on 28 December 2026:

| Reference (observed skill blob) | License checked | Adopted principle |
| --- | --- | --- |
| [Marketing Skills: copywriting](https://github.com/coreyhaines31/marketingskills/blob/main/skills/copywriting/SKILL.md) (`6a502950696c69d6d264d889c9f78bad044963f6`) | MIT | An explicit audience, objective and proof before polishing a claim. |
| [Marketing Skills: copy-editing](https://github.com/coreyhaines31/marketingskills/blob/main/skills/copy-editing/SKILL.md) (`24128754156ff455ca336d2017b0715d67b27b79`) | MIT | Focused checks; preserve a draft rather than silently rewriting it. |
| [Vyral short-form](https://github.com/vyralcontent/content-skills/blob/main/skills/viral-short-form/SKILL.md) (`1c9bd34ce53cc57e8ed7217fa0af28f91e73dfa5`) | MIT | Check the opening and payoff, pacing and timed on-screen copy. |
| [Boring Marketing brand voice](https://github.com/boringmarketer/boring-marketing-skills/blob/main/skills/brand-voice/SKILL.md) (`a78095f892c96ca5a1f1a43417c2592af861f4ec`) and [direct-response copy](https://github.com/boringmarketer/boring-marketing-skills/blob/main/skills/direct-response-copy/SKILL.md) (`d97b2060c3b45a0d9d2350a9e4aa287eb6269320`) | MIT | Explicit voice preferences and concrete evidence-linked claims, not persuasive exaggeration. |

No third-party code or prompts were copied or executed; no install command,
scraping API, model provider, credentials, scraped corpus, media, or marketing
automation was acquired. The rules below are original bounded deterministic
checks; they do not promise virality, rewrite existing user prose, detect AI
authorship, bypass detectors, or establish factual accuracy.

## Local MCP operation

`freefall_review_editorial_script(profile, script, editorial)` builds on
the existing [content script packet](content-creation-survey.md). The
`profile` and `script` retain their previous schemas. The new `editorial`
object explicitly declares the purpose, one objective, as-of date for news,
planning rates, opt-in avoid phrases, source metadata, and an ordered detail
record for every beat. For example, with a supplied synthetic script whose
second narration beat is "The trial measured 12 units." and whose source
declarations contain exactly the supplied excerpts:

```json
{
  "purpose": "news",
  "objective": "Briefly explain the synthetic trial",
  "as_of_date": "2026-12-28",
  "narration_wpm": 150,
  "overlay_cps": 15,
  "avoid_phrases": ["guaranteed"],
  "source_metadata": [
    {"source_id": "origin", "kind": "primary",
     "published_on": "2026-12-27", "accessed_on": "2026-12-28"},
    {"source_id": "second", "kind": "independent",
     "published_on": "2026-12-28", "accessed_on": "2026-12-28"}
  ],
  "beat_details": [
    {"beat_index": 0, "claims": [], "overlays": []},
    {
      "beat_index": 1,
      "claims": [
        {"text": "12 units", "kind": "fact", "evidence": [
          {"source_id": "origin", "excerpt": "measured 12 units"},
          {"source_id": "second", "excerpt": "recorded 12 units"}
        ]}
      ],
      "overlays": [{"text": "12 units", "start_ms": 3000, "end_ms": 8000}]
    }
  ]
}
```

Use purpose `news`, `explainer`, `product` or `tutorial`.
For every source declare `primary`, `independent`, `context` or `local`;
dates may be null if honestly unknown. The date is explicit supplied context,
not a claim about the machine's current clock. Each claim anchor must be an
exact distinct substring of that beat's narration or overlays, and each
evidence excerpt must occur exactly inside a source's supplied evidence note.
Source IDs must also be linked to that beat. Claim types are `fact`,
`reported`, or `estimate`; the latter two prompt an attribution review.

Checks include:

- Explicitly linked claims on factual beats, missing numeric evidence,
  unlinked visible/spoken numerals (including on creative beats), and absolute
  promises worth checking. Numerical equality is not semantic support; units,
  interpretation, the source's actual content, and omissions need review.
- For news, review supplied dates against the as-of date and require linked
  evidence from at least two distinct HTTPS host strings, including at least
  one declared primary source. Host diversity does not prove independent
  reporting. A seven-day age warning is a contextual reminder only.
- Approximate Unicode word units and narration time estimates against beat
  duration; timed overlay character rates and overlapping text density,
  repeated narration, lengthy opening, and explicitly supplied avoid phrases.
  The language estimates are not speech timing or actual visual measurements.
- The draft is not edited; detailed structured issues and a deterministic
  SHA-256 bind the supplied review packet. `requires_review` always remains
  true, `facts_verified` and `sources_fetched` always remain false.
  A clean mechanical review is not an editorial approval, originality
  guarantee, legal rights analysis or claim that a particular topic is trending.

## Approved companion workflow

The existing local subprocess offers a separate review-only action:

```json
{"version":1,"request_id":"draft-review1","action":"review_editorial","params":{"job_id":"draft1"}}
```

The trusted local job contains `plan.json` with exactly `profile`,
`script`, and `editorial`. As with other worker actions, requests cannot
supply arbitrary paths, execute commands, publish or access accounts. This
action returns only packet/manifest digests, issue codes and positions,
numeric summary and timing estimates; it does not send private draft text,
source URLs or evidence excerpts to the caller. It writes no output and
neither issues nor consumes an approval. `render_editorial` is unsupported.

A reviewed script still requires independent factual/voice/rights/layout
review, an original scene and timeline plan, and the existing separate
media snapshot approval before using `render_motion` or `render_timeline`.
No automatic generation or news fetching is implied by this route.

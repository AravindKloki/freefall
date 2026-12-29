# Keyless headless public-news candidate discovery

Freefall can now research recent topics in the cloud or on Windows without
desktop capture, a configured text model or a YouTube API key. It uses only
the exact fixed HTTPS RSS/Atom endpoints below, with no external package,
arbitrary URLs, automatic redirects, article download, media acquisition,
external embeddings or publication. Unlike the YouTube metadata adapter,
this provides a recent publisher headline shortlist, not measured popularity.

| Profile | Feed and publisher group |
|---|---|
| science | [NASA publication feed](https://www.nasa.gov/news-release/feed/) and [JPL news](https://www.jpl.nasa.gov/feeds/news/) — both NASA |
| tech | [Google blog](https://blog.google/rss/), [Apple Newsroom](https://www.apple.com/newsroom/rss-feed.rss), [Microsoft blog](https://blogs.microsoft.com/feed/), NASA |
| sports | [ESPN headlines](https://www.espn.com/espn/rss/news), [ESPNcricinfo feed](https://www.cricinfo.com/rss/content/story/feeds/0.xml) — both ESPN |
| all | All seven endpoints |

Endpoints returned RSS or Atom during the 28 December 2026 real cloud check.
The NASA URL named news releases returned broader NASA publications. The
canonical legacy Cricinfo feed was verified directly after observing the
publisher redirect from espncricinfo.com; the application itself never
follows redirects. Feed endpoints can change; failed/empty results are shown
as such instead of fabricated headlines. Publication dates must fall in the
requested 1–14-day lookback; Atom updated-only dates are distinctly labeled.
Titles, dates and validated publisher article URLs only are retained.
The seven feed requests are bounded by time, bytes and entry count, with
actual XML DTD/entity rejection; HTML text inside a valid CDATA article
description is not treated as an active XML declaration. Descriptions,
enclosures, media and article bodies are not extracted or stored.

```
python -m freefall.news_discovery discover --profile all --days 7 --limit 12 --output NEW_REPORT.json --confirm DISCOVER
```

At most 240 deduplicated candidate records are retained, with omitted count.
The shortlist favors recency, headline-term overlap across distinct declared
publisher groups and representation of more than one publisher when available.
A related-title link is only lexical similarity, not evidence of corroboration.
The report includes fetch outcomes and source/feed SHA-256s, candidate IDs,
an exact report digest, and explicit `facts_verified: false`.
The read-only MCP shortlist is additionally available after the local
operator opts in with `FREEFALL_PUBLIC_NEWS_ENABLED=1`; its per-process
budget is four scans/hour. The complete report stays in the CLI output.

## Evidence-reviewed handoff to the existing story planner

Write a separate JSON selection referencing the exact report digest and at
least two candidate IDs from distinct publisher groups. After checking each
actual article and its context, supply independently reviewed evidence (for
example original factual paraphrases). Titles alone must not become script
facts. The review metadata binds the chosen candidate link and source title
to the saved discovery run; it is a declaration, **not** automated fact
certification. The acknowledgement must come from the actual reviewer.
NASA/JPL or ESPN/ESPNcricinfo pairs alone do not qualify as separate
publisher groups.

```json
{
  "report_sha256": "EXACT_REPORT_DIGEST",
  "title": "Choose a specific verified subject",
  "duration_ms": 30000,
  "objective": "Explain the result and why it matters",
  "max_beats": 6,
  "sources": [
    {"candidate_id":"ID_FROM_REPORT", "reviewed_evidence":"Independently reviewed factual paraphrase."},
    {"candidate_id":"DIFFERENT_PUBLISHER_ID", "reviewed_evidence":"Separate independently reviewed factual paraphrase."}
  ]
}
```

```
python -m freefall.news_discovery brief --report NEW_REPORT.json --selection REVIEWED_SELECTION.json --output NEW_BRIEF.json --confirm REVIEW
python -m freefall.story_planner --profile CREATOR.json --brief NEW_BRIEF.json --provider CONFIGURED_TEXT_MODEL --output NEW_DRAFT_DIRECTORY --confirm PLAN
```

No automatic story is generated from headlines or a fabricated evidence packet.
The actual configured text provider, visual rights, factual/editorial review,
audio and native render remain separate gates.

## Verification checkpoint

Real 28 December cloud runs initially encountered transient HTTP failures;
a subsequent successful retry revealed that a valid NASA feed included
literal HTML DOCTYPE text inside CDATA. The parser was corrected to reject
actual XML DTD/entity events using standard-library Expat and retested.
Final real CLI run at 15:31:58 UTC retrieved 7/7 feeds, retained 113 recent
candidates from a seven-day window, selected 12 research candidates (four
each from NASA, ESPN and Google publisher groups). Apple and Microsoft had
no qualifying recent entries; no shortlist item had a matching independent
publisher-group headline under the lexical heuristic. No cross-source
news verification was invented. The original feed bodies/report are private
scratch and not committed. The test fixture independently verifies RSS
and Atom, real DTD rejection, CDATA, bad/foreign links, stale/future dates,
duplicates, bounded inputs, no redirect, diverse publisher grouping and
source-review handoff through the real story-planner validator.

## Source-informed original adaptation

- [Feedparser](https://github.com/kurtmckee/feedparser/tree/a22c5521cbb109871f1a2318948581901bd47e26)
  BSD-2-Clause library/license, docs/introduction.rst, feedparser/api.py and
  date parsing entry point reviewed; its permissive parser/fetch is not
  imported. Original narrowly scoped parser only.
- [GaryRogers/rss-reader-mcp](https://github.com/GaryRogers/rss-reader-mcp/tree/5356a08b6785e4e67d9d4c3641c680a2afde818a)
  README metadata discovery concept; no LICENSE at standard path, no copied
  source or deployment.
- User-supplied [youtube-automation-agent](https://github.com/darkzOGx/youtube-automation-agent/tree/81e0d5474d734f2fca85d297756c4b9db259d3a7)
  MIT README/LICENSE and features guide revisited for evidence/review separation;
  no arbitrary URL ingestion, third-party media, paid services or publish
  operations imported.

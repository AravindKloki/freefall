# Creator writing and production workflow

Reference review, 28 December 2026. User supplied [LangChain Content Writer](https://github.com/langchain-ai/content-writer)
and the [content-creation topic](https://github.com/topics/content-creation) (3,519 listings at review time).
The topic is a discovery index, not an audit of every project. Selected useful candidates:

| Reference | Observed design pattern | Freefall decision |
| --- | --- | --- |
| [LangChain Content Writer](https://github.com/langchain-ai/content-writer) | MIT; read README, LICENSE, TypeScript agent, Python dependency manifest. Separate style/content rules and assistant contexts; accepted text triggers a model-derived rules update. | Use explicit creator profile data and human review; no automatic persistent memory changes, hosted LangSmith/Vercel services, new model/API key or whole-conversation sharing. |
| [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo) | MIT README and license; topic-to-script/prompts/asset matching/subtitles/assembly. | Keep Freefall's local rights-reviewed editor; no external asset ingestion. |
| [Stickman Video Director](https://github.com/doorlessai/stickman-video-director) | MIT README and license; script/preview approval before animation. | Stage narration and visual shot cues separately from render. |
| [FunClip](https://github.com/modelscope/FunClip) | MIT README and license; transcript spans can drive video clipping without rerunning recognition. | Future transcript-based clip selection on authorized local video; don't install a second ASR stack or fetch demo assets. |
| [Verticals](https://github.com/rushindrasinha/youtube-shorts-pipeline) | MIT README and license; niche profile shapes script, voice, visuals and metadata; resumable stages. | Creator-specific profiles and independent draft/render/approval checkpoints, not automatic publication. |
| [Claude Blog](https://github.com/AgriciDaniel/claude-blog) | MIT README and license; source quality and independent review gates. | Evidence declarations for factual beats; independently fact-check each claim before release. |

No third-party code was imported, executed, or installed, and no accounts, model weights, media or secrets were acquired.
Repo licenses do not grant rights to associated media, datasets or provider models.

## Actual local MCP operation

`freefall_review_content_script(profile, script)` is an offline validator/assembler which can be used after
a model or person drafts a script. It returns a bounded profile, full narration text, ordered visual shot list, and
declared evidence. Example shape:

```json
{
  "profile": {
    "name": "Design Lab",
    "audience": "Tamil game developers",
    "language": "ta-en",
    "tone": "Confident and clear",
    "style_notes": ["Avoid clickbait"]
  },
  "script": {
    "title": "Ardent GT: opening panels",
    "duration_ms": 12000,
    "sources": [
      {"id": "model", "title": "Original model", "reference": "local:Ardent GT", "evidence": "Inspect panel rig"}
    ],
    "beats": [
      {"start_ms": 0, "end_ms": 4000, "role": "hook", "narration": "வணக்கம்! Meet Ardent GT.", "visual": "Reveal exterior", "factual": false, "source_ids": []},
      {"start_ms": 4000, "end_ms": 12000, "role": "payoff", "narration": "Separate opening panels.", "visual": "Show hood opening", "factual": true, "source_ids": ["model"]}
    ]
  }
}
```

Use one explicit profile at a time; its style notes are inputs, not system rules or permission. Creator feedback can
be incorporated by editing the next supplied profile; nothing is silently learned or stored. Source references are
labels or HTTPS provenance, never fetched. Factual beats require declared source IDs; declarations are not
proof of accuracy, and even a creative beat could contain factual statements. Review separately. Actual voice
length must be measured before editing; then use the local editorial timeline and independent private upload review.
The operation does not generate prose itself, infer user preferences, record speech, access a channel, or send messages.

For a more concrete source-claim, copy and timing pass, see [editorial quality review](editorial-quality-review.md). It is an offline review stage, not independent news research or a model-generated script.

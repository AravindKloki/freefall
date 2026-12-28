# Direct application-server and workflow adoption

The user's main priority is now an autonomous, verified YouTube workflow,
with direct application-server calls over UI clicking wherever possible.
A broad catalogue is not an install list. Each third-party tool needs a
pinned version, source/licence and dependency review, explicit operator
configuration, selected app/project identity, scoped call permissions,
and an independently verified result. Do not expose arbitrary execute-code,
delete, publish, billing or credential operations to the planner. Keep
Freefall's existing Windows control and restricted Codex provider boundaries.
Do not modify MGC or main.

## Implemented: direct local MCP connections

`python -m freefall.app_mcp inventory --url http://127.0.0.1:PORT/mcp
--server-name NAME --server-version VERSION --confirm CONNECT`
performs the standard MCP handshake and bounded paginated tool inventory with
exact server-declared identity/version and input-schema digests. It is
inventory-only, no generic invocation. Use `--bearer` only with the
operator-configured `FREEFALL_APP_MCP_TOKEN` for that exact local server.
It refuses remote addresses, DNS names, credentials in URLs, arbitrary paths,
proxies and redirects. Server name/version is a claimed identity, not
cryptographic authentication. The SDK protocol was exercised over an in-memory
HTTP fixture; real Windows loopback endpoints still require device testing.

### Music Studio: actual direct integration

[linxule/mcp-music-studio](https://github.com/linxule/mcp-music-studio/tree/25bd9f1d2c9254363ab913c2e17d1dd692c8bb74)
release `0.17.0` (AGPL-3.0-or-later) is separately installed, not incorporated,
modified or redistributed by Freefall. The later repository head
`2b676dc475c50759b8f713aadbff6c50ba2470c1` declares 0.17.1, which the official
npm registry did not yet offer at the check. Use the verified release.
Its official npm archive SHA-512 integrity was checked against registry
metadata; the package contained no audio recording/MIDI files. It was unpacked
unmodified in private scratch. Node 24.24.0 and the actual server's stdio
handshake, ten tool schemas, isolated chord detection and ABC-to-Strudel
conversion of an original two-bar test were exercised. README, licence,
third-party notices, server/transport, tool definitions and share handler were
reviewed. The package has separate AGPL/LGPL dependencies and assets with
individual licences.

The reviewed Freefall profile binds exact release file hashes, handshake
name/version and the two selected tool schema digests. It launches an
explicitly trusted Node executable with fixed arguments in private temporary
working/home directories, no API token inheritance, no global installation,
and closes the owned server. Only chord analysis and conversion of original
or user-supplied exact ABC note material are callable. Returned code/text is
untrusted data, not executed. Live coding, arbitrary scripts, remote player
links, session interactions and public sharing are not called. Music Studio's
browser player uses web-hosted instruments even in local server mode; this
is not offline audio rendering. A future explicit playback/export step needs
asset rights and review; do not reproduce or fetch protected songs.

Local CLI, for an operator who obtained and verified the separately installed
package:

```powershell
python -m freefall.app_mcp music-inventory --node NODE_EXE --music-studio-dir RELEASE_DIR --confirm CONNECT
python -m freefall.app_mcp music-harmony --node NODE_EXE --music-studio-dir RELEASE_DIR --notes C4 Eb4 G4 --confirm CONNECT
python -m freefall.app_mcp music-convert --node NODE_EXE --music-studio-dir RELEASE_DIR --abc-file ORIGINAL_ABC --origin original --confirm CONNECT
```

The Freefall MCP exposes these selected two direct app-server actions only if
the local operator explicitly sets `FREEFALL_MUSIC_STUDIO_ENABLED=1`,
`FREEFALL_MUSIC_NODE` and `FREEFALL_MUSIC_STUDIO_DIR`.

### Main priority: YouTube discovery and evidence

Public platform metadata through the [official YouTube Data API](https://developers.google.com/youtube/data/reference/rest/v3/search/list)
is now a direct bounded native adapter. Set a restricted `YOUTUBE_API_KEY`
locally, not in source, prompts or published files. No account setup or OAuth
is performed. The current cloud does not have a key; live public search is
not yet verified. The adapter uses one search.list and at most one videos.list
request, fixed Google origin, key header, no redirect, retry or paging,
bounded 1–20 candidates/1–30 days, public query, region/language preference,
optional sports (17), science/tech (28), news (25), gaming (20), order by
date/relevance/viewCount. Results include canonical watch URL, source title,
channel, date and available raw statistics, not media or transcripts. Titles
and popularity are discovery signals, not evidence that claims are true or
a general trending chart. In particular, the official mostPopular chart
changed in July 2025; it is not an unrestricted news trend source. Google
[quota documentation](https://developers.google.com/youtube/data/determine_quota_cost)
describes separate daily search and upload allocations. No automatic repeated
requests or paid service calls.

```powershell
python -m freefall.youtube_discovery --doctor
python -m freefall.youtube_discovery --query "cricket" --region IN --language ta --category 17 --days 3 --limit 8 --confirm SEARCH
```

The MCP public discovery tool requires `FREEFALL_YOUTUBE_DISCOVERY_ENABLED=1`
and the locally configured key, with six searches/hour and 30/day per running
instance; never supply private text as search terms. Tests use a protocol
fixture with an invalid dummy key, not live data.

The local evidence MCP searches bounded authorized **supplied** timed
transcripts in Unicode, including Tamil combining marks; it returns the exact
matching excerpt, source video/timestamp and digest. This adapts the useful
discovery/index idea from IA-Programming without external embeddings,
transcript scraping, ASCII stripping or storage. It is lexical, not semantic
vector search. The
[official captions download method](https://developers.google.com/youtube/data/reference/rest/v3/captions/download)
requires permission to edit the video's captions; no undocumented caption
extraction or media download is integrated. Original/source-verified news
still needs independent reputable evidence before script and render.

## Workflow coverage and next integration gates

| Workflow | Reviewed candidate or existing supported route | Next acceptance gate |
|---|---|---|
| Windows desktop | Own scoped Freefall MCP server and native app control; now direct local app-server inventory | Actual device scope, saved result verification, signed/verified install and recovery |
| Browser/research | [microsoft/playwright-mcp](https://github.com/microsoft/playwright-mcp/tree/1c98b42f8df6dfc2bcc58932e1232087b3a2f995) Apache-2.0 README/LICENSE; structured browser accessibility | Explicit isolated browser profile, tab/origin/read/write scope; no arbitrary JavaScript, account action, bypass or remote tool server |
| YouTube/content | IA-Programming/Youtube-MCP MIT `d881b90116700e5e00069a7a74aaf7c0d18693a1`: README, LICENSE, server.py; unofficial retrieval, external Google embeddings, local LanceDB, ASCII stripping. PPiai/youtube-mcp `a39bd6f562e60d1fd0400289764964f74a3177fd` metadata API reference (no LICENSE at standard path); Promethic-Labs/youtube-mcp MIT `d1a47ccf7335acbe610988ea6b1394c952aa3a53` README/LICENSE. Original native official API metadata adapter and local timed evidence search implemented. | Key configuration; real metadata and independent source-check; source packet→script→shot→voice→render; owner-only analytics OAuth, upload as separate authorized action |
| Content/copy/story | Existing source-declared editorial/narrative review and bounded text planner; BuildWithClaude discovery index; source packet and evidence search | Live model/source providers, authored variants and quality benchmark; no weights trained by prompt catalogue |
| Video/motion | Existing native FFmpeg 1080p60, EDL, approved backdrops, captions and mix; OpenShot architectural source review | General movable masks/path/depth, native editor optional adapters and visual/time/performance acceptance; no arbitrary filter command |
| Voice | Actual local eSpeak and optional gated Indic Parler adapter; optional paid REST; free connected voice MCP separate | Natural neural model access, pronunciation, emotional quality and hardware tests |
| Music | Native reviewed original score → actual offline WAV/stems/MIDI and narration mixer (see [music-score.md](music-score.md)); Music Studio direct approved harmony/ABC conversion; [gmoddev/MusicMCP](https://github.com/gmoddev/MusicMCP/tree/146c46a75031bffacb1cf58ac032b803f353cc10) MIT README/LICENSE/MidiExporter (structured score, MIDI/stems/render; .NET 10); [tubone24/midi-mcp-server](https://github.com/tubone24/midi-mcp-server/tree/fdde5a98b5adb0efc2beffceff9485f089a08f34) MIT README/LICENSE/index (stdio preferred; unrestricted HTTP/path helpers not imported); REAPER MCP MIT `2f2b8b08964ce5daeaabff014a6e2df3c967f266` README/LICENSE; Ableton Studio MCP `440ce6c4c7df58f4138106d5b6d33dc61ae1871e` MIT except named CC BY-NC module (not imported). | Native render verified; real external DAW import, instrument/beat-aware editing and listening acceptance pending; installed DAW licensing; no bulk install or protected music reproduction |
| Music asset library | [gorums/music-mcp-server](https://github.com/gorums/music-mcp-server/tree/ddfad541e0d0e9e159414019aff92d01236ba4f7) README/entry point; standard LICENSE path absent, hold source copying; caching/metadata classification useful | Original/user-provided rights-cleared local library only; read-only metadata and verified asset hashes, no automatic migration/deletion |
| Blender/native 3D | [ahujasid/mcp-for-blender](https://github.com/ahujasid/mcp-for-blender/tree/ed60f22a78d1a30e57178622092dcb6bda0fa9e6) GPL-3.0 README/LICENSE, documented full Python execution; own bounded native Blender adapter already tested | Prefer native scoped inspect/edit verified copy, no unrestricted code bridge or pipe installer; actual Windows target and native exporting |
| Unreal | [chongdashu/unreal-mcp](https://github.com/chongdashu/unreal-mcp/tree/4e5f00da50733190481311e254d16d137a84ef33) experimental, README MIT badge but standard LICENSE absent; editor_tools.py inspected | Connect already installed compatible Unreal editor bridge on scratch project; inspect actor/object, validate exact version and session; import, Chaos and saved-project acceptance |
| Unity | [CoplayDev/unity-mcp](https://github.com/CoplayDev/unity-mcp/tree/e6f6d2e6612af85b301bfe14f1ac7c87a2e5cb2a) MIT README/LICENSE; local editor bridge | Actual installed editor scratch project, scope native asset/scene tests before mutations |
| Structural/CAD/BIM | [ETABS MCP](https://github.com/Aaradhya-Dev-Tamrakar/etabs-mcp/tree/447ee9d941f2ae7523a68b53b7ffc09797c69994) MIT README/LICENSE, COM OAPI v19–22; user has v23; [Revit MCP](https://github.com/mcp-servers-for-revit/mcp-servers-for-revit/tree/86cf7057785f2423fc0d0892c9a5d9c93deb1aa3) MIT README/LICENSE | Real app versions and read-only model checks/units first; scratch model, independently verified engineering calculations, professional sign-off; AutoCAD/STAAD native API compatibility still needs review |
| Documents/spreadsheets/slides | [ibis-office](https://github.com/ibisjp/ibis-office/tree/b500bf0f3edf6ca5e1cce17b603d0b1b34077f3b) AGPL-3.0 README/LICENSE, MCP revision-gated document concept; native file format adapters preferred | Verify actual supported format, preserve originals, formula recalculation and visual QA, no replacement of user's Office |
| Development/skill training | [BuildWithClaude](https://github.com/davepoon/buildwithclaude/tree/02ecb838d66cb7d76ef87989726d3869af39fb91) MIT README/LICENSE/marketplace manifest inspected | Catalog discovery only; each external plugin has its own licence, source and requirements, no bulk hooks or arbitrary command install. Adapt verified update-test-check workflows, not model training claims |
| Android/MGC/phone | Existing private MGC application and typed approval-bound companion unchanged | Verified Windows installer and authenticated local pairing, no remote unscoped input or source replacement |

All retrieved 43 music-editor and 21 YouTube-MCP topic entries are in
[mcp-adoption-queue.json](mcp-adoption-queue.json). This is a dated metadata
inventory, not a completed individual audit. The actual source reads listed
above are scoped; missing LICENSE and advertised features remain holds for
copying or installation. Assess further sources individually, verify exact
server identity, version and schema, and use small approved app-specific
capability profiles. Do not import global agent config or bypass the existing
controlled provider MCP disable policy.

Keyless public-news candidate discovery is now available through the
[fixed-source RSS/Atom workflow](news-discovery.md). It does not replace
the official YouTube discovery key for platform statistics, nor independently
certify source claims. A reviewed evidence handoff produces the existing
story-planner brief format only after a separate reviewer attests factual
evidence from at least two distinct publisher groups.

### Structural export workflow (U48)

CSI official table export, unique-name and display-unit documentation plus the pinned MIT ETABS MCP README reviewed. Menu 14 and CLI compare explicitly normalized local joint/frame CSV snapshots with source receipts, consistent model identity declarations, metric coordinate/endpoint changes and bounded samples. No app COM call, engineering judgment, raw workbook parser, or source edits. See [structural export review](structural-export-review.md).

### Document editing workflow (U49)

Microsoft WordprocessingML documentation and python-docx MIT v1.2.0 source/license reviewed. Scoped native DOCX copy with exact source and recipe hashes, text escaping, retained formatting bytes, package reopening and no original edits. Independently exercised with python-docx; no additional runtime library or live Office MCP. See [document copy](document-copy.md).

### Scoped game editor readiness (U51)

Reviewed pinned Unity MCP 10.4.0 Python project-info and C# implementation, official Epic project format/directory docs, and retained Unreal MCP reference. Added direct Unity MCP fixed project-info resource with local identity/path/version checks (actual SDK fixture), avoiding nominal scene read tools that can refresh assets and editor-state scanner with extra package roots. Offline Unreal v3 descriptor and Content filename/size inventory. No engine-native live acceptance. See [game editor inspection](game-editor-inspection.md).

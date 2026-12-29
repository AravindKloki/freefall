# Ten original motion templates (Update 60)

The editor previously repeated centered headline-and-card compositions. This
library uses different layout geometry, color systems, visual hierarchy,
type roles and entrance motion. The same local brief is intentionally used
for all ten example previews to demonstrate distinct compositions, not just
different subject matter. All artwork and keyframes are original.

| Template ID | Use case | Layout |
| --- | --- | --- |
| editorial | magazine, explainer, feature story | asymmetrical cream paper, serif headline, offset metric block |
| broadcast | news and factual update | broadcast strap, moving lower third, contrasting metric panel |
| kinetic | opening hook or promotional copy | diagonal strip, elastic headline, oversize type |
| data | factual comparison | native zero-based animated chart and separately visible source |
| sports | match/result coverage | field stripes, two-sided scoreboard, animated divider |
| product | product detail or key result | dark radial stage and centered geometric emblem |
| blueprint | technical diagram | schematic gear, datum lines, monospaced annotation |
| dashboard | performance/metrics | asymmetric modular metric blocks, staggered reveal |
| story | human-interest or narrative chapter | warm layered organic geometry, lower-third editorial title |
| poster | bold visual summary | split-screen color blocks and off-center circular badge |

Use the **Windows menu 18**, select a template ID or `auto`, and provide the
local brief and a fresh output JSON. For `auto`, specify content type and
scene role; the deterministic selector ranks compatible layouts and avoids
repeating the immediately preceding template. This is a recommendation, not
a trained design model or a guarantee of coherent aesthetic direction.
Choose different compositions where justified by the story, not randomly.

CLI:

```
python -m freefall.motion_templates --list
python -m freefall.motion_templates --template broadcast --brief docs/motion-template-brief-example.json --output scene.json
python -m freefall.motion_templates --template auto --content-type technical --scene-role evidence --previous blueprint --brief docs/motion-template-brief-example.json --output evidence.json
```

The result is **editable native scene JSON**, not a render or upload.
Review and render using menu 12. Supported portrait formats: vertical
720x1280 at 30 fps and vertical-hd 1080x1920 at 60 fps. Built-in templates
default to 4 seconds. A Python caller may specify 3–8 seconds. The chart
uses only the supplied numeric values and visible source. Supplied words
and facts still require human review; the sample numbers are schematic.

Default fonts are the renderer's local default. To reproduce distinct
typographic roles, supply a local `--font-map FONT_MAP.json` (or the menu
prompt) with any of `body`, `display`, `mono`, `serif` mapped to the existing
asset object: direct filename next to the destination manifest, exact SHA-256,
rights declaration and rights note. The examples used locally installed
Inter, Bebas Neue, DM Mono, Bodoni Moda, and Space Grotesk, each with the
corresponding SIL Open Font License notices. Nothing downloads or bundles
fonts automatically. Inspect non-Latin scripts with an appropriate installed
font and language-specific layout before publishing.

The same template can be edited and adapted with the native keyframes;
these are not imported Jitter designs or professionally approved template
weights. Ten distinct layer geometry signatures, real first/final composition
at both supported resolutions, input-bounds rejection, menu creation and
same-input numeric consistency are tested. Additional layouts with actual
B-roll, footage, mask compositing, custom typography and 3D objects remain
creative milestones. User's feedback that prior output appeared repetitive
is a design rejection, not a positive training label.

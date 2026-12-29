# Free-first model council (U79)

The council is an optional **text-only, planning-only** stage before Freefall's
existing execution and verification loop. It is not an autonomous agent with
access to other models' tools, screen, files, account sessions or credentials.
It does not change the current default brain or the Android application.

## Start without a subscription

Start a model you already have installed in a local server (for example Ollama
with `qwen3:4b`). Then run:

```shell
freefall council --text "Plan a safe, reversible edit of a copy of my project."
```

The default is `ollama:qwen3:4b`; an absent model or server fails clearly, with
no cloud fallback. Use `--member` to select a different installed model, or
repeat it to choose up to four. LM Studio, vLLM and OpenAI-compatible local
servers are also supported. Local means an actual loopback endpoint; verify
that your server executes locally rather than proxying to a cloud service.
Known Ollama cloud-model names and remote endpoint overrides are refused.

With two locally served models, they propose independently, critique each
other's plans, then one synthesizes a revised recommendation:

```shell
freefall council --member ollama:qwen3:4b --member ollama:YOUR_OTHER_LOCAL_MODEL --text "Plan a non-destructive media edit."
```

Replace the example model with an installed model ID. A single available model
returns a useful but explicitly unreviewed proposal. Two or more successful
peer reviews are necessary for synthesis. Failure or disagreement is visible;
no action is automatically executed, and review is not proof of correctness.

## Connect optional accounts

Cloud membership is opt-in per exact `vendor:model` on each council run. The
user must choose to share the task **and other selected members' answers** with
that provider, not just an isolated prompt. No screen capture, attached files,
API keys, credentials, or other account state are included. Do not put sensitive
information in hosted tasks; free services can have different data policies.
Freefall uses existing provider adapters and the user's own official account
connection. It does not scrape consumer chat websites or read their cookies.

| Route | Connection | Free-first behaviour |
|---|---|---|
| Ollama/LM Studio/vLLM | Installed local model and loopback server | No account needed, default local route. |
| ChatGPT | Official Codex CLI, `codex login` using an eligible ChatGPT plan | No API key fallback; plan availability/quota and any user-enabled extra usage are controlled by account. ChatGPT Free eligibility is not guaranteed. |
| OpenRouter free model | Own OpenRouter key, explicit `:free` model or `openrouter/free` router | Zero prompt/completion/request price ceiling, no paid fallback model, no retry on mandatory reasoning. Free quotas may run out; router may choose different free models. |
| Gemini | Own Google AI Studio developer API key | Some models have free quotas on eligible projects; use a non-billed project for zero spend. Freefall cannot verify the account's billing tier; explicit API-use permission required. |
| Claude and DeepSeek | Own official developer API key | Optional metered routes; consumer chat sign-in does not grant free API usage. |
| OpenAI API | Own official API key | Optional metered route, separate from the ChatGPT plan. |

`--allow-hosted` is required for every hosted member; `--allow-api` is additionally
required for API members other than the explicit OpenRouter free routes. This
second flag acknowledges that API use may be billable; a provider-side free
project/quota or hard billing limit is necessary for actual zero spend. Never
use a paid fallback simply because a free member has exceeded its quota. The
app cannot enforce a dollar budget at an arbitrary provider. ChatGPT plan usage
can consume a user's quota; check plan limits and disable any metered extra
usage at the provider. Keys stay in existing environment-based configuration,
not CLI arguments, code, logs or receipts.

Examples (use installed/eligible model IDs and preconfigured keys):

```shell
freefall council --member ollama:qwen3:4b --member chatgpt: --allow-hosted chatgpt: --text "Plan an edit on a copy."
freefall council --member ollama:qwen3:4b --member openrouter:openrouter/free --allow-hosted openrouter:openrouter/free --text "Plan an edit on a copy."
freefall council --member ollama:qwen3:4b --member gemini:gemini-3.1-flash-lite --allow-hosted gemini:gemini-3.1-flash-lite --allow-api gemini:gemini-3.1-flash-lite --text "Plan an edit on a copy."
```

Sources checked Dec 29, 2026: [Codex authentication](https://learn.chatgpt.com/docs/auth),
[OpenAI sign-in eligibility](https://developers.openai.com/siwc/quickstart),
[Gemini pricing and free project](https://ai.google.dev/gemini-api/docs/pricing),
[Gemini CLI third-party terms](https://geminicli.com/docs/resources/tos-privacy/),
[Claude authentication](https://platform.claude.com/docs/en/manage-claude/authentication),
[Claude linked billing limits](https://platform.claude.com/docs/en/manage-claude/oauth-apps/linked-billing),
[DeepSeek API pricing](https://api-docs.deepseek.com/quick_start/pricing/),
[OpenRouter free routes](https://openrouter.ai/docs/guides/routing/model-variants/free),
[OpenRouter price ceiling](https://openrouter.ai/docs/guides/routing/provider-selection).

## Safety, performance and test status

* Independent text proposals, strict bounded JSON schemas, anonymous peer
  proposal IDs, critiques and one synthesis. At most nine logical model calls
  (four proposals + four reviews + one synthesis), bounded response size and
  per-call timeout. No automatic model substitution, no API-thinking retries
  for Gemini/OpenRouter council use. Provider-internal processing is not a
  guarantee of actual token totals; Codex does not expose an output-token cap
  through this interface. Only the selected hosted participants receive data.
* The JSON receipt reports which model routes were selected, failures, task
  hashes, proposals, reviews and recommendation separately. Invalid, oversized,
  truncated or inconsistent streamed replies are refused, not treated as
  action commands. A `recommended_plan` is advice, not a claim of success or
  confirmation. `execution_authorized` and `executed` are always false. An
  operator may review the suggestion and submit their **own** scoped task to
  the existing Freefall action loop; no automatic forwarding from council yet.
* Tests use real provider adapter serialization/SSE parsing with isolated
  transport fixtures; a four-route test performs all nine logical calls
  without network or paid usage. Scripted failure paths cover API key fallback,
  free router rate limits, multi-model failure, malformed proposals, duplicate
  stream deltas, redaction and unapproved destinations. None demonstrate actual
  frontier model quality or a live signed-in user session.
* Next: actual local model-vs-model evaluation on unseen tasks; a trusted,
  receipt-bound review-to-execution handoff, connection selection in the Windows
  MGC interface, native Windows acceptance. No automatic installation, model
  download or payment from the council.

U79 regression evidence: 103 passing scoped Python tests (30 new council tests
plus provider/SSE/CLI tests); Ruff and Git whitespace checks passed. An additional
existing Codex subprocess timeout test failed identically on U78 and U79 in the
cloud because the fixture's restricted process could not find `sleep`. That
case is not a passing Windows acceptance test. On an installed Windows build,
the direct equivalent of the Python CLI is PowerShell's
`& 'C:\Program Files\Freefall\brain\python\python.exe' -I -B -m freefall.cli council ...`
(adjust to the user's actual install directory). U75 installed earlier does not
contain this U79 command; no upgrade is performed by the new CLI.

## Windows menu (U80)

Option 24 opens the council without launching the native capture/action loop.
Blank member selection uses the installed local Ollama model. Each hosted
member must be approved separately by typing `SHARE`; an API route that may
charge additionally requires `ALLOW API`. Declined members are skipped, not
replaced. The last `PLAN` confirmation convenes only the selected members.
Use the resulting JSON as a review aid; not a permission receipt. No screen,
account passwords or input injection. The menu calls the same CLI within its
process, so the task is not placed in a child process command line. 67 scoped
Windows menu and council tests passed on Linux; native Windows UI acceptance is
pending.

Local decoding also defaults to a bounded JSON schema for each proposal,
review and synthesis, following [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs),
[LM Studio](https://lmstudio.ai/docs/developer/openai-compat/structured-output) and
[llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md).
The client still independently validates every response; constrained decoding
cannot make a claim true. For a local server that does not implement
`response_format`, use `--plain-local` explicitly; no hidden retry or fallback.
Hosted provider payloads are unchanged. See [live CPU benchmark](../benchmarks/model-council-u80/README.md).

Live proof: the same two small local models failed the plain-output test but
completed all five council calls using the new constrained setup. The final
plan omitted an explicit source-hash verification requirement, so it failed full
semantic acceptance. The CLI's success code means it produced a structurally
valid recommendation, not that it solved the task. 142 combined regression
checks passed, including the menu and provider wire contracts.

## U83 frontend-safe standard input and capability discovery

For a local desktop frontend, `freefall council --capabilities` returns
`freefall.council.capabilities.v1` without reading configuration, starting a
model or touching the desktop. Detect this exact interface, not the package
version (older builds can have the same version number).

`--stdin` accepts one UTF-8 task piped until EOF, at most 6,000 characters and
24,000 UTF-8 bytes. It rejects non-UTF8, empty, oversized and control-character
inputs without loading configuration or making any provider request. It is
mutually exclusive with `--text` and `--capabilities`. Unlike command-line
text, the task does not appear in the worker's argument list; the process
still handles task content in memory, so keep secrets and personal data out
of tasks as appropriate.

`--local-only` refuses every hosted member or API/hosted permission flag,
including ChatGPT plan and free router routes. Existing loopback endpoint
validation still applies. A selected loopback inference server must actually
be local, not a user-configured proxy to cloud inference. The CLI receipt
includes `local_only` as an explicit boolean. Example on a local console:

```shell
printf '%s' 'Plan a safe edit of a local copy.' | freefall council --stdin --local-only --member ollama:qwen3:4b
```

A frontend should run the trusted installed backend with a fixed executable
and argument vector, bound input/output and timeout, parse the exact receipt
schema/hash, and display recommendations as inert text. No execution or
approval can be conferred by this interface. The 64 scoped regression tests
passed, including an actual subprocess using the CLI over stdin with a local
SSE transport fixture and multilingual task text, no hosted usage. This is
interface/transport verification, not a new model quality benchmark.

## U84: free consumer chat accounts, manual copy/paste

A free consumer web account is not generally an API credential. As of Dec 30,
2026, [Claude Code](https://support.claude.com/en/articles/14554922-claude-code-user-faq)
requires a paid plan or Console access, [DeepSeek API](https://api-docs.deepseek.com/quick_start/pricing/)
has metered pricing, and Google's [Gemini CLI terms](https://geminicli.com/docs/resources/tos-privacy/)
prohibit directly accessing its underlying OAuth service through third-party
tools. Gemini CLI also [announces a migration](https://geminicli.com/), so the
former consumer CLI route should not be assumed to be a stable free API.
The existing U79–83 local and explicitly approved official account/API routes
remain unchanged.

For people with ordinary free ChatGPT, Claude, Gemini or DeepSeek accounts,
Freefall now supports **manual copy/paste council packets**. The user signs into
the official sites themselves, selects what to share and pastes model responses
back into the application. There is no subscription requirement in this mode,
no special API key and no consumer-site automation. Availability and usage
limits at each site are controlled by its provider. Freefall never logs in,
reads cookies, contacts a provider, opens a site, captures the clipboard or
spends API credits. It cannot verify a manually pasted reply's actual author.
The model names in a receipt are operator-asserted labels, not authentication.

The new command is a local JSON-in/JSON-out state machine:

```sh
freefall manual-council capabilities
freefall manual-council start < start.json > proposals.json
freefall manual-council proposals < proposal-replies.json > reviews.json
freefall manual-council reviews < review-replies.json > synthesis.json
freefall manual-council finish < synthesis-reply.json > receipt.json
```

Create `start.json` as:

```json
{"task":"Plan a safe edit on a copy; include observable checks.",
 "members":["chatgpt","claude","gemini","deepseek"]}
```

For each packet in the output, manually open its fixed official chat URL if
you wish, copy the `prompt` text, and copy back its JSON response. Keep the
exact previous `state` object locally. The response format is
`{"member":"...","packet_id":"...","answer":{...}}`; the packet's prompt
specifies the exact member, digest and response schema. Do not copy the
whole state to a provider. Avoid sharing personal or confidential data;
the recognized-secret filter is not a complete privacy detector.

- `proposals` takes `{"state": <previous state>, "replies": [<replies>],
  "share_with": ["chatgpt","gemini"]}`. At least two distinct proposals
  must be present; users explicitly name two to four responders eligible to
  receive anonymous peer proposals. Others are omitted, not replaced.
- `reviews` takes `{"state": <previous state>, "replies": [<reviews>],
  "synthesize_with": "gemini"}`. At least two selected reviewers must reply;
  the named synthesis member must be one of them. Only that packet contains
  the peer critiques and proposals.
- `finish` takes `{"state": <previous state>, "reply": <synthesis reply>}`.
  It returns a recommendation and reports missing proposals/reviews. A
  model rejected due to quota or invalid output is not silently substituted.

These commands use bounded UTF-8 JSON via stdin (128 KiB, max depth 12), strict
duplicate-field/answer schema checks, fresh session IDs and task, state and
packet SHA-256 hashes. Exact stage, recipient and peer context are included in
the packet digest. State corruption, wrong-stage/session/recipient replies,
unknown votes, repeated members and recognized credentials are refused.
The hashes prevent accidental mixing, not determined forgery; there is no
signature or provider attestation. All accepted text is advice only.
The output always has `execution_authorized=false` and `executed=false`;
it does not go to the Freefall action loop. Clipboard/site GUI integration
is a separate frontend step.

**Test evidence:** actual local CLI subprocesses complete the four-member,
nine-packet propose → review → synthesis workflow with deterministic test
replies. A partial-quota path uses three proposals, two reviews and one
synthesis, and explicitly reports the omitted fourth member. Tests cover
recipient selection, wrong session/stage/member, state mutation, malformed
or oversized input, duplicate fields, invalid votes, recognized credentials,
replay across stages, and execution-field injection. No live model responses,
website login, provider network request, API cost or creative-quality claim.

The U84 scoped regression passed 75 tests and 5 subtests; Ruff passed. The
actual four-member CLI packet round-trip proof is
[here](../benchmarks/manual-council-u84/README.md).

## U87: optional exact cutter requirements before deliberation

For cutter tasks with explicitly selected machine-readable requirements,
add both `--requirements requirements.json` and
`--requirements-sha256 EXACT_REQUIREMENTS_SHA` to the existing
`cutter-council` command. See [U86 requirements schema](specialist-proposal-gate.md#u86-explicit-cutter-constraints-timing-and-order-review-only).
They must bind the same exact reviewed cutter input and pass the existing
contract before any provider call. This pilot accepts up to four required
shots. The exact requirements and task are sent only to the selected
council members under the existing explicit hosted consent rules;
do not include secrets or private material in hosted packets.

The local schema couples required duration and source bounds; a separate
exact semantic check verifies order, transitions, grade, framing and other
specified fields. With `--plain-local`, the independent check still applies.
Only proposals passing both checks are shown to peers or eligible for
selection. If no proposal satisfies the requirements, there is no selected
candidate and no fallback; constraints and input bytes are checked through
the entire deliberation. The receipt carries the requirement hash and
constraint-pair hash, not human authorization. For fully specified timing,
U86 deterministic compilation is much faster and needs no model.

[U87 actual model proof](../benchmarks/cutter-requirements-u87/README.md):
the exact failed U85 three-shot synthetic case, same 4B model and local
runtime, with the explicitly selected U86 requirements. One model call in
94.475s passed the existing contract and independent semantic check.
U86 deterministic compilation solved the same timing constraints without
model calls in 0.401s. No training or render permission was inferred.

## U92: read-only local Ollama model inventory

Run `freefall local-model-inventory` before choosing local council members.
This independent command makes exactly one bounded GET to the fixed
`http://127.0.0.1:11434/api/tags` endpoint documented by
[Ollama](https://docs.ollama.com/api/tags); ignores proxy environment
configuration, refuses redirects and compressed/oversized responses, and
does not load Freefall account configuration, call inference, download or
install a model, or send a task. No remote endpoint override is offered.

The output lists conservative candidate member strings, reported digest,
storage size, parameter and quantization metadata (if safe), with a response
hash. Known cloud/remote markers, malformed identities, missing digests,
non-GGUF rows, and zero-size entries are excluded, not treated as installed
local candidates. Duplicate model identities fail the inventory; untrusted
metadata outside the bounded allowlist is not displayed. An empty inventory or
unavailable local service is valid information, not permission to fall back.

This is **metadata reported by the local server**, not proof of the file
content, actual inference locality, GPU fit, model accuracy or zero-cost
inference. A local server can proxy requests and metadata can be forged.
Use only a personally trusted, offline-capable local server/model; verify the
actual local setup independently before sharing any task. The frontend must
still explicitly select members and use the existing review-only council.
No provider authentication or model execution is inferred from this receipt.

The actual CLI was exercised in three real child processes against an
isolated loopback synthetic HTTP fixture: two candidate models, two known
cloud aliases excluded, redirect and duplicate-field responses refused.
See `benchmarks/local-model-inventory-u92/wire-proof.json`. This verified
transport, not actual model installation on the user's laptop. Optional
Windows frontend model chooser integration remains separate.

# Local PC companion worker contract (v1)

This is the first installable-module integration boundary, not a network server. An existing phone companion may invoke the installed Freefall Python module through a fixed subprocess argument vector and pass one UTF-8 JSON request on stdin, then close stdin. No custom shell command or Python script accepted. The caller must provide authenticated, authorized local transport and a bounded task queue; do not expose this module directly to the internet, or configure it as a listener or service. Native app automation will be a separate typed interface retaining exact target binding, owner consent, stop, and outcome verification.

The existing Windows MSI already installs the Python package and native client. Both staging and post-install smoke checks now test this handshake. The MSI still requires a real Windows build/installer/uninstaller test.

## Handshake (no models, network, or PC interaction)

From an installed package, e.g. PowerShell:

```powershell
$python = "C:\Program Files\Freefall\brain\python\python.exe"
'{"version":1,"request_id":"test1","action":"capabilities","params":{}}' | & $python -I -B -m freefall.companion_worker
```

One JSON result with `version`, `request_id`, `status`, and a `result` or bounded error. Exit 0 means done, 2 rejected (unprocessable or missing approval), 1 failed. A review result is not an approved render, and a render result is not a published video. Never accept a process exit status alone as evidence of a completed remote task; check the structured status and artifact hashes.

## Typed local jobs

A local operator provides an existing, trusted, private workspace; each job is a direct directory such as `jobs/job1/` containing `plan.json` and the authorized local assets for its typed operation. Shorts jobs follow [the local Shorts workflow](youtube-channel-workflow.md). The request has only a job identifier; file paths, command-line arguments, tool paths, approvals and scripts cannot be supplied via request parameters.

```json
{"version":1,"request_id":"review1","action":"review_shorts","params":{"job_id":"job1"}}
```

Launch with `--workspace WORKSPACE` to receive manifest and source SHA-256 for local inspection. This checks structure and snapshots source bytes but **does not** certify the provenance or validate all video frames. A trusted local operator independently reviews the actual contents and rights, then approves this exact job and hashes through a private local approval store (recommended) or manual local launch flags. The remote request cannot grant its own approval.

```json
{"version":1,"request_id":"render1","action":"render_shorts","params":{"job_id":"job1"}}
```

For a companion integration, configure a separate, pre-existing owner-only approval directory outside the entire job workspace (not an ancestor or descendant). On Windows use a private local directory with an owner-only ACL, not a shared folder; the Windows ACL must be established and checked by the deploying operator. On POSIX the module checks directory ownership and mode. Do not expose this directory, the issuer, or arbitrary process argument construction to the remote caller. Use privileged local operator interaction, not the phone task payload, for approval.

After viewing the source, plan and any local audio, issue a receipt from a local terminal (replace the two hashes with the exact reviewed values):

```powershell
& $python -I -B -m freefall.companion_approval --workspace $jobsRoot --approval-dir $localApprovals --job job1 --manifest-sha256 $manifestHash --source-sha256 $sourceHash --confirm APPROVE
```

The fixed local worker arguments are `--workspace WORKSPACE --approval-dir PRIVATE_DIRECTORY --ffmpeg PATH --ffprobe PATH`. Receipts bind the workspace, job ID and both hashes, expire in 15 minutes and authorize one attempt. The worker consumes approval only after validating its snapshot; concurrent workers cannot both consume it. A failed or interrupted render after consumption requires a new job ID and fresh review, never automatic replay. Keep receipts and consumed markers under local operator control; do not remove them automatically. This is a local authorization boundary, not a replacement for authentication, private transport or isolation from hostile local processes.

For a manual, interactive standalone invocation only, the existing `--approved-job job1 --approved-manifest-sha256 HASH --approved-source-sha256 HASH` flags remain supported (mutually exclusive with the approval store). Configure paths and approvals locally; never accept them from phone/model text. Rendering verifies the exact approved manifest and source snapshot, creates a new `output/` directory, and returns verified clip hashes and relative paths. A duplicate job cannot overwrite existing output. There is no upload or publication code.

## Approved native motion and editorial jobs

The same worker now supports four additional fixed operations without screen
capture, a running model, or a listener:

- `review_motion` / `render_motion`: a `plan.json` following the
  [keyframed motion scene format](motion-graphics.md), with explicitly declared
  local image/font assets in the job root; the rendered file is `output/motion.mp4`.
- `review_timeline` / `render_timeline`: a `plan.json` following the
  [editorial timeline format](editorial-timeline.md), with hashed local clips
  and optional reviewed narration in the job root; the rendered file is
  `output/film.mp4`.

The request still takes exactly one job ID. Use a fresh ID for each stage;
never let remote text choose filesystem paths, executable locations, approval
settings, scripts or publication actions. For example:

```json
{"version":1,"request_id":"review-motion1","action":"review_motion","params":{"job_id":"motion1"}}
```

Review returns the exact raw `manifest_sha256`, plus `source_sha256`
(which for these two new job kinds is a **domain-separated asset-set digest**,
also returned as `asset_set_sha256`), profile, expected frame count and asset
count/bytes. Use those exact two reviewed digests with the **same** local
single-use approval issuer as above. The digest is computed from the job kind,
sorted exact basenames, SHA-256 and copied byte counts; it is not the hash of
one media file. Even a scene without external assets has a domain-bound
digest. A review of one job kind cannot approve another kind's render.

The worker copies direct regular assets into an empty private snapshot,
rejects linked, replaced, conflicting case-insensitive names and changed
hashes, validates the complete declarative plan, consumes only the specific
local approval, then invokes the bounded existing native render. Source bytes
and the reviewed manifest are never overwritten. A successful response
includes exact relative output paths, SHA-256, profile/rate/frame count,
duration, contact-sheet hash when available, `rendered: true` and
`uploaded: false`. Review checks structure and byte identity, not visual
quality or truth of copyright declarations.

This allows a caller to use typed, independently approved local HD motion or
editorial jobs without relying on unsupported desktop capture. It does **not**
provide an autonomous topic/research/script generator or authenticated
phone connection. A trusted existing companion would still need a bounded
adapter that implements these fixed requests, handles local approval and
cancellation, checks the returned artifacts, and never forwards arbitrary
command-line arguments. Both MSI staging and installed smoke checks require
the added actions and Full-HD profile in the handshake; actual Windows MSI
installation and phone pairing remain separate acceptance gates.


## Editorial review-only jobs

`review_editorial` is a separate typed operation. Its local `plan.json`
contains exactly `profile`, `script` and `editorial` (see
[editorial quality review](editorial-quality-review.md)). It returns packet and
manifest digests, issue codes with beat positions and timing/count summaries,
not private draft content or source evidence. No output directory is created,
no approval is issued/consumed, and `render_editorial` is not supported.
Media rendering still requires its own explicit approved snapshot.

## Future companion integration acceptance criteria

- Reuse the existing phone UI and keep current features intact; add a narrow versioned task action adapter only after authentication, authorization, local approval and remote cancellation are tested.
- Local approval store now implemented and tested; Windows ACL and identity isolation remain deployment prerequisites. Require strong authentication and encrypted private transport. Reject missing, stale, mismatched or duplicated requests; no generic remote scripts, shell, or process launch parameters.
- Bound request bodies, queues, timeouts and resource usage. Return structured progress and terminal status; distinguish rejection from failure, cancellation and needs-review. Never log user content or tokens.
- Run a scratch end-to-end Android→Windows fixture and real MSI install/uninstall before offering an installable companion release. Existing Freefall native Windows screen tasks retain the consent and exact-target controls; they are not exposed through this worker yet.

No private companion implementation is included in this public module, and no Android application changes have been made.

Optional local background audio in plan.json is bound to its SHA-256 in the
approved manifest. The worker copies and checks the exact asset in the private
job snapshot before rendering. It never fetches URLs or accepts a separate
remote path. See the local Shorts workflow for format and gain limits.

### Narrative review-only jobs

`review_narrative` accepts a fixed job ID whose local `plan.json` contains
exactly `profile`, `script` and `narrative`, as documented in
[narrative continuity](narrative-review.md). It returns only hashes,
structural counts, issue codes and review flags. No generation, source
fetch, rendering, upload, retention prediction or local approval is performed.

## Opt-in authenticated receiver (signed envelope v1)

This is an **offline-ready**, not a live MGC connection. An independently
trusted phone/adapter may sign typed v1 requests with its Ed25519 private key.
Freefall only enrolls the corresponding 32-byte public key, checked by the
local operator against its SHA-256 fingerprint obtained through a trusted
out-of-band channel. Private key creation, storage, transport, and mobile UI
are outside this implementation. Do not send any private key to the PC.

A local operator creates a **fresh empty** private pairing directory separate
from (not inside or above) both job workspace and approval directory. Use
trusted local parent directories; on Windows only the current user, SYSTEM,
and Administrators may access it. On POSIX use mode 0700. The enrollment
command never replaces an existing pairing, and only enrolls after explicit
local confirmation:

```powershell
& $python -I -B -m freefall.companion_auth --workspace $jobsRoot --auth-dir $pairDir --peer-public-key-hex $verifiedPublicKeyHex --fingerprint-sha256 $verifiedFingerprint --confirm PAIR
```

The output provides a random 32-byte receiver audience (64 lowercase hex
characters) and public-key fingerprint. Return these via the existing
trusted private channel. The pinned audience and key are bound to the local
workspace; not credentials the request may override.

Configure the existing local adapter with a **fixed** argument vector:
```powershell
& $python -I -B -m freefall.companion_worker --workspace $jobsRoot --auth-dir $pairDir --approval-dir $localApprovals --ffmpeg $ffmpeg --ffprobe $ffprobe
```
No remote action can supply or remove these arguments. When `--auth-dir` is
configured, unsigned requests are rejected; there is no downgrade fallback.
The older unsigned v1 CLI remains for trusted **local** callers only (e.g.
installer handshake); never expose that entrypoint to a remote caller.

The signed envelope is UTF-8 JSON of at most 24 KiB, exactly these fields:
```json
{
  "auth_version": 1,
  "audience": "<64 lowercase hex characters from enrollment>",
  "issued_at": 1798497000,
  "nonce": "<64 lowercase random hex characters, fresh each time>",
  "request_b64": "<canonical padded RFC 4648 base64 of exact inner v1 JSON bytes>",
  "signature": "<128 lowercase hex characters>"
}
```
Replace the example timestamp with current UTC Unix seconds. Sign the
following byte sequence with standard Ed25519 (RFC 8032), not pre-hashed:
```text
ASCII("freefall-companion-request-v1") || 0x00 ||
hex_decode(audience) || uint64_big_endian(issued_at) ||
hex_decode(nonce) || base64_decode(request_b64)
```
No JSON reserialization is needed for signing. The inner JSON retains its
existing 16 KiB limit, typed action and request ID. Every request, including
capabilities, must be signed. At verification and just before replay
consumption, a request must be non-future and less than 120 seconds old.
Synchronize clocks before use. The SQLite ledger consumes nonce and
case-insensitive request ID atomically before dispatch; repeated and
concurrent duplicates fail even across process restarts. Failed actions
consume their authenticated request too. Unique signed requests do NOT
replace local per-content approval: every paired render also requires
the separate expiring single-use approval receipt. Manual approval flags are
forbidden in paired mode. Windows privacy/ACL inspections of authorization
paths fail closed rather than weakening to warning-only.

The ledger holds at most 10,000 requests and is never silently reset or
pruned; when full, stop use and enroll into a new empty directory with a new
audience. Do not restore or clone an old replay database, rotate its key in
place, or allow the remote adapter to write pairing files. Stop the adapter
before revoking a pairing; remove access to the fixed invocation locally.
A missing, mismatched, or unavailable ledger rejects requests.

The signature authenticates the request **only**. It does not encrypt job
content, sign the response, establish TLS, protect against a malicious local
operator with filesystem/process access, manage the phone key, establish
a network listener, or rate-limit an external service. The existing
transport must still provide authentication, encryption, private isolation,
request and queue limits and cancellation. Native mobile-to-PC pairing,
Windows ACL/installation on the actual device, and MGC compatibility
remain acceptance gates. No changes to the MGC app.

### Installed-package smoke check

The Windows MSI staging and post-install checks also run:
```powershell
& $python -I -B -m freefall.package_smoke
```
It imports the current workflow modules and packaged JSON data, generates an
ephemeral synthetic signing key and private temporary store, launches the
actual installed worker with a signed capabilities request, verifies replay
and unsigned rejection, and opens/quits the Windows menu using a dummy
client file. It does not start a native client, use a model, access a real
phone/account, connect to a network, or create credentials outside the
temporary store. This catches missing bundled SQLite/Ed25519/authorization
dependencies before MSI handoff. The check is not proof of a live MGC
connection or a validated Windows installation until it runs there.

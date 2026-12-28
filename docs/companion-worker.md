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

A local operator provides an existing, trusted, private workspace; each job is a direct directory such as `jobs/job1/` containing `plan.json` and an authorized source video following [the local Shorts workflow](youtube-channel-workflow.md). The request has only a job identifier; file paths, command-line arguments, tool paths, approvals and scripts cannot be supplied via request parameters.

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

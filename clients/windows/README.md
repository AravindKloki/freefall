# Freefall for Windows

The Windows client: the shared Rust core (`../core`) plus real Windows
backends. One binary, `freefall-windows`, talks to the brain over the loopback
WebSocket like the macOS app does.

```
freefall-windows [--brain ws://127.0.0.1:8765/v1/session] [--text "..."]
                 [--mode dry-run|background|guide] [--private APP] [--seconds N]
freefall-windows --list-apps     # local-only inventory, no brain or screen sharing
freefall-windows --fake ...      # fake backends, any OS: nothing captured or touched
```

Dry-run is the default. Full screen is the default capture scope; `--private
APP` binds the session to one visible app process (pid plus process creation
time). An executable name (e.g. `notepad`) works only if one process matches.
A path-qualified name must match the reported full executable path (including
the extension), never a different installation with the same name. If more
than one process matches, run `--list-apps` and copy the exact
`pid:PID@START` token. The list is local-only and displays executable file
names and instance tokens, not document/window titles or screen contents.
A stale token, closed or minimized app, or reused PID is refused; it never
falls back to another instance or the whole display. The selected instance's
visible windows are shared together (not one document in a process).
The app name used by the sharing notice is refreshed from the pinned
process; the local token is not sent as the app name to the brain. Background
mode needs `--private APP`: it only acts on the bound app, and a full-screen
session binds none. The client prints what it shares before the first
frame, and Windows draws its yellow capture border around it while the run
lasts. `--private WindowsTerminal` is refused: its tabs can hold other
programs, so the agent could see or type into the wrong one. Start a shell in
a console window of its own (`conhost.exe powershell`) and name the shell.
A Store app is found by its own executable (`Notepad`, `CalculatorApp`), not by
ApplicationFrameHost, which draws every Store app's frame:
`--private ApplicationFrameHost` is refused for that reason. When no window
matches, the error lists the visible windows it considered (title, executable
file name, and why each did not count); titles can name your files, so edit
them before sharing that list.
Esc twice stops everything.

If the selected app is minimized, off the selected display, or temporarily
fails to provide a Windows.Graphics.Capture frame, Freefall holds the task's
screen updates. It releases any held input, invalidates old frame mappings and
element tables, and drops cached Private-mode capture streams. Commands and
accessibility queries cannot use the held picture; input after recovery must
cite a newly captured frame. Recovery is limited by the existing task/hold
timeouts, with no automatic replay, app restart, or switch of capture scope.
If the exact process exited, became unreadable or was replaced, the session
stops and asks for a new selection. Only the explicit temporary no-window or
no-frame capture errors are retried; device, ownership, permission and other
capture failures still stop the native runner.

Command results and replies go to stdout. The exit status is 0 when the task
is reported done by the brain, when you stopped it with Esc twice, or when
there was no `--text` (a connection check); 1 when any requested task stopped,
`--seconds` ran out or the run failed; 2 for bad arguments, including a blank
`--text`; 4 when the brain explicitly needs your answer. The Linux client
(`freefall-linux`) shares this runner. A numbered user task list waits for all
its requested tasks, ignoring model-created subtasks. Outcome-capable brains
distinguish a question from completion; legacy brains may not. Review actual
saved results rather than treating a brain report or exit code as proof of
artifact correctness.

If every build script fails on Windows with `LNK1104: cannot open file
...build_script_build-*.exe`, the checkout path is too long: files under
`clients\target` add about 130 characters, and the linker cannot open paths
over 260. Clone to a shorter path, or point Cargo at a short folder for the
session:

```powershell
$env:CARGO_TARGET_DIR = "C:\ft"
```

## What each part does

| Part | Windows API | Decisions (tested on any OS) |
|---|---|---|
| Process identity, window list | `OpenProcess` + `GetProcessTimes` (exited processes refused), `EnumWindows`, `IsWindowVisible`, `IsIconic`, `DWMWA_CLOAKED`, `DWMWA_EXTENDED_FRAME_BOUNDS` | `winlist.rs` |
| Capture, full screen | Windows.Graphics.Capture monitor item, D3D11 staging readback, WIC JPEG | `frame.rs` (crop, fit the longer edge to 1920) |
| Capture, Private mode | one capture item per top-level window of the target, composited on black; no window or a failed window capture means no frame; `Frame.owner` is the target; a window that grows past its capture gets a new one at the new size, started after the old one is closed (Windows 10 sends nothing to a second capture of the same window); until the new one sends its first frame the old cut-off picture is not used: if it does not start or sends nothing in 2 s, the grab fails and the next one opens a fresh capture | `frame.rs` (composite), `winlist.rs` (paint order) |
| Accessibility | `IUIAutomation`, `ElementFromHandleBuildCache` on the target's windows, one cache request (control view, subtree) | `uia.rs` (`to_ax`, rect mapping, re-locating an element) |
| Password manager windows (desktop apps) | The visible part blacked out of every frame before JPEG, full screen and Private mode: windows whose app image (QueryFullProcessImageNameW) is 1Password, Bitwarden, KeePassXC, KeePass, Dashlane, LastPass, Proton Pass or CredentialUIBroker, and Explorer's window titled exactly "Credential Manager"; a window above covers it unless it is layered, click-through (WS_EX_LAYERED, WS_EX_TRANSPARENT) or left out of capture (GetWindowDisplayAffinity); the list is read before and after each grab; `--show-password-managers` turns it off | `winlist.rs` (`password_manager_rects`), `win/capture.rs` |
| Secure fields | `IsPassword` cached; the value is never in the cache request and is read afterwards for plain fields only, never for a password field or under one; a password field is never acted on by element | `uia.rs` (`reads_value`, `plan_act`) |
| Act, background | `InvokePattern`, `TogglePattern`, `SelectionItemPattern`, `ExpandCollapsePattern`, `ValuePattern.SetValue`, `SetFocus`; raw lines as messages posted to the target's own windows (`WindowFromPoint` checked against the target; keys go to the target thread's focus or caret window, and a focus, caret or active window of another process (a WebView2 or browser embed) refuses the line with `off_target_window`; with neither, the window of the last `click` or `double` line (a drag, hold or scroll never sets it) or a unique visible writable `Edit`/`RichEdit*` child such as Windows 11 Notepad's `RichEditD2DPT`, never guessing across multiple fields; a window beyond focus and caret that is, holds or may be a password field (`ES_PASSWORD` on any edit by its real class, so WinForms and VCL too, or UIA `IsPassword` on it or inside it; unreadable counts as one) refuses the line rather than sending it to another field, and a click on the top window itself or on a window that is gone falls back to the active window (UIA calls time out after 2 s, and a hung app counts as unreadable); plain text typing is read back through UIA `TextPattern`/`ValuePattern` afterwards, never from a password field or one under it: text that changed in any way counts as delivered (autocomplete, autocorrect, a length limit), and only a field left unchanged for 1 s, and still unchanged 300 ms after its UI thread answers a message, fails with `type_not_delivered` (a thread that does not answer within 2 s is not checked)). The pointer never moves. Shortcuts with modifiers need drive mode. | `uia.rs` (`plan_act`), `background.rs` (`verify_typed`), `winlist.rs` (`background_key_target`) |
| Act, drive | `SendInput`, every record tagged `EVENT_TAG` in `dwExtraInfo`; typed text goes one character per call with a 15 ms pause at every length (one burst lost and repeated characters in Windows 11 Notepad, and squeezing long lines down to 6 ms still corrupted 2,000-character runs, public #939); the brain refuses a Drive `type` line over 1,000 characters (about 15 s) and tells the model to split it; before each character after the first, a user key or button press, a scroll, lost hooks, a held modifier or another window in front stops the line and lets go of held keys; refused while the user holds left or right Shift, Ctrl, Alt or Win (keys the agent holds itself are left out); in Private mode every point and press must be on the target's window and keys go out only while it is in front; punctuation through `VkKeyScanExW` on the foreground layout | `keys.rs` (`drive`, `pace_typing`, `modifier_guard`, `require_on_target`) |
| Held keys and buttons | what the agent holds (`hold control`, `hold mouse`) is tracked and let go of on Esc twice, takeover, `release all`, a `SendInput` that Windows cuts short (including a character left half typed) and exit; `computer.input.nack` lists what was released | core `plan::Held`, `Input::release_all`; `keys.rs` |
| Esc twice, takeover | `WH_KEYBOARD_LL` and `WH_MOUSE_LL` on their own thread, never swallowing input; the session polls them between brain messages and before every command; if the hook loop fails (`GetMessageW` returns -1) the session stops as if Esc was pressed twice | `hooks.rs`, core `safety.rs`, `session.rs` (`poll_user`) |

Esc twice stops the session in every mode. Takeover (user input interrupting
the agent) applies while commands run or the agent holds a key or button,
and not in background or guide mode, as in the macOS app: the rest of the
batch never runs and held keys are let go.

Esc twice may not reach Freefall while a window running as administrator
has focus: Windows does not pass input meant for an elevated window to a
non-elevated process's hooks. Click a normal window first, or close the
terminal running `freefall-windows`. The client says so before the first frame.

Drive mode needs a consent UI the headless binary does not have, so
`freefall-windows` refuses `--mode drive` today (TODO in
`clients/core/src/runner.rs`). The drive fixes above are tested with fakes on
any OS and, on the Windows runner, by `tests/e2e_windows.rs`; none has run on
a real desktop yet.

The session sends `platform: "windows"` in `session.create`, so the brain plans
ctrl shortcuts (`cmd` is the Windows key there), the safety gate confirms
Shift+Delete and checks other combos for risk, and typed text goes through
the Windows shell deny rules.

Coordinates: the client is per-monitor DPI aware (v2), so global points are
physical pixels and every display reports scale 1. Full-screen capture uses
the primary monitor (display 1). At startup, `--private APP` picks the monitor
showing the largest part of the app's topmost visible window. It stays on
that monitor for the session. If you move the app to another monitor, start
a new session there.

## Tests

```
make test-windows      # every decision above, on any OS
make check-windows     # the real backends type-check for x86_64-pc-windows-msvc, warnings denied
make test-clients      # plus the real brain: tests/brain_platform.rs checks ctrl is planned for this client
```

`tests/e2e_windows.rs` runs on a real Windows desktop only (the
`windows-latest` CI job sets `FREEFALL_WINDOWS_E2E=1`): it starts the brain
with a scripted fake model and the fixture app (`src/bin/fixture.rs`: a Name
field, a Password field holding a known secret, a button), binds to the
fixture in Private mode, types into the field and presses the button through
UI Automation, and checks that the fixture saw the press, the secret never
appeared in any tree, every read and frame was the fixture's, a full-screen
frame is a JPEG of the primary display, and the hooks turn the user's Esc
twice into a stop while ignoring the agent's own tagged Esc.

## Windows CI coverage

The [CI workflow](../../.github/workflows/ci.yml) runs Clippy and the Rust
client tests on a Windows runner, then the desktop end-to-end tests against
the fixture app: capture, UI Automation and the hooks. The separate `msi` job
builds the installer, then installs, checks and removes it.

Try the release on your own setup and report differences, especially for
particular apps, Windows versions and display configurations.

## Packaging

`packaging/build-msi.ps1` builds `Freefall-<version>-x64.msi` (WiX 5, pinned):
the release client in `bin\` (added to PATH), the python.org Windows
embeddable Python in `brain\python\` (version and SHA-256 pinned in the
script), the brain and its dependencies next to it, `freefall-brain.cmd`
to start it on loopback, and `freefall.cmd`, the Start menu entry. Only
`bin\` goes on PATH, so `bin\freefall-brain.cmd` runs the brain launcher one
folder up: `freefall-brain.cmd` (arguments pass through, e.g. `--port 8799`)
and `freefall-windows` both work by name in a new terminal (public #1105).

- **Started by hand.** `freefall-windows` run from a terminal, without
  `--fake`, starts the bundled brain itself when nothing listens at `--brain`
  (public #1213: it used to stop at "connection refused"). It finds the brain
  one folder above its own `bin\` (`brain\python\python.exe`), runs it the
  way `freefall-brain.cmd` does on the `--brain` port, waits up to a minute
  for it to listen, prints its notes (a missing model key, for one), and
  stops it when the run ends; the brain also exits when the client's pipe to
  it closes. If the brain exits before it listens, never listens, or dies
  during the run, the error ends with the brain's own output, one `brain:`
  line each. `--fake` never starts one (it is the Start menu entry's check),
  and a client outside an install adds how to start a brain to "cannot reach
  the brain".

- **The brain proves it is ours.** A brain the client or the Start menu entry
  starts gets a fresh 32-byte owner token in `FREEFALL_OWNER_TOKEN` (the
  entry makes it with the bundled Python). Every client run sends a fresh
  nonce and HMAC-SHA256(token, "freefall owner app\n" + nonce) in
  `session.create` and needs HMAC-SHA256(token, "freefall owner brain\n" +
  nonce) back in `session.created`: the Mac app's handshake. Until then the
  client acts on nothing the brain sends (no command, element table or
  confirmation reply), and without it the run stops with "brain not
  verified" before any frame. The token never crosses the socket. If another
  program (not a Freefall brain) holds the asked port, the client starts its
  brain on the next free one, up to 10 ports on. A brain started by hand
  (`freefall-brain.cmd`, no token) is used as it is, and the run prints
  "brain not verified: this launch did not start the brain".

- **A second launch.** A brain started with a token serves only the
  Freefall that started it. A second Start menu launch, or
  `freefall-windows` in a terminal, while that brain runs is refused by
  it: the client says "another Freefall is running ... Close that Freefall
  first (on Windows, the "Freefall brain" window on the taskbar)" and exits
  3, and the Start menu entry prints "Freefall is already running" at once
  instead of waiting a minute for a second brain that cannot get the port.
  If the first launch's brain window was closed, `freefall-windows` starts
  its own brain with a fresh token.

- **Keys and hosted services.** The brain the client or the Start menu entry
  starts keeps the keys set in the shell (that is where the planner's key
  lives on Windows), but runs with `serve --only-named-hosted`: the safety
  check and speech-to-text use a hosted model only when you named one
  (`decider` / `stt` in the brain's config file, `FREEFALL_DECIDER` /
  `FREEFALL_STT`, or `--decider` / `--stt` to `freefall-brain.cmd`).
  Otherwise the safety check is the offline `local` checker and push to talk
  is off, even with `OPENAI_API_KEY` set, and the brain prints a `note:`
  saying so (public #1250). Every run then prints which hosted services the
  brain sends the screen, text or audio to, from its `session.created`, for
  example `hosted services the brain sends screen, text or audio to:
  Anthropic (planner)`. A self-hosted server is named when its
  `FREEFALL_<VENDOR>_BASE_URL` in this shell is not loopback; an
  OpenAI-compatible server without one is named as "set in the brain's
  config". `freefall-brain.cmd` run by hand does not add the flag.

- **What a user sees.** The Start menu entry "Freefall" runs
  `freefall.cmd`, checks the brain without capture and starts the bundled
  brain in a minimized window. The Start menu will not reuse an unverified
  pre-existing brain. Its startup probe and tasks require owner proof. The
  readiness check uses a monotonic 60-second total budget, including each
  connection attempt, so a stuck handshake cannot extend startup indefinitely. Once connected, the installed
  Python opens the interactive workflow menu:

  1. **Preview** (default): plans only; no mouse or keyboard input.
  2. **Guide**: asks for guidance; never acts. This is a console workflow,
     not the macOS visual overlay.
  3. **Background**: requires an already-open app executable name or exact
     instance token from option 7, and an explicit `YES` for that one task. The native client's Private-mode
     binding, sharing notice and confirmation gate still apply; it will
     never be launched with `--yes` or `--show-password-managers`.
  4. **Connection and model diagnostics**: runs the existing doctor
     without paid provider pings.
  5. **Open an installed Windows app**: paste its absolute local EXE path
     and type `YES`. No command shell or arguments are used, and the new app
     does not inherit provider API keys or the brain-owner token. Wait for
     the actual app window, then choose Background to let Freefall act in it.
     Apps that need specialized license environment variables should be opened
     normally instead. This is a user-approved launcher, not automatic
     cross-app model control.
  6. **Blender: inspect, edit a project copy, or create a demo car**: choose a trusted Blender
     executable and .blend. The first fixed native operations inspect the
     active scene, or translate one exact object in local scene units into a
     new file, after explicit confirmation. Blender runs in background with
     factory settings and automatic script execution disabled; no arbitrary
     script, hosted model or screenshots are required. The copy is reopened
     to verify the translation, and an existing destination is never
     replaced. This is not a sandbox for malicious .blend files; use trusted
     projects and backups. Blender must already be installed.
     The third option creates the fixed, original [Kestrel GT benchmark](../../docs/car-benchmark.md)
     in a fresh verified project after explicit CREATE confirmation.
     The fourth creates an original [Sora 98 coupe](../../docs/sora98-benchmark.md);
     the fifth prepares a separate verified UV/LOD/rig/collision candidate after PREPARE.
     The sixth benchmarks local GLB metadata without opening Blender or loading external resources.
     The seventh validates a local [metric vehicle packaging brief](../../docs/automotive-design-workflow.md).
     The eighth generates a fresh technical side/plan SVG hard-point schematic after CREATE confirmation.
     Options 9 and 10 create and prepare the [package-led Ardent GT](../../docs/ardent-gt-benchmark.md) with separate wheel and panel pivots, UVs and LODs.
     Option 11 audits stored Blender mesh quality.
  7. **List visible Windows app instances**: local, read-only enumeration;
     copy a fresh exact token for the app prompt. No screen capture, task,
     model call or input occurs. A 15-second menu timeout bounds the listing.
  8. **Q**: exits the menu; close the "Freefall brain" window to stop
     the bundled brain as well.

  Each task can specify a 1–600 second time limit (default 30). Preview and
  Guide can share one named app, or require typing `SCREEN` explicitly to
  share the whole screen, subject to the client's disclosure/consent. Each
  task requires owner proof before connecting or capturing. Task punctuation and Unicode are preserved using an
  argument vector; the task is not interpreted by a command shell. The
  native client retains its existing emergency stop (Esc twice) and
  validates target identity and permissions. Drive mode remains unavailable.
  The package still ships only the existing client and bundled Python;
  the build writes cmd launchers with CRLF line endings.
  Apps and features lists Freefall and removes it.
- **Package check.** Before installing anything, the `msi` CI job and the
  release job run `scripts/ci/check_msi.py tables` on the built MSI. It reads
  the MSI's own database and fails unless it ships `freefall.cmd`, both
  `freefall-brain.cmd` copies, the client, the brain's `python.exe` and
  `LICENSE.txt`, the Start menu entry running `freefall.cmd`, the PATH entry,
  the setup pages and the upgrade code. The v0.2.0 MSI had no launchers, no
  Start menu entry and no setup pages (public #1440, #1462). The same script
  runs locally with msitools: `python3 scripts/ci/check_msi.py tables <msi>`.
- **No Visual C++ runtime needed.** The client links the C runtime in
  (`+crt-static`): a clean Windows has no Visual C++ runtime, and the
  v0.2.0 client needed `VCRUNTIME140.dll`. The CI runners have that runtime,
  so the build checks the client's imports (`check_msi.py imports`) instead.
- **Install check.** The `msi` CI job and the release job run
  `packaging/check-msi.ps1` on the runner after the build. It installs the
  MSI silently and checks the Apps and features entry (name, version,
  publisher, uninstall command), the Start menu entry and its target, the
  installed files, that the installed brain imports, and, with the PATH a
  new terminal gets, that `freefall-brain.cmd` and `freefall-windows` are
  found by name and the brain starts by name. Then it uninstalls
  and checks that the entry, the Start menu entry and the folder are gone.

- **Signed Python.** Windows Smart App Control, which runs only signed or
  reputable code, blocked the unsigned `_asyncio.pyd` and `_overlapped.pyd` of
  the earlier standalone CPython, so the brain could not start (public #810).
  python.org's embeddable Python is signed, and the build fails unless every
  `.exe`, `.dll` and `.pyd` in it has a valid signature from an exact,
  expected signer, matched by certificate thumbprint and common name: the
  Python Software Foundation for everything except `vcruntime140.dll` and
  `vcruntime140_1.dll`, which are Microsoft's: their own signature ("Microsoft
  Windows Software Compatibility Publisher"), or the Windows system catalog's
  ("Microsoft Windows"), which Windows can report instead because it ships the
  same DLLs. The SHA-256 pin on the archive fixes the files themselves. A
  failed check lists every file that did not match.
- **Hash-locked dependencies,** as the macOS DMG does: every dependency is an
  exact pin in `pyproject.toml` (with `pywin32`, mcp's Windows-only
  dependency, under a `sys_platform == 'win32'` marker), installed from
  `scripts/brain-lock-windows.txt` (`python3 scripts/dmg_brain.py lock`
  regenerates it with `uv pip compile --python-platform x86_64-pc-windows-msvc
  --generate-hashes`) with `--require-hashes --no-deps`, wheels only, from
  PyPI only, with `PIP_CONFIG_FILE` set to the null device and no `PIP_*`
  variable from the build machine. The build fails if the lock and the pins
  differ or if pip installed anything that is not an exact pin. The embeddable
  Python has no pip, so a host Python of the same minor version installs into
  its `Lib\site-packages` through a throwaway build venv, and the brain itself
  is built offline (`--no-build-isolation --no-index`) with the locked
  setuptools.
- **Only what the brain runs,** as the macOS DMG does (`PRUNE_SITE` in
  `scripts/dmg_brain.py`). setuptools is left out after the build: its
  unsigned launchers would ship, and its `distutils-precedence.pth` would run
  at every brain start. Of pywin32 only what mcp imports stays: `pywintypes`,
  `win32api`, `win32con` and `win32job` (with `_win32sysloader` and the
  pywintypes DLL). Pythonwin, COM, ISAPI, the service host, the demos, tests,
  headers and the other extension modules are left out. The build, and the
  install check on the installed copy, import these modules and fail if they
  do not load.
- **Still unsigned:** the client and the compiled parts of some dependency
  wheels (cffi, cryptography, msgpack, pillow, pydantic-core, pywin32,
  rpds-py, websockets). The build prints them; Smart App Control judges those
  by reputation.
- **Isolated brain:** `freefall-brain.cmd` runs `python.exe -I -B`, so user
  site-packages, `PYTHONPATH` and `PYTHONUSERBASE` cannot load code into it.
- **No build-machine paths:** the client is built with `--remap-path-prefix`
  for the checkout and the cargo home, pip installs with `--no-compile`,
  `direct_url.json` and the console-script launchers are removed, byte-code is
  compiled once with
  `python -B -m compileall -f -s <stage> -p brain\python --invalidation-mode unchecked-hash`,
  and the build fails if any staged file still names the checkout, the stage
  folder or the cargo home.

It builds a file; it does not sign, upload or publish. The `msi` CI job runs it
on every pull request, with Python 3.13 as the host.

```
pwsh clients/windows/packaging/build-msi.ps1 -HostPython python
```

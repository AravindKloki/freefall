# Freefall refinement and regression loop

The goal is general-purpose reliable software control, not a collection of
fixed vehicle generators. The skill catalog is reference material; it does
not mean each application or task is already supported.

## One repeatable cycle

- Identify the user objective, target app, input permissions, delivery format,
  and measurable acceptance criteria. Choose a native interface if available,
  otherwise the scoped Windows UI. Keep user originals intact.
- Record the baseline and expected failure. Make the smallest cohesive change.
  Exercise the actual workflow entry point against a disposable fixture,
  not only an isolated helper or simulated success.
- Repeat prior tests and add one regression test that detects the failure.
  Check input preservation and refuse unexpected scope, stale targets, missing
  files, existing output, invalid input and cancelled operations.
- Independently reopen saved output, compare semantic content and inspect
  visible results. For multi-step tasks distinguish planned, attempted,
  verified and blocked. Never present blocked checks as passes.
- For unexpected failures, replay the same test against the previous commit
  before diagnosing a regression. Record environment limitations separately;
  never disable permission or security checks to make a test green.
- Commit only verified changes on the refinement branch. Report actual
  passed/failed/blocked counts and remaining real-machine tests.

## Acceptance matrix

| Task area | Representative success check | Remaining platform check |
| --- | --- | --- |
| Windows control | correct app target, bounded wait, scope and confirmation enforced, actual result | native Windows runtime and installer |
| Blender | original unchanged; correct object edits or new model; audit geometry/UV/weights; reopen and export/reimport | visual quality and runtime asset performance |
| Unreal | import scratch asset, verify materials, bounds, skeleton/LOD, configure vehicle, run a test map | real UE editor, Chaos vehicle and profiling |
| CAD / engineering | units, named geometry, quantities and dimensions match independent checks; original unchanged | actual CAD/analysis tool, domain validation by qualified person |
| Docs, spreadsheets, presentations | correct content, formulas, pages/slides and file integrity; render and inspect | target application reopen/visual parity |
| Creative media | intended resolution/timing/content, editable files where requested, rights and provenance | playback/engine integration and visual or listening review |

Only add capabilities whose supported interfaces, permitted scope and success
criteria can be exercised. A passing benchmark is evidence about that task,
not a claim of flawless execution of every possible request.

## Ardent UV regression example (Blender 4.3.2)

| Check | Previous prepared mesh | Refined prepared mesh |
| --- | ---: | ---: |
| LOD0 collapsed texture UV triangles | 12,363 | 0 |
| LOD1 collapsed texture UV triangles | 4,617 | 0 |
| LOD2 collapsed texture UV triangles | 2,355 | 0 |
| Geometry degenerates across all three LODs | 0 | 0 |
| Packed UV degenerates across all three LODs | 0 | 0 |
| Triangles LOD0 / LOD1 / LOD2 | 34,950 / 20,270 / 10,134 | 34,950 / 20,270 / 10,134 |

The first correction passed stored-mesh checks, but a real GLB round trip
exposed two UV triangles collapsing from float32 V-axis inversion. A second
correction screened this conversion and fixed unstable triangles using a
packed fallback. Actual FBX LOD0/1/2 and GLB reimports then passed both UV
layer checks, triangle counts, pivots and nine-bone hierarchy. Texture seam
quality and Unreal runtime acceptance remain open. The GLB round trip is
now part of the native Ardent fixture regression.

The wider Python Windows/security/menu/asset suite ran 1,393 collected tests.
Of these, 70 integration cases halted at denied Unix-socket creation, and all
70 reproduced on the previous commit in the same environment. Rerunning the
remaining cases resulted in 1,317 passed, 6 platform skips and nine passing
subtests. This is not evidence that the blocked integrations passed.

## Windows instance selection regression

Previously a bare executable name selected the topmost matching process,
and a path-qualified selector compared only the file stem. This could choose
a different running copy of an app. The local `--list-apps` command (menu 7)
lists up to 80 eligible visible process instances by executable name and
PID + creation time, without reading document titles or contacting the brain.
Names now require a unique matching process; path-qualified requests match
the reported executable path. Exact selectors are rechecked before sharing
and fail on stale identity, hidden/minimized windows, unreadable process
or shared frame hosts. Same-process windows continue to be shared together.

Regression fixtures cover same-name processes, duplicate windows of one
process, wrong installation path, stale/reused PID, hidden and unreadable
instances, malformed selectors, forbidden frame hosts, and bounded inventory.
The standalone CLI is also tested without a Windows desktop, and a Windows-only
fixture checks actual enumeration of two same-name processes and a closed
selection. The latter is ready for Windows CI; it has not been executed in
the Linux cloud. Windows-target compilation and Clippy with warnings denied
pass; 143 Windows-client and 99 core OS-neutral unit tests, 2 standalone CLI
tests and 28 Python menu tests (9 subtests) pass. A concurrent run exposed
one timing-sensitive core socket test; the unchanged core passed all 99 on
a serial rerun. Do not claim all timing problems eliminated from this evidence.

## Task lifecycle regression (native CLI and real scripted brain)

The native runner previously finished on any `task.updated` with state
`done` or `stopped`. A real two-item user list could exit after item one,
and a planner question was counted as completion because the state was
also `done`. Both failures were reproduced using an isolated clean build of
the previous commit, with the actual Python brain and fake desktop/model:
the list printed one of two expected replies and the question returned
success. No user files, network services, or real input were involved.

The runner now distinguishes user-origin requests from model subtasks,
waits for every published user-list member (including queued entries), and
does not claim success if a member stopped. An optional `task.outcome`
capability provides terminal outcome information to the native client
without changing legacy app updates. A question needing an answer returns
exit 4, leaves the question visible, and never silently retries the task.
In real scripted brain tests a two-item list finishes both items, while a
question stops the list with the unstarted item reported. Reported terminal
completion is not proof of a correct file or real application result;
preview/Guide and fake backends explicitly distinguish plans/simulation
from app input.

The regression includes core, protocol, Windows client, real scripted brain,
protocol compatibility, and Python task/menu cases. Native Windows live
application/installer acceptance remains a separate milestone.

Final checks for this cycle: 101 core, 143 Windows-client and 4 protocol
unit tests, 9 protocol-spec tests, 2 standalone CLI tests, 6 real-scripted
brain runner tests, and 137 Python regressions passed (plus 9 subtests).
Windows-target check/Clippy and host core/protocol Clippy passed with
warnings denied. The two new real-brain defect tests failed on the previous
clean commit before passing here.

## Private-mode capture recovery regression

The previous core could accept an input line based on an old frame after its
own bound window went away between capture and input. A clean baseline build
with a controlled hidden fixture reproduced this: the fake input backend
reported a click as posted. It is a core fixture result, not a claim that the
real Windows backend actually clicked a minimized app.

Now the exact process start time is checked before capture, acting and
accessibility queries. A live but hidden app or unavailable selected display
enters a local frame hold. Windows also recognizes only its explicit
temporary no-window/no-frame WGC failures. Cached window streams, coordinate
and accessibility mappings and old focus data are invalidated, and any held
input is released. No old or unframed input is replayed after restoration;
the app needs a fresh frame and new command. A reused/exited/unreadable
process or foreign frame latches the capture guard; the native runner
reports the blocker rather than selecting another process. Other capture
errors still fail, and prior frame mappings are invalidated even if a
lower-level caller catches the error. Existing timeout and stop mechanisms
remain in force.

Tests cover hiding between frames, a temporary error and recovery, an old
element table, raw stale and unframed keys, an AX query while held, fatal
capture errors, and permanent PID reuse. Real scripted-brain tests exercise
the held-first-frame recovery and the initial process guard. A Windows-only
fixture test minimizes/restores its own app and closes it; cross-compilation
cannot substitute for running that fixture on Windows.

Final checks: 101 core, 144 Windows-client and 4 protocol unit tests; 43
simulated session tests; and all 15 actual scripted Python-brain tests
passed (307 total). The original background scripted test was refused by
the cloud's read-only default home acting-lock path; the whole real-brain
suite passed in a dedicated writable test home with the normal exclusive
acting lock intact and fake desktop backends only. Host core/protocol Clippy
and Windows-target check/Clippy with warnings denied passed. The new
Windows-only minimize/restore fixture was type-checked, not executed here.

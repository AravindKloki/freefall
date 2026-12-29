# Cloud platform and socket audit, 29 December 2026

The delivered U53 verification recorded 2,192 tests in scope, 2,119 selected,
2,084 passing, 35 conditionally skipped and 73 deselected after identical
failures on the clean U42 baseline. The archived source/build and report did
not preserve the exact original 35 or 73 node-ID lists. These current scoped
runs are fresh evidence, **not** a claim that those historical counts have
been individually reconciled or that the complete test suite has passed.

## Platform and optional prerequisites

Current full collection at U59: 13,457 nodes (collection only). Across the
current active Linux static skip markers and two explicitly invoked opt-in
tests, 52 nodes skipped. All 20 involved test modules are byte-identical to
the archived U53 version. A separate portable counterpart run passed 85,
skipped 15 and deliberately deselected one overlapping package smoke test.

| Fresh audited category | Nodes | Resolution |
| --- | ---: | --- |
| Native Windows desktop, ACL, hook, input, socketpair, display, installer or file locking | 25 | Native Windows CI and actual device acceptance |
| macOS application bundle | 3 | macOS runner |
| PowerShell / MSI script prerequisites | 9 | PowerShell on matching CI runner |
| Linux real ACL | 1 | A real ACL-capable filesystem |
| Source-only documentation and developer checkout paths | 12 | Intended upstream development checkout; not a production failure |
| Explicit local eSpeak/FFmpeg integration | 1 | **Recovered and passed** |
| Explicit Music Studio server integration | 1 | Trusted pinned local server and opt-in |

Verified official Debian snapshot packages (signed repository metadata and
package SHA-256), extracted into an isolated workspace without modifying
system installation or permissions. The bilingual eSpeak NG 1.52.0 test
actually passed (1.90s); it is a non-neural synthesis fixture, not voice
naturalness evidence. The `setfacl` 2.3.2 executable was recovered but the
ACL test still skipped in both work and temporary locations because the
cloud filesystem refused the test ACL xattr (Invalid argument). Thus 51
of the 52 fresh skip nodes remain for their specific prerequisites.

## Socket scope

Direct capability probe: IPv4 and IPv6 loopback TCP bind succeeded; creating
an AF_UNIX stream socket failed with PermissionError errno 1 (Operation not
permitted). Reproduced the Unix WebSocket fixture startup failure at socket
creation, before Freefall application behavior. Actual service startup also
failed before signaling ready. No sandbox restrictions circumvented.

- Hermetic 119-node HTTP loop, control, bind and security scope: initially
  116 passed / 3 failed under inherited test environment. Two used an
  inherited SOCKS proxy without the optional httpx socksio dependency; one
  tried to create a private directory in read-only HOME. All **119 passed**
  in 8.42s with an explicitly isolated test-only HOME and cleared inherited
  SOCKS proxy variables. Production proxy/security behavior was not changed.
- A separate representative 14-node real transport scope: 10 direct AF_UNIX
  permission errors, two consequent startup timeouts, two passed. The TCP
  Windows-style authentication test rejected missing/wrong tokens and
  accepted the right token; HTTP auth passed.
- Eight selected transport test/helper modules and three production
  socket/HTTP/private-directory modules were verified byte-identical to
  archived U53. No new regression indicated by these permission failures.
- Recovered hermetic nodes:
  `test_http_client_loops.py::test_only_loopback_clients_ignore_environment`,
  `test_http_client_loops.py::test_loopback_skips_proxy_but_remote_still_uses_it`,
  `test_serve_bind.py::test_serve_itself_takes_the_flag`.

Use a normal authorized Linux/macOS/Windows CI runner to test actual Unix and
Windows transport and platform functionality. Existing CI matrix is present
in source; latest U59 GitHub push showed no workflow runs. Investigate pinned
optional SOCKS support or a clear config diagnostic separately. Never weaken
auth, disable sandbox controls, treat mock TCP as native Unix acceptance, or
claim real Windows/MGC acceptance without the user's device. Laptop remained
offline at 08:40 IST. No production code changes came from this audit.

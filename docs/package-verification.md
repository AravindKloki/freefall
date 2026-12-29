# Build and package verification

The Python package version remains 0.3.1, with the changes on the
`windows-refinement` branch (identify a build by commit/tree and artifact
SHA-256, not version alone). This is an experimental build; do not install
it over a production environment until native acceptance.

## Python wheel
From a clean checkout with the reviewed build requirements installed:
```text
python -m pip wheel --no-deps --no-build-isolation --no-index --wheel-dir dist .
```
The wheel contains the Python worker and workflows, not the native Windows
client or the MSI. Install in a fresh virtual environment with the pinned
dependencies in pyproject.toml (platform markers matter; the Windows MSI
lock is in scripts/brain-lock-windows.txt). A no-deps wheel install is only
appropriate when those exact runtime dependencies are already installed.
For example on Windows:
```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .\dist\freefall-0.3.1-py3-none-any.whl
.\.venv\Scripts\python.exe -I -B -m freefall.package_smoke
```
This user-installed wheel may download dependencies from PyPI; do not use
untrusted package indexes or install as administrator. The standalone MSI
uses its stricter reviewed hash lock and signed embedded Python procedure.

## Windows MSI
Use a Windows x64 build host, Rust, PowerShell, WiX 5, and the matching
full Python version from the existing installer instructions in
[clients/windows/README.md](../clients/windows/README.md). Build:
```powershell
pwsh clients/windows/packaging/build-msi.ps1 -HostPython python
```
The script retains signature/hash checks on Python and the dependency lock,
and now runs the signed local companion package smoke after the staged
installation. The post-install verification script runs the same smoke plus
the actual installed menu and other checks. Run it on an isolated Windows test
host only, because it installs and uninstalls the test MSI; see the Windows
README. No installer is signed or uploaded by the build script.

## Gates
Python smoke success verifies imports, the data catalog, one real subprocess
signed capabilities handshake with an ephemeral synthetic peer, replay and
unsigned rejection, and menu open/quit. It is not validation of Windows
desktop capture or input, installer lifecycle, device ACLs on Windows,
model credentials/inference, phone transport, actual Unity/Unreal/ETABS
connections, or complete autonomous media production. Verify all of those
on the intended setup before relying on the build.

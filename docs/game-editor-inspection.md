# Scoped game editor inspection

## Unreal Engine: offline inventory

Select a **trusted local, stable scratch project**. In Windows menu 16 or
from the CLI, use its full direct .uproject path:
```powershell
python -m freefall.game_project "C:\Projects\Racer\Racer.uproject"
```

The v3 JSON descriptor is read only, with a 1 MiB limit, strict duplicate
field and declaration checks. The report shows the declared engine
association, named modules and explicitly enabled/disabled plugins. It
counts .uasset, .umap, .uexp, .ubulk and .uptnl file names/sizes in the root
Content directory, samples maps and sidecars without matching primary
packages, and hashes the ordered path/size inventory (not asset contents).
It rejects links, Windows reparse points, non-regular entries, path/package
case collisions, excessive names, depth >64, and >100,000 entries. It does
not open binary assets, launch Unreal, scan Config/Saved/Source/plugin
content or follow additional descriptor paths. A missing Content directory
is reported as such, not assumed complete. It cannot establish actor counts,
asset validity, dependencies, plugin availability, build or rendering
quality; the file snapshot is not atomic.

References: Epic's [project descriptor](https://dev.epicgames.com/documentation/unreal-engine/API/Runtime/Projects/FProjectDescriptor),
[project association and v3 example](https://dev.epicgames.com/documentation/unreal-engine/managing-game-code-in-unreal-engine),
[directory structure](https://dev.epicgames.com/documentation/unreal-engine/unreal-engine-directory-structure).
The earlier [Unreal MCP reference](https://github.com/chongdashu/unreal-mcp/tree/4e5f00da50733190481311e254d16d137a84ef33)
is not installed or called. The file inventory was exercised against 10,000
synthetic asset filenames, not actual .uasset binary data or an open editor.

## Unity: direct project-info MCP resource

A locally installed, independently reviewed MCP for Unity server is required.
The pinned MIT source [CoplayDev/unity-mcp 10.4.0](https://github.com/CoplayDev/unity-mcp/tree/e6f6d2e6612af85b301bfe14f1ac7c87a2e5cb2a)
defines `mcpforunity://project/info` in
[project_info.py](https://github.com/CoplayDev/unity-mcp/blob/e6f6d2e6612af85b301bfe14f1ac7c87a2e5cb2a/Server/src/services/resources/project_info.py).
Its [C# implementation](https://github.com/CoplayDev/unity-mcp/blob/e6f6d2e6612af85b301bfe14f1ac7c87a2e5cb2a/MCPForUnity/Editor/Resources/Project/ProjectInfo.cs)
reads application project metadata. Freefall does not install the server or
start the Unity editor. Make sure only the intended editor is connected.
Confirm the installed source and the actual server-reported version (the
source does not explicitly set the FastMCP handshake version).

```powershell
python -m freefall.app_mcp unity-project --url http://127.0.0.1:8080/mcp --server-version <reviewed-server-reported-version> --project-root "C:\Projects\Racer" --unity-version <exact-editor-version> --confirm CONNECT
```

Use `--bearer` only when a locally configured FREEFALL_APP_MCP_TOKEN is
needed. The client initializes a fixed loopback session (no proxy or
redirect), checks exact server-reported name/version, reads a single
fixed resource with the real MCP SDK, validates bounded text JSON and
checks project directory, Assets directory, project name and exact Unity
editor version. If the target differs, it rejects without returning the
wrong project's details. It returns only fixed validated metadata, no
arbitrary server text. No tools or resource-template calls, remote scripts,
instance changes, dynamic commands, file operations, or editor mutations
are requested. The source's nominally read-only `manage_scene` preflight
can refresh dirty assets; that tool is intentionally not called.
`editor_state` can scan extra local package roots, so that resource is also
not called.

The resource identity and result are server declarations, not cryptographic
attestation; the endpoint must be trusted and independently pinned. This is
a project identity/readiness check, not a hierarchy or asset inventory.
Actual MCP SDK HTTP request sequence tested against a local mock transport
with success, altered identity/project/version/URI, invalid/oversized
payloads and redirects. Neither the user's live Unity instance nor Unreal
5.9 was available. Native editor acceptance, game asset import, play mode,
and packaging remain separate tests.

# Offline structural frame-export reconciliation

Freefall menu 14 or:
```powershell
python -m freefall.structural_review "C:\review\before" "C:\review\after" --output "C:\review\comparison.json"
```

Use two **local normalized exports** from the same model at different
revisions. This is not a direct ETABS connector, a raw Excel import, or an
engineering check. ETABS provides [table export to Excel](https://docs.csiamerica.com/help-files/etabs/Menus/File/Export/Export.htm)
and [display tables](https://docs.csiamerica.com/help-files/etabs/Menus/Display/Show_Tables.htm).
Export the complete frame-object and joint-object tables (not analysis mesh
elements or filtered selections), confirm [display units](https://docs.csiamerica.com/help-files/etabs/Getting_Started/Modeling_Process.htm),
and normalize them to the exact contract below. Use actual
[unique names](https://docs.csiamerica.com/help-files/etabs/Keyboard_Commands_and_Special_Features/Labels_and_Unique_Names.htm),
not repeating story labels. Source column labels and table availability depend
on the app version; a person must verify the mapping. Do not round during
conversion; Excel can strip leading zeros or alter text IDs.

Each directory has three files. Example manifest:
```json
{"schema":1,"model_id":"Example-A","revision":"before","app_version":"ETABS 23.3.2","length_unit":"mm","scope":"all-frame-objects"}
```
The application, scope, model and revisions are user declarations. Each
revision may use a different explicit unit (m, mm, cm, ft or in). The CSVs
must be UTF-8 (optional BOM) with these exact headers and columns:

```csv
unique_name,story,x,y,z
J1,Base,0,0,0
J2,L1,0,0,3000
J3,L1,4000,0,3000
```
Save as `joints.csv`, using global coordinates only.
```csv
unique_name,label,story,joint_i,joint_j,section
F1,C1,L1,J1,J2,S1
F2,B1,L1,J2,J3,S2
```
Save as `frames.csv`. Give the second manifest a different revision.
The CLI/menu reads the supplied files, reports malformed rows, duplicate
names, absent endpoints and coincident endpoint coordinates; it never edits
the inputs or accesses a live model. It writes a new JSON file exclusively.
Input caps: 16 MiB per CSV, 100,000 data rows per table; manifest 4 KiB.

Counts cover all normalized rows; up to 100 samples of each added, removed
and changed category. Changed samples include before/after story, section,
connectivity and global coordinates where applicable. Coordinates compare
as exact decimal metric quantities; no tolerance, no inferred ID matches.
Changes to a joint position also show up in connected frame endpoints even
if the frame row is otherwise unchanged. Reversed I/J is explicitly reported.
SHA-256 receipts identify the exact files read, not the original native model.
Repeated endpoint pairs and joints unused by frames are informational only.

Slabs, walls, links, offsets, releases, restraints, material definitions,
loads, solver state and member demand/capacity are **not** represented. An
unchanged report does not establish that the model is unchanged or safe.
No design recommendations or safety certification. Verify with the actual
ETABS version and a qualified engineer. The external
[ETABS MCP](https://github.com/Aaradhya-Dev-Tamrakar/etabs-mcp/tree/447ee9d941f2ae7523a68b53b7ffc09797c69994)
supports a Windows COM route for v19–22; its README and MIT license were
reviewed, but it was not installed or invoked. The user's v23.3.2 app remains
offline; the present integration is independent standard-library code and
uses synthetic normalized CSV fixtures, not a live ETABS export.

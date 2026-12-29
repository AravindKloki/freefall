# Exact local DOCX paragraph edits

Menu 15 (or the CLI) uses a trusted, local, unsigned, ordinary DOCX and an
explicit JSON recipe to make an independently checked new copy. No Office
automation or network connection is required. It is intentionally not a
general document editor or a sanitizer.

Example recipe:
```json
{
  "schema": 1,
  "replacements": [
    {"paragraph": 1, "before": "Initial status: pending.", "after": "Review status: verified."}
  ]
}
```

The paragraph index is zero-based among direct main-body paragraphs (tables
are not counted). A selected paragraph must contain a single run with one
plain text node and optional paragraph/run formatting. The exact original
text must match. Up to 16 distinct edits, each up to 4,000 printable
characters; leading/trailing spaces, line breaks and no-op edits are rejected.
Text containing Unicode, ampersands and angle brackets is escaped as text.
Split runs, fields, hyperlinks in selected paragraphs, table cells,
headers/footers, revisions, imported parts and protected documents are not
supported for editing. Fields and revisions anywhere in the main body are
rejected. The package is bounded, with no DTD, external relationships,
macros, OLE, or unexpected binary parts. Use trusted documents only.

Preview first:
```powershell
python -m freefall.document_copy source.docx recipe.json
```
Review the text and hashes, then explicitly apply to a new file:
```powershell
python -m freefall.document_copy source.docx recipe.json --output reviewed.docx --source-sha256 <preview-source-hash> --recipe-sha256 <preview-recipe-hash> --confirm EDIT
```

The implementation changes only exact text payload byte ranges in
`word/document.xml`. All other uncompressed package parts remain byte-exact,
including the existing styles, tables, headers and images. The ZIP container
is rebuilt, so archive metadata/timestamps can differ. It verifies the
reopened package, new paragraph texts and saved output hash; originals are
untouched and existing destinations cannot be overwritten. Page wrapping,
pagination, fonts, and real Word rendering are not verified. Review the
copy in Word before sharing. This operation does not remove hidden metadata
or other pre-existing private content.

Reference: Microsoft [WordprocessingML structure](https://learn.microsoft.com/en-us/office/open-xml/word/structure-of-a-wordprocessingml-document)
and [paragraphs](https://learn.microsoft.com/en-us/office/open-xml/word/working-with-paragraphs).
Reviewed [python-docx v1.2.0](https://github.com/python-openxml/python-docx/tree/e45454602b53e8e572b179ccf1c91093ec9f4ed7)
MIT license; available separately in the cloud for an independent real
format read-back, not a new Freefall dependency. Actual synthetic DOCX
generated and reopened with python-docx; all non-main parts and all
unselected main-document bytes preserved, bold and 14pt text, header and
table independently checked. Native Word visual inspection still pending.

import hashlib
import json
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.parsers import expat

import pytest

from freefall import document_copy as copy
from freefall import windows_workflow


def fixture(tmp_path, body=None, extra=None):
    source = tmp_path / "source.docx"
    body = body if body is not None else (
        '<w:p><w:pPr><w:keepNext/></w:pPr><w:r><w:rPr><w:b/></w:rPr>'
        '<w:t>Old &amp; verified</w:t></w:r></w:p>'
        '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Table</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        '<w:p><w:r><w:t>Keep this</w:t></w:r></w:p>')
    parts = {
        copy.MAIN: f'<w:document xmlns:w="{copy.W}"><w:body>{body}</w:body></w:document>',
        "[Content_Types].xml": f'<Types xmlns="{copy.CT}"><Override PartName="/{copy.MAIN}" ContentType="{copy.MAIN_TYPE}"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{copy.REL}"><Relationship Id="rId1" Type="{copy.OFFICE_REL}" Target="{copy.MAIN}"/></Relationships>',
        "word/styles.xml": f'<w:styles xmlns:w="{copy.W}"/>',
    }
    parts.update(extra or {})
    with zipfile.ZipFile(source, "w") as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    recipe = tmp_path / "recipe.json"
    recipe.write_text(json.dumps({"schema": 1, "replacements": [
        {"paragraph": 0, "before": "Old & verified", "after": "New <value> & தமிழ்"}
    ]}), encoding="utf-8")
    return source, recipe


def edit(source, recipe, output):
    preview = copy.preview(source, recipe)
    return copy.create_copy(source, recipe, output, source_sha256=preview["source_sha256"],
                            recipe_sha256=preview["recipe_sha256"])


def test_copy_bytes_and_reopen(tmp_path):
    src, recipe = fixture(tmp_path)
    original = src.read_bytes()
    output = tmp_path / "copy.docx"
    receipt = edit(src, recipe, output)
    assert receipt["verified_reopen"]
    assert hashlib.sha256(output.read_bytes()).hexdigest() == receipt["output_sha256"]
    assert src.read_bytes() == original
    with zipfile.ZipFile(src) as before, zipfile.ZipFile(output) as after:
        assert set(before.namelist()) == set(after.namelist())
        for name in before.namelist():
            if name == copy.MAIN:
                assert after.read(name) == before.read(name).replace(
                    b"Old &amp; verified", "New &lt;value&gt; &amp; தமிழ்".encode())
            else:
                assert before.read(name) == after.read(name)
    with pytest.raises(FileExistsError):
        edit(src, recipe, output)
    with pytest.raises(FileExistsError):
        edit(src, recipe, src)
    assert src.read_bytes() == original


@pytest.mark.parametrize("fragment", [
    '<w:r><w:t>Old &amp; verified</w:t></w:r><w:r><w:t>Other</w:t></w:r>',
    '<w:hyperlink><w:r><w:t>Old &amp; verified</w:t></w:r></w:hyperlink>',
    '<w:r><w:t>Old &amp; verified</w:t><w:br/></w:r>',
    '<w:r><w:t>Old &amp; <!-- hidden -->verified</w:t></w:r>',
    '<w:r><w:instrText>Old &amp; verified</w:instrText></w:r>',
    '<w:r><w:t>Different</w:t></w:r>',
    '<w:r><w:t/></w:r>',
    '<w:r><w:t><![CDATA[Old & verified]]></w:t></w:r>',
    '<w:pPr><w:pPrChange/></w:pPr><w:r><w:t>Old &amp; verified</w:t></w:r>',
])
def test_complex_or_wrong_paragraph_fails(tmp_path, fragment):
    source, recipe = fixture(tmp_path, f"<w:p>{fragment}</w:p>")
    with pytest.raises(ValueError):
        copy.preview(source, recipe)


@pytest.mark.parametrize("extra", [
    {"word/_rels/document.xml.rels": f'<Relationships xmlns="{copy.REL}"><Relationship Id="r" Type="x" Target="https://example.org" TargetMode="External"/></Relationships>'},
    {"word/vbaProject.bin": b"not allowed"},
    {"word/settings.xml": f'<w:settings xmlns:w="{copy.W}"><w:documentProtection/></w:settings>'},
    {"word/../outside.xml": "<x/>"},
    {"WORD/DOCUMENT.XML": "<x/>"},
    {"word/other.xml": '<!DOCTYPE a [<!ENTITY b "bad">]><a>&b;</a>'},
    {"word/other.xml": '<?xml-stylesheet href="remote"?><a/>'},
    {"word/other.xml": b'<?xml version="1.0" encoding="ISO-8859-1"?><a/>'},
])
def test_unsafe_package_rejected(tmp_path, extra):
    source, recipe = fixture(tmp_path, extra=extra)
    with pytest.raises((ValueError, expat.ExpatError)):
        copy.preview(source, recipe)


@pytest.mark.parametrize("change", [
    {"paragraph": True}, {"paragraph": 100000}, {"paragraph": -1},
    {"after": "  leading"}, {"after": "line\nbreak"}, {"after": ""},
    {"after": "Old & verified"},
])
def test_invalid_recipe(tmp_path, change):
    source, recipe = fixture(tmp_path)
    plan = json.loads(recipe.read_text())
    plan["replacements"][0].update(change)
    recipe.write_text(json.dumps(plan))
    with pytest.raises(ValueError):
        copy.preview(source, recipe)


def test_hash_and_menu(tmp_path):
    src, recipe = fixture(tmp_path)
    preview = copy.preview(src, recipe)
    recipe.write_bytes(recipe.read_bytes() + b" ")
    output = tmp_path / "copy.docx"
    with pytest.raises(ValueError, match="changed after review"):
        copy.create_copy(src, recipe, output, source_sha256=preview["source_sha256"],
                         recipe_sha256=preview["recipe_sha256"])
    with patch("builtins.input", side_effect=["15", str(src), str(recipe), str(output), "NO", "q"]):
        assert windows_workflow.menu(Path("unused")) == 0
    assert not output.exists()
    with patch("builtins.input", side_effect=["15", str(src), str(recipe), str(output), "EDIT", "q"]):
        assert windows_workflow.menu(Path("unused")) == 0
    assert output.exists()


def test_multiple_exact_changes(tmp_path):
    source, recipe = fixture(tmp_path)
    plan = json.loads(recipe.read_text())
    plan["replacements"].append({"paragraph": 1, "before": "Keep this", "after": "Short"})
    recipe.write_text(json.dumps(plan))
    report = edit(source, recipe, tmp_path / "copy.docx")
    assert report["paragraph_count"] == 2 and len(report["replacements"]) == 2

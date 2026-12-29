"""Exact single-run paragraph replacement in trusted local DOCX copies."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import stat
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.parsers import expat
from xml.sax.saxutils import escape

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MAIN = "word/document.xml"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
MAIN_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
OFFICE_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
MAX_ZIP = 32 * 1024 * 1024
MAX_PART = 16 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _read(path, limit):
    path = Path(path)
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024
            or info.st_size > limit):
        raise ValueError("Select a bounded regular local file, not a link or reparse point")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Input exceeds size limit")
    return data


def _deny(*_args):
    raise ValueError("Unsupported XML declaration, DTD, entity or processing instruction")


def _parse(raw, *, spans=False):
    # Expat's byte offsets are meaningful only with the exact original UTF-8.
    raw.decode("utf-8")
    if b"\x00" in raw:
        raise ValueError("Expected UTF-8 XML")
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.StartDoctypeDeclHandler = _deny
    parser.EntityDeclHandler = _deny
    parser.ExternalEntityRefHandler = _deny
    parser.ProcessingInstructionHandler = _deny
    parser.StartCdataSectionHandler = _deny
    stack = []
    text_ranges = []
    count = 0

    def declared(_version, encoding, _standalone):
        if encoding and encoding.lower() not in {"utf-8", "utf8"}:
            _deny()

    def start(tag, attrs):
        nonlocal count
        count += 1
        if len(stack) >= 96 or count > 300_000:
            raise ValueError("XML structure exceeds review budget")
        stack.append((tag, parser.CurrentByteIndex))
        if spans and tag == W + " t" and any(k != "http://www.w3.org/XML/1998/namespace space" for k in attrs):
            raise ValueError("Unsupported text element attributes")

    def end(tag):
        _, offset = stack.pop()
        if spans and tag == W + " t":
            # Start tag only: permitted attribute is xml:space; namespace
            # declarations could contain '>', so scan through quoted values.
            quote = None
            for i in range(offset, min(offset + 4096, len(raw))):
                char = raw[i]
                if quote is not None:
                    if char == quote:
                        quote = None
                elif char in (34, 39):
                    quote = char
                elif char == 62:
                    break
            else:
                raise ValueError("Oversized text start tag")
            stop = parser.CurrentByteIndex
            if raw[i-1:i] == b"/":
                text_ranges.append(None)
            elif stop >= i+1 and raw[stop:stop+2] == b"</":
                text_ranges.append((i+1, stop))
            else:
                raise ValueError("Unexpected XML text range")

    parser.XmlDeclHandler = declared
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(raw, True)
    return ET.fromstring(raw), text_ranges


def _allowed_part(name):
    return bool(
        name in {"[Content_Types].xml", "_rels/.rels"}
        or re.fullmatch(r"(?:word|docProps|customXml)/(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.(?:xml|rels)", name)
        or re.fullmatch(r"(?:word/media|docProps)/[A-Za-z0-9_.-]+\.(?:png|jpeg|jpg|gif)", name)
    )


def _package(raw):
    parts = {}
    trees = {}
    ranges = []
    names = set()
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        if not 1 <= len(infos) <= 256 or sum(i.file_size for i in infos) > MAX_TOTAL:
            raise ValueError("DOCX package exceeds review budget")
        for info in infos:
            name = info.filename
            if (info.orig_filename != name or name.casefold() in names or not _allowed_part(name)
                    or any(piece in {".", ".."} for piece in name.split("/"))
                    or info.flag_bits & 1 or info.file_size > MAX_PART
                    or info.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                    or stat.S_ISLNK(info.external_attr >> 16)):
                raise ValueError("Unsupported, duplicate or unsafe DOCX package part")
            names.add(name.casefold())
            data = archive.read(info)
            parts[name] = data
            if name.endswith((".xml", ".rels")):
                tree, positions = _parse(data, spans=name == MAIN)
                trees[name] = tree
                if name == MAIN:
                    ranges = positions
    if not {MAIN, "[Content_Types].xml", "_rels/.rels"} <= trees.keys():
        raise ValueError("Required DOCX package parts are missing")
    types = trees["[Content_Types].xml"]
    if types.tag != f"{{{CT}}}Types":
        raise ValueError("Invalid content type manifest")
    main_types = [n.get("ContentType") for n in types if n.get("PartName") == "/" + MAIN]
    if main_types != [MAIN_TYPE] or any(
        any(word in n.get("ContentType", "").lower() for word in
            ("macroenabled", "vbaproject", "oleobject", "activex", "digitalsignature")) for n in types
    ):
        raise ValueError("Only unsigned non-macro DOCX is supported")
    for name, tree in trees.items():
        if name.endswith(".rels"):
            if tree.tag != f"{{{REL}}}Relationships":
                raise ValueError("Invalid relationship manifest")
            for rel in tree:
                target = rel.get("Target", "")
                kind = rel.get("Type", "").lower()
                if (rel.tag != f"{{{REL}}}Relationship" or rel.get("TargetMode", "Internal") != "Internal"
                        or not target or ":" in target or "\\" in target or "?" in target
                        or any(x in kind for x in ("oleobject", "activex", "altchunk", "afchunk", "attachedtemplate", "vbaproject"))):
                    raise ValueError("External or active package relationship not supported")
    roots = [n.get("Target") for n in trees["_rels/.rels"] if n.get("Type") == OFFICE_REL]
    if roots not in (["word/document.xml"], ["/word/document.xml"]):
        raise ValueError("Unexpected main document relationship")
    settings = trees.get("word/settings.xml")
    if settings is not None and any(n.tag in {f"{{{W}}}documentProtection", f"{{{W}}}writeProtection"}
                                    for n in settings.iter()):
        raise ValueError("Protected document is outside the editing scope")
    tree = trees[MAIN]
    if any(n.tag in {f"{{{W}}}{kind}" for kind in
                     ("fldChar", "instrText", "fldSimple", "ins", "del", "moveFrom", "moveTo", "altChunk")}
           for n in tree.iter()):
        raise ValueError("Document contains fields, revisions or imported parts")
    if tree.tag != f"{{{W}}}document":
        raise ValueError("Unexpected main document root")
    body = tree.findall(f"{{{W}}}body")
    if len(body) != 1:
        raise ValueError("Expected one main document body")
    return parts, tree, ranges


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate recipe key")
        result[key] = value
    return result


def _recipe(raw):
    plan = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs)
    if (not isinstance(plan, dict) or set(plan) != {"schema", "replacements"}
            or type(plan["schema"]) is not int or plan["schema"] != 1
            or not isinstance(plan["replacements"], list) or not 1 <= len(plan["replacements"]) <= 16):
        raise ValueError("Invalid replacement recipe")
    seen = set()
    for item in plan["replacements"]:
        if not isinstance(item, dict) or set(item) != {"paragraph", "before", "after"}:
            raise ValueError("Invalid replacement fields")
        p = item["paragraph"]
        if type(p) is not int or not 0 <= p < 100_000 or p in seen:
            raise ValueError("Duplicate or invalid paragraph index")
        seen.add(p)
        for text in (item["before"], item["after"]):
            if (not isinstance(text, str) or not 1 <= len(text) <= 4000 or text.strip() != text
                    or any(not c.isprintable() for c in text)):
                raise ValueError("Use non-empty printable text, no leading/trailing whitespace")
        if item["before"] == item["after"]:
            raise ValueError("Replacement does not change text")
    return plan["replacements"]


def _prepare(source, recipe):
    raw = _read(source, MAX_ZIP)
    recipe_raw = _read(recipe, 128 * 1024)
    changes = _recipe(recipe_raw)
    parts, tree, ranges = _package(raw)
    tag = lambda name: f"{{{W}}}{name}"  # noqa: E731
    # Match Expat's positions to independent tree preorder. Never edit inline
    # fields, hyperlinks, tracked changes, comments, content controls or tables.
    text_nodes = list(tree.iter(tag("t")))
    if len(text_nodes) != len(ranges):
        raise ValueError("Text position verification failed")
    positions = dict(zip(text_nodes, ranges, strict=True))
    body = tree.find(tag("body"))
    paragraphs = body.findall(tag("p"))
    patches = []
    for item in changes:
        index = item["paragraph"]
        if index >= len(paragraphs):
            raise ValueError("Paragraph index outside main body")
        paragraph = paragraphs[index]
        # Only simple pPr/r and rPr/t. Reject property changes hidden in
        # formatting subtrees, and all other run content.
        runs = paragraph.findall(tag("r"))
        if (len(runs) != 1 or any(child.tag not in {tag("pPr"), tag("r")} for child in paragraph)
                or any(n.tag in {tag("pPrChange"), tag("rPrChange")} for n in paragraph.iter())):
            raise ValueError("Selected paragraph is not a simple single-run paragraph")
        run = runs[0]
        texts = run.findall(tag("t"))
        if len(texts) != 1 or any(child.tag not in {tag("rPr"), tag("t")} for child in run):
            raise ValueError("Selected run is not a plain text run")
        node = texts[0]
        if len(node) or node.text != item["before"] or positions[node] is None:
            raise ValueError("Reviewed original paragraph text does not match")
        start, end = positions[node]
        if b"<" in parts[MAIN][start:end]:
            raise ValueError("Text element contains non-text markup")
        patches.append((start, end, escape(item["after"]).encode("utf-8")))
    updated = parts[MAIN]
    for start, end, replacement in sorted(patches, reverse=True):
        updated = updated[:start] + replacement + updated[end:]
    receipt = {"source_sha256": _sha(raw), "recipe_sha256": _sha(recipe_raw),
               "paragraph_count": len(paragraphs), "replacements": changes,
               "unchanged_package_parts": len(parts)-1,
               "scope": "Direct body, exact single-run paragraphs; layout not verified"}
    return parts, updated, receipt


def preview(source, recipe):
    return _prepare(source, recipe)[2]


def create_copy(source, recipe, output, *, source_sha256, recipe_sha256):
    if Path(output).suffix.lower() != ".docx" or Path(source).suffix.lower() != ".docx":
        raise ValueError("Use .docx source and new output paths")
    parts, updated, receipt = _prepare(source, recipe)
    if (receipt["source_sha256"], receipt["recipe_sha256"]) != (source_sha256, recipe_sha256):
        raise ValueError("Source or recipe changed after review")
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, data in parts.items():
            archive.writestr(name, updated if name == MAIN else data)
    result = stream.getvalue()
    if len(result) > MAX_ZIP:
        raise ValueError("Output exceeds size limit")
    reopened, tree, _ = _package(result)
    if reopened.keys() != parts.keys() or any(
        data != reopened[name] for name, data in parts.items() if name != MAIN
    ) or reopened[MAIN] != updated:
        raise ValueError("Package parts changed unexpectedly")
    tag = lambda name: f"{{{W}}}{name}"  # noqa: E731
    paragraphs = tree.find(tag("body")).findall(tag("p"))
    if len(paragraphs) != receipt["paragraph_count"] or any(
        paragraphs[item["paragraph"]].find(tag("r")).find(tag("t")).text != item["after"]
        for item in receipt["replacements"]
    ):
        raise ValueError("Reopened paragraph verification failed")
    if _sha(_read(source, MAX_ZIP)) != source_sha256 or _sha(_read(recipe, 128*1024)) != recipe_sha256:
        raise ValueError("Inputs changed before output creation")
    with Path(output).open("xb") as destination:
        destination.write(result)
    if _sha(_read(output, MAX_ZIP)) != _sha(result):
        raise ValueError("Saved document differs from verified package")
    return {**receipt, "output_sha256": _sha(result), "verified_reopen": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--source-sha256")
    parser.add_argument("--recipe-sha256")
    parser.add_argument("--confirm", choices=["EDIT"])
    args = parser.parse_args(argv)
    try:
        if args.output:
            if not (args.confirm and args.source_sha256 and args.recipe_sha256):
                raise ValueError("Review first, then supply both hashes and --confirm EDIT")
            result = create_copy(args.source, args.recipe, args.output,
                                 source_sha256=args.source_sha256, recipe_sha256=args.recipe_sha256)
        else:
            result = preview(args.source, args.recipe)
    except (ValueError, OSError, RuntimeError, RecursionError, zipfile.BadZipFile, expat.ExpatError, ET.ParseError) as exc:
        parser.exit(2, f"Document copy stopped: {exc}\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""The parts of a built deck that no page shows carry nothing of the deck the specimen was before.

見本の package はそのまま組んだ資料になる。画面に出ない部品 (= 頁の題の一覧・作成者・縮小画・コメントとその作成者・
タグ・独自のプロパティ・`customXml`・共同編集の履歴) に前の資料の中身が残ると、別の相手へ渡る。部品の全部に印を
入れた見本と輸入元から組み、出た zip の全部の部品を開いて見る。機密ラベルだけは残る。

`task test:unit` runs it.
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True
AGENDA_RULE_LIFTED = True

import posixpath
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from lxml import etree  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.oxml.ns import nsuri  # noqa: E402

from pptx_agent_maker._common.slide import read  # noqa: E402
from pptx_agent_maker.checks import run_all  # noqa: E402
from pptx_agent_maker.deck.build import build  # noqa: E402
from pptx_agent_maker.project import Workspace, create  # noqa: E402
from pptx_agent_maker.project.files.manifest import Manifest  # noqa: E402
from pptx_agent_maker.write import write_properties  # noqa: E402
from deck.test_deck import a_specimen, make_dot  # noqa: E402

P, R = nsuri("p"), nsuri("r")
VT = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
EXTENDED = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"
TYPE = "application/vnd.openxmlformats-officedocument."
MODERN = "http://schemas.microsoft.com/office/2018/10/relationships/"
LABELS = "http://schemas.microsoft.com/office/2020/02/relationships/classificationlabels"

MANIFEST = """
specimen = "specimen.pptx"
out = "built.pptx"

[[pages]]
kind = "copy"
page = 1

[[pages]]
kind = "declare"
type = "board"
title = "宣言で組んだ頁"
table = [["列", "値"], ["A", "1"]]

[[pages]]
kind = "import"
deck = "earlier.pptx"
page = 1
"""

STALE_APP = (
    f'<Properties xmlns="{EXTENDED}" xmlns:vt="{VT}"><Slides>9</Slides><HeadingPairs><vt:vector size="2" '
    'baseType="variant"><vt:variant><vt:lpstr>Slide Titles</vt:lpstr></vt:variant><vt:variant><vt:i4>1</vt:i4>'
    '</vt:variant></vt:vector></HeadingPairs><TitlesOfParts><vt:vector size="1" baseType="lpstr">'
    '<vt:lpstr>LEAK_app_title</vt:lpstr></vt:vector></TitlesOfParts><Company>LEAK_app_company</Company>'
    '<Manager>LEAK_app_manager</Manager><HyperlinkBase>LEAK_app_link</HyperlinkBase></Properties>')
STALE_CORE = (
    '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/">' + "".join(
        f"<{tag}>LEAK_core_{number}</{tag}>" for number, tag in enumerate(
            ("dc:title", "dc:creator", "cp:lastModifiedBy", "dc:subject", "cp:keywords", "dc:description",
             "cp:category"))) + "</cp:coreProperties>")


def custom_properties(*rows: tuple[str, str]) -> str:
    listed = "".join(
        f'<property fmtid="{{D5CDD505-2E9C-101B-9397-08002B2CF9AE}}" pid="{number}" name="{name}">'
        f"<vt:lpwstr>{value}</vt:lpwstr></property>" for number, (name, value) in enumerate(rows, start=2))
    return (f'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/custom-properties" '
            f'xmlns:vt="{VT}">{listed}</Properties>')


def rewrite(deck: Path, *, replaced: dict[str, bytes] | None = None, added: dict[str, tuple[str, str]] | None = None,
            relations: dict[str, list[tuple[str, str]]] | None = None) -> None:
    """Change the package of `deck` by hand: parts replaced, parts added with their type, relationships added.

    `relations` is, for each rels part, the (type, target) pairs to add; the ids are `rIdX1`, `rIdX2`, … in order.
    """
    replaced, added, relations = replaced or {}, added or {}, relations or {}
    with zipfile.ZipFile(deck) as archive:
        parts = {name: archive.read(name) for name in archive.namelist()}
    parts.update(replaced)
    for name, (kind, text) in added.items():
        parts[name] = text.encode()
        parts["[Content_Types].xml"] = parts["[Content_Types].xml"].replace(
            b"</Types>", f'<Override PartName="/{name}" ContentType="{kind}"/></Types>'.encode())
    for rels, found in relations.items():
        parts.setdefault(rels, b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                               b"</Relationships>")
        for number, (kind, target) in enumerate(found, start=1):
            entry = f'<Relationship Id="rIdX{number}" Type="{kind}" Target="{target}"/></Relationships>'
            parts[rels] = parts[rels].replace(b"</Relationships>", entry.encode())
    with zipfile.ZipFile(deck, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)


def mark_page(deck: Path, mark: str, number: int) -> None:
    """A comment of both kinds, a tag on the page and a tag on a shape, on the first page of `deck`."""
    with zipfile.ZipFile(deck) as archive:
        xml = archive.read("ppt/slides/slide1.xml").decode()
    xml = xml.replace("<p:nvPr/>", '<p:nvPr><p:custDataLst><p:tags r:id="rIdX2"/></p:custDataLst></p:nvPr>', 1)
    xml = xml.replace("</p:cSld>", '<p:custDataLst><p:tags r:id="rIdX1"/></p:custDataLst></p:cSld>')
    xml = xml.replace("</p:sld>", (
        '<p:extLst><p:ext uri="{6950BFC3-D8DA-4A85-94F7-54DA5524770B}"><p188:commentRel '
        'xmlns:p188="http://schemas.microsoft.com/office/powerpoint/2018/8/main" r:id="rIdX4"/></p:ext></p:extLst>'
        "</p:sld>"))
    tags = f"{TYPE}presentationml.tags+xml"
    rewrite(deck, replaced={"ppt/slides/slide1.xml": xml.encode()}, added={
        f"ppt/tags/tag{number}.xml": (tags, f'<p:tagLst xmlns:p="{P}"><p:tag name="N" val="LEAK_{mark}_tag"/></p:tagLst>'),
        f"ppt/tags/tag{number + 1}.xml": (tags, f'<p:tagLst xmlns:p="{P}"><p:tag name="N" val="LEAK_{mark}_shape"/></p:tagLst>'),
        f"ppt/comments/comment{number}.xml": (f"{TYPE}presentationml.comments+xml", f"<x>LEAK_{mark}_comment</x>"),
        f"ppt/comments/modernComment{number}.xml": ("application/vnd.ms-powerpoint.comments+xml",
                                                    f"<x>LEAK_{mark}_modern</x>"),
    }, relations={"ppt/slides/_rels/slide1.xml.rels": [
        (f"{R}/tags", f"../tags/tag{number}.xml"), (f"{R}/tags", f"../tags/tag{number + 1}.xml"),
        (f"{R}/comments", f"../comments/comment{number}.xml"),
        (f"{MODERN}comments", f"../comments/modernComment{number}.xml")]})


def mark_specimen(specimen: Path) -> None:
    """Everything a deck keeps that no page shows, each with a mark, and the sensitivity label that stays."""
    with zipfile.ZipFile(specimen) as archive:
        presentation = archive.read("ppt/presentation.xml").decode()
    presentation = presentation.replace("<p:defaultTextStyle", (
        '<p:custDataLst><p:custData r:id="rIdX4"/><p:tags r:id="rIdX3"/></p:custDataLst><p:defaultTextStyle'))
    rewrite(specimen, replaced={
        "ppt/presentation.xml": presentation.encode(),
        "docProps/app.xml": STALE_APP.encode(), "docProps/core.xml": STALE_CORE.encode(),
        "docProps/thumbnail.jpeg": b"LEAK_thumbnail",
    }, added={
        "docProps/custom.xml": (f"{TYPE}custom-properties+xml", custom_properties(
            ("LEAK_custom_name", "LEAK_custom_value"), ("MSIP_Label_1_Name", "KEEP_label_row"))),
        "docMetadata/LabelInfo.xml": ("application/vnd.ms-office.classificationlabels+xml", "<x>KEEP_label_part</x>"),
        "ppt/commentAuthors.xml": (f"{TYPE}presentationml.commentAuthors+xml", "<x>LEAK_comment_author</x>"),
        "ppt/authors.xml": ("application/vnd.ms-powerpoint.authors+xml", "<x>LEAK_modern_author</x>"),
        "ppt/tags/tag9.xml": (f"{TYPE}presentationml.tags+xml", "<x>LEAK_presentation_tag</x>"),
        "customXml/item9.xml": ("application/xml", "<x>LEAK_custom_xml</x>"),
        "ppt/changesInfos/changesInfo1.xml": ("application/vnd.ms-powerpoint.changesinfo+xml", "<x>LEAK_changes</x>"),
        "ppt/revisionInfo.xml": ("application/vnd.ms-powerpoint.revisioninfo+xml", "<x>LEAK_revision</x>"),
    }, relations={
        "_rels/.rels": [(f"{R}/custom-properties", "docProps/custom.xml"), (LABELS, "docMetadata/LabelInfo.xml")],
        "ppt/_rels/presentation.xml.rels": [
            (f"{R}/commentAuthors", "commentAuthors.xml"), (f"{MODERN}authors", "authors.xml"),
            (f"{R}/tags", "tags/tag9.xml"), (f"{R}/customXml", "../customXml/item9.xml"),
            ("http://schemas.microsoft.com/office/2016/11/relationships/changesInfo", "changesInfos/changesInfo1.xml"),
            ("http://schemas.microsoft.com/office/2015/10/relationships/revisionInfo", "revisionInfo.xml")],
    })


class NothingOfTheOldDeckIsCarried(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "project"
        create(self.root)
        make_dot()
        a_specimen(self.root / "specimen.pptx", ["一枚目", "LEAK_dropped_page"])
        a_specimen(self.root / "earlier.pptx", ["前の週の頁"])
        mark_page(self.root / "specimen.pptx", "copied", 1)
        mark_page(self.root / "earlier.pptx", "imported", 11)
        mark_specimen(self.root / "specimen.pptx")
        shutil.copy(REPO / "tests" / "data" / "dot.png", self.root / "assets" / "example.png")
        (self.root / "deck.toml").write_text(MANIFEST, encoding="utf-8")
        self.deck = build(Workspace.load(self.root), Manifest.load(Workspace.load(self.root).manifest("deck")))
        with zipfile.ZipFile(self.deck) as archive:
            self.parts = {name: archive.read(name) for name in archive.namelist()}

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_no_part_holds_a_mark(self) -> None:
        found = [f"{name}: {mark.decode()}" for name, data in self.parts.items()
                 for mark in sorted(set(re.findall(rb"LEAK_\w+", data)))]
        self.assertEqual([], found)

    def test_handwriting_keeps_its_part(self) -> None:
        """PowerPoint points at ink with the relationship type of a custom XML part; the page still shows it."""
        rels = f"ppt/slides/_rels/{read(self.deck)[1].name}.rels"
        rewrite(self.deck, added={"ppt/ink/ink1.xml": ("application/inkml+xml", "<x>KEEP_ink</x>")},
                relations={rels: [(f"{R}/customXml", "../ink/ink1.xml")]})
        write_properties(self.deck)
        with zipfile.ZipFile(self.deck) as archive:
            self.assertIn("ppt/ink/ink1.xml", archive.namelist())
            self.assertIn(b"../ink/ink1.xml", archive.read(rels))

    def test_the_sensitivity_label_stays(self) -> None:
        self.assertIn(b"KEEP_label_part", self.parts["docMetadata/LabelInfo.xml"])
        rows = etree.fromstring(self.parts["docProps/custom.xml"])
        self.assertEqual([("2", "MSIP_Label_1_Name")], [(row.get("pid"), row.get("name")) for row in rows])

    def test_nothing_points_at_a_part_that_is_gone(self) -> None:
        missing = []
        for name, data in self.parts.items():
            if not name.endswith(".rels"):
                continue
            owner = posixpath.join(posixpath.dirname(posixpath.dirname(name)), posixpath.basename(name)[:-5])
            for relationship in etree.fromstring(data):
                if relationship.get("TargetMode") != "External":
                    target = relationship.get("Target")
                    part = target.lstrip("/") if target.startswith("/") else posixpath.normpath(
                        posixpath.join(posixpath.dirname(owner), target))
                    if part not in self.parts:
                        missing.append(f"{name} -> {target}")
        types = etree.fromstring(self.parts["[Content_Types].xml"])
        missing += [entry.get("PartName") for entry in types
                    if entry.get("PartName") and entry.get("PartName").lstrip("/") not in self.parts]
        self.assertEqual([], missing)

    def test_the_pages_name_no_relationship_they_do_not_have(self) -> None:
        for name, data in self.parts.items():
            if not re.fullmatch(r"ppt/(presentation|slides/slide\d+)\.xml", name):
                continue
            folder, base = posixpath.split(name)
            listed = {entry.get("Id") for entry in etree.fromstring(self.parts[f"{folder}/_rels/{base}.rels"])}
            root = etree.fromstring(data)
            named = {node.get(f"{{{R}}}id") for node in root.iter(etree.Element)} - {None, ""}
            self.assertEqual(set(), named - listed, name)
            self.assertEqual([], [node.tag for node in root.iter(f"{{{P}}}custDataLst") if len(node) == 0], name)

    def test_the_properties_are_those_of_the_pages(self) -> None:
        app = etree.fromstring(self.parts["docProps/app.xml"])
        titles = [node.text for node in app.iterfind(f"{{{EXTENDED}}}TitlesOfParts//{{{VT}}}lpstr")]
        self.assertEqual("3", app.findtext(f"{{{EXTENDED}}}Slides"))
        self.assertEqual(["一枚目", "宣言で組んだ頁", "前の週の頁"], titles)
        self.assertEqual("一枚目", Presentation(str(self.deck)).core_properties.title)
        self.assertEqual("", Presentation(str(self.deck)).core_properties.author)
        self.assertEqual([], [found for found in run_all(self.deck)
                              if found.check in ("stale_properties", "untyped_parts")])


class TheOutlineStaysAndHiddenPagesAreCounted(unittest.TestCase):

    def test_the_toolkits_own_custom_xml_stays_and_a_hidden_page_is_counted(self) -> None:
        from deck.test_sections import MANIFEST as SECTIONED, PAM, _BuiltDeck

        built = _BuiltDeck("build")
        built.setUp()
        try:
            deck = built.build(SECTIONED)
            with zipfile.ZipFile(deck) as archive:
                self.assertTrue(any(PAM.encode() in archive.read(name) for name in archive.namelist()
                                    if name.startswith("customXml/item")))
                first = f"ppt/slides/{read(deck)[0].name}"
                xml = archive.read(first)
            rewrite(deck, replaced={first: xml.replace(b"<p:sld ", b'<p:sld show="0" ', 1)})
            write_properties(deck)
            with zipfile.ZipFile(deck) as archive:
                app = etree.fromstring(archive.read("docProps/app.xml"))
            self.assertEqual("1", app.findtext(f"{{{EXTENDED}}}HiddenSlides"))
        finally:
            built.tearDown()


if __name__ == "__main__":
    unittest.main()

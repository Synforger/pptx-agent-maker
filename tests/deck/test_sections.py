"""The sections a built deck carries: PowerPoint's own sections, one for each chapter its agenda pages open.

`task test:unit` runs it.
"""

from __future__ import annotations

import contextlib
import io
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from lxml import etree  # noqa: E402
from pptx import Presentation  # noqa: E402

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.deck.sections import Section, sections  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.files.manifest import Entry, Manifest  # noqa: E402
from pptx_agent_maker.write import write_sections  # noqa: E402
from deck.test_deck import a_specimen, make_dot  # noqa: E402

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
SECTION_URI = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"
BUCKETS = [["Method", ["Data", "Model"]], ["Results", ["Quality", "Cost"]], ["Next", []]]


def page(title: str, *, kind: str = "declare", **data) -> Entry:
    return Entry(kind=kind, data={"type": "figure", "title": title, **data} if kind == "declare" else data)


def agenda(title: str, highlight=None, **data) -> Entry:
    shown = {"type": "agenda", "title": title, "buckets": BUCKETS, **data}
    if highlight is not None:
        shown["highlight"] = highlight
    return Entry(kind="declare", data=shown)


def manifest_of(*entries: Entry) -> Manifest:
    return Manifest(specimen="specimen.pptx", out="deck.pptx", entries=tuple(entries))


def named(found: list[Section]) -> list[tuple[str, int, int]]:
    return [(section.name, section.first, section.count) for section in found]


class WhereTheSectionsBegin(unittest.TestCase):
    """The sections read from a manifest: which agenda page opens one, and what it is called."""

    def test_an_agenda_of_one_chapter_opens_a_section_named_by_the_chapter(self) -> None:
        found = sections(manifest_of(page("Cover"), agenda("Agenda", 1), page("a"), agenda("Agenda", 2), page("b")))
        self.assertEqual([("Cover", 1, 1), ("Method", 2, 2), ("Results", 4, 2)], named(found))

    def test_an_agenda_of_the_same_chapter_again_does_not_cut_the_section(self) -> None:
        found = sections(manifest_of(agenda("A", 1), page("a"), agenda("A", 1, highlight_item=2, look="cards"),
                                     page("b"), agenda("A", 2)))
        self.assertEqual([("Method", 1, 4), ("Results", 5, 1)], named(found))

    def test_a_list_of_one_chapter_is_that_chapter(self) -> None:
        found = sections(manifest_of(agenda("A", [2]), page("a"), agenda("A", 2)))
        self.assertEqual([("Results", 1, 3)], named(found))

    def test_an_agenda_that_marks_no_chapter_or_two_is_named_by_its_own_title(self) -> None:
        found = sections(manifest_of(agenda("Where we are"), page("a"), agenda("Both at once", [1, 2]), page("b")))
        self.assertEqual([("Where we are", 1, 2), ("Both at once", 3, 2)], named(found))

    def test_an_agenda_that_marks_no_chapter_cuts_the_chapter_before_it(self) -> None:
        found = sections(manifest_of(agenda("A", 1), agenda("Where we are"), agenda("A", 1)))
        self.assertEqual([("Method", 1, 1), ("Where we are", 2, 1), ("Method", 3, 1)], named(found))

    def test_the_pages_before_the_first_agenda_are_one_section_named_by_the_first_page(self) -> None:
        found = sections(manifest_of(page("Cover"), page("Why"), agenda("A", 1)))
        self.assertEqual([("Cover", 1, 2), ("Method", 3, 1)], named(found))

    def test_a_copied_and_an_imported_page_join_the_section_they_stand_in(self) -> None:
        found = sections(manifest_of(agenda("A", 1), page("", kind="copy", page=3), page("", kind="import", deck="x.pptx")))
        self.assertEqual([("Method", 1, 3)], named(found))

    def test_a_copied_page_is_not_read_as_an_agenda(self) -> None:
        copied = Entry(kind="copy", data={"type": "agenda", "highlight": 2, "buckets": BUCKETS})
        found = sections(manifest_of(page("Cover"), copied, agenda("A", 1)))
        self.assertEqual([("Cover", 1, 2), ("Method", 3, 1)], named(found))

    def test_a_deck_with_no_agenda_has_no_sections(self) -> None:
        self.assertEqual([], sections(manifest_of(page("Cover"), page("a"))))

    def test_the_title_the_manifest_swaps_is_the_name(self) -> None:
        cover = Entry(kind="declare", data={"type": "figure", "title": "Draft"}, replace=(("Draft", "Final"),))
        self.assertEqual("Final", sections(manifest_of(cover, agenda("A", 1)))[0].name)

    def test_the_title_of_a_copied_first_page_is_read_from_the_built_deck(self) -> None:
        copied = page("", kind="copy", page=1)
        found = sections(manifest_of(copied, agenda("A", 1)), built_title=lambda number: f"built {number}")
        self.assertEqual("built 1", found[0].name)
        self.assertEqual("Untitled", sections(manifest_of(copied, agenda("A", 1)))[0].name)


MANIFEST = """specimen = "specimen.pptx"
out = "deck.pptx"

[[pages]]
kind = "declare"
type = "figure"
title = "Cover"
figure = "dot.png"

[[pages]]
kind = "declare"
type = "agenda"
title = "Agenda"
buckets = [["Method", ["Data", "Model"]], ["Results", ["Quality", "Cost"]]]
highlight = 1

[[pages]]
kind = "declare"
type = "figure"
title = "Data"
figure = "dot.png"

[[pages]]
kind = "declare"
type = "agenda"
title = "Agenda"
look = "cards"
buckets = [["Method", ["Data", "Model"]], ["Results", ["Quality", "Cost"]]]
highlight = 1
highlight_item = 2

[[pages]]
kind = "declare"
type = "figure"
title = "Model"
figure = "dot.png"

[[pages]]
kind = "declare"
type = "agenda"
title = "Agenda"
buckets = [["Method", ["Data", "Model"]], ["Results", ["Quality", "Cost"]]]
highlight = 2

[[pages]]
kind = "declare"
type = "figure"
title = "Quality"
figure = "dot.png"
"""


FIGURE_PAGE = '''[[pages]]
kind = "declare"
type = "figure"
title = "%s"
figure = "dot.png"

'''


def written_sections(deck: Path) -> list[tuple[str, int, list[str]]]:
    """(name, id, the slide ids) of each section the deck's `presentation.xml` carries."""
    with zipfile.ZipFile(deck) as archive:
        root = etree.fromstring(archive.read("ppt/presentation.xml"))
    return [(node.get("name"), node.get("id"), [slide.get("id") for slide in node.iterfind(f".//{{{P14}}}sldId")])
            for node in root.iterfind(f".//{{{P14}}}section")]


def presentation_of(deck: Path) -> bytes:
    with zipfile.ZipFile(deck) as archive:
        return archive.read("ppt/presentation.xml")


class ASectionIsWritten(unittest.TestCase):
    """A built deck carries its sections in `ppt/presentation.xml`, in the form PowerPoint writes."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "project"
        create(self.root)
        make_dot()
        a_specimen(self.root / "specimen.pptx", ["first"])
        (self.root / "assets").mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / "tests" / "data" / "dot.png", self.root / "assets" / "dot.png")

    def build(self, manifest: str, name: str = "deck") -> Path:
        (self.root / f"{name}.toml").write_text(manifest.replace('out = "deck.pptx"', f'out = "{name}.pptx"'),
                                                encoding="utf-8")
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["build", str(self.root), name, "--skip-checks"])
        self.assertEqual(0, code, said.getvalue())
        return self.root / f"{name}.pptx"

    def test_the_sample_deck_has_a_section_for_the_cover_and_one_for_each_chapter(self) -> None:
        deck = self.build(MANIFEST)
        with zipfile.ZipFile(deck) as archive:
            slide_ids = re.findall(r'<p:sldId id="(\d+)"', archive.read("ppt/presentation.xml").decode())
        found = written_sections(deck)
        self.assertEqual(["Cover", "Method", "Results"], [name for name, _, _ in found])
        self.assertEqual([1, 4, 2], [len(ids) for _, _, ids in found])
        self.assertEqual(slide_ids, [slide for _, _, ids in found for slide in ids])

    def test_the_deck_opens_again_and_holds_the_section_list_once(self) -> None:
        deck = self.build(MANIFEST)
        self.assertEqual(7, len(Presentation(str(deck)).slides))
        root = etree.fromstring(presentation_of(deck))
        self.assertEqual([SECTION_URI], [ext.get("uri") for ext in root.iterfind(f"{{{P}}}extLst/{{{P}}}ext")])
        self.assertEqual("extLst", etree.QName(root[-1]).localname)

    def test_the_ids_are_the_same_when_the_deck_is_built_again(self) -> None:
        first = presentation_of(self.build(MANIFEST, "one"))
        second = presentation_of(self.build(MANIFEST, "two"))
        self.assertEqual(first, second)

    def test_a_deck_with_no_agenda_is_not_changed_by_the_sections(self) -> None:
        plain = MANIFEST.split("[[pages]]")[0] + 2 * (FIGURE_PAGE % "A page")
        with mock.patch("pptx_agent_maker.deck.build.write_sections"):
            before = self.build(plain, "before")
        after = self.build(plain, "after")
        self.assertEqual(presentation_of(before), presentation_of(after))
        self.assertNotIn(b"sectionLst", presentation_of(after))

    def test_writing_again_replaces_the_sections_the_deck_had(self) -> None:
        deck = self.build(MANIFEST)
        write_sections(deck, [Section("All of it", 1, 7)])
        self.assertEqual(["All of it"], [name for name, _, _ in written_sections(deck)])
        self.assertEqual(1, presentation_of(deck).count(SECTION_URI.encode()))
        write_sections(deck, [])
        self.assertNotIn(b"extLst", presentation_of(deck))
        self.assertEqual(7, len(Presentation(str(deck)).slides))

    def test_another_extension_the_deck_had_stays_and_the_sections_come_first(self) -> None:
        deck = self.build(MANIFEST)
        other = ('<p:ext uri="{EFAFB233-063F-42B5-8137-9DF3F51BA10A}" xmlns:p15="http://schemas.microsoft.com/office/'
                 'powerpoint/2012/main"><p15:sldGuideLst/></p:ext>')
        _put_extension(deck, other)
        write_sections(deck, [Section("All of it", 1, 7)])
        root = etree.fromstring(presentation_of(deck))
        uris = [ext.get("uri") for ext in root.iterfind(f"{{{P}}}extLst/{{{P}}}ext")]
        self.assertEqual([SECTION_URI, "{EFAFB233-063F-42B5-8137-9DF3F51BA10A}"], uris)

    def test_sections_that_do_not_cover_the_slides_are_refused(self) -> None:
        deck = self.build(MANIFEST)
        with self.assertRaises(ValueError):
            write_sections(deck, [Section("Short", 1, 3)])
        self.assertEqual(7, len(Presentation(str(deck)).slides))


def _put_extension(deck: Path, extension: str) -> None:
    """Give a built deck an `p:extLst` of its own, as a deck PowerPoint saved has."""
    with zipfile.ZipFile(deck) as archive:
        parts = [(info, archive.read(info)) for info in archive.infolist()]
    with zipfile.ZipFile(deck, "w") as rewritten:
        for info, data in parts:
            if info.filename == "ppt/presentation.xml":
                text = data.decode("utf-8")
                holder = f"<p:extLst>{extension}</p:extLst>"
                text = re.sub(r"<p:extLst>.*</p:extLst>", lambda found: found.group(0).replace("</p:extLst>", extension + "</p:extLst>"),
                              text, flags=re.S) if "<p:extLst>" in text else text.replace("</p:presentation>", holder + "</p:presentation>")
                data = text.encode("utf-8")
            rewritten.writestr(info, data)


if __name__ == "__main__":
    unittest.main()

"""`pages` draws a built deck as a PDF and one picture per page, and the pictures carry the number PowerPoint prints.

`soffice` and `pdftoppm` are stood in for, so this runs on a machine without them. The stand-in soffice leaves a hidden
page (= `show="0"`) out of its PDF the way LibreOffice does, so a hidden page that is not drawn fails these.
"""

from __future__ import annotations

import contextlib
import io
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "preview" / "src"))

from pptx import Presentation  # noqa: E402

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.project import Workspace, create  # noqa: E402
from pptx_agent_maker.project.files.page_pictures import picture_names  # noqa: E402
from pptx_agent_maker.project.files.workspace import FOLDERS  # noqa: E402
from pptx_agent_maker.project.files.state_folder import STATE  # noqa: E402

#: `soffice` の代わり。LibreOffice と同じく、隠した頁 (= `show="0"`) は PDF に出さず、1 頁を 1 行にする
FAKE_SOFFICE = """#!{python}
import re
import sys
import zipfile
from pathlib import Path

at = sys.argv.index("--outdir")
out = Path(sys.argv[at + 1])
for deck in map(Path, sys.argv[at + 2:]):
    with zipfile.ZipFile(deck) as archive:
        presentation = archive.read("ppt/presentation.xml").decode()
        relations = archive.read("ppt/_rels/presentation.xml.rels").decode()
        targets = dict(re.findall(r'<Relationship\\b[^>]*?Id="([^"]+)"[^>]*?Target="([^"]+)"', relations))
        targets.update((i, t) for t, i in re.findall(r'<Relationship\\b[^>]*?Target="([^"]+)"[^>]*?Id="([^"]+)"', relations))
        shown = [part for part in ("ppt/" + targets[i] for i in re.findall(r'<p:sldId\\b[^>]*r:id="([^"]+)"', presentation))
                 if not re.search(rb'<p:sld\\b[^>]*\\bshow="0"', archive.read(part))]
    (out / (deck.stem + ".pdf")).write_text("".join(f"page {{n}}\\n" for n in range(len(shown))))
"""

#: `pdftoppm` の代わり。PDF の 1 行を 1 頁の絵にする
FAKE_PDFTOPPM = """#!{python}
import sys
from pathlib import Path
from PIL import Image

for number, _line in enumerate(Path(sys.argv[-2]).read_text().splitlines(), 1):
    Image.new("RGB", (8, 6)).save(f"{{sys.argv[-1]}}-{{number}}.png")
"""


def a_deck(destination: Path, pages: int, *, counts_from: int | None = None, hidden: tuple[int, ...] = ()) -> Path:
    """A deck of `pages` blank pages, counted from `counts_from`; `hidden` are the places (from 1) of hidden pages."""
    deck = Presentation()
    for place in range(1, pages + 1):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        if place in hidden:
            slide._element.set("show", "0")
    if counts_from is not None:
        deck.part._element.set("firstSlideNum", str(counts_from))
    deck.save(str(destination))
    return destination


class Pages(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        programs = self.folder / "bin"
        programs.mkdir()
        for name, source in (("soffice", FAKE_SOFFICE), ("pdftoppm", FAKE_PDFTOPPM)):
            program = programs / name
            program.write_text(source.format(python=sys.executable), encoding="utf-8")
            program.chmod(program.stat().st_mode | stat.S_IXUSR)
        patch = mock.patch.dict(os.environ, {"PATH": f"{programs}{os.pathsep}{os.environ['PATH']}",
                                             "XDG_CACHE_HOME": str(self.folder / "cache")})
        patch.start()
        self.addCleanup(patch.stop)
        self.root = self.folder / "project"
        create(self.root)

    def pages(self, *argv: str) -> tuple[int, str]:
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            code = main(["pages", str(self.root), *argv])
        return code, said.getvalue()

    def drawn(self, deck: str = "deck") -> Path:
        return self.root / STATE / "pages" / deck

    def names(self, deck: str = "deck") -> list[str]:
        return sorted(path.name for path in self.drawn(deck).glob("*.png"))

    def test_a_deck_with_a_cover_has_pictures_named_by_the_numbers_PowerPoint_prints(self) -> None:
        a_deck(self.root / "deck.pptx", 3, counts_from=0)
        code, said = self.pages("deck.pptx")
        self.assertEqual(0, code, said)
        self.assertEqual(["p00.png", "p01.png", "p02.png"], self.names())
        self.assertTrue((self.drawn() / "deck.pdf").is_file())

    def test_a_deck_counted_from_one_has_pictures_named_from_one(self) -> None:
        a_deck(self.root / "deck.pptx", 2)
        self.assertEqual(0, self.pages("deck.pptx")[0])
        self.assertEqual(["p01.png", "p02.png"], self.names())

    def test_it_prints_the_pdf_the_folder_and_where_the_numbers_start(self) -> None:
        a_deck(self.root / "deck.pptx", 3, counts_from=0)
        _code, said = self.pages("deck.pptx")
        self.assertIn(f"pdf       {self.drawn() / 'deck.pdf'}", said)
        self.assertIn(f"pictures  {self.drawn()}  (p00.png .. p02.png, 3 pages)", said)
        self.assertIn("the numbers are the ones PowerPoint prints (the first page = 0)", said)

    def test_a_hidden_page_is_drawn_and_keeps_its_number(self) -> None:
        a_deck(self.root / "deck.pptx", 4, counts_from=0, hidden=(3,))
        code, said = self.pages("deck.pptx")
        self.assertEqual(0, code, said)
        self.assertEqual(["p00.png", "p01.png", "p02.png", "p03.png"], self.names())

    def test_a_second_run_leaves_no_picture_of_a_page_the_deck_no_longer_has(self) -> None:
        deck = a_deck(self.root / "deck.pptx", 4, counts_from=0)
        self.pages("deck.pptx")
        a_deck(deck, 2, counts_from=0)
        self.assertEqual(0, self.pages("deck.pptx")[0])
        self.assertEqual(["p00.png", "p01.png"], self.names())

    def test_a_manifest_name_draws_the_deck_the_manifest_builds(self) -> None:
        (self.root / "round.toml").write_text(
            'specimen = "specimen.pptx"\nout = "round-deck.pptx"\n\n[[pages]]\nkind = "copy"\npage = 1\n', encoding="utf-8")
        a_deck(self.root / "round-deck.pptx", 2, counts_from=0)
        code, said = self.pages("round")
        self.assertEqual(0, code, said)
        self.assertEqual(["p00.png", "p01.png"], self.names("round-deck"))

    def test_a_deck_that_is_not_built_says_so_and_draws_nothing(self) -> None:
        code, said = self.pages("missing.pptx")
        self.assertEqual(1, code)
        self.assertIn("no deck at", said)
        self.assertFalse((self.root / STATE / "pages").exists())

    def test_two_decks_keep_their_pictures_apart(self) -> None:
        a_deck(self.root / "one.pptx", 2, counts_from=0)
        a_deck(self.root / "two.pptx", 3)
        self.pages("one.pptx")
        self.pages("two.pptx")
        self.assertEqual(["p00.png", "p01.png"], self.names("one"))
        self.assertEqual(["p01.png", "p02.png", "p03.png"], self.names("two"))


class PictureNames(unittest.TestCase):

    def test_the_digits_follow_the_biggest_number_so_the_names_sort_in_order(self) -> None:
        self.assertEqual(["p00", "p01"], [name[:-4] for name in picture_names(0, 2)])
        names = picture_names(95, 10)
        self.assertEqual(["p095", "p104"], [names[0][:-4], names[-1][:-4]])
        self.assertEqual(sorted(names), names)

    def test_there_is_a_name_for_every_page_and_none_more(self) -> None:
        self.assertEqual(41, len(picture_names(0, 41)))
        self.assertEqual("p40.png", picture_names(0, 41)[-1])


class WherePagesAreKept(unittest.TestCase):

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "project"
        create(self.root)

    def test_the_folder_is_in_the_table_show_prints_and_stands_in_the_toolkits_state_folder(self) -> None:
        self.assertEqual(f"{STATE}/pages", FOLDERS["pages"])
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            main(["show", str(self.root)])
        self.assertIn(f"pages     {self.root.resolve() / STATE / 'pages'}", said.getvalue())

    def test_a_project_may_name_another_place_for_it(self) -> None:
        settings = self.root / "workspace.toml"
        settings.write_text(settings.read_text(encoding="utf-8").replace(
            '[paths]\n', '[paths]\npages = "looked-at"\n', 1), encoding="utf-8")
        self.assertEqual(self.root.resolve() / "looked-at", Workspace.load(self.root).pages)


if __name__ == "__main__":
    unittest.main()

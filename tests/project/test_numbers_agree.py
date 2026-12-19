"""Every way of naming a page says the same number: the picture `pages` draws, the PDF, `titles` and the preview.

⚠ **人は刷られた番号で頁を言う。**表紙に番号を付けない資料は数え始めを 0 にする (= 表紙が 0)。`pages` の絵の
名前・PDF に刷られた番号・`titles` の番号・プレビューの番号のどれか 1 つでも別の数え方をすると、操作者の「12 ページ」が
別の頁を指す。数え始めが 0 の資料と 1 の資料 (= 書いていない) の両方で、4 つが全部の頁で同じ番号を言うことを守る。

絵と PDF は `soffice` と `pdftoppm` で描く。絵の名前を見る試験は、それらの代わり (= `test_pages` の物) で流す。PDF に
刷られた番号を読む試験だけが、本物の `soffice` と `pdftotext` を要り、無い機械では飛ばす。
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "preview" / "src"))
sys.path.insert(0, str(REPO / "tests"))

from project.test_pages import FAKE_PDFTOPPM, FAKE_SOFFICE  # noqa: E402
from support.templates import a_template, with_a_cover  # noqa: E402

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.project.files.state_folder import STATE  # noqa: E402
from pptx_live_preview.render import read_numbering  # noqa: E402

#: 頁の番号は、頁の字の一番最後の行に 1 つだけ刷られる (= 題と脚注に、数字だけの行を作らない)
PAGE = ('[[pages]]\nkind = "declare"\ntype = "figure"\ntitle = "{title}"\nfigure = "example.png"\n'
        'footer = "出所 (= 見本)"\n\n')
AGENDA = ('[[pages]]\nkind = "declare"\ntype = "agenda"\ntitle = "Agenda"\n'
          'buckets = [["Method", ["Data", "Model"]], ["Results", ["Quality", "Cost"]]]\nhighlight = 1\n\n')
COVER = '[[pages]]\nkind = "copy"\npage = 1\n\n'

#: 数え始めと、それを作る資料の形 (= 表紙に番号を付けない資料は 0、書いていない資料は 1)
FIRST_NUMBERS = {0: True, 1: False}
#: 数え始めごとの頁の数 (= 表紙のある資料は表紙の分だけ多い)
PAGE_COUNTS = {0: 4, 1: 3}


def a_project(folder: Path, *, with_cover: bool) -> Path:
    """A built project of an agenda and two pages, with a cover that prints no number in front when `with_cover`."""
    root = folder / ("from-zero" if with_cover else "from-one")
    template = a_template(folder / f"{root.name}.pptx", numbered=True)
    if with_cover:
        with_a_cover(template)
    create(root, specimen=template)
    (root / "assets" / "deck").mkdir(parents=True)
    (root / "assets" / "deck" / "example.png").write_bytes((root / "assets" / "example" / "example.png").read_bytes())
    (root / "deck.toml").write_text(
        'specimen = "specimen.pptx"\nout = "deck.pptx"\n\n' + (COVER if with_cover else "")
        + AGENDA + PAGE.format(title="題 A") + PAGE.format(title="題 B"), encoding="utf-8")
    said = run(root, "build", "deck")
    assert said[0] == 0, said[1]
    return root


def run(root: Path, command: str, *argv: str) -> tuple[int, str]:
    """The exit code and everything a command printed."""
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
        code = main([command, str(root), *argv])
    return code, said.getvalue()


def number_in_titles_line(line: str) -> int:
    """The number a `titles` line names its page by: the one printed when it differs from the place, else the place."""
    named = re.match(r"\s*(\d+)(?: \(printed (-?\d+)\))?  ", line)
    assert named, line
    return int(named.group(2) or named.group(1))


def number_in_picture_name(name: str) -> int:
    return int(re.fullmatch(r"p(\d+)\.png", name).group(1))


class FourNamesOfAPage(unittest.TestCase):
    """The pictures are drawn by stand-ins for `soffice` and `pdftoppm`, so this runs on every machine."""

    @classmethod
    def setUpClass(cls) -> None:
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, ignore_errors=True)
        programs = folder / "bin"
        programs.mkdir()
        for name, source in (("soffice", FAKE_SOFFICE), ("pdftoppm", FAKE_PDFTOPPM)):
            program = programs / name
            program.write_text(source.format(python=sys.executable), encoding="utf-8")
            program.chmod(program.stat().st_mode | stat.S_IXUSR)
        patch = mock.patch.dict(os.environ, {"PATH": f"{programs}{os.pathsep}{os.environ['PATH']}",
                                             "XDG_CACHE_HOME": str(folder / "cache")})
        patch.start()
        cls.addClassCleanup(patch.stop)
        cls.projects = {first: a_project(folder, with_cover=with_cover) for first, with_cover in FIRST_NUMBERS.items()}

    def test_the_four_say_the_same_number_on_every_page(self) -> None:
        for first, root in self.projects.items():
            with self.subTest(counted_from=first):
                expected = list(range(first, first + PAGE_COUNTS[first]))
                self.assertEqual(0, run(root, "pages", "deck")[0])
                pictures = sorted((root / STATE / "pages" / "deck").glob("p*.png"))
                drawn = [number_in_picture_name(path.name) for path in pictures]
                listed = [number_in_titles_line(line) for line in run(root, "titles", "deck")[1].splitlines()]
                previewed = list(read_numbering(root / "deck.pptx").numbers)
                self.assertEqual(expected, drawn, "the names of the pictures `pages` drew")
                self.assertEqual(expected, listed, "the numbers `titles` prints")
                self.assertEqual(expected, previewed, "the numbers the preview reads")

    def test_titles_page_gives_the_line_of_every_number_in_the_list(self) -> None:
        for first, root in self.projects.items():
            with self.subTest(counted_from=first):
                lines = run(root, "titles", "deck")[1].splitlines()
                for line in lines:
                    number = number_in_titles_line(line)
                    code, said = run(root, "titles", "deck", "--page", str(number))
                    self.assertEqual(0, code, said)
                    self.assertEqual(line.strip(), said.strip(), f"the line of the page that prints {number}")


# 本物の soffice の 1 回の変換は単独で約 8.5 秒、機械が重いと 19 秒 (12-20、1 分の負荷 16 / 8 コアの実測)。
# 全体の上限 12 秒では負荷で落ちるので、重い時の実測の 2.5 倍を置く
SOFFICE_LIMIT_S = 45


@pytest.mark.timeout(SOFFICE_LIMIT_S)
@unittest.skipUnless(all(shutil.which(name) for name in ("soffice", "pdftoppm", "pdftotext", "pdfinfo")),
                     "reads the numbers LibreOffice prints: needs LibreOffice (soffice) and poppler (pdftoppm, pdftotext, "
                     "pdfinfo), "
                     "which the machine that runs `task ci` before a commit has")
class TheNumberPrintedOnThePdf(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        folder = Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, folder, ignore_errors=True)
        # 常駐のプレビューや利用者の cache に触れない (= プロファイルの置き場を試験の中に移す)
        patch = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(folder / "cache")})
        patch.start()
        cls.addClassCleanup(patch.stop)
        cls.projects = {first: a_project(folder, with_cover=with_cover) for first, with_cover in FIRST_NUMBERS.items()}

    @staticmethod
    def printed_on(pdf: Path) -> list[int | None]:
        """The number printed on each page of the PDF, in order; None for a page with no number (= a cover).

        頁番号は頁の最後の行に、数字だけで出る。アジェンダの章の番号は字と同じ行に出るので取り違えない。
        """
        pages = int(re.search(r"Pages:\s+(\d+)", subprocess.run(
            ["pdfinfo", str(pdf)], capture_output=True, text=True, check=True).stdout).group(1))
        found = []
        for page in range(1, pages + 1):
            text = subprocess.run(["pdftotext", "-layout", "-f", str(page), "-l", str(page), str(pdf), "-"],
                                  capture_output=True, text=True, check=True).stdout
            last = [line.strip() for line in text.splitlines() if line.strip()][-1:]
            found.append(int(last[0]) if last and last[0].isdigit() else None)
        return found

    def check_the_pdf_of(self, first: int) -> None:
        root = self.projects[first]
        code, said = run(root, "pages", "deck")
        self.assertEqual(0, code, said)
        printed = self.printed_on(root / STATE / "pages" / "deck" / "deck.pdf")
        named = [number_in_titles_line(line) for line in run(root, "titles", "deck")[1].splitlines()]
        self.assertEqual(len(named), len(printed), "one PDF page for each page of the deck")
        # 番号の欄の無い頁 (= 表紙) は、刷られた番号が無いので数から外す
        numbered = [(name, number) for name, number in zip(named, printed) if number is not None]
        self.assertEqual(len(named) - (first == 0), len(numbered), "only the cover prints no number")
        self.assertEqual([name for name, _ in numbered], [number for _, number in numbered])

    # 本物の soffice の 1 回の変換が 1 本ごとの上限 (12 秒) の半分を使うので、資料ごとに 1 本にする
    def test_the_pdf_of_a_deck_counted_from_zero_prints_the_numbers_the_other_three_name(self) -> None:
        self.check_the_pdf_of(0)

    def test_the_pdf_of_a_deck_counted_from_one_prints_the_numbers_the_other_three_name(self) -> None:
        self.check_the_pdf_of(1)


if __name__ == "__main__":
    unittest.main()

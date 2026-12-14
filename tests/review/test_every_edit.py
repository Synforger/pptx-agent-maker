"""Every edit a person made in PowerPoint is told: a table cell with its row and column, a page moved, a shape moved or resized.

⚠ 実際に起きたこと ― 22 頁の資料の表のマス・札の小さい字・付録の頁の並びと絵の位置を PowerPoint で直して保存したら、
`review` は slide の部品の番号の振り直しでほぼ全部を differ と出し、並べ替えの前後の頁の字を丸ごと消えた・増えたと出し、
表のマスの直しを読めなかった。頁は `p:sldId` の id で結び、字は場所 (= 図形の名前、表なら行と列) ごとに比べる。
"""

from __future__ import annotations

import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

import sys

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker.__main__ import main  # noqa: E402
from pptx_agent_maker.project import create  # noqa: E402
from pptx_agent_maker.review import as_manifest_entries, changes, compare_parts, frame_changes, moves  # noqa: E402
from review.saved_in_powerpoint import edit, specimen, with_new_page_ids  # noqa: E402

CELLS = {1: {(2, 1): "あり", (3, 1): "なし"}, 3: {(2, 1): "甲", (2, 2): "乙", (2, 3): "丙"}}
WORDS = {"二の条件": "二の条件 (改)", "四の出所": "四の出所 (改)"}
#: 絵 1 枚を動かした大きさ (pt) = 左・上・幅・高さの増分
PICTURE = (4, (25.0, -30.0, 20.0, 15.0))


class EveryEditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.built = specimen(cls.root / "built.pptx")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def saved(self, name: str, **edits) -> Path:
        return edit(self.built, self.root / f"{name}.pptx", **edits)

    def test_a_table_cell_is_told_with_its_page_row_and_column(self) -> None:
        """(a) two cells of one page and three cells of a row of another."""
        found = changes(self.built, self.saved("cells", cells=CELLS))
        told = [(c.page, c.place.split(" ", 1)[1], c.before, c.after) for c in found]
        self.assertEqual([(1, "row 2, col 1", "○", "あり"), (1, "row 3, col 1", "×", "なし"),
                          (3, "row 2, col 1", "○", "甲"), (3, "row 2, col 2", "三x", "乙"),
                          (3, "row 2, col 3", "1", "丙")], told)

    def test_small_words_are_told_with_the_shape_they_stand_in(self) -> None:
        found = changes(self.built, self.saved("words", words=WORDS))
        self.assertEqual([(2, "二の条件", "二の条件 (改)"), (4, "四の出所", "四の出所 (改)")],
                         [(c.page, c.before, c.after) for c in found])
        self.assertTrue(all(c.place for c in found), "a word is told with no place")

    def test_a_page_moved_two_earlier_is_one_line_and_no_other_page_differs(self) -> None:
        """(b) the page between does not move; the pages the move passes are not reported as other pages' words."""
        moved = self.saved("moved", move=(5, 3))
        self.assertEqual(["moved: page 5 -> page 3"], [move.render() for move in moves(self.built, moved)])
        self.assertEqual([], changes(self.built, moved))
        self.assertEqual([], frame_changes(self.built, moved))

    def test_an_edit_on_a_page_that_moved_is_told_against_the_page_it_was(self) -> None:
        found = changes(self.built, self.saved("both", cells={5: {(2, 1): "甲"}}, move=(5, 3)))
        self.assertEqual([(3, "○", "甲")], [(c.page, c.before, c.after) for c in found])

    def test_pages_are_found_again_by_their_words_when_no_id_says_which_is_which(self) -> None:
        rebuilt = with_new_page_ids(self.saved("ids", words=WORDS, move=(5, 3)))
        self.assertEqual([(2, "二の条件"), (5, "四の出所")], [(c.page, c.before) for c in changes(self.built, rebuilt)])
        self.assertEqual(1, len(moves(self.built, rebuilt)))

    def test_slide_files_named_again_are_not_a_difference_of_a_page(self) -> None:
        """(c) the slide parts of a deck only moved: none is listed, the other parts are named as they are."""
        listed = compare_parts(self.built, self.saved("renamed", move=(5, 3)))
        self.assertEqual([], [part.name for part in listed.parts if part.name.startswith("ppt/slides/")])

    def test_an_edited_slide_part_is_listed_under_the_name_it_has_now(self) -> None:
        listed = compare_parts(self.built, self.saved("renamed_edit", cells={5: {(2, 1): "甲"}}, move=(5, 3)))
        slides = [part for part in listed.parts if part.name.startswith("ppt/slides/")]
        self.assertEqual([("ppt/slides/slide3.xml", "ppt/slides/slide5.xml")], [(part.name, part.was) for part in slides])

    def test_a_picture_moved_and_resized_is_one_line_and_no_other_shape_is(self) -> None:
        """(d) a picture's frame moved 25 and 30 pt and resized 20 and 15 pt."""
        found = frame_changes(self.built, self.saved("picture", picture=PICTURE))
        self.assertEqual(1, len(found))
        left, top, width, height = (value / 12700 for value in found[0].after)
        was = [value / 12700 for value in found[0].before]
        self.assertEqual((was[0] + 25, was[1] - 30, was[2] + 20, was[3] + 15), (left, top, width, height))
        line = found[0].render()
        self.assertTrue(line.startswith("page 4: picture pam:figure::"), line)
        self.assertRegex(line, r": \(\d+\.\d, \d+\.\d \d+\.\d+x\d+\.\d\) -> \(\d+\.\d, \d+\.\d \d+\.\d+x\d+\.\d\) pt$")

    def test_everything_at_once_is_told_in_the_command_and_folds_into_the_manifest(self) -> None:
        """The three edits of the request and the picture on one deck: what `review` prints, and what the manifest entries say."""
        edited = self.saved("all", cells=CELLS, words=WORDS, move=(5, 3), picture=PICTURE)
        project = self.root / "project"
        create(project)
        shutil.copy(edited, project / "edited.pptx")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["review", str(project), "edited", "--against", str(self.built)])
        self.assertEqual(0, code)
        printed = out.getvalue()
        for line in ("moved: page 5 -> page 3", "row 2, col 1: '○' -> 'あり'", "row 3, col 1: '×' -> 'なし'",
                     "row 2, col 3: '1' -> '丙'", "'二の条件' -> '二の条件 (改)'", "page 5: picture"):
            self.assertIn(line, printed)
        self.assertLess(printed.index("moved:"), printed.index("row 2, col 1"), "the move comes before the words")
        self.assertIn('["○", "あり"]', as_manifest_entries(changes(self.built, edited)))


if __name__ == "__main__":
    unittest.main()

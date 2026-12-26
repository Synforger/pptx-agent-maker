"""Which page of one deck is which page of the other, when their ids say who a page is and when they do not.

⚠ **id が身元になるのは PowerPoint の手直しだけ。**組み直した版どうしの id は並び順で、信じると頁を 1 枚消した後ろが
全部別の頁と組になる。
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker.review import moves, pair_pages  # noqa: E402


def page(name: str) -> list[str]:
    return [name, f"{name} first", f"{name} second", f"{name} third"]


ONE, TWO, THREE, FOUR = (page(name) for name in ("one", "two", "three", "four"))


class Pairing(unittest.TestCase):

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def deck(self, name: str, pages: list[list[str]]) -> Path:
        """A deck built in one go, so its pages take their ids from their places."""
        built = Presentation()
        for lines in pages:
            slide = built.slides.add_slide(built.slide_layouts[6])
            frame = slide.shapes.add_textbox(Inches(0), Inches(0), Inches(6), Inches(3)).text_frame
            frame.text = lines[0]
            for line in lines[1:]:
                frame.add_paragraph().text = line
        path = Path(self.folder.name) / f"{name}.pptx"
        built.save(path)
        return path

    def paired(self, before: list[list[str]], after: list[list[str]], **said: bool) -> list[tuple[int | None, int | None]]:
        pairs = pair_pages(self.deck("before", before), self.deck("after", after), **said)
        return [(pair.built and pair.built.number, pair.edited and pair.edited.number) for pair in pairs]


class IdsKept(Pairing):

    def test_a_page_rewritten_to_read_like_another_keeps_its_own_id(self) -> None:
        self.assertEqual(self.paired([ONE, TWO], [TWO, THREE]), [(1, 1), (2, 2)])


class IdsNotKept(Pairing):

    def test_a_removed_page_and_a_moved_one_are_found_though_every_id_is_a_place(self) -> None:
        before, after = [ONE, TWO, THREE, FOUR], [FOUR, ONE, THREE]
        self.assertEqual(self.paired(before, after, ids_kept=False), [(4, 1), (1, 2), (3, 3), (2, None)])
        self.assertEqual([move.render() for move in moves(self.deck("a", before), self.deck("b", after), ids_kept=False)],
                         ["moved: page 4 -> page 1"])

    def test_pages_of_the_same_words_go_to_the_nearest_place(self) -> None:
        agenda = page("agenda")
        self.assertEqual(self.paired([agenda, ONE, agenda, TWO], [agenda, ONE, THREE, agenda, TWO], ids_kept=False),
                         [(1, 1), (2, 2), (None, 3), (3, 4), (4, 5)])

    def test_a_page_rewritten_whole_is_paired_when_it_stands_alone_between_the_same_two(self) -> None:
        for before, after, pairs in (
                ([ONE, TWO, THREE], [ONE, FOUR, THREE], [(1, 1), (2, 2), (3, 3)]),
                ([ONE, TWO], [ONE, FOUR], [(1, 1), (2, 2)]),
                ([ONE, TWO], [THREE, TWO], [(1, 1), (2, 2)])):
            with self.subTest(pairs=pairs, after=[lines[0] for lines in after]):
                self.assertEqual(self.paired(before, after, ids_kept=False), pairs)

    def test_two_pages_rewritten_side_by_side_are_left_removed_and_added(self) -> None:
        other = page("five")
        self.assertEqual(self.paired([ONE, TWO, THREE], [ONE, FOUR, other, THREE], ids_kept=False),
                         [(1, 1), (None, 2), (None, 3), (3, 4), (2, None)])


if __name__ == "__main__":
    unittest.main()

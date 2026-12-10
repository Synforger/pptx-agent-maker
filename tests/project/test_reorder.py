"""Moving a page of a manifest's text: the page's own block moves, and every other character stays.

`task test:unit` runs it.
"""

from __future__ import annotations

import itertools
import sys
import tomllib
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker.project.files.reorder import ReorderError, reordered, single_moves  # noqa: E402

HEAD = '# The weekly deck.\nspecimen = "specimen.pptx"\nout = "deck.pptx"\n\n'
A = '[[pages]]\nkind = "declare"\ntitle = "A"   # said on the cover\n'
B = ('# why B is here\n[[pages]]\nkind = "declare"\ntitle = "B"\nrows = [\n  ["x", "1"],\n  ["y", "2"]\n]\n'
     'note = """\n[[pages]]\nnot a page\n"""\n')
#: a comment set apart from both pages by blank lines: it marks a place, and stays in it
MARK = '# ── the second half ──\n\n'
C = ('# about C\n[[pages]]\nkind = "declare"\ntitle = "C"\n\n[pages.fill]\nname = "c"\n\n'
     '[[pages.cells]]\ntext = "one"\n\n[[pages.cells]]\ntext = "two"\n')
D = '[[pages]]\nkind="declare"\ntitle="D"\n# the last word on D\n'
TAIL = '\n# [[pages]]\n# kind = "copy"   (= a sample kept for later)\n'

MANIFEST = HEAD + A + "\n" + B + "\n" + MARK + C + "\n" + D + TAIL


def titles(text: str) -> list[str]:
    return [page["title"] for page in tomllib.loads(text)["pages"]]


class TheBlockMoves(unittest.TestCase):

    def test_a_page_moved_to_the_front_takes_its_comment_and_leaves_every_other_character(self) -> None:
        self.assertEqual(HEAD + B + "\n" + A + "\n" + MARK + C + "\n" + D + TAIL, reordered(MANIFEST, 1, 0))

    def test_a_page_moved_down_takes_the_tables_under_it(self) -> None:
        self.assertEqual(HEAD + A + "\n" + B + "\n" + MARK + D + "\n" + C + TAIL, reordered(MANIFEST, 2, 3))

    def test_the_last_page_moves_up_with_the_comment_under_it(self) -> None:
        self.assertEqual(HEAD + A + "\n" + D + "\n" + MARK + B + "\n" + C + TAIL, reordered(MANIFEST, 3, 1))

    def test_what_is_read_back_differs_only_in_the_order_of_the_pages(self) -> None:
        before = tomllib.loads(MANIFEST)
        for source in range(4):
            for target in range(4):
                with self.subTest(source=source, target=target):
                    after = tomllib.loads(reordered(MANIFEST, source, target))
                    pages = list(before["pages"])
                    pages.insert(target, pages.pop(source))
                    self.assertEqual({**before, "pages": pages}, after)

    def test_moving_a_page_and_moving_it_back_gives_the_same_text(self) -> None:
        for source in range(4):
            for target in range(4):
                with self.subTest(source=source, target=target):
                    self.assertEqual(MANIFEST, reordered(reordered(MANIFEST, source, target), target, source))

    def test_a_file_with_no_newline_at_its_end_keeps_having_none(self) -> None:
        text = 'out = "d"\n\n[[pages]]\ntitle = "A"\n\n[[pages]]\ntitle = "B"'
        self.assertEqual('out = "d"\n\n[[pages]]\ntitle = "B"\n\n[[pages]]\ntitle = "A"', reordered(text, 1, 0))

    def test_pages_written_with_no_blank_line_between_them_move(self) -> None:
        text = '[[pages]]\ntitle = "A"\n# about B\n[[pages]]\ntitle = "B"\n'
        self.assertEqual('# about B\n[[pages]]\ntitle = "B"\n[[pages]]\ntitle = "A"\n', reordered(text, 1, 0))

    def test_a_page_that_does_not_exist_is_refused_in_the_numbers_a_person_counts(self) -> None:
        with self.assertRaisesRegex(ReorderError, "there is no page 5: the manifest has 4"):
            reordered(MANIFEST, 4, 0)

    def test_pages_not_written_as_blocks_are_refused(self) -> None:
        with self.assertRaisesRegex(ReorderError, "not each written as a"):
            reordered('pages = [{title = "A"}, {title = "B"}]\n', 0, 1)

    def test_a_table_between_the_pages_is_refused(self) -> None:
        text = '[[pages]]\ntitle = "A"\n\n[other]\nx = 1\n\n[[pages]]\ntitle = "B"\n'
        with self.assertRaisesRegex(ReorderError, "stands between the pages"):
            reordered(text, 0, 1)


def made(order: list[int], moves: list[tuple[int, int]]) -> list[int]:
    pages = list(range(len(order)))
    for source, target in moves:
        pages.insert(target, pages.pop(source))
    return pages


class AWholeNewOrderAsSingleMoves(unittest.TestCase):

    def test_the_moves_make_the_order_whatever_it_is(self) -> None:
        for order in map(list, itertools.permutations(range(5))):
            for anchors in (set(), {0}, {1, 3}):
                self.assertEqual(order, made(order, single_moves(order, anchors)), (order, anchors))

    def test_one_page_carried_a_way_is_one_move_of_that_page(self) -> None:
        for source, target in itertools.permutations(range(6), 2):
            if abs(source - target) < 2:
                continue  # two neighbours changing places can be said of either one
            order = list(range(6))
            order.insert(target, order.pop(source))
            self.assertEqual([(source, target)], single_moves(order))

    def test_of_two_neighbours_changing_places_the_anchor_stays(self) -> None:
        self.assertEqual([(2, 1)], single_moves([0, 2, 1], anchors={1}))
        self.assertEqual([(1, 2)], single_moves([0, 2, 1], anchors={2}))

    def test_the_order_as_it_is_takes_no_move(self) -> None:
        self.assertEqual([], single_moves([0, 1, 2, 3]))


if __name__ == "__main__":
    unittest.main()

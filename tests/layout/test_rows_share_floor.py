"""Pictures that do not all fit share what is left by what they fit, and a row is held at its floor, never shared less.

見張るのは 6 つ ― 縦長と横長の絵を縦に積んだマス (= 6 列の矢羽根の段の下の 1 列) が、比で配られて横長の絵が `figure_floor`
を割る時に、その絵の段を下限で固め、残りを残りの段が比で配り直して組めること、固めた後の残りが比のままであること
(= 3 枚積めば、残る 2 枚は幅で取る高さの比)、字と並ぶ絵の段・2 枚を積んだ入れ子の段が、比で配られて字の高さ・2 枚の
下限の合計を割る時も同じこと、全部の下限の合計が残りを超える頁は今までどおり止まること、どれも割らない時は今までどおり
比で配られること。
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from PIL import Image  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.layout import types  # noqa: E402
from pptx_agent_maker.layout.parts.page import PageFullError  # noqa: E402
from pptx_agent_maker.write import aspect  # noqa: E402

DATA = REPO / "tests" / "data"
#: 縦横比 3.9 の絵 (= 幅いっぱいで 1.2cm を少し超える高さ。`wide.png` の 4 は、幅いっぱいでも 1.2cm に届かない)
LOW_PICTURE = "low.png"
#: 縦横比 10 の絵 (= 幅いっぱいで低い。2 枚を積んだ段の下限は、2 枚の下限の合計)
FLAT_PICTURE = "flat.png"
#: 縦横比 2 の絵 (= 縦長の絵と積んで、比で配られても下限を割らない高さ)
HALF_PICTURE = "half.png"
FLOOR = DEFAULT.spacing.figure_floor


def drawn(name: str, width: int, height: int, folder: Path) -> None:
    Image.new("RGB", (width, height), "white").save(folder / name)


def row(*cells, **more):
    return {"cells": list(cells), **more}


def figures(built) -> list:
    return [element for element in built.build() if element.kind == "figure"]


class PicturesSharedAboveTheirFloor(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.folder = tempfile.TemporaryDirectory()
        folder = Path(cls.folder.name)
        drawn(LOW_PICTURE, 390, 100, folder)
        drawn(HALF_PICTURE, 200, 100, folder)
        drawn(FLAT_PICTURE, 1000, 100, folder)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.folder.cleanup()

    def asset(self, name: str) -> Path:
        mine = Path(self.folder.name) / name
        return mine if mine.exists() else DATA / name

    def compose(self, rows):
        return types.build({"type": "compose", "title": "A page", "rows": rows}, self.asset, aspect, DEFAULT)

    def chevrons_over(self, cell_row: dict, *below):
        """Six arrowheads, a cell under each (= the last one is `cell_row`'s), and what stands under them."""
        stages = [{"name": f"Step {number}"} for number in range(1, 7)]
        cards = [{"card": {"heading": f"Cell {number}", "body": "words"}} for number in range(1, 6)]
        return self.compose([row({"roadmap": {"stages": stages}}), row(*cards, cell_row), *below])

    def test_a_tall_and_a_low_picture_in_a_column_under_six_arrowheads_are_built(self) -> None:
        pictures = {"rows": [row({"figure": "dot.png"}), row({"figure": LOW_PICTURE})]}
        built = self.chevrons_over(pictures, row({"text": "one line\nanother"}))
        tall, low = figures(built)
        self.assertGreaterEqual(low.rect.height, FLOOR)
        self.assertGreaterEqual(tall.rect.height, FLOOR)
        # shared by what they fit, the low one would have stood below its floor: it is held at the floor, the tall one takes the rest
        self.assertEqual(FLOOR, low.frame.height)
        self.assertGreater(tall.frame.height, FLOOR)

    def test_what_is_left_after_a_held_row_is_still_shared_by_what_the_others_fit(self) -> None:
        pictures = {"rows": [row({"figure": "dot.png"}), row({"figure": HALF_PICTURE}), row({"figure": LOW_PICTURE})]}
        built = self.chevrons_over(pictures, row({"text": "one line\nanother"}))
        square, half, low = figures(built)
        self.assertEqual(FLOOR, low.frame.height)
        # a square fits twice the height of a picture twice as wide as it is tall: they share the rest two to one
        self.assertLessEqual(abs(square.frame.height - 2 * half.frame.height), 2)
        self.assertGreaterEqual(half.rect.height, FLOOR)

    def test_a_page_whose_floors_do_not_all_fit_is_still_refused(self) -> None:
        pictures = {"rows": [row({"figure": "dot.png"}) for _ in range(5)]}
        with self.assertRaises(PageFullError):
            self.chevrons_over(pictures, row({"text": "one line\nanother"}))

    def test_a_row_of_words_beside_a_picture_is_not_shared_less_than_its_words_need(self) -> None:
        built = self.compose([
            row({"rows": [row({"figure": "dot.png", "caption": "one"}), row({"figure": "wide.png", "caption": "two"})]}),
            row({"text": "word " * 17}, {"figure": "wide.png"}),
        ])
        self.assertEqual(3, len(figures(built)))

    def test_two_flat_pictures_stacked_in_a_row_are_not_shared_less_than_both_stand_at(self) -> None:
        built = self.compose([row({"rows": [row({"figure": FLAT_PICTURE}), row({"figure": FLAT_PICTURE})]}),
                              row({"figure": "dot.png"})])
        flat, other, square = figures(built)
        self.assertGreaterEqual(flat.rect.height, FLOOR)
        self.assertGreaterEqual(other.rect.height, FLOOR)

    def test_pictures_that_keep_their_floors_are_still_shared_by_what_they_fit(self) -> None:
        built = self.chevrons_over({"rows": [row({"figure": "dot.png"}), row({"figure": HALF_PICTURE})]},
                                   row({"text": "one line\nanother"}))
        tall, half = figures(built)
        # no row would stand below its floor: the two share the room two to one, as what they fit
        self.assertLessEqual(abs(tall.frame.height - 2 * half.frame.height), 2)
        self.assertGreaterEqual(half.rect.height, FLOOR)


if __name__ == "__main__":
    unittest.main()

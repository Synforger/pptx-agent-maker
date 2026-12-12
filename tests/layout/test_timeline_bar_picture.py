"""A picture that stands alone in a bar of a timeline stays an icon's size, so the bar does not grow as tall as it is wide.

見張るのは 3 つ ― 1 つだけの絵の高さがアイコンの一辺に収まること (= 縦横比は保つ)、`inset` を書いた絵と 2 つ以上並べた絵と
もう細い絵は今まで通りであること、棒が絵の高さだけ高くなること。
"""

from __future__ import annotations

import itertools
import sys
import unittest
from dataclasses import replace
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build  # noqa: E402

from pptx_agent_maker.layout.parts.page import PageFullError  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT  # noqa: E402

NO_FIGURE = "a timeline whose bar holds a picture"
#: 縦横 8 x 8 の絵と 16 x 4 の絵 (= `tests/data`)
DOT, WIDE = "dot.png", "wide.png"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]
S = DEFAULT.spacing


def timeline(*cells, span=(0, 6), **more):
    bar = {"from": span[0], "to": span[1], "text": "review", "rows": [{"cells": list(cells)}], **more}
    return build({"type": "timeline", "title": "A plan", "no_figure": NO_FIGURE, "periods": MONTHS,
                  "lanes": [{"name": "Work", "bars": [bar]}]})


def pictures(page):
    return [e for e in page.build() if e.kind == "figure"]


def the_bar(page):
    return next(e for e in page.build() if e.kind == "bar")


class AloneInABar(unittest.TestCase):
    def test_a_square_picture_is_an_icon_tall_in_a_bar_as_wide_as_the_plot(self):
        (picture,) = pictures(timeline({"figure": DOT}))
        self.assertGreaterEqual(the_bar(timeline({"figure": DOT})).rect.width, 8 * S.icon)
        self.assertAlmostEqual(S.icon, picture.rect.height, delta=4)
        self.assertEqual(picture.rect.width, picture.rect.height)

    def test_a_wide_picture_keeps_its_shape(self):
        (picture,) = pictures(timeline({"figure": WIDE}))
        self.assertAlmostEqual(S.icon, picture.rect.height, delta=4)
        self.assertAlmostEqual(4 * picture.rect.height, picture.rect.width, delta=16)

    def test_the_picture_stands_in_the_middle_of_the_bar_under_its_name(self):
        page = timeline({"figure": DOT})
        (picture,), bar = pictures(page), the_bar(page)
        self.assertTrue(bar.rect.contains(picture.rect))
        self.assertAlmostEqual(bar.rect.left - 0, picture.rect.left - (bar.rect.width - picture.rect.width) / 2, delta=2)
        self.assertGreaterEqual(picture.rect.top, bar.rect.top + S.bar_pad_y + bar.words + S.gap_s)

    def test_the_page_that_a_picture_as_wide_as_the_bar_would_fill_is_built(self):
        """幅いっぱいなら 6 か月の棒の絵は頁の高さを超えて止まった (= 棒が幅と同じだけ高くなる)。"""
        timeline({"figure": DOT}).build()
        with self.assertRaises(PageFullError):
            timeline({"figure": DOT, "inset": 1}).build()

    def test_a_bar_too_narrow_for_an_icon_is_left_as_it_was(self):
        """幅が一辺より狭い棒の絵は、今まで通り棒の幅いっぱい (= 縮めない)。"""
        (picture,) = pictures(timeline({"figure": DOT}, span=(0, 1)))
        self.assertLess(picture.rect.height, S.icon * 3)
        self.assertEqual(picture.rect.width, picture.rect.height)

    def test_a_bar_narrower_than_an_icon_keeps_the_picture_inside_it_at_the_width_of_the_bar(self):
        """絵を幅より広げない (= 一辺に満たない棒の絵は、今まで通り棒の幅いっぱい)。"""
        page = timeline({"figure": DOT}, span=(0, 0.3))
        (picture,), bar = pictures(page), the_bar(page)
        self.assertTrue(bar.rect.contains(picture.rect))
        self.assertAlmostEqual(bar.rect.width - 2 * S.bar_pad_x, picture.rect.width, delta=2)

    def test_a_picture_with_an_inset_is_left_as_written(self):
        page = timeline({"figure": DOT, "inset": 10})
        (written,), bar = pictures(page), the_bar(page)
        self.assertGreater(written.rect.height, 3 * S.icon)
        self.assertAlmostEqual(bar.rect.width - 2 * S.bar_pad_x - 2 * 10 * 360000, written.rect.width, delta=4)


class WhereItStops(unittest.TestCase):
    def test_a_bar_of_any_width_holds_its_picture_without_the_picture_falling_under_the_floor(self):
        for end, name in itertools.product(range(2, 7), (DOT, WIDE)):
            with self.subTest(end=end, name=name):
                (picture,) = pictures(timeline({"figure": name}, span=(0, end)))
                self.assertGreaterEqual(picture.rect.height, S.figure_floor)

    def test_a_floor_above_the_icon_is_the_height_the_picture_keeps(self):
        theme = replace(DEFAULT, spacing=replace(S, figure_floor=2 * S.icon))
        bar = {"from": 0, "to": 6, "text": "review", "rows": [{"cells": [{"figure": DOT}]}]}
        page = build({"type": "timeline", "title": "A plan", "no_figure": NO_FIGURE, "periods": MONTHS,
                      "lanes": [{"name": "Work", "bars": [bar]}]}, theme)
        (picture,) = pictures(page)
        self.assertAlmostEqual(2 * S.icon, picture.rect.height, delta=4)


class NotAlone(unittest.TestCase):
    def test_pictures_side_by_side_share_the_width_of_the_bar_as_before(self):
        page = timeline(*({"figure": DOT} for _ in range(6)))
        row, bar = pictures(page), the_bar(page)
        self.assertEqual(6, len(row))
        share = (bar.rect.width - 2 * S.bar_pad_x - 5 * S.gap_x) / 6
        self.assertTrue(all(abs(picture.rect.width - share) <= 1 for picture in row))
        self.assertGreater(row[0].rect.height, 2 * S.icon)

    def test_a_bar_without_pictures_is_not_touched(self):
        bar = {"from": 0, "to": 6, "text": "review"}
        page = build({"type": "timeline", "title": "A plan", "no_figure": NO_FIGURE, "periods": MONTHS,
                      "lanes": [{"name": "Work", "bars": [bar]}]})
        self.assertEqual([], pictures(page))


if __name__ == "__main__":
    unittest.main()

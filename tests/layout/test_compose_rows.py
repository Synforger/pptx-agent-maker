"""compose rows: a row that stands under what is above it, gaps and heights said per row, the width of words, a grid as tall as its cells.

見張るのは 9 つ ― 段の `snug` (= 前の段が置いた全部の要素の一番下から始まる)、段の `gap`・`above` (= 使い方の
`gap_s`・`gap_m`・`gap_l`)、段の `match` (= 同じ名の段は一番高い段の高さ)、文章の役 `marker` (= マスの全高の枠)・
`reading` (= 置いた所から段の並びの下端まで)、マスの `weight = "content"` (= 中身の一番長い行の幅)、格子の
`rows = "content"`、段の並びが入らない時の絵の段の縮み方 (= 幅から決まる高さの比)、型を `compose` の段への展開として
登録する口 (`expansion`。図の規則は元の型のまま)。どれも、書かない頁は今まで通りに組まれる。
"""

from __future__ import annotations

import itertools
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import box_of, build, named  # noqa: E402

from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.layout.parts.page import PageFullError  # noqa: E402
from pptx_agent_maker.layout.tokens import theme_from  # noqa: E402
from pptx_agent_maker.layout.types.bodies.compose import expansion  # noqa: E402
from pptx_agent_maker.layout.types.core import registry  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.layout.types.core.shrink import bring_down  # noqa: E402

SPACING = DEFAULT.spacing
PICTURE = {"figure": "wide.png"}


def compose(rows, theme=DEFAULT, **extra):
    return build({"type": "compose", "title": "A page", "rows": rows, **extra}, theme)


def row(*cells, **more):
    return {"cells": list(cells), **more}


def card(heading, body="", **more):
    return {"card": {"heading": heading, "body": body, **more}}


def text(words, **more):
    return {"text": words, **more}


def of_kind(built, kind):
    return [element for element in built.build() if element.kind == kind]


class Refusing(unittest.TestCase):
    def refused(self, rows, expected, theme=DEFAULT, **extra) -> None:
        """Build a page that has to stop, and check what the stop says."""
        with self.assertRaises((PageTypeError, PageFullError)) as stopped:
            compose(rows, theme, **extra).build()
        self.assertIn(expected, str(stopped.exception))


class ASnugRow(Refusing):
    """A row with `snug = true` starts where the rows above it stopped, and the rows below it follow."""

    def test_it_stands_under_the_picture_not_at_the_foot_of_the_rows_above(self) -> None:
        snug = compose([row(PICTURE, weight=1), row(text("How to read", role="reading"), snug=True)])
        apart = compose([row(PICTURE, weight=1), row(text("How to read", role="reading"))])
        picture = of_kind(snug, "figure")[0].rect
        self.assertEqual(picture.bottom + SPACING.gap_y, named(snug, "How to read").rect.top)
        self.assertGreater(named(apart, "How to read").rect.top, named(snug, "How to read").rect.top)

    def test_a_row_that_is_not_snug_is_laid_as_before(self) -> None:
        plain = compose([row(PICTURE, weight=1), row(text("Below"))])
        said = compose([row(PICTURE, weight=1), row(text("Below"), snug=False)])
        self.assertEqual(named(plain, "Below").rect, named(said, "Below").rect)

    def test_the_name_under_a_picture_is_counted(self) -> None:
        built = compose([row({**PICTURE, "caption": "Its name"}, weight=1), row(text("Under"), snug=True)])
        self.assertEqual(named(built, "Its name").rect.bottom + SPACING.gap_y, named(built, "Under").rect.top)

    def test_the_rows_below_it_move_up_with_it(self) -> None:
        built = compose([row(PICTURE, weight=1), row(text("First"), snug=True), row(text("Second"))])
        first, second = named(built, "First").rect, named(built, "Second").rect
        self.assertEqual(first.bottom + SPACING.gap_y, second.top)

    def test_a_snug_row_after_an_empty_one_stands_at_the_top_of_the_body(self) -> None:
        built = compose([row(text("")), row(PICTURE), row(text("Table"), snug=True)])
        self.assertEqual(of_kind(built, "figure")[0].rect.bottom + SPACING.gap_y, named(built, "Table").rect.top)

    def test_it_takes_the_gap_above_it_that_the_row_says(self) -> None:
        built = compose([row(PICTURE, weight=1), row(text("Near"), snug=True, above="s")])
        self.assertEqual(of_kind(built, "figure")[0].rect.bottom + SPACING.gap_s, named(built, "Near").rect.top)

    def test_the_cells_of_a_snug_row_are_where_an_arrow_would_find_them(self) -> None:
        built = compose([row({**PICTURE, "id": "up"}, weight=1), row({**card("Under", "a"), "id": "down"}, snug=True)],
                        links=[{"from": "up", "to": "down", "out": "bottom", "in": "top"}])
        figure, under = of_kind(built, "figure")[0].rect, box_of(built, "Under").rect
        self.assertEqual(figure.bottom + SPACING.gap_y, under.top)
        arrow = [element for element in built.build() if element.kind in ("arrow", "connector", "line")]
        self.assertTrue(arrow)

    def test_the_first_row_has_nothing_above_to_stand_under(self) -> None:
        self.refused([row(text("A"), snug=True), row(PICTURE)], "the first row has none above it")

    def test_it_does_not_share_the_rest_by_weight(self) -> None:
        self.refused([row(PICTURE), row(text("A"), snug=True, weight=1)], "`snug` and `weight` ask two things")

    def test_it_is_true_or_false(self) -> None:
        self.refused([row(PICTURE), row(text("A"), snug="yes")], "`snug` is true or false")

    def test_it_leaves_a_row_backdrop_behind_so_the_two_are_refused_together(self) -> None:
        self.refused([row(PICTURE), row(text("A"), snug=True)], "no `snug` row",
                     backdrops=[{"from": 1, "to": 2}])


class TheGapOfARow(Refusing):
    """`gap` sets the cells of one row apart and `above` sets a row from the one above it, by `s`, `m` or `l`."""

    def gap_between(self, theme_gap: str, **more) -> int:
        built = compose([row(card("A", "a"), card("B", "b"), **more), row(PICTURE)])
        return box_of(built, "B").rect.left - box_of(built, "A").rect.right

    def test_the_cells_of_a_row_are_set_apart_by_the_gap_it_says(self) -> None:
        for size, name in (("s", "gap_s"), ("m", "gap_m"), ("l", "gap_l")):
            with self.subTest(size):
                self.assertEqual(getattr(SPACING, name), self.gap_between(name, gap=size))

    def test_unsaid_the_cells_stand_the_gap_across_apart(self) -> None:
        self.assertEqual(SPACING.gap_x, self.gap_between("gap_x"))

    def test_a_row_stands_the_gap_it_says_below_the_row_above(self) -> None:
        for size, name in (("s", "gap_s"), ("l", "gap_l")):
            with self.subTest(size):
                built = compose([row(card("A", "a")), row(card("B", "b"), above=size), row(PICTURE)])
                self.assertEqual(getattr(SPACING, name),
                                 box_of(built, "B").rect.top - box_of(built, "A").rect.bottom)

    def test_unsaid_the_rows_stand_the_gap_down_apart(self) -> None:
        built = compose([row(card("A", "a")), row(card("B", "b")), row(PICTURE)])
        self.assertEqual(SPACING.gap_y, box_of(built, "B").rect.top - box_of(built, "A").rect.bottom)

    def test_the_rows_inside_a_panel_count_the_gap_they_say_in_its_height(self) -> None:
        def panel_height(**more):
            built = compose([row({"panel": {"heading": "P", "rows": [row(text("a")), row(text("b"), **more)]}}),
                             row(PICTURE)])
            return of_kind(built, "panel")[0].rect.height
        self.assertEqual(SPACING.gap_l - SPACING.gap_y, panel_height(above="l") - panel_height())

    def test_the_first_row_has_no_row_above_to_be_set_apart_from(self) -> None:
        built = compose([row(card("A", "a"), above="l"), row(PICTURE)])
        self.assertEqual(compose([row(card("A", "a")), row(PICTURE)]).build(), built.build())

    def test_a_size_that_is_none_of_the_three_is_refused(self) -> None:
        self.refused([row(card("A", "a"), gap="xl"), row(PICTURE)], "`gap` is one of 's', 'm', 'l'")
        self.refused([row(card("A", "a")), row(card("B", "b"), above=2), row(PICTURE)], "`above` is one of")


class RowsOfOneHeight(Refusing):
    """The rows of one `match` stand as tall as the tallest of them; a row in no group keeps its own height."""

    LONG = "a long line of words that wraps over several lines inside a narrow card, one after another, and so on"

    def boxes(self, built):
        return [box_of(built, heading).rect for heading in ("Long", "Short", "Alone")]

    def test_the_rows_of_a_group_are_as_tall_as_the_tallest_and_the_rest_are_not(self) -> None:
        rows = [row(card("Long", self.LONG), card("Beside", self.LONG), match="cards"),
                row(card("Short", "a"), match="cards"), row(card("Alone", "b")), row(PICTURE)]
        long, short, alone = self.boxes(compose(rows))
        self.assertEqual(long.height, short.height)
        self.assertLess(alone.height, long.height)

    def test_without_a_group_the_rows_keep_their_own_heights(self) -> None:
        rows = [row(card("Long", self.LONG), card("Beside", self.LONG)), row(card("Short", "a")), row(card("Alone", "b")),
                row(PICTURE)]
        long, short, _alone = self.boxes(compose(rows))
        self.assertGreater(long.height, short.height)

    def test_two_groups_are_matched_apart(self) -> None:
        words = "words that wrap " * 4
        rows = [row(card("Long", words), card("Beside", words), card("Third", words), match="x"),
                row(card("Short", "a"), match="x"),
                row(card("Alone", "b"), match="y"), row(card("Small", "c"), match="y"), row(PICTURE)]
        built = compose(rows)
        long, short, alone = self.boxes(built)
        self.assertEqual(long.height, short.height)
        self.assertEqual(alone.height, box_of(built, "Small").rect.height)
        self.assertLess(alone.height, long.height)

    def test_a_row_that_shares_the_rest_has_no_height_to_match(self) -> None:
        self.refused([row(card("A", "a"), match="x"), row(PICTURE, match="x")], "has no height of its own to match")

    def test_a_group_is_named_in_words(self) -> None:
        self.refused([row(card("A", "a"), match=3), row(PICTURE)], "`match` is the name of a group")


class TheRolesOfAMarkAndAReading(Refusing):
    def test_a_marker_is_one_mark_in_the_middle_of_the_whole_height_of_its_cell(self) -> None:
        built = compose([row(card("A", "a"), text("→", role="marker", weight=0.2), card("B", "b")), row(PICTURE)])
        marker = of_kind(built, "marker")[0]
        self.assertEqual("→", marker.text)
        self.assertEqual(box_of(built, "A").rect.height, marker.rect.height)
        self.assertEqual(box_of(built, "A").rect.top, marker.rect.top)

    def test_a_marker_alone_in_a_row_is_one_line_tall(self) -> None:
        built = compose([row(card("A", "a")), row(text("↓", role="marker")), row(card("B", "b")), row(PICTURE)])
        self.assertEqual(DEFAULT.line_height(DEFAULT.type.marker), of_kind(built, "marker")[0].rect.height)

    def test_a_reading_is_the_note_a_page_writes_and_stands_to_the_foot_of_the_rows(self) -> None:
        built = compose([row(PICTURE, weight=1), row(text("Read it so", role="reading"), snug=True)])
        note = named(built, "Read it so")
        self.assertEqual("note", note.kind)
        self.assertEqual(built.body.bottom, note.rect.bottom)

    def test_in_a_deck_that_sets_the_body_in_the_middle_a_reading_is_as_tall_as_its_words(self) -> None:
        middle = theme_from({"box_height": "middle"})
        built = compose([row(PICTURE, weight=1), row(text("Read it so", role="reading"), snug=True)], middle)
        self.assertEqual(middle.text_height("Read it so", built.body.width), named(built, "Read it so").rect.height)

    def test_a_reading_is_set_as_the_note_of_a_page_is(self) -> None:
        words = "Read it so, and so, and so on again " * 6
        middle = theme_from({"box_height": "middle"})
        reading = compose([row(PICTURE, weight=1), row(text(words, role="reading"), snug=True)], middle)
        page_note = build({"type": "figure", "title": "A page", "figure": "wide.png", "note": words}, middle)
        self.assertEqual(named(page_note, words).rect.height, named(reading, words).rect.height)
        self.assertEqual(named(page_note, words).size, named(reading, words).size)

    def test_a_note_is_not_a_reading(self) -> None:
        built = compose([row(PICTURE, weight=1), row(text("Small", role="note"))])
        self.assertEqual(DEFAULT.type.caption, named(built, "Small").size)

    def test_a_stage_is_a_centred_heading_in_the_whole_cell_and_as_tall_as_its_longest_name(self) -> None:
        built = compose([row(text("Short", role="stage"), text("A long name that wraps in a narrow cell " * 2, role="stage")),
                         row(PICTURE, weight=1)])
        short, long = of_kind(built, "stage")
        self.assertEqual((DEFAULT.type.stage, True, "center"), (short.size, short.bold, short.align))
        self.assertEqual(short.rect.height, long.rect.height)
        self.assertEqual(DEFAULT.wrapped_height(long.text, long.rect.width, DEFAULT.type.stage, bold=True), long.rect.height)

    def test_a_remark_is_the_note_of_the_body_size_in_the_whole_cell_of_its_row(self) -> None:
        built = compose([row(PICTURE, weight=1), row(text("One", role="remark"), text("Two " * 30, role="remark"))])
        one, two = of_kind(built, "note")
        self.assertEqual((DEFAULT.type.body, DEFAULT.palette.muted), (one.size, one.colour))
        self.assertEqual(one.rect.height, two.rect.height)
        room = two.rect.width - 2 * DEFAULT.spacing.text_inset
        self.assertEqual(DEFAULT.wrapped_height(two.text, room, DEFAULT.type.body), two.rect.height)

    def test_a_stage_and_a_remark_are_as_tall_as_they_fold_in_the_frame_they_are_drawn_in(self) -> None:
        """測った高さと、置いた枠の幅から折った高さが、どの長さ・どの幅でも同じ (= 太字の測り違いも余白の数え違いも出る)。"""
        for role, bold, inset in (("stage", True, 0), ("remark", False, DEFAULT.spacing.text_inset)):
            size = DEFAULT.type.stage if role == "stage" else DEFAULT.type.body
            for share, length in itertools.product((1, 2, 3, 5), range(1, 90, 2)):
                with self.subTest(role=role, share=share, length=length):
                    words = "word " * length
                    built = compose([row(text(words, role=role, weight=share), text("x", role=role)),
                                     row(PICTURE, weight=1)])
                    shape = of_kind(built, "stage" if role == "stage" else "note")[0]
                    self.assertEqual(DEFAULT.wrapped_height(words, shape.rect.width - 2 * inset, size, bold=bold),
                                     shape.rect.height)

    def test_a_name_is_one_line_per_line_it_is_written_in_and_does_not_fold(self) -> None:
        built = compose([row(text("A name\non two lines", role="name", weight=0.1)), row(PICTURE, weight=1)])
        (name,) = of_kind(built, "label")
        self.assertEqual(2 * DEFAULT.line_height(DEFAULT.type.stage), name.rect.height)
        self.assertTrue(name.bold)

    def test_they_are_set_one_way_so_no_tone_or_align_is_written(self) -> None:
        for role in ("marker", "reading", "stage", "remark", "name"):
            for key, value in (("tone", "accent"), ("align", "center")):
                with self.subTest(role=role, key=key):
                    self.refused([row(text("x", role=role, **{key: value})), row(PICTURE)],
                                 f"`{key}` belongs to a text of words, and this cell holds a {role} text")


class TheWidthOfWords(Refusing):
    """A cell with `weight = "content"` takes the width of its longest line; the others share what is left."""

    def test_a_cell_takes_the_width_of_its_words_and_the_rest_is_shared_by_weight(self) -> None:
        built = compose([row(text("Name", role="label", weight="content"), card("A", "a"), card("B", "b")),
                         row(PICTURE)])
        label = named(built, "Name").rect
        self.assertEqual(DEFAULT.width("Name", DEFAULT.type.stage, bold=True), label.width)
        first, second = box_of(built, "A").rect, box_of(built, "B").rect
        self.assertEqual(SPACING.gap_x, first.left - label.right)
        self.assertLessEqual(abs(first.width - second.width), 1)

    def test_the_longest_of_several_lines_is_the_width(self) -> None:
        built = compose([row(text("Short\nA longer line here", role="label", weight="content"), card("A", "a")),
                         row(PICTURE)])
        shown = named(built, "Short\nA longer line here").rect
        self.assertEqual(DEFAULT.width("A longer line here", DEFAULT.type.stage, bold=True), shown.width)
        self.assertEqual(2 * DEFAULT.line_height(DEFAULT.type.stage), shown.height)

    def test_the_words_go_in_without_breaking_in_the_width_they_take(self) -> None:
        for words in ("Review", "Customer interviews", "Ship it, and then watch what happens"):
            with self.subTest(words):
                built = compose([row(text(words, role="label", weight="content"), card("A", "a")), row(PICTURE)])
                self.assertEqual(DEFAULT.line_height(DEFAULT.type.stage), named(built, words).rect.height)

    def test_the_words_are_set_on_one_line_that_does_not_wrap(self) -> None:
        built = compose([row(text("Draft", role="label", weight="content"), card("A", "a")), row(PICTURE)])
        self.assertEqual("label", named(built, "Draft").kind)

    def test_a_tone_or_a_reading_has_no_place_on_words_set_on_one_line(self) -> None:
        self.refused([row(text("x", weight="content", tone="accent"), card("A", "a")), row(PICTURE)], "leave `tone` out")
        self.refused([row(text("x", role="reading", weight="content"), card("A", "a")), row(PICTURE)],
                     "a reading takes the width of the row")

    def test_the_gap_a_row_says_sets_the_words_from_what_stands_beside(self) -> None:
        built = compose([row(text("Name", role="label", weight="content"), card("A", "a"), gap="m"), row(PICTURE)])
        self.assertEqual(SPACING.gap_m, box_of(built, "A").rect.left - named(built, "Name").rect.right)

    def test_two_cells_of_words_each_take_their_own(self) -> None:
        built = compose([row(text("One", weight="content"), text("A much longer second", weight="content"),
                              card("A", "a")), row(PICTURE)])
        one, two = named(built, "One").rect, named(built, "A much longer second").rect
        self.assertEqual(one.right + SPACING.gap_x, two.left)
        self.assertGreater(two.width, one.width)

    def test_a_part_that_holds_no_words_has_no_width_to_take(self) -> None:
        self.refused([row({**card("A", "a"), "weight": "content"}, card("B", "b")), row(PICTURE)],
                     "takes the width of the words a text holds, and this cell holds a card")

    def test_words_that_leave_the_others_no_room_are_refused(self) -> None:
        self.refused([row(text("x " * 400, weight="content"), card("A", "a")), row(PICTURE)],
                     "leave the others")

    def test_any_other_word_is_not_a_weight(self) -> None:
        self.refused([row(text("x", weight="auto"), card("A", "a")), row(PICTURE)], "`weight` is a number above 0")


class AGridAsTallAsItsCells(Refusing):
    """`grid.rows = "content"`: each row is as tall as the tallest cell that stands in it alone."""

    LONG = "a long line of words that wraps over several lines inside a narrow card, one after another, and so on"

    def grid(self, cells, rows="content", **extra):
        return build({"type": "compose", "title": "A page", "grid": {"columns": [1, 1, 1], "rows": rows},
                      "cells": cells, **extra})

    def test_each_row_is_as_tall_as_its_tallest_cell(self) -> None:
        built = self.grid([{"at": [1, 1], **card("Tall", self.LONG)}, {"at": [1, 2], **card("Short", "a")},
                           {"at": [2, 1], **card("Low", "b")}, {"at": [2, 2], **PICTURE}])
        tall, short, low = (box_of(built, heading).rect for heading in ("Tall", "Short", "Low"))
        self.assertEqual(tall.height, short.height)
        self.assertLess(low.height, tall.height)
        inset = round(SPACING.gap_m / 2)
        self.assertEqual(tall.bottom + inset + SPACING.gap_y + inset, low.top)

    def test_a_row_is_not_stretched_to_the_body(self) -> None:
        shares = self.grid([{"at": [1, 1], **card("A", "a")}, {"at": [2, 1], **card("B", "b")}, {"at": [2, 2], **PICTURE}],
                           rows=[1, 1])
        content = self.grid([{"at": [1, 1], **card("A", "a")}, {"at": [2, 1], **card("B", "b")}, {"at": [2, 2], **PICTURE}])
        self.assertLess(box_of(content, "A").rect.height, box_of(shares, "A").rect.height)

    def test_a_cell_across_rows_decides_no_row_height_and_takes_the_rows_it_covers(self) -> None:
        built = self.grid([{"at": [1, 1], **card("Top", "a")}, {"at": [2, 1], **card("Bottom", self.LONG)},
                           {"at": [1, 2], "span": [2, 1], **card("Across", "x")}, {"at": [1, 3], **PICTURE}])
        top, bottom, across = (box_of(built, heading).rect for heading in ("Top", "Bottom", "Across"))
        self.assertEqual(top.top, across.top)
        self.assertEqual(bottom.bottom, across.bottom)

    def test_a_tall_cell_across_rows_does_not_make_the_first_row_taller(self) -> None:
        cells = [{"at": [1, 1], **card("Top", "a")}, {"at": [2, 1], **card("Bottom", "b")}, {"at": [1, 3], **PICTURE}]
        alone = self.grid(cells)
        across = self.grid([*cells, {"at": [1, 2], "span": [2, 1], **card("Across", "a few words " * 8)}])
        self.assertEqual(box_of(alone, "Top").rect.height, box_of(across, "Top").rect.height)

    def test_a_row_only_a_cell_across_covers_has_no_height_of_its_own(self) -> None:
        self.refused_grid([{"at": [1, 1], "span": [2, 1], **card("Across", "x")}, {"at": [1, 2], **PICTURE}],
                          "row 2 of the grid holds no cell that stands in it alone")

    def refused_grid(self, cells, expected) -> None:
        with self.assertRaises((PageTypeError, PageFullError)) as stopped:
            self.grid(cells).build()
        self.assertIn(expected, str(stopped.exception))

    def test_cells_that_are_taller_than_the_body_are_refused_in_words(self) -> None:
        cells = [{"at": [row_number, 1], **card(f"Card {row_number}", self.LONG * 3)} for row_number in range(1, 7)]
        self.refused_grid(cells + [{"at": [1, 2], **PICTURE}], "the rows of the grid need")

    def test_a_part_whose_height_its_width_cannot_tell_is_refused(self) -> None:
        self.refused_grid([{"at": [1, 1], "chart": {"kind": "column", "categories": ["a"], "series": [
            {"name": "s", "values": [1]}]}}, {"at": [1, 2], **PICTURE}], "cannot be told from its width")

    def test_a_column_of_content_holding_no_text_is_refused(self) -> None:
        cells = [{"at": [1, 1], **card("A", "a")}, {"at": [1, 2], **PICTURE}]
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "compose", "title": "A page", "grid": {"columns": ["content", 1], "rows": "content"},
                   "cells": cells})
        self.assertIn("takes the width of the words a text holds", str(stopped.exception))

    def test_a_column_of_content_with_no_cell_standing_in_it_alone_and_a_grid_of_nothing_else_are_refused(self) -> None:
        for columns, cells, words in (
                (["content", 1], [{"at": [1, 1], "span": [1, 2], **text("x")}], "no cell stands in it alone"),
                (["content", "content"], [{"at": [1, 1], **text("a")}, {"at": [1, 2], **text("b")}], "all \"content\"")):
            with self.subTest(columns=columns), self.assertRaises(PageTypeError) as stopped:
                build({"type": "compose", "title": "A page", "no_figure": "x",
                       "grid": {"columns": columns, "rows": "content"}, "cells": cells})
            self.assertIn(words, str(stopped.exception))

    def test_rows_as_shares_are_written_as_before_and_other_words_are_refused(self) -> None:
        self.grid([{"at": [1, 1], **card("A", "a")}, {"at": [1, 2], **PICTURE}], rows=[1]).build()
        with self.assertRaises(PageTypeError) as stopped:
            self.grid([{"at": [1, 1], **card("A", "a")}], rows="full").build()
        self.assertIn("or \"content\"", str(stopped.exception))


class TheGapsOfAGrid(Refusing):
    """`grid.gap`: one name sets the gap across and down, a pair sets them apart; without it, the deck's `gap_x` and `gap_y`."""

    CELLS = [{"at": [1, 1], **card("A", "a")}, {"at": [1, 2], **card("B", "b")},
             {"at": [2, 1], **card("C", "c")}, {"at": [2, 2], **card("D", "d")}]

    def grid(self, gap=None, theme=DEFAULT, rows="content"):
        grid = {"columns": [1, 1], "rows": rows, **({"gap": gap} if gap is not None else {})}
        return build({"type": "compose", "title": "A page", "no_figure": "cards", "grid": grid, "cells": self.CELLS}, theme)

    def between(self, built):
        a, b, c = (box_of(built, heading).rect for heading in "ABC")
        return b.left - a.right, c.top - a.bottom

    def test_a_pair_names_the_gap_across_and_the_gap_down(self) -> None:
        across, down = self.between(self.grid(["l", "s"]))
        s = DEFAULT.spacing
        inset = round(s.gap_m / 2)
        self.assertEqual((s.gap_l + 2 * inset, s.gap_s + 2 * inset), (across, down))

    def test_one_name_sets_both_and_none_leaves_the_decks_own(self) -> None:
        s = DEFAULT.spacing
        inset = round(s.gap_m / 2)
        self.assertEqual((s.gap_m + 2 * inset,) * 2, self.between(self.grid("m")))
        self.assertEqual((s.gap_x + 2 * inset, s.gap_y + 2 * inset), self.between(self.grid()))

    def test_the_rows_as_shares_use_the_gap_too(self) -> None:
        s = DEFAULT.spacing
        inset = round(s.gap_m / 2)
        self.assertEqual((s.gap_l + 2 * inset, s.gap_l + 2 * inset), self.between(self.grid("l", rows=[1, 1])))

    def test_a_name_that_is_no_gap_is_refused(self) -> None:
        for gap in ("xl", 1, ["m"], ["m", "s", "l"], ["m", 2]):
            with self.subTest(gap=gap), self.assertRaises(PageTypeError):
                self.grid(gap)


class RowsThatDoNotAllFit(Refusing):
    """When what the picture rows fit is more than is left, they come down by the same share; words never do."""

    def test_two_pictures_that_do_not_fit_come_down_by_one_share(self) -> None:
        built = compose([row(PICTURE), row({"figure": "dot.png"})])
        wide, square = (element.rect for element in of_kind(built, "figure"))
        # the two pictures have the same width: each was brought down by the same share of the height it fits
        self.assertLessEqual(abs(wide.width - square.width), 2)

    def test_a_row_with_a_weight_keeps_the_share_it_wrote(self) -> None:
        built = compose([row(PICTURE, weight=1), row({"figure": "dot.png"}, weight=1)])
        wide, square = (element.rect for element in of_kind(built, "figure"))
        self.assertLessEqual(abs(wide.height - square.height), 2)
        self.assertGreater(abs(wide.width - square.width), 2)

    def test_pictures_that_fit_are_not_touched(self) -> None:
        fits = compose([row({"figure": "wide.png", "inset": 8}), row({"figure": "wide.png", "inset": 8})])
        again = compose([row({"figure": "wide.png", "inset": 8}, weight=1), row({"figure": "wide.png", "inset": 8}, weight=1)])
        self.assertEqual(fits.build(), again.build())

    def test_words_that_do_not_fit_stop_the_page_as_before(self) -> None:
        many = [row(card(f"Card {number}", "word " * 80)) for number in range(1, 9)]
        self.refused([*many, row(PICTURE)], "before any picture or diagram gets room")

    def test_what_is_missing_is_taken_off_each_by_what_it_can_give(self) -> None:
        self.assertEqual([7, 14], bring_down([10, 20], [4, 8], 9))
        self.assertEqual([4, 8], bring_down([10, 20], [4, 8], 18))
        self.assertIsNone(bring_down([10, 20], [9, 19], 3))


class ACardAsTallAsWhatItHolds(Refusing):
    """A card with `fit = true` stands as tall as its rows by what they fit, and its pictures come down when the rows do not fit."""

    @staticmethod
    def with_picture(heading, **more):
        return {**card(heading, "words", **more), "card": {"heading": heading, "body": "words", "rows": [row(PICTURE)]}}

    def stack_of(self, count):
        cards = [{"card": {"heading": f"Node {n}", "body": "words", "rows": [row(PICTURE)]}, "fit": True}
                 for n in range(1, count + 1)]
        return compose([row({"rows": [row(each) for each in cards], "weight": 1}, {"rows": [row(each) for each in cards]})])

    def test_it_is_as_tall_as_its_words_and_the_picture_by_its_width(self) -> None:
        built = compose([row({"card": {"heading": "Node", "body": "words", "rows": [row(PICTURE)]}, "fit": True}, text("x"))])
        (frame,) = [e for e in built.build() if e.kind == "box"]
        (picture,) = of_kind(built, "figure")
        self.assertLess(picture.rect.bottom, frame.rect.bottom)
        self.assertGreater(picture.rect.height, DEFAULT.spacing.icon)

    def test_stacks_that_do_not_fit_come_down_with_their_pictures_and_do_not_stop_the_page(self) -> None:
        few, many = self.stack_of(1), self.stack_of(3)
        pictures = lambda page: [e.rect.height for e in of_kind(page, "figure")]
        self.assertLess(max(pictures(many)), max(pictures(few)))
        self.assertLessEqual(max(e.rect.bottom for e in many.build()), many.body.bottom)

    def test_stacks_that_do_not_fit_even_brought_down_stop_the_page(self) -> None:
        with self.assertRaises(PageFullError) as stopped:
            self.stack_of(8).build()
        self.assertIn("before any picture or diagram gets room", str(stopped.exception))

    def test_it_is_written_true_or_false_and_only_on_a_card(self) -> None:
        self.refused([row({**card("A", "a"), "fit": "yes"}), row(PICTURE)], "`fit` is true or false")
        self.refused([row({"text": "x", "fit": True}), row(PICTURE)], "`fit` belongs to a card, and this cell holds text")

    def test_the_cells_inside_it_name_no_arrow_and_hold_no_legend(self) -> None:
        inside = {"card": {"heading": "A", "rows": [row({**PICTURE, "id": "p"})]}, "fit": True}
        self.refused([row(inside), row(PICTURE)], "an arrow can reach")
        legend = {"card": {"heading": "A", "rows": [row({"legend": True})]}, "fit": True}
        self.refused([row(legend), row(PICTURE)], "a legend cell inside")


class ATypeWrittenAsRows(unittest.TestCase):
    """`expansion` registers a type as a short way to write a compose page; the type keeps its own rule of figures."""

    NAMES = ("pair_of_words", "pair_with_a_picture")

    def tearDown(self) -> None:
        for name in self.NAMES:
            registry.TYPES.pop(name, None)

    def register(self, name: str, figure: bool) -> None:
        @expansion(name, needs=["first", "second"], figure=figure)
        def _(spec):
            return {"rows": [{"cells": [{"text": spec.get("first")}, {"text": spec.get("second")}]}]}

    def test_a_type_that_may_carry_no_figure_builds_a_page_of_words(self) -> None:
        self.register("pair_of_words", figure=False)
        built = build({"type": "pair_of_words", "title": "A page", "first": "One", "second": "Two"})
        built.build()
        self.assertLess(named(built, "One").rect.left, named(built, "Two").rect.left)

    def test_a_type_that_needs_a_figure_is_refused_without_one_as_compose_is(self) -> None:
        self.register("pair_with_a_picture", figure=True)
        with self.assertRaises(ValueError) as stopped:
            build({"type": "pair_with_a_picture", "title": "A page", "first": "One", "second": "Two"}).build()
        self.assertIn("no figure", str(stopped.exception))

    def test_the_keys_it_reads_are_the_keys_it_registered(self) -> None:
        self.register("pair_of_words", figure=False)
        with self.assertRaises(PageTypeError) as stopped:
            build({"type": "pair_of_words", "title": "A page", "first": "One"})
        self.assertIn("missing second", str(stopped.exception))

    def test_the_extras_of_a_page_are_placed_by_the_page_not_by_the_rows(self) -> None:
        self.register("pair_of_words", figure=False)
        built = build({"type": "pair_of_words", "title": "A page", "first": "One", "second": "Two",
                       "note": "How to read"})
        self.assertGreater(named(built, "How to read").rect.top, named(built, "One").rect.bottom)

    def test_compose_itself_asks_for_a_figure(self) -> None:
        self.assertTrue(registry.TYPES["compose"][3])
        self.assertEqual(["agenda"], sorted(name for name, entry in registry.TYPES.items() if not entry[3]))


if __name__ == "__main__":
    unittest.main()

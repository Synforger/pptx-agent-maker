"""The two parts an agenda is made of (= `outline`, `numbered`): the same page as `look = "cards"`, and what each refuses.

見張るのは、目次の型 (`look = "cards"`) が描く頁と、同じ頁を `compose` の段と部品 (= 左に `outline`、右に見出しと
`numbered` の段) で組んだ頁が、置いた要素の矩形・種類・色・字の大きさ・太さまで全部同じになること。違うのは見出し 1 つで、
型は専用の種類 `agenda_heading`、部品の頁は文章の `text` で置く (= 矩形と字は同じ)。

間は、型が列の間に `gap_l`、カードの間に `gap_s`、見出しの下に `gap_m` を使い、`compose` は段もマスも `gap_x`・`gap_y` を使う。
段が間を名前で選べるまでは、頁の間を全部同じにした資料で比べる (= 部品の描き方だけが違いに出る)。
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

from pptx_agent_maker.layout.parts.elements import Ellipse, Fill, Text  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT, theme_from  # noqa: E402
from pptx_agent_maker.layout.parts.page import PageFullError  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import PageTypeError  # noqa: E402
from pptx_agent_maker.layout.types.bodies.skeleton import CARDS_COLUMNS, CARDS_HEADING, SUMMARY  # noqa: E402

NO_FIGURE = "a page of words alone"
#: 間を全部同じにした資料 (= 型の `gap_l`・`gap_s` と、`compose` の `gap_x`・`gap_y` が同じ距離になる)
EVEN = replace(DEFAULT, spacing=replace(DEFAULT.spacing, **{
    name: DEFAULT.spacing.gap_m for name in ("gap_s", "gap_l", "gap_x", "gap_y")}))
#: 案件が地に名前を付けた資料 (= 今の章の色の役に、名前の付いた地も書ける)
TONED = replace(theme_from({"grounds": {"Inside": "EAF0F8", "Deep": "1F3A5F"}}), spacing=EVEN.spacing)

BUCKETS = [["しょう 1 ― ようし", ["こうもく"]], ["しょう 2 ― ようし", ["こうもく", ["つぎ", ["した 1", "した 2"]]]],
           ["しょう 3", []], ["ふろく ― ようし", ["ひとつ"]]]


def agenda(theme=EVEN, **more):
    """The agenda of the type, `look = "cards"`."""
    return build({"type": "agenda", "title": "だい", "look": "cards", "buckets": BUCKETS, **more}, theme)


def as_parts(theme=EVEN, *, highlight=0, highlight_item=None, highlight_tone=None, list_marks=None, list_only=(),
             **_more):
    """The same page, written with a row of two cells: an `outline` on the left, a heading and `numbered` cards on the right."""
    here = {highlight} if isinstance(highlight, int) and highlight else set(highlight or ())
    numbered = list_marks == "numbers"
    lines, cards = [], []
    for number, (title, items) in enumerate(BUCKETS, start=1):
        name, _, summary = title.partition(SUMMARY)
        marked = number in here
        lines.append({"text": name, "bullet": str(number) if numbered else "•", "size": "stage",
                      "tone": "accent" if marked else "ink", "bold": marked, "above": "s"})
        for index, item in enumerate(items, start=1):
            entry, under = (item, []) if isinstance(item, str) else item
            picked = marked and index == highlight_item
            lines.append({"text": entry, "bullet": f"({index})" if numbered else "–", "indent": 1,
                          "tone": "accent" if picked else "ink", "bullet_tone": "accent" if picked else "muted",
                          "bold": picked})
            if not here or marked:
                lines.extend({"text": each, "bullet": "" if numbered else "–", "indent": 2, "bullet_tone": "muted"}
                             for each in under)
        if number not in list_only:
            card = {"number": number, "name": name, **({"summary": summary} if summary else {})}
            if marked:
                card = {**card, "marked": True, **({"tone": highlight_tone} if highlight_tone else {})}
            cards.append({"cells": [{"numbered": card}], "weight": 1})
    right = [{"cells": [{"text": CARDS_HEADING, "role": "label"}]}, *cards]
    left, wide = CARDS_COLUMNS
    row = {"cells": [{"outline": lines, "weight": left}, {"rows": right, "weight": wide}]}
    return build({"type": "compose", "title": "だい", "no_figure": NO_FIGURE, "rows": [row]}, theme)


def beside(typed, parts):
    """The elements of the page the type draws and of the one the parts draw, the heading aside: (the type's, the parts')."""
    first, second = typed.build(), parts.build()
    return ([e for e in first if e.kind != "agenda_heading"], [e for e in second if e.kind != "text" or e.size != DEFAULT.type.stage],
            [e for e in first if e.kind == "agenda_heading"], [e for e in second if e.kind == "text" and e.size == DEFAULT.type.stage])


def same_page(case, theme=EVEN, **written):
    typed, parts = agenda(theme, **written), as_parts(theme, **written)
    kept_typed, kept_parts, head_typed, head_parts = beside(typed, parts)
    case.assertGreater(len(kept_typed), 10, "the page holds the agenda")
    case.assertEqual(kept_typed, kept_parts)
    case.assertEqual([(h.rect, h.text, h.size, h.colour, h.bold) for h in head_typed],
                     [(h.rect, h.text, h.size, h.colour, h.bold) for h in head_parts])


class TheSamePageAsTheType(unittest.TestCase):
    """Every element the agenda places is placed by the parts, where it was, in the size and colour it had."""

    def test_a_page_marking_no_chapter(self):
        same_page(self)

    def test_a_page_marking_the_chapter_in_hand(self):
        same_page(self, highlight=2)

    def test_a_page_marking_chapters_that_are_read_in_a_row(self):
        same_page(self, highlight=[1, 2])

    def test_a_page_marking_an_item_of_the_chapter(self):
        same_page(self, highlight=2, highlight_item=2)

    def test_a_page_whose_list_is_numbered(self):
        same_page(self, highlight=2, list_marks="numbers")
        same_page(self, list_marks="numbers")

    def test_a_page_with_a_chapter_kept_to_the_list(self):
        same_page(self, highlight=1, list_only=[4])

    def test_a_page_whose_chapter_takes_a_tone_of_the_palette(self):
        same_page(self, highlight=1, highlight_tone="good")
        same_page(self, highlight=3, highlight_tone="band")

    def test_a_page_whose_chapter_takes_a_ground_the_project_named(self):
        same_page(self, TONED, highlight=2, highlight_tone="Deep")
        same_page(self, TONED, highlight=2, highlight_tone="Inside")

    def test_the_gaps_that_stay_apart_are_the_only_difference_in_the_default_deck(self):
        """間を揃えない資料では、型の `gap_l`・`gap_s` が `compose` の間と違う (= 揃えられるまでの印)。"""
        typed, parts = agenda(DEFAULT), as_parts(DEFAULT)
        self.assertNotEqual([e.rect for e in typed.build() if e.kind == "agenda_card"],
                            [e.rect for e in parts.build() if e.kind == "agenda_card"])


class AnOutline(unittest.TestCase):
    """Lines with their own mark, indent, size, colour and weight."""

    def page(self, *lines, theme=DEFAULT, share=1):
        row = {"cells": [{"outline": list(lines), "weight": share}, {"text": "beside it"}]}
        return build({"type": "compose", "title": "A list", "no_figure": NO_FIGURE, "rows": [row]}, theme)

    def of(self, page, kind):
        return [e for e in page.build() if e.kind == kind]

    def test_a_line_of_words_alone_is_a_string(self):
        page = self.page("first", {"text": "second"})
        self.assertEqual(["first", "second"], [e.text for e in self.of(page, "agenda_item")])
        self.assertEqual([], self.of(page, "agenda_mark"))

    def test_lines_stand_one_under_another_with_the_gap_they_name(self):
        page = self.page({"text": "a"}, {"text": "b", "above": "row"}, {"text": "c", "above": "l"})
        a, b, c = self.of(page, "agenda_item")
        s = DEFAULT.spacing
        self.assertEqual(s.row_gap, b.rect.top - a.rect.bottom)
        self.assertEqual(s.gap_l, c.rect.top - b.rect.bottom)

    def test_the_first_line_leaves_no_gap_above_it(self):
        flat, spaced = self.page({"text": "a"}), self.page({"text": "a", "above": "l"})
        self.assertEqual(self.of(flat, "agenda_item")[0].rect, self.of(spaced, "agenda_item")[0].rect)

    def test_an_indent_is_a_step_of_two_gaps_for_each_level(self):
        page = self.page({"text": "a"}, {"text": "b", "indent": 1}, {"text": "c", "indent": 2})
        a, b, c = self.of(page, "agenda_item")
        step = DEFAULT.spacing.gap_l + DEFAULT.spacing.gap_m
        self.assertEqual((step, 2 * step), (b.rect.left - a.rect.left, c.rect.left - a.rect.left))

    def test_the_words_of_a_level_start_after_the_widest_mark_of_the_level(self):
        page = self.page({"text": "a", "bullet": "(1)"}, {"text": "b", "bullet": "(10)"}, {"text": "c", "bullet": "x"})
        marks = self.of(page, "agenda_mark")
        widest = DEFAULT.width("(10) ", DEFAULT.type.body)
        self.assertEqual({marks[0].rect.left + widest}, {e.rect.left for e in self.of(page, "agenda_item")})

    def test_a_level_without_marks_takes_no_room_for_one_beside_levels_that_have_them(self):
        page = self.page({"text": "a", "bullet": "(10)"}, {"text": "b", "indent": 1})
        a, b = self.of(page, "agenda_item")
        self.assertEqual(DEFAULT.width("(10) ", DEFAULT.type.body), a.rect.left - self.of(page, "agenda_mark")[0].rect.left)
        self.assertEqual(DEFAULT.spacing.gap_l + DEFAULT.spacing.gap_m, b.rect.left - self.of(page, "agenda_mark")[0].rect.left)

    def test_a_mark_has_the_colour_of_its_words_unless_it_is_told_another(self):
        palette = DEFAULT.palette
        page = self.page({"text": "a", "bullet": "•", "tone": "accent"},
                         {"text": "b", "bullet": "•", "tone": "accent", "bullet_tone": "muted"})
        self.assertEqual([palette.accent, palette.muted], [e.colour for e in self.of(page, "agenda_mark")])
        self.assertEqual([palette.accent, palette.accent], [e.colour for e in self.of(page, "agenda_item")])

    def test_size_and_weight_are_the_lines_own(self):
        page = self.page({"text": "a", "size": "stage", "bold": True}, {"text": "b"}, {"text": "c", "size": "caption"})
        self.assertEqual([DEFAULT.type.stage, DEFAULT.type.body, DEFAULT.type.caption],
                         [e.size for e in self.of(page, "agenda_item")])
        self.assertEqual([True, False, False], [e.bold for e in self.of(page, "agenda_item")])

    def test_a_long_line_folds_at_the_width_left_after_its_indent_and_mark(self):
        words = "words that run on and on until they have to fold " * 4
        plain, indented = (self.page({"text": words, **more}) for more in ({}, {"indent": 2, "bullet": "•"}))
        self.assertLess(self.of(plain, "agenda_item")[0].rect.height, self.of(indented, "agenda_item")[0].rect.height)

    def test_a_line_is_as_tall_as_it_folds_in_the_room_its_words_are_set_in(self):
        """測った高さと、置いた字の枠の幅から折った高さが、どの長さの行でも同じ (= 余白の数え違いも太字の測り違いも出る)。"""
        for bold, share, length in itertools.product((False, True), (1, 2, 3), range(1, 30)):
            words = "words " * length
            with self.subTest(bold=bold, share=share, length=length):
                page = self.page({"text": words, "bold": bold, "bullet": "\u2022", "indent": 1}, share=share)
                (item,) = self.of(page, "agenda_item")
                room = item.rect.width - 2 * DEFAULT.spacing.text_inset
                self.assertEqual(DEFAULT.wrapped_height(words, room, DEFAULT.type.body, bold=bold), item.rect.height)

    def test_lines_that_do_not_fit_stop_the_page(self):
        with self.assertRaises(PageFullError):
            self.page(*({"text": f"line {n}"} for n in range(80))).build()

    def test_what_it_refuses(self):
        for line, words in [({"bullet": "x"}, "has no `text`"), ({"text": "a", "indent": -1}, "`indent`"),
                            ({"text": "a", "indent": True}, "`indent`"), ({"text": "a", "size": "huge"}, "`size` is one of"),
                            ({"text": "a", "above": "xl"}, "`above` is one of"), ({"text": "a", "bold": "yes"}, "`bold`"),
                            ({"text": "a", "tone": "mauve"}, "tone 'mauve'"),
                            ({"text": "a", "bullet_tone": "mauve"}, "tone 'mauve'"), ({"text": "a", "colour": "red"}, "colour")]:
            with self.subTest(line=line), self.assertRaises(PageTypeError) as raised:
                self.page(line).build()
            self.assertIn(words, str(raised.exception))

    def test_an_outline_that_is_not_a_list_of_lines(self):
        for written in ([], "a line", {"text": "a"}):
            with self.subTest(written=written), self.assertRaises(PageTypeError):
                build({"type": "compose", "title": "A list", "no_figure": NO_FIGURE,
                       "rows": [{"cells": [{"outline": written}]}]}).build()


class ANumberedCard(unittest.TestCase):
    """One card with its disc, name and line: grey, or marked in a colour."""

    def page(self, *cards, theme=DEFAULT):
        rows = [{"cells": [{"numbered": card}], "weight": 1} for card in cards]
        return build({"type": "compose", "title": "Chapters", "no_figure": NO_FIGURE, "rows": rows}, theme)

    def of(self, page, kind):
        return [e for e in page.build() if e.kind == kind]

    def test_a_card_that_is_not_marked_is_grey(self):
        palette = DEFAULT.palette
        page = self.page({"number": 1, "name": "One", "summary": "what it says"})
        self.assertEqual([palette.wash], [e.colour for e in self.of(page, "agenda_card")])
        self.assertEqual([palette.rule], [e.colour for e in self.of(page, "agenda_disc")])
        self.assertEqual([palette.ink], [e.colour for e in self.of(page, "agenda_number")])
        self.assertEqual([palette.muted, palette.muted],
                         [e.colour for e in self.of(page, "agenda_chapter") + self.of(page, "agenda_summary")])

    def test_a_marked_card_is_in_the_accent_unless_it_names_a_tone(self):
        palette = DEFAULT.palette
        page = self.page({"number": 1, "name": "One", "marked": True})
        self.assertEqual([palette.thinned(palette.FAINT)], [e.colour for e in self.of(page, "agenda_card")])
        self.assertEqual([palette.accent], [e.colour for e in self.of(page, "agenda_disc")])
        self.assertEqual([palette.paper], [e.colour for e in self.of(page, "agenda_number")])
        self.assertEqual([palette.accent], [e.colour for e in self.of(page, "agenda_chapter")])

    def test_a_marked_card_in_a_pale_tone_takes_the_tone_as_its_ground(self):
        palette = DEFAULT.palette
        page = self.page({"number": 1, "name": "One", "marked": True, "tone": "band"})
        self.assertEqual([palette.band], [e.colour for e in self.of(page, "agenda_card")])
        self.assertEqual([palette.edge(palette.band)], [e.colour for e in self.of(page, "agenda_disc")])
        self.assertEqual([palette.ink], [e.colour for e in self.of(page, "agenda_chapter")])

    def test_no_line_under_the_name_leaves_the_name_in_the_middle(self):
        page = self.page({"number": 1, "name": "One"})
        (card,), (disc,), (name,) = (self.of(page, kind) for kind in ("agenda_card", "agenda_disc", "agenda_chapter"))
        self.assertEqual([], self.of(page, "agenda_summary"))
        self.assertEqual(card.rect.top + (card.rect.height - name.rect.height) // 2, name.rect.top)

    def test_cards_with_a_weight_share_the_height_of_their_cell(self):
        page = self.page({"number": 1, "name": "One"}, {"number": 2, "name": "Two"}, {"number": 3, "name": "Three"})
        heights = [e.rect.height for e in self.of(page, "agenda_card")]
        self.assertLessEqual(max(heights) - min(heights), 1)
        self.assertEqual(page.body.bottom, self.of(page, "agenda_card")[-1].rect.bottom)

    def test_a_card_that_is_not_in_a_row_that_shares_stands_as_tall_as_it_needs(self):
        row = {"cells": [{"numbered": {"number": 1, "name": "One", "summary": "line"}}]}
        page = build({"type": "compose", "title": "Chapters", "no_figure": NO_FIGURE, "rows": [row]})
        (card,), (disc,) = self.of(page, "agenda_card"), self.of(page, "agenda_disc")
        self.assertEqual(disc.rect.height + 2 * DEFAULT.spacing.pad, card.rect.height)

    def test_a_card_whose_row_is_too_low_stops_the_page(self):
        rows = [{"cells": [{"numbered": {"number": n, "name": f"No. {n}"}}], "weight": 1} for n in range(20)]
        with self.assertRaises(PageFullError):
            build({"type": "compose", "title": "Chapters", "no_figure": NO_FIGURE, "rows": rows}).build()

    def test_what_it_refuses(self):
        for card, words in [({"name": "One"}, "`number`"), ({"number": True, "name": "One"}, "`number`"),
                            ({"number": 1}, "has no `name`"), ({"number": 1, "name": "One", "marked": "yes"}, "`marked`"),
                            ({"number": 1, "name": "One", "tone": "accent"}, "this card is not marked"),
                            ({"number": 1, "name": "One", "marked": True, "tone": "mauve"}, "tone 'mauve'"),
                            ({"number": 1, "name": "One", "heading": "x"}, "heading")]:
            with self.subTest(card=card), self.assertRaises(PageTypeError) as raised:
                self.page(card).build()
            self.assertIn(words, str(raised.exception))

    def test_the_shapes_it_places(self):
        page = self.page({"number": 1, "name": "One", "summary": "line"})
        self.assertEqual([Fill, Ellipse, Text, Text, Text],
                         [type(e) for e in page.build() if e.kind.startswith("agenda_")])


if __name__ == "__main__":
    unittest.main()

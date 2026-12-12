"""Every check reads every depth: a part in a panel, under `layers`, in a table cell, in a grid in a grid, in a ring and in a tree.

⚠ **宣言で組んだ入れ子の部品は、焼くと頁の直下の平らな図形になる。**外側も内側も同じに見えるはずだが、図形の「名前の印」「親の箱」
「宣言の鍵の一覧」に頼る検査は、入れ子の深さで抜けた。ここは、6 つの入れ物のそれぞれに部品 (= 並んだカード 2 枚・絵 2 枚・
グラフ 2 つ) を置いて焼き、焼いた file の部品を 1 つだけ壊して、検査が当たることを見る。壊さない時は当たらない
(= 当たりが増えたことで見る。検査が元から言う物は数えない)。

見ない検査: `overlap` と `empty_cells` は図形の名前の印を読み、名前の形を変える別の単位 (= 取り込みの側) が持つ。
`long_title`・`section_agenda`・`untyped_parts` は、頁か箱の検査で、入れ物の中に置く物ではない。
"""

from __future__ import annotations

#: the pages hold only the part under test: a picture beside it would be a second thing to break (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True

import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.pages import build  # noqa: E402
from pptx_agent_maker import DEFAULT  # noqa: E402
from pptx_agent_maker.checks.declared import unnamed_axis, unsourced, untoned_cards  # noqa: E402
from pptx_agent_maker.checks.rules import (  # noqa: E402
    avoided_words, broken_words, contrast, internal_names, low_resolution, near_alignment, off_page, stretched,
    type_floor, unreplaced)
from pptx_agent_maker.layout.tokens import theme_from  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402

FIRST, SECOND = "MARKERONE", "MARKERTWO"
#: a deck that names its grounds, which `untoned_cards` asks for
NAMED = theme_from({"grounds": {"Single": "FCE4CC", "Shared": "EEEEEE"}})
CHART = {"chart": {"kind": "column", "categories": ["a", "b"], "series": [{"name": "n", "values": [1, 2]}], "bare": True}}
#: the shapes of a deck, as the checks read them (= the whole `p:sp` of a heading is the shape that holds its words)
SHAPE = re.compile(r"<p:sp>.*?</p:sp>", re.S)


def card(heading: str) -> dict:
    return {"card": {"heading": heading, "body": "body words"}}


def parts(kind: str) -> list[dict]:
    """Two parts of one kind, as a cell holds them."""
    return {"cards": [card(FIRST), card(SECOND)], "figure": [{"figure": "wide.png"}] * 2, "chart": [CHART] * 2}[kind]


def in_a_panel(cells: list[dict]) -> dict:
    return {"rows": [{"cells": [{"panel": {"heading": "P", "rows": [{"cells": cells}]}}]}]}


def under_layers(cells: list[dict]) -> dict:
    """The parts laid over a picture, side by side (= a chart in a layer says its own height)."""
    layers = [{"at": [0.02 + 0.5 * number, 0.05], "width": 0.46, **({"height": 0.5} if "chart" in cell else {}), **cell}
              for number, cell in enumerate(cells)]
    return {"rows": [{"cells": [{"figure": "wide.png", "layers": layers}]}]}


def in_table_cells(cells: list[dict]) -> dict:
    return {"rows": [{"cells": [{"table": [["A", "B"], cells], "table_columns": [1, 1]}]}]}


def in_a_grid_in_a_grid(cells: list[dict]) -> dict:
    inner = {"at": [1, 2], "grid": {"columns": [1] * len(cells), "rows": [1]},
             "cells": [{"at": [1, number + 1], **cell} for number, cell in enumerate(cells)]}
    return {"grid": {"columns": [1, 1], "rows": [1]}, "cells": [{"at": [1, 1], **card("Left")}, inner]}


def in_a_ring(cells: list[dict]) -> dict:
    return {"rows": [{"cells": [{"ring": [{"heading": "R1", "rows": [{"cells": cells}]}, {"heading": "R2"},
                                          {"heading": "R3"}]}]}]}


def in_a_tree(cells: list[dict]) -> dict:
    return {"rows": [{"cells": [{"tree": {"heading": "Root", "children": [
        {"heading": "K1", "rows": [{"cells": cells}]}, {"heading": "K2"}]}}]}]}


#: where a part is put, and the kinds of part that place can hold (= a chart's height cannot be told inside a box that is as
#: tall as what it holds, so a ring and a tree take none)
FORMS = {"panel": (in_a_panel, ("cards", "figure", "chart")), "layers": (under_layers, ("cards", "figure", "chart")),
         "table cell": (in_table_cells, ("cards", "figure", "chart")), "grid in a grid": (in_a_grid_in_a_grid, ("cards", "figure", "chart")),
         "ring": (in_a_ring, ("cards", "figure")), "tree": (in_a_tree, ("cards", "figure"))}


def page_spec(form: str, kind: str) -> dict:
    return {"type": "compose", "title": "A nested page", **FORMS[form][0](parts(kind))}


def bent(deck: Path, words: str, edit) -> Path:
    """The deck with the one shape that holds `words` changed by `edit` (= the same deck for the rest)."""
    out = deck.with_name(f"{deck.stem}-bent.pptx")
    with zipfile.ZipFile(deck) as source, zipfile.ZipFile(out, "w") as target:
        for item in source.infolist():
            data = source.read(item)
            if item.filename == "ppt/slides/slide1.xml":
                xml = data.decode("utf-8")
                found = [body for body in SHAPE.findall(xml) if f">{words}<" in body]
                if len(found) != 1:
                    raise AssertionError(f"{len(found)} shapes hold {words!r} in {deck.name}; the fixture needs exactly 1")
                data = xml.replace(found[0], edit(found[0])).encode("utf-8")
            target.writestr(item, data)
    return out


def bent_pictures(deck: Path, edit) -> Path:
    out = deck.with_name(f"{deck.stem}-bent.pptx")
    with zipfile.ZipFile(deck) as source, zipfile.ZipFile(out, "w") as target:
        for item in source.infolist():
            data = source.read(item)
            if item.filename == "ppt/slides/slide1.xml":
                data = re.sub(r"<p:pic>.*?</p:pic>", lambda found: edit(found.group(0)), data.decode("utf-8"), flags=re.S).encode("utf-8")
            target.writestr(item, data)
    return out


def bent_charts(deck: Path, edit) -> Path:
    out = deck.with_name(f"{deck.stem}-bent.pptx")
    with zipfile.ZipFile(deck) as source, zipfile.ZipFile(out, "w") as target:
        for item in source.infolist():
            data = source.read(item)
            if re.fullmatch(r"ppt/charts/chart\d+\.xml", item.filename):
                data = edit(data.decode("utf-8")).encode("utf-8")
            target.writestr(item, data)
    return out


class Decks(unittest.TestCase):
    """One deck for each place and each kind of part, built once."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.decks: dict[tuple[str, str], Path] = {}
        for form, (_wrap, kinds) in FORMS.items():
            for kind in kinds:
                deck = new_deck()
                add_page(deck, build(page_spec(form, kind)).build())
                cls.decks[form, kind] = save(deck, cls.dir / f"{form.replace(' ', '-')}-{kind}.pptx")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def across(self, kind: str, body) -> None:
        """Run `body(place, its deck)` for each place that holds this kind of part, each its own sub-test."""
        for (form, held), deck in self.decks.items():
            if held == kind:
                with self.subTest(form):
                    body(form, deck)

    def assertBreaks(self, check, config: dict | None, clean: Path, broken: Path) -> None:
        before, after = check.run(clean, config or {}), check.run(broken, config or {})
        self.assertGreater(len(after), len(before), f"{check.NAME}: the change was not told ({len(before)} before)")


class TheWordsOfTheBuiltDeck(Decks):
    def test_a_shape_pushed_off_the_page_is_told_at_every_depth(self) -> None:
        def past(xml: str) -> str:
            return re.sub(r'<a:off x="-?\d+"', f'<a:off x="{DEFAULT.slide.width - 1000}"', xml, count=1)
        self.across("cards", lambda _form, deck: self.assertBreaks(off_page, None, deck, bent(deck, FIRST, past)))

    def test_type_below_the_floor_is_told_at_every_depth(self) -> None:
        self.across("cards", lambda _form, deck: self.assertBreaks(
            type_floor, None, deck, bent(deck, FIRST, lambda xml: re.sub(r' sz="\d+"', ' sz="700"', xml))))

    def test_words_that_fade_into_their_ground_are_told_at_every_depth(self) -> None:
        def pale(xml: str) -> str:
            return re.sub(r"<a:rPr\b.*?</a:rPr>", lambda run: re.sub(r'<a:srgbClr val="[0-9A-Fa-f]{6}"/>',
                                                                      '<a:srgbClr val="FAFAFA"/>', run.group(0)), xml, flags=re.S)
        self.across("cards", lambda _form, deck: self.assertBreaks(contrast, None, deck, bent(deck, FIRST, pale)))

    def test_a_word_wider_than_its_box_is_told_at_every_depth(self) -> None:
        self.across("cards", lambda _form, deck: self.assertBreaks(broken_words, None, deck, bent(deck, FIRST, lambda xml: re.sub(
            r'<a:ext cx="\d+"', '<a:ext cx="600000"', xml, count=1))))

    def test_siblings_that_miss_by_a_hair_are_told_at_every_depth(self) -> None:
        def lower(xml: str) -> str:
            return re.sub(r'<a:off x="(-?\d+)" y="(-?\d+)"', lambda at: f'<a:off x="{at.group(1)}" y="{int(at.group(2)) + 10800}"',
                          xml, count=1)
        def check(form: str, deck: Path) -> None:
            if form != "table cell":  # a table lays its cells out on a grid of its own: its parts are not boxes of one row
                self.assertBreaks(near_alignment, None, deck, bent(deck, SECOND, lower))
        self.across("cards", check)

    def test_words_the_project_names_are_told_at_every_depth(self) -> None:
        def check(_form: str, deck: Path) -> None:
            self.assertEqual(1, len(unreplaced.run(deck, {"stale_words": [FIRST]})))
            self.assertEqual(1, len(avoided_words.run(deck, {"avoid": {FIRST: "other"}})))
            self.assertEqual([], unreplaced.run(deck, {"stale_words": ["ABSENT"]}))
        self.across("cards", check)

    def test_a_name_of_ours_in_a_part_is_told_at_every_depth(self) -> None:
        for form, kind in self.decks:
            if kind != "cards":
                continue
            with self.subTest(form):
                deck = new_deck()
                spec = page_spec(form, "cards")
                spec = {**spec, **FORMS[form][0]([card("see src/run.py"), card(SECOND)])}
                add_page(deck, build(spec).build())
                path = save(deck, self.dir / f"names-{form.replace(' ', '-')}.pptx")
                self.assertEqual(["see src/run.py"], [found.what for found in internal_names.run(path, {})])
                self.assertEqual([], internal_names.run(self.decks[form, "cards"], {}))


class ThePicturesOfTheBuiltDeck(Decks):
    def test_a_picture_pulled_out_of_its_shape_is_told_at_every_depth(self) -> None:
        def tall(xml: str) -> str:
            return re.sub(r'<a:ext cx="(\d+)" cy="(\d+)"', lambda size: f'<a:ext cx="{size.group(1)}" cy="{int(size.group(2)) * 3}"',
                          xml, count=1)
        self.across("figure", lambda _form, deck: self.assertBreaks(stretched, None, deck, bent_pictures(deck, tall)))

    def test_a_picture_blown_up_past_its_pixels_is_told_at_every_depth(self) -> None:
        def large(xml: str) -> str:
            return re.sub(r'<a:ext cx="(\d+)" cy="(\d+)"', lambda size: f'<a:ext cx="{int(size.group(1)) * 16}" cy="{int(size.group(2)) * 16}"',
                          xml, count=1)
        self.across("figure", lambda _form, deck: self.assertBreaks(low_resolution, None, deck, bent_pictures(deck, large)))


class TheChartsOfTheBuiltDeck(Decks):
    def test_the_words_inside_a_chart_are_read_at_every_depth(self) -> None:
        def named(words: str):
            return lambda xml: xml.replace("<c:v>a</c:v>", f"<c:v>{words}</c:v>")

        def check(_form: str, deck: Path) -> None:
            self.assertBreaks(type_floor, None, deck, bent_charts(deck, lambda xml: re.sub(r' sz="\d+"', ' sz="700"', xml)))
            self.assertBreaks(internal_names, None, deck, bent_charts(deck, named("src/run.py")))
            self.assertBreaks(unreplaced, {"stale_words": ["stale"]}, deck, bent_charts(deck, named("stale")))
            self.assertBreaks(avoided_words, {"avoid": {"banned": ""}}, deck, bent_charts(deck, named("banned")))
            self.assertBreaks(broken_words, None, deck, bent_charts(deck, named("W" * 120)))
        self.across("chart", check)


class TheDeclarationsBeforeTheyAreBuilt(unittest.TestCase):
    CHART = {"kind": "column", "categories": ["a", "b"], "series": [{"name": "n", "values": [1, 2]}]}

    def manifest(self, form: str, kind: str, cells: list[dict] | None = None) -> SimpleNamespace:
        """A manifest of one declared page: the parts of `kind` as `form` holds them (= or the `cells` given)."""
        spec = {"type": "compose", "title": "A nested page", **FORMS[form][0](cells if cells is not None else parts(kind))}
        return SimpleNamespace(entries=[SimpleNamespace(kind="declare", data=spec)])

    #: the boxes a page of `cards` in each place writes with no tone: the two cards, and the boxes the place has of its own
    #: (= the card beside them in the grid; the three boxes of a ring; a root and its two children)
    UNTONED = {"panel": 2, "layers": 2, "table cell": 2, "grid in a grid": 3, "ring": 5, "tree": 5}

    def test_a_card_with_no_tone_is_told_in_every_place(self) -> None:
        for form, count in self.UNTONED.items():
            with self.subTest(form):
                found = untoned_cards.run(self.manifest(form, "cards"), NAMED, {})
                self.assertEqual([f"{count} cards"], [found[0].why.split(" with")[0]] if found else [], f"the cards of {form}")

    def test_a_chart_with_no_axis_name_is_told_and_one_with_both_is_not_in_every_place(self) -> None:
        for form, (_wrap, kinds) in FORMS.items():
            if "chart" in kinds:
                with self.subTest(form):
                    bare = self.manifest(form, "chart", [{"chart": self.CHART}] * 2)
                    named = self.manifest(form, "chart", [{"chart": {**self.CHART, "x": "Group", "y": "Count (n)"}}] * 2)
                    self.assertTrue(unnamed_axis.run(bare, None, {}), f"the axes of {form} were not read")
                    self.assertEqual([], unnamed_axis.run(named, None, {}))

    def test_a_picture_or_a_chart_with_no_source_is_told_in_every_place(self) -> None:
        for form, (_wrap, kinds) in FORMS.items():
            for kind in kinds:
                if kind != "cards":
                    with self.subTest(f"{form}, {kind}"):
                        self.assertTrue(unsourced.run(self.manifest(form, kind), None, {"unsourced": True}),
                                        f"the source of a {kind} in {form} was not asked for")


if __name__ == "__main__":
    unittest.main()

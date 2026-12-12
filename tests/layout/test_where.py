"""Where a drawn element stands in the declaration: the path of its cell, written on every element a part draws.

頁の要素には、描いた部品の名前 (`part`) と、マスの宣言の木の道 (`where`。`rows.0.cells.1.panel.rows.0.cells.0` の形、`:` を
含まない) が付く。付けるのは `place_cell` の 1 か所で、中の部品が付けた物は外の物に負けない。入れ物の中・重ねた部品・格子・
表のセルの部品・同じ語が複数の頁で、道が宣言の木と一致することを見る。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from support.pages import build  # noqa: E402

from pptx_agent_maker.layout.parts.elements import name_tag, shape_name  # noqa: E402
from pptx_agent_maker.layout.types.core.where import cell_path  # noqa: E402
from pptx_agent_maker.layout.types.core.read import Spec  # noqa: E402
from pptx_agent_maker.layout.tokens import DEFAULT  # noqa: E402

WORDS = "words " * 30
PANEL = {"heading": "Box", "rows": [{"cells": [{"text": "first"}, {"card": {"heading": "Deep", "body": WORDS},
                                                                    "layers": [{"at": [0.4, 0.1], "width": 0.5,
                                                                                "card": {"heading": "Over", "body": "n"}}]}]}]}


def compose(*rows, **extra) -> list:
    return build({"type": "compose", "title": "A page", "no_figure": "a test page", "rows": list(rows), **extra}).build()


def where_of(elements: list, words: str) -> str:
    return next(element.where for element in elements if getattr(element, "text", None) == words)


class WhereAnElementStands(unittest.TestCase):
    def test_a_cell_of_a_row_stands_at_its_row_and_its_cell(self) -> None:
        elements = compose({"cells": [{"text": "one"}]}, {"cells": [{"text": "two"}, {"text": "three"}]})
        self.assertEqual(["rows.0.cells.0", "rows.1.cells.0", "rows.1.cells.1"],
                         [where_of(elements, words) for words in ("one", "two", "three")])

    def test_a_cell_in_a_panel_stands_through_the_panel_and_its_rows(self) -> None:
        elements = compose({"cells": [{"text": "beside"}, {"panel": PANEL}]})
        self.assertEqual("rows.0.cells.1.panel.rows.0.cells.0", where_of(elements, "first"))
        self.assertEqual("rows.0.cells.1.panel.rows.0.cells.1", where_of(elements, "Deep"))

    def test_what_the_panel_draws_itself_stands_at_the_panel_cell(self) -> None:
        elements = compose({"cells": [{"text": "beside"}, {"panel": PANEL}]})
        self.assertEqual("rows.0.cells.1", where_of(elements, "Box"))

    def test_a_part_laid_over_another_stands_through_layers(self) -> None:
        elements = compose({"cells": [{"text": "beside"}, {"panel": PANEL}]})
        where = where_of(elements, "Over")
        self.assertEqual("rows.0.cells.1.panel.rows.0.cells.1.layers.0", where)
        self.assertTrue(name_tag(shape_name("card", where, 1)).laid_over)
        self.assertFalse(name_tag(shape_name("card", where_of(elements, "Deep"), 1)).laid_over)

    def test_a_cell_of_a_grid_stands_at_its_number_in_cells(self) -> None:
        elements = build({"type": "compose", "title": "A page", "no_figure": "a test page", "grid": {"columns": [1, 1], "rows": [1]},
                          "cells": [{"at": [1, 1], "text": "left"}, {"at": [1, 2], "text": "right"}]}).build()
        self.assertEqual(["cells.0", "cells.1"], [where_of(elements, words) for words in ("left", "right")])

    def test_a_part_in_a_table_cell_stands_at_the_cell_of_the_table(self) -> None:
        table = [["Name", "Shape"], ["Cap", {"figure": "wide.png", "caption": "Front"}]]
        elements = compose({"cells": [{"table": table, "table_columns": [1, 2]}]})
        shapes = [element for element in elements if element.tag == "cell-part"]
        self.assertTrue(shapes)
        self.assertEqual({"rows.0.cells.0.table.1.1"}, {element.where for element in shapes})

    def test_the_same_words_in_two_cells_stand_in_two_places(self) -> None:
        elements = compose({"cells": [{"text": "same"}, {"panel": {"heading": "Box", "rows": [{"cells": [{"text": "same"}]}]}}]})
        self.assertEqual(["rows.0.cells.0", "rows.0.cells.1.panel.rows.0.cells.0"],
                         [element.where for element in elements if getattr(element, "text", None) == "same"])

    def test_a_part_names_what_it_draws(self) -> None:
        elements = compose({"cells": [{"card": {"heading": "Name", "body": "words"}}, {"text": "plain"}]})
        self.assertEqual({"card", "text"},
                         {element.part for element in elements if element.where.startswith("rows.0.cells")})

    def test_what_the_page_draws_beyond_its_cells_has_no_place(self) -> None:
        elements = compose({"cells": [{"text": "one"}]})
        title = next(element for element in elements if getattr(element, "text", None) == "A page")
        self.assertEqual(("", ""), (title.where, title.part))

    def test_no_path_has_a_colon_in_it(self) -> None:
        elements = compose({"cells": [{"text": "beside"}, {"panel": PANEL}]})
        self.assertTrue(all(":" not in element.where for element in elements))


class WhereATypeWrittenInACellStands(unittest.TestCase):
    """型をマスに書いた物 (= `flow = { stages = … }`) は自分の木で組まれる ― 中の図形は、書いた人が宣言した所 (= 外のマスの道) を持つ。"""

    FLOW = {"flow": {"stages": [{"name": "Start", "nodes": [["Measure", "three sizes"], ["Sort", "keep or fix"]]},
                                {"name": "End", "nodes": [["Send", "in order"]]}]}}

    def test_everything_the_type_draws_carries_the_path_of_the_cell_it_was_written_in(self) -> None:
        elements = compose({"cells": [{"card": {"heading": "Beside", "body": "words"}}, self.FLOW]})
        inside = [element for element in elements if getattr(element, "text", None) in ("Start", "Measure", "keep or fix", "Send")]
        self.assertEqual(4, len(inside))
        self.assertEqual({"rows.0.cells.1"}, {element.where for element in inside})
        self.assertEqual({"rows.0.cells.1"}, {element.where for element in elements if element.kind == "marker"})

    def test_a_type_inside_a_panel_carries_the_path_of_its_cell_in_the_panel(self) -> None:
        panel = {"panel": {"heading": "Box", "rows": [{"cells": [self.FLOW]}]}}
        elements = compose({"cells": [{"text": "beside"}, panel]})
        self.assertEqual({"rows.0.cells.1.panel.rows.0.cells.0"},
                         {element.where for element in elements if getattr(element, "text", None) in ("Start", "Measure")})
        self.assertEqual("rows.0.cells.1", where_of(elements, "Box"))

    def test_the_cell_after_it_stands_where_it_is_written(self) -> None:
        elements = compose({"cells": [self.FLOW, {"card": {"heading": "After", "body": "words"}}]})
        self.assertEqual("rows.0.cells.1", where_of(elements, "After"))


class ThePathOfACell(unittest.TestCase):
    def test_the_table_of_paths_belongs_to_its_spec(self) -> None:
        one = Spec({"rows": [{"cells": [{"text": "a"}]}]}, None, None, DEFAULT)
        other = Spec({"rows": [{"cells": [{"text": "a"}, {"text": "b"}]}]}, None, None, DEFAULT)
        self.assertEqual({}, one.paths)
        cell_path(one, one.data["rows"][0]["cells"][0])
        self.assertTrue(one.paths)
        self.assertEqual({}, other.paths)
        self.assertEqual("rows.0.cells.1", cell_path(other, other.data["rows"][0]["cells"][1]))
        self.assertEqual("", cell_path(one, other.data["rows"][0]["cells"][1]))

    def test_a_cell_that_is_not_in_the_declaration_has_no_path(self) -> None:
        spec = Spec({"rows": [{"cells": [{"text": "a"}]}]}, None, None, DEFAULT)
        self.assertEqual("rows.0.cells.0", cell_path(spec, spec.data["rows"][0]["cells"][0]))
        self.assertEqual("", cell_path(spec, {"text": "a"}))

    def test_a_cell_is_found_by_the_object_not_by_its_words(self) -> None:
        one, two = {"text": "same"}, {"text": "same"}
        spec = Spec({"rows": [{"cells": [one, two]}]}, None, None, DEFAULT)
        self.assertEqual(["rows.0.cells.0", "rows.0.cells.1"], [cell_path(spec, one), cell_path(spec, two)])


if __name__ == "__main__":
    unittest.main()

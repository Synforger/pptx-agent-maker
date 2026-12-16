"""A cell written as `{ blank = true }` is empty on purpose: the check of blank cells (`empty_cells`) leaves it alone.

書き出しは、意図して空けたセルに印 (= セルの拡張 `urn:pptx-agent-maker:blank`) を付ける。同じ空でも、組んだ後に
人が字を消したセルには印が無く、検査はこれまでどおり数える。結合の続きのセルは、検査が数えない (= 上のセルの一部)。
"""

from __future__ import annotations

#: written when a page of words in boxes alone could be built (= `tests/conftest.py`)
FIGURE_RULE_LIFTED = True


import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
from support.pages import build  # noqa: E402

from pptx import Presentation  # noqa: E402

from pptx_agent_maker.checks.rules import empty_cells  # noqa: E402
from pptx_agent_maker.write import add_page, new_deck, save  # noqa: E402

ROWS = [["規模", "種別", "値"],
        ["64 本級", "単体", {"blank": True}],
        [{"merge": "up"}, "融合", "-"]]


class TheCheckOfBlankCells(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp())

    def written(self, rows: list) -> Path:
        deck = new_deck()
        page = build({"type": "board", "title": "だい", "table": rows})
        add_page(deck, page.build(), page.theme)
        return save(deck, self.folder / "blank.pptx")

    def test_a_cell_left_empty_on_purpose_is_not_told(self) -> None:
        self.assertEqual([], empty_cells.run(self.written(ROWS)))

    def test_a_merged_cell_is_not_told_as_blank(self) -> None:
        rows = [["規模", "種別", "値"], ["64 本級", "単体", "1"], [{"merge": "up"}, "融合", "2"]]
        self.assertEqual([], empty_cells.run(self.written(rows)))

    def test_a_cell_emptied_by_hand_after_the_build_is_still_told(self) -> None:
        path = self.written([["規模", "種別", "値"], ["64 本級", "単体", "1"]])
        deck = Presentation(str(path))
        table = next(shape for shape in deck.slides[0].shapes if shape.has_table).table
        table.cell(1, 2).text = ""
        deck.save(str(path))
        found = empty_cells.run(path)
        self.assertEqual(["row 2 column 3 ('64 本級')"], [finding.what for finding in found])


if __name__ == "__main__":
    unittest.main()

"""A built deck carries no name of the toolkit or of its owner, in any part of the file.

組んだ pptx は、会社の資料にも外へ出す資料にもなる。道具の名前と持ち主の名前が 1 つの部品にでも入ると、その資料は
送り先で止められ、組んだ人に切る口が無い (= 目次の木の名前空間に入っていた、#237)。ここは部品の 1 つずつ
(= `docProps/`・図形の名前・customXml を含む zip の全部) を開いて見るので、どの部品から入っても止まる。

`task test:unit` runs it.
"""

from __future__ import annotations

import sys
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from deck.test_sections import MANIFEST, _BuiltDeck  # noqa: E402

#: 組んだ資料に入ってはいけない語 (= 道具の名前の 2 つの書き方と、持ち主の名前)。大文字と小文字は区別しない
NAMES = ("pptx-agent-maker", "pptx_agent_maker", "synforger")

#: 書き出しが印を付ける表のマス (= 意図して空けたマスと縦の結合) も、組んだ資料の部品に入る
TABLE_PAGE = """
[[pages]]
kind = "declare"
type = "compose"
title = "Table"
no_figure = "a table alone, to carry the marks of its cells"
rows = [{ cells = [{ table = [
  ["区分", "項目", "値"],
  ["A 群", "項目 1", "1"],
  [{ merge = "up" }, "項目 2", { blank = true }],
] }] }]
"""


class NoNameIsBuiltIn(_BuiltDeck):
    """Every part of a built deck, with agenda pages, sections, the outline and the marks of table cells, is free of the names."""

    def test_no_part_of_a_built_deck_holds_the_names(self) -> None:
        deck = self.build(MANIFEST + TABLE_PAGE)
        found = []
        with zipfile.ZipFile(deck) as archive:
            names = archive.namelist()
            self.assertTrue(any(name.startswith("customXml/") for name in names), "the sample must carry an outline")
            self.assertTrue(any(b"rowSpan" in archive.read(name) for name in names if name.startswith("ppt/slides/")),
                            "the sample must carry a merged cell")
            for name in names:
                text = archive.read(name).lower()
                found += [f"{name}: {word}" for word in NAMES if word.encode() in text or word in name.lower()]
        self.assertEqual([], found)


if __name__ == "__main__":
    unittest.main()

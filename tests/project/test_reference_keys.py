"""Every key and name the toolkit reads is in `reference.md`, the page that tells the one who writes a deck what to write.

⚠ **道具が新しい鍵を読むようになっても、`reference.md` に書かなければ、書く人はその鍵を知らないまま、
別の書き方で組む。**鍵は実装の表 (= 部品の `keys`・型の `needs` と `takes`・段と格子の鍵・文章の役・グラフの種類と鍵)
から集める。文書の側に一覧を持たないので、実装に足した鍵は、`reference.md` に書くまで、ここが名指しで落ちる。
"""

from __future__ import annotations

import importlib
import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from pptx_agent_maker.layout.types import bodies  # noqa: E402,F401 (= 読むと、型とグラフの種類が登録される)
from pptx_agent_maker.layout.types.bodies import chart as charts  # noqa: E402
from pptx_agent_maker.layout.types.bodies.chart import histogram, overlays, points, radar, strip  # noqa: E402
from pptx_agent_maker.layout.types.cells.text import ROLES  # noqa: E402
from pptx_agent_maker.layout.types.core import grid, rows  # noqa: E402
from pptx_agent_maker.layout.types.core.part import PARTS  # noqa: E402
from pptx_agent_maker.layout.types.core.registry import DRAWERS, EXTRA_KEYS, FRAME_KEYS, TYPES  # noqa: E402
from pptx_agent_maker.layout.types.core.row_keys import ROW_KEYS  # noqa: E402

# `chart/__init__.py` が関数 `slices` を出すので、同じ名前の file は import の道で引く
slices = importlib.import_module("pptx_agent_maker.layout.types.bodies.chart.slices")

REFERENCE = REPO / "src" / "pptx_agent_maker" / "templates" / "project" / ".claude" / "skills" / "deck" / "reference.md"


#: 名前を探す節 (= 見出しの行から、次の同じ段以上の見出しの前まで)
TYPES_HEADING = "## 型 (= 本体に何を置くか)"
COMPOSE_HEADING = "### `compose` の書き方"
CHART_HEADING = "### `chart` の書き方"
EXTRAS_HEADING = "## どの型にも添えられるもの"
FRAME_HEADING = "## 枠まわり"
LOOK_HEADING = "## 見た目"
EXPANSIONS_HEADING = "### 型ごとの展開"
#: 型の数の下限 (= 頁の型 10 と `compose`)。登録を読み損ねて空の表を見ていないことの確かめ
TYPES_AT_LEAST = 11


def names() -> dict[str, tuple[str | tuple[str, ...], set[str]]]:
    """What the toolkit reads, by where it is read: the group's name (= said in the failure), the section (or sections) that tell it, its names."""
    return {
        "a part a cell holds": (COMPOSE_HEADING, set(PARTS)),
        "a key only one part reads": (COMPOSE_HEADING, {key for part in PARTS.values() for key in part.keys}),
        "a key of a row": (COMPOSE_HEADING, set(ROW_KEYS)),
        "a key of a cell": (COMPOSE_HEADING, set(rows.CELL_OWN_KEYS)),
        "a key of a layer": (COMPOSE_HEADING, set(rows.LAYER_KEYS)),
        "a key of a backdrop over rows": (COMPOSE_HEADING, set(rows.BAND_KEYS)),
        "a key of a grid": (COMPOSE_HEADING, set(grid.GRID_KEYS)),
        "a key of a backdrop on a grid": (COMPOSE_HEADING, set(grid.BACKDROP_KEYS)),
        "a role of a text": (COMPOSE_HEADING, set(ROLES)),
        "a key any page type reads": ((EXTRAS_HEADING, FRAME_HEADING, LOOK_HEADING), set(EXTRA_KEYS) | set(FRAME_KEYS)),
        "a kind of chart": (CHART_HEADING, set(charts.KINDS)),
        "a key of a chart": (CHART_HEADING, set(charts.KEYS) | set(radar.RADAR_KEYS) | set(histogram.HISTOGRAM_KEYS)
                             | set(points.POINT_KEYS) | set(strip.STRIP_KEYS) | set(slices.SLICE_KEYS)),
        "a key of a series": (CHART_HEADING, set(charts.SERIES_KEYS) | set(points.POINT_SERIES_KEYS)
                              | set(strip.STRIP_SERIES_KEYS) | set(histogram.HISTOGRAM_SERIES_KEYS)),
        "a key of a callout and a target": (CHART_HEADING, set(charts.CALLOUT_KEYS) | set(overlays.TARGET_KEYS)),
    }


def headings(lines: list[str]) -> list[tuple[int, int]]:
    """The lines that are headings, with their depth (= a `#` line inside a fenced code block is a comment, not a heading)."""
    found, fenced = [], False
    for number, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and (match := re.match(r"(#{1,6}) ", line)):
            found.append((number, len(match.group(1))))
    return found


def section(text: str, heading: str) -> str:
    """The lines under a heading, up to the next heading of the same depth or a shallower one."""
    lines = text.splitlines()
    marks = headings(lines)
    first = next((index for index, (number, _depth) in enumerate(marks) if lines[number].startswith(heading)), None)
    if first is None:
        raise AssertionError(f"reference.md has no heading {heading!r}")
    depth = marks[first][1]
    last = next((number for number, deeper in marks[first + 1:] if deeper <= depth), len(lines))
    return "\n".join(lines[marks[first][0]:last])


def written(name: str) -> re.Pattern:
    """How a name stands in the reference: alone in backticks, in quotes, or as a key being set (= `name = …`).

    ⚠ **文の中にたまたま在る語 (= `at` や `to`) では数えない。**書く人が写せる形 (= 鍵なら `name = …` か
    `` `name` ``、値なら `"name"` か `` `name` ``) でだけ在るとする。
    """
    word = re.escape(name)
    return re.compile(rf'`{word}`|"{word}"|(?<![\w.]){word}\s*=(?!=)|`{word}[ =]')


def type_rows(text: str) -> dict[str, str]:
    """The row of the table of types for each type (= the line that starts with its name)."""
    return {match.group(1): match.group(0) for match in re.finditer(r"^\| `(\w+)` \|.*$", section(text, TYPES_HEADING), re.M)}


class EveryKeyIsWritten(unittest.TestCase):
    def test_the_reference_names_every_key_the_toolkit_reads(self) -> None:
        text = REFERENCE.read_text(encoding="utf-8")
        missing = []
        for group, (headings_told, group_names) in names().items():
            told = "\n".join(section(text, heading) for heading in ((headings_told,) if isinstance(headings_told, str) else headings_told))
            missing += [f"{group}: {name} (= in {headings_told!r})" for name in sorted(group_names) if not written(name).search(told)]
        self.assertEqual([], missing, "reference.md does not name these (= write each where the one who writes a deck looks "
                         "for it, in the form they copy):\n  " + "\n  ".join(missing))

    def test_the_table_of_types_has_a_row_for_every_type_with_every_key_it_reads(self) -> None:
        rows_of_types = type_rows(REFERENCE.read_text(encoding="utf-8"))
        missing = [f"no row for the type {name}" for name in sorted(TYPES) if name not in rows_of_types]
        for name, (_filler, needs, takes, _figure) in sorted(TYPES.items()):
            row = rows_of_types.get(name, "")
            missing += [f"the row of {name} does not name {key}" for key in sorted(needs | takes) if not written(key).search(row)]
        self.assertEqual([], missing, "the table of types in reference.md is behind the registry:\n  " + "\n  ".join(missing))

    def test_every_type_says_which_rows_it_expands_to(self) -> None:
        said = {match.group(1) for match in re.finditer(r"^- `(\w+)` ― ", section(REFERENCE.read_text(encoding="utf-8"),
                                                                              EXPANSIONS_HEADING), re.M)}
        missing = sorted(set(TYPES) - said)
        self.assertEqual([], missing, f"{EXPANSIONS_HEADING} has no line for these types (= `- `name` ― …`): {missing}")

    def test_the_names_are_collected_from_every_table(self) -> None:
        """The collection itself: a table that came up empty would pass the test above with nothing in it."""
        for group, (_heading, group_names) in names().items():
            with self.subTest(group=group):
                self.assertTrue(group_names, f"no name collected for {group}")
        self.assertGreaterEqual(len(TYPES), TYPES_AT_LEAST)

    def test_a_name_that_is_not_written_is_told(self) -> None:
        text = "`card = { heading = \"x\" }` and the role `marker`, kind = \"treemap\", and the word at"
        self.assertTrue(written("card").search(text))
        self.assertTrue(written("marker").search(text))
        self.assertTrue(written("treemap").search(text))
        self.assertFalse(written("at").search(text))
        self.assertFalse(written("snug").search(text))


if __name__ == "__main__":
    unittest.main()

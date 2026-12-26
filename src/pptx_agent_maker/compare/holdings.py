"""Count and name what one page of a deck holds, from the XML of its slide and its chart parts.

`contents.py` lays two of these against each other; takes a page `_common.slide` read, touches no file.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from xml.etree import ElementTree as ET

from .._common.slide import BuiltSlide

_DRAWING = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_CHART = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
#: PowerPoint の新しいグラフ (= ウォーターフォール・ツリーマップなど) は別の部品。数には入れ、中の名前は読まない
_CHART_EXTENDED = "{http://schemas.microsoft.com/office/drawing/2014/chartex}"
_PRESENTATION = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
#: 古い読み手向けの代わりの絵 (= 中身の写し) と、頁番号・日付の欄 (= 人が書いた字でない)
_NOT_COUNTED = ("{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback", f"{_DRAWING}fld")


@dataclass(frozen=True)
class PageHoldings:
    """What a page holds that a person would miss. The tuples name things across every chart or table of the page."""

    title: str
    pictures: int
    charts: int
    tables: int
    chart_kinds: tuple[str, ...]
    series: tuple[str, ...]
    categories: tuple[str, ...]
    table_rows: int
    table_columns: int
    table_headers: tuple[str, ...]
    #: 頁の字の数 (= 空白とグラフの中の字は除く)
    characters: int


def holdings_of(page: BuiltSlide) -> PageHoldings:
    """What the page holds."""
    elements = list(_walk(ET.fromstring(page.xml.encode("utf-8"))))
    tables = [element for element in elements if element.tag == f"{_DRAWING}tbl"]
    kinds: list[str] = []
    series: list[str] = []
    categories: list[str] = []
    for chart in page.charts:
        plots = _plots(chart)
        kinds.extend(dict.fromkeys(_kind(plot) for plot in plots))
        columns = [column for plot in plots for column in plot.findall(f"{_CHART}ser")]
        series.extend(_series_name(column) for column in columns)
        # 項目は系列ごとに同じ並びが書かれる。いちばん長い 1 本を、そのグラフの項目にする
        categories.extend(max(([point.findtext(f"{_CHART}v", "") for point in column.findall(f"{_CHART}cat//{_CHART}pt")]
                               for column in columns), key=len, default=[]))
    return PageHoldings(
        title=page.headline() or next(iter(page.lines()), "(no words)"),
        pictures=sum(1 for element in elements if element.tag == f"{_PRESENTATION}pic"),
        charts=sum(1 for element in elements if element.tag in (f"{_CHART}chart", f"{_CHART_EXTENDED}chart")),
        tables=len(tables),
        chart_kinds=tuple(kinds),
        series=tuple(series),
        categories=tuple(categories),
        table_rows=sum(len(table.findall(f"{_DRAWING}tr")) for table in tables),
        table_columns=sum(len(table.findall(f"{_DRAWING}tblGrid/{_DRAWING}gridCol")) for table in tables),
        table_headers=tuple(header for table in tables for header in _headers(table)),
        characters=sum(len("".join((element.text or "").split()))
                       for element in elements if element.tag == f"{_DRAWING}t"),
    )


def _walk(element: ET.Element) -> Iterator[ET.Element]:
    """The element and everything under it, leaving out what `_NOT_COUNTED` names."""
    yield element
    for child in element:
        if child.tag not in _NOT_COUNTED:
            yield from _walk(child)


def _plots(chart: str) -> list[ET.Element]:
    """The plots of one chart part (= two for a chart of columns and a line)."""
    area = ET.fromstring(chart.encode("utf-8")).find(f"{_CHART}chart/{_CHART}plotArea")
    if area is None:
        return []
    return [child for child in area if child.tag.startswith(_CHART) and child.tag.endswith("Chart")]


def _kind(plot: ET.Element) -> str:
    """What a plot is called: `column` (upright bars), `bar` (bars lying down), `stacked area`, `line` and so on."""
    name = plot.tag.removeprefix(_CHART).removesuffix("Chart")
    depth = "3D " if name.endswith("3D") else ""
    name = name.removesuffix("3D")
    if name == "bar":
        direction = plot.find(f"{_CHART}barDir")
        name = "bar" if direction is not None and direction.get("val") == "bar" else "column"
    grouping = plot.find(f"{_CHART}grouping")
    stacking = {"stacked": "stacked ", "percentStacked": "100% stacked "}.get(
        "" if grouping is None else grouping.get("val", ""), "")
    return f"{depth}{stacking}{name}"


def _series_name(series: ET.Element) -> str:
    return " ".join(value.text or "" for value in series.findall(f"{_CHART}tx//{_CHART}v")) or "(unnamed)"


def _headers(table: ET.Element) -> list[str]:
    """The words of each cell of a table's first row that says something."""
    first = table.find(f"{_DRAWING}tr")
    if first is None:
        return []
    cells = ("".join(text.text or "" for text in cell.iter(f"{_DRAWING}t")).strip()
             for cell in first.findall(f"{_DRAWING}tc"))
    return [cell for cell in cells if cell]

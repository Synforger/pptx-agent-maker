"""Pictures and a chart as the body: one picture, several side by side, a grid of them, or one chart. Each is written as rows of cells."""

from __future__ import annotations

from ..core.read import Spec
from ..core.registry import PageTypeError
from .compose import expansion


def _picture(source, caption: str = "") -> dict:
    """A cell holding one picture, standing in the middle of its cell (= the cell is as tall as the page leaves it)."""
    cell: dict = {"figure": source, "valign": "middle"}
    if caption:
        cell["caption"] = caption
    return cell


def _items(spec: Spec) -> list[tuple[object, str]]:
    """The pictures a page lists (= `"name.png"` or `[name, caption]`), each with its caption (= "" for none)."""
    return [(item[0], str(item[1]) if len(item) > 1 else "") if isinstance(item, (list, tuple)) else (item, "")
            for item in spec.get("figures")]


@expansion("figure", needs=["figure"], takes=["caption"], figure=True)
def _figure(spec: Spec) -> dict:
    """One image holding the body."""
    return {"rows": [{"cells": [_picture(spec.get("figure"), spec.text("caption"))]}]}


@expansion("chart", needs=["chart"], figure=True)
def _chart(spec: Spec) -> dict:
    """One chart holding the body, drawn by the `chart` cell (= `bodies/chart/`)."""
    return {"rows": [{"cells": [{"chart": spec.get("chart")}]}]}


@expansion("figures", needs=["figures"], figure=True)
def _figures(spec: Spec) -> dict:
    """Images side by side — the shape for comparing conditions."""
    items = _items(spec)
    if len(items) < 2:
        raise PageTypeError("figures: put at least two images side by side, or use `figure`")
    return {"rows": [{"gap": "m", "cells": [_picture(source, caption) for source, caption in items]}]}


@expansion("figure_grid", needs=["figures"], takes=["columns"], figure=True)
def _figure_grid(spec: Spec) -> dict:
    """Images on a grid — two axes at once (= item × method).

    最後の段が短い時は、空の文章のマス (= 高さも描く物も無い) で列の幅を保つ。
    """
    items = _items(spec)
    columns = int(spec.get("columns", 3))
    if columns < 1:
        raise PageTypeError("figure_grid: `columns` must be at least 1")
    rows = []
    for start in range(0, len(items), columns):
        band = [_picture(source, caption) for source, caption in items[start:start + columns]]
        band += [{"text": ""}] * (columns - len(band))
        rows.append({"gap": "s", "above": "s", "weight": 1, "cells": band})
    return {"rows": rows}

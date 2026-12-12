"""What the tests of the charts drawn with shapes all do: build one chart page, and read the polygons and the words it drew."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))

from pptx_agent_maker import DEFAULT, PageTypeError  # noqa: E402
from pptx_agent_maker.layout.geometry import Rect  # noqa: E402
from pptx_agent_maker.layout.parts.elements import Polygon, Text  # noqa: E402
from pptx_agent_maker.layout.parts.page import PageFullError  # noqa: E402
from support.pages import build  # noqa: E402

PALETTE = DEFAULT.palette


def page(chart: dict, **keys):
    """A page that holds one chart as its whole body (= more keys of the page, such as `footer`, can be given)."""
    return build({"type": "chart", "title": "A drawn chart", "chart": chart, **keys})


def drawn(chart: dict) -> tuple[list[Polygon], list[Text]]:
    """The polygons and the words a chart drew, in the order drawn (= the page's title and footer are not among them)."""
    elements = page(chart).build()
    return ([e for e in elements if isinstance(e, Polygon)],
            [e for e in elements if isinstance(e, Text) and e.kind in ("diagram_text", "label")])


def refused(chart: dict, error: type[Exception] = PageTypeError) -> str:
    """The words a chart is refused with."""
    try:
        page(chart).build()
    except error as stopped:
        return str(stopped)
    raise AssertionError("the chart was not refused")


def area(polygon: Polygon) -> float:
    """The area a polygon encloses, from its points (= the shoelace formula)."""
    points = polygon.points
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]))) / 2


def body(chart: dict) -> Rect:
    """The room the chart was given (= the box round everything it drew)."""
    polygons, _words = drawn(chart)
    return Rect(min(p.rect.left for p in polygons), min(p.rect.top for p in polygons),
                max(p.rect.right for p in polygons) - min(p.rect.left for p in polygons),
                max(p.rect.bottom for p in polygons) - min(p.rect.top for p in polygons))


__all__ = ["PALETTE", "PageFullError", "PageTypeError", "area", "body", "drawn", "page", "refused"]

"""Where a shape lies as the file draws it: its rectangle, or the polygon a freeform of straight lines makes.

呼ぶのは、字の地を探す検査 (= `rules/contrast.py`)。曲がりのある形 (= `a:custGeom` の図形。`Polygon` と、輸入した頁の
自由な形) の外接矩形は、形の外の角まで含む。字の中心がその角に在る時、矩形で読むと形の塗りを地と取り違える。

読めるのは、折れ線だけの形 (= `moveTo` と `lnTo` と `close`)。曲線 (= `cubicBezTo`・`quadBezTo`・`arcTo`) を持つ形と、
回した形は、点の内外を厳密に言えないので読まず、外接矩形で扱う (= 今までどおり)。
"""

from __future__ import annotations

import re

from ..._common.slide import Shape

CUSTOM = re.compile(r"<a:custGeom\b")
PATH = re.compile(r"<a:path\b([^>]*)>(.*?)</a:path>", re.S)
STEP = re.compile(r"<a:(moveTo|lnTo|close|cubicBezTo|quadBezTo|arcTo)\b[^>]*?(?:/>|>(.*?)</a:\1>)", re.S)
POINT = re.compile(r'<a:pt x="(-?\d+)" y="(-?\d+)"/>')
TRANSFORM = re.compile(r"<a:xfrm\b([^>]*)>")
TURN = re.compile(r'\brot="(-?\d+)"')
MIRRORED = {"x": re.compile(r'\bflipH="(?:1|true)"'), "y": re.compile(r'\bflipV="(?:1|true)"')}
PATH_SIZE = {"w": re.compile(r'\bw="(\d+)"'), "h": re.compile(r'\bh="(\d+)"')}
CURVES = ("cubicBezTo", "quadBezTo", "arcTo")

#: a closed polygon, as points of the page in EMU
Contour = list[tuple[float, float]]


def contours(shape: Shape) -> list[Contour] | None:
    """The polygons a freeform of straight lines draws, in EMU of the page (= None when the file draws no such shape)."""
    if shape.kind != "sp" or not CUSTOM.search(shape.xml):
        return None
    transform = TRANSFORM.search(shape.xml)
    attributes = transform.group(1) if transform else ""
    turned = TURN.search(attributes)
    if turned and int(turned.group(1)) % 21600000:
        return None
    mirrored = {axis: bool(pattern.search(attributes)) for axis, pattern in MIRRORED.items()}
    found: list[Contour] = []
    for header, body in PATH.findall(shape.xml):
        sizes = {axis: PATH_SIZE[axis].search(header) for axis in PATH_SIZE}
        scale_x = shape.width / int(sizes["w"].group(1)) if sizes["w"] and int(sizes["w"].group(1)) else 1.0
        scale_y = shape.height / int(sizes["h"].group(1)) if sizes["h"] and int(sizes["h"].group(1)) else 1.0
        contour: Contour = []
        for step, inner in STEP.findall(body):
            if step in CURVES:
                return None
            if step == "moveTo" and contour:
                found.append(contour)
                contour = []
            for x, y in POINT.findall(inner) if step in ("moveTo", "lnTo") else ():
                across, down = int(x) * scale_x, int(y) * scale_y
                contour.append((shape.left + (shape.width - across if mirrored["x"] else across),
                                shape.top + (shape.height - down if mirrored["y"] else down)))
        if contour:
            found.append(contour)
    return found or None


def covers(shape: Shape, x: int, y: int) -> bool:
    """Whether a point of the page lies on the shape: inside its polygon when it is a freeform, else inside its rectangle."""
    if not (shape.left <= x <= shape.right and shape.top <= y <= shape.bottom):
        return False
    drawn = contours(shape)
    if drawn is None:
        return True
    crossings = 0
    for contour in drawn:
        for (x0, y0), (x1, y1) in zip(contour, [*contour[1:], contour[0]]):
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                crossings += 1
    return crossings % 2 == 1

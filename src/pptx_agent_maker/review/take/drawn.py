"""A page of a deck read as the shapes it draws: each shape's name, words, box, picture and chart, and the rest of its XML.

呼ぶのは `apply.py` (= 取り込み)。図形の名前 (`pam:<印か部品の名前>:<位置>:<番号>`) は、PowerPoint が保存しても残る。
元の版と手直し版は、**名前の並びが同じなら、同じ並びの図形どうし**で結ぶ (= 人が足した・消した・並べ替えた頁は結ばない)。
結んだ図形のうち、**文・箱・絵・グラフの数だけが違い、残りの XML が同じ**物だけが、宣言の言葉で言い直せる直し
(= `placed.py`)。色や線のような残りが違う図形は、言い直せない。
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from dataclasses import dataclass

from lxml import etree

from ..._common.xml_part import load_part_text
from ...deck.pages.swap import EMBED, NS
from ...layout.parts.elements import name_tag

#: グラフの部品を読む時の名前空間 (= `c:` はグラフの部品、`r:` は頁の中の関係の id)
CHART_NS = {**NS, "c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}

#: 形を比べる前に落とすもの (= 保存のたびに PowerPoint が書き換える印と、文言そのもの)
UNSHAPE = (
    (re.compile(r"(<a:t\b[^>]*(?<!/)>).*?(</a:t>)", re.S), r"\1\2"),
    (re.compile(r'\s(?:dirty|err|lang|altLang|smtClean|smtId|noProof|bmk)="[^"]*"'), ""),
    (re.compile(r'\bid="\d+"'), 'id="#"'),
    (re.compile(r'name="([^"\d]+)\d+"'), r'name="\1#"'),
    (re.compile(r'r:(embed|link|id)="[^"]*"'), r'r:\1=""'),
    (re.compile(r"<(a|p):extLst>.*?</\1:extLst>", re.S), ""),
    (re.compile(r"<a:endParaRPr\b[^>]*/>"), ""),
    (re.compile(r"<a:endParaRPr\b.*?</a:endParaRPr>", re.S), ""),
)
#: 図形の箱 (= 位置と大きさ。別に持つので、残りの XML からは外す)
_BOX = re.compile(r"<(?:a|p):xfrm\b.*?</(?:a|p):xfrm>", re.S)
#: 図形を持つ要素 (= 頁の木の中の、図形 1 つに当たる物)
_SHAPES = tuple(f"{{{NS['p']}}}{tag}" for tag in ("sp", "pic", "graphicFrame", "cxnSp", "grpSp"))
#: 系列が持つ、項目と数の並び (= 棒・折れ線・円は `cat` と `val`、散布図は `xVal` と `yVal`、泡は `bubbleSize` も)
_SERIES_NUMBERS = ("cat", "val", "xVal", "yVal", "bubbleSize")


@dataclass(frozen=True)
class DrawnShape:
    """One shape of a page: what its name says, and what is in it."""

    name: str
    #: 名前が言う位置 (= 宣言の木の道。名前が道具の物でなければ、または位置が空なら空)
    where: str
    #: 文 (= `a:t` の run ごと)
    texts: tuple[str, ...]
    #: 位置と大きさ (左・上・幅・高さ)。持たなければ None
    box: tuple[int, int, int, int] | None
    #: 文・箱・絵・グラフの数を除いた残りの XML (= 色・線・書式)
    body: str
    #: 絵の中身 (= 絵でなければ空) と、素材の file の名前
    blob: bytes
    media: str
    #: グラフの、系列ごとの名・項目・数と、題の文 (= グラフでなければ空)
    chart: tuple


def plain(xml: str) -> str:
    """A part's XML with what a save rewrites, and the words, taken off (= to tell the shape of a page)."""
    for pattern, replacement in UNSHAPE:
        xml = pattern.sub(replacement, xml)
    return xml


def read_shapes(archive: zipfile.ZipFile, xml: str, target: dict[str, str]) -> tuple[DrawnShape, ...]:
    """Every shape of a slide, in the order the file draws them (= a group, then what is in it)."""
    root = load_part_text(xml.encode("utf-8"))
    tree = root.find("p:cSld/p:spTree", NS)
    return tuple(_shape(archive, element, target) for element in tree.iter(*_SHAPES))


def _shape(archive: zipfile.ZipFile, element, target: dict[str, str]) -> DrawnShape:
    group = element.tag == f"{{{NS['p']}}}grpSp"
    holder = _group_head(element) if group else element
    name = holder.find(".//p:cNvPr", NS).get("name", "")
    named = name_tag(name)
    body = _BOX.sub("", plain(etree.tostring(holder, encoding="unicode", with_tail=False)))
    blob, media = b"", ""
    pic = element.find(".//a:blip", NS) if element.tag == f"{{{NS['p']}}}pic" else None
    if pic is not None:
        media = target.get(pic.get(EMBED), "").rsplit("/", 1)[-1]
        blob = archive.read(f"ppt/media/{media}") if media else b""
    frame = element.find(".//c:chart", CHART_NS) if element.tag == f"{{{NS['p']}}}graphicFrame" else None
    texts = () if group else tuple(t.text or "" for t in element.iter(f"{{{NS['a']}}}t"))
    return DrawnShape(name, named.where if named else "", texts, _box(holder), body, blob, media,
                      chart_part(archive, frame, target) if frame is not None else ())


def _group_head(group):
    """A group's own properties, without the shapes in it (= they are read as shapes of their own)."""
    head = etree.Element(group.tag, nsmap=group.nsmap)
    for child in group:
        if child.tag in (f"{{{NS['p']}}}nvGrpSpPr", f"{{{NS['p']}}}grpSpPr"):
            head.append(etree.fromstring(etree.tostring(child)))
    return head


def _box(element) -> tuple[int, int, int, int] | None:
    """Where a shape stands and how big it is (= its own `xfrm`: a shape's, a frame's or a group's), None for one that has none."""
    for path in ("p:spPr/a:xfrm", "p:xfrm", "p:grpSpPr/a:xfrm"):
        frame = element.find(path, NS)
        if frame is None:
            continue
        offset, extent = frame.find("a:off", NS), frame.find("a:ext", NS)
        if offset is not None and extent is not None:
            return int(offset.get("x")), int(offset.get("y")), int(extent.get("cx")), int(extent.get("cy"))
    return None


def chart_part(archive: zipfile.ZipFile, chart, target: dict[str, str]) -> tuple:
    """What a chart holds that the declaration holds too: each series' name, categories and numbers, and the words of its titles (= the chart's and each axis's).

    書式 (色・線・軸・体裁) は宣言が持たず、PowerPoint は保存のたびに触っていないグラフも書き直す。
    部品の XML 全体を比べると、文を 1 字直しただけでグラフの在る頁が全部「直した」と読まれる。
    """
    name = posixpath.normpath(posixpath.join("ppt/slides", target.get(chart.get(f"{{{NS['r']}}}id"), "")))
    root = load_part_text(archive.read(name))
    series = tuple((_cached(one, "tx"), *(_cached(one, kind) for kind in _SERIES_NUMBERS))
                   for one in root.iterfind(".//c:ser", CHART_NS))
    titles = tuple("".join(title.itertext()) for title in root.iterfind(".//c:title", CHART_NS))
    return series, titles


def _cached(series, kind: str) -> tuple[str, ...]:
    """The values one series part (= its name `tx`, its `cat`, `val` ...) holds, in order (= empty when it has none)."""
    return tuple(value.text or "" for part in series.iterfind(f"c:{kind}", CHART_NS)
                 for value in part.iterfind(".//c:v", CHART_NS))

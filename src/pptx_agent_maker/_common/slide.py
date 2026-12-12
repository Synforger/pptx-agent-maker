"""Reading a built slide back out of the file.

宣言層は置く前に解くが、**複製と輸入で入ってきた頁は座標を誰も保証していない** ―
過去のデッキから来た頁は、その週の誰かが手で置いたもの。焼いたものを読み直す口が要る。

python-pptx を使わず XML を読むのは、`deck/` と同じ理由 (= 複製・輸入が部品を直に触るので、
検査も同じ層で見た方が、見ているものが 1 つになる)。
"""

from __future__ import annotations

import html
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

SHAPE = re.compile(r"<p:(sp|pic|graphicFrame)>(.*?)</p:\1>", re.S)
OFFSET = re.compile(r'<a:off x="(-?\d+)" y="(-?\d+)"/>')
EXTENT = re.compile(r'<a:ext cx="(\d+)" cy="(\d+)"/>')
RUN = re.compile(r"<a:r>(.*?)</a:r>", re.S)
SIZE = re.compile(r'<a:rPr[^>]*\bsz="(\d+)"')
# ⚠ 自己終了の <a:t/> を「開始タグ」と読むと、次の </a:t> まで飲んで XML ごと
# 中身として拾う (= 実物で 1 回踏んだ)。直前が / でない > だけを開始とみなす。
TEXT = re.compile(r"<a:t\b[^>]*(?<!/)>(.*?)</a:t>", re.S)
#: 文字を持てる図形 (= 位置を書いていない物も含む。プレースホルダは位置をレイアウトから継ぐ)
TEXT_SHAPE = re.compile(r"<p:sp>(.*?)</p:sp>", re.S)
TITLE_PLACEHOLDER = re.compile(r'<p:ph\b[^>]*\btype="(?:title|ctrTitle)"')
PARAGRAPH = re.compile(r"<a:p[ >](.*?)</a:p>", re.S)
LINE_BREAK = re.compile(r"<a:br\b(?:[^>]*/>|[^>]*>.*?</a:br>)", re.S)
#: 資料が「スライド開始番号」を自分で書いている時の、最初の頁に刷られる番号
FIRST_NUMBER = re.compile(r'<p:presentation\b[^>]*\bfirstSlideNum="(-?\d+)"')
RELATIONSHIP = re.compile(r"<Relationship\b[^>]*>")
RELATIONSHIP_ID = re.compile(r'\bId="([^"]+)"')
CHART_OF_SLIDE = re.compile(r'Target="[^"]*/charts/(chart\d+\.xml)"')
#: 頁の図形のうち、グラフの部品を指す枠 (= 指す先の関係の番号)
FRAME_OF_CHART = re.compile(r'<c:chart\b[^>]*\br:id="([^"]+)"')
#: グラフの部品が持つ文字の写し (= 項目名・系列名)。数の写し (`numCache`) は読まない
STRING_CACHE = re.compile(r"<c:str(?:Cache|Lit)>(.*?)</c:str(?:Cache|Lit)>", re.S)
CACHED_VALUE = re.compile(r"<c:v>(.*?)</c:v>", re.S)
#: グラフの字の大きさを決める物 (= 字の塊の既定 `c:txPr` の中の `defRPr`)。数の書式や項目名を持つ塊は run を持たない
CHART_TEXT_DEFAULTS = re.compile(r"<c:txPr>(.*?)</c:txPr>", re.S)
DEFAULT_RUN_SIZE = re.compile(r'<a:defRPr\b[^>]*\bsz="(\d+)"')
#: グラフの部品全体の字の既定 (= 部品の最後に書かれる `c:txPr`)。大きさと書体を書かない字はこれを継ぐ
CHART_WIDE_TEXT = re.compile(r"</c:chart>\s*<c:txPr>(.*?)</c:txPr>", re.S)
LATIN_FACE = re.compile(r'<a:latin\b[^>]*\btypeface="([^"]*)"')


@dataclass(frozen=True)
class Shape:
    """One shape as the file has it."""

    kind: str
    left: int
    top: int
    width: int
    height: int
    xml: str

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    def texts(self) -> list[str]:
        return [html.unescape(t) for t in TEXT.findall(self.xml)]

    def type_sizes(self) -> list[float]:
        """Point sizes written on runs that carry text.

        ⚠ 大きさを書いていない run は、レイアウトの既定を継ぐので**ここでは測れない**。
        測れないものを赤にしない (= 誤検出は「黙らせるためだけの直し」を書かせる)。
        """
        sizes: list[float] = []
        for body in RUN.findall(self.xml):
            if not html.unescape("".join(TEXT.findall(body))).strip():
                continue
            declared = SIZE.search(body)
            if declared:
                sizes.append(int(declared.group(1)) / 100)
        return sizes


@dataclass(frozen=True)
class BuiltSlide:
    """One page of a built deck."""

    number: int
    name: str
    xml: str
    #: この頁が乗るレイアウトの図形 (= ロゴ・頁番号・飾り)。読めなければ空
    beneath: tuple["Shape", ...] = ()
    #: そのレイアウトとマスターの XML (= 題の文字の大きさのように、図形の外に書かれる物を読む)
    under: tuple[str, ...] = ()
    #: この頁に載ったグラフの部品の XML (= 載っていなければ空)
    charts: tuple[str, ...] = ()
    #: `charts` の部品ごとに、頁の上でそれを指す枠 (= 並びは同じ。指す枠が頁に無ければ None)
    chart_frames: tuple["Shape | None", ...] = ()

    def shapes(self) -> list[Shape]:
        return shapes_in(self.xml)

    def texts(self) -> list[str]:
        return [html.unescape(t) for t in TEXT.findall(self.xml)]

    def lines(self) -> list[str]:
        """The words on the page, a line at a time, with the runs of a paragraph joined.

        ⚠ 1 語が太字の run の境で割れていても、1 行として読める (= `texts()` は run ごと)。
        段落の中の改行 (`<a:br/>`) は行を分ける。
        """
        return lines_of(self.xml)

    def chart_lines(self) -> list[str]:
        """The words inside the charts on the page: titles, axis names, item names and series names.

        絵の中の字と、グラフの下に付く表 (= 埋め込みの Excel) の中身は読まない。項目名は系列ごとに書かれるが、
        同じ語は 1 度だけ返す (= 数えるのは語で、書かれた回数ではない)。
        """
        return list(dict.fromkeys(line for chart in self.charts for line in chart_lines_of(chart)))

    def chart_sizes(self) -> list[float]:
        """The point sizes written for the words inside the charts on the page, each once (= what `type_floor` measures)."""
        return sorted(dict.fromkeys(size for chart in self.charts for size in chart_sizes_of(chart)))

    def chart_of(self, frame: "Shape") -> str | None:
        """The XML of the chart part a graphic frame of this page points at (= None for a frame that is not a chart)."""
        return next((chart for chart, held in zip(self.charts, self.chart_frames) if held == frame), None)

    def title(self) -> str | None:
        """The XML of the page's title placeholder, when it has one that says something.

        あるのは、テンプレートから複製した頁と、過去のデッキから輸入した頁、そして**題の枠を持つ
        レイアウトに乗った、宣言で組んだ頁** (= 題をその枠として書く)。題の枠の無いレイアウトに乗った
        宣言の頁には無い (= 文字の枠として置くので、どれが題かは焼いた file からは分からない)。
        """
        for body in TEXT_SHAPE.findall(self.xml):
            if TITLE_PLACEHOLDER.search(body) and "".join(TEXT.findall(body)).strip():
                return body
        return None

    def headline(self) -> str:
        """What the page is called, for a person reading a list: its title, else its largest words.

        題のプレースホルダを持たない頁 (= 道具が焼いた見本の表紙など) は、いちばん大きい文字を題と読む。
        """
        title = self.title()
        if title is not None:
            return html.unescape(" ".join(TEXT.findall(title))).strip()
        best, size = "", 0.0
        for body in TEXT_SHAPE.findall(self.xml):
            for run in RUN.findall(body):
                words = html.unescape("".join(TEXT.findall(run))).strip()
                declared = SIZE.search(run)
                if words and declared and int(declared.group(1)) / 100 > size:
                    best, size = html.unescape(" ".join(TEXT.findall(body))).strip(), int(declared.group(1)) / 100
        return best


def lines_of(xml: str) -> list[str]:
    """The words in one part's XML, a line at a time: the runs of a paragraph joined, a break starting a new line."""
    lines = (html.unescape("".join(TEXT.findall(line)))
             for body in PARAGRAPH.findall(xml) for line in LINE_BREAK.split(body))
    return [line for line in lines if line]


def chart_lines_of(xml: str) -> list[str]:
    """The words in one chart part: what its rich text says (= titles, axis names), then its item and series names."""
    cached = [html.unescape(value) for cache in STRING_CACHE.findall(xml) for value in CACHED_VALUE.findall(cache)]
    return [*lines_of(xml), *cached]


def chart_sizes_of(xml: str) -> list[float]:
    """The point sizes written for the words in one chart part: its runs that carry words, and the defaults of its text blocks.

    ⚠ 大きさを書いていない字は、部品全体の既定か PowerPoint の既定を継ぐので**ここでは測れない** (= `Shape.type_sizes` と同じ)。
    run の中の既定 (= 題の段落の `defRPr`) は、その run の大きさに負けるので数えない。
    """
    sizes = [int(declared.group(1)) / 100 for body in RUN.findall(xml)
             if html.unescape("".join(TEXT.findall(body))).strip() and (declared := SIZE.search(body))]
    sizes += [int(found) / 100 for block in CHART_TEXT_DEFAULTS.findall(xml) for found in DEFAULT_RUN_SIZE.findall(block)]
    return sizes


def chart_default_of(xml: str) -> tuple[float | None, str]:
    """The size (pt) and the face a chart part gives the words that say neither (= None and "" when it gives none)."""
    block = CHART_WIDE_TEXT.search(xml)
    if not block:
        return None, ""
    size, face = DEFAULT_RUN_SIZE.search(block.group(1)), LATIN_FACE.search(block.group(1))
    return (int(size.group(1)) / 100 if size else None), (face.group(1) if face else "")


def shapes_in(xml: str) -> list[Shape]:
    """Every placed shape in one part's XML."""
    found: list[Shape] = []
    for kind, body in SHAPE.findall(xml):
        offset, extent = OFFSET.search(body), EXTENT.search(body)
        if not (offset and extent):
            continue
        found.append(Shape(kind, int(offset.group(1)), int(offset.group(2)),
                           int(extent.group(1)), int(extent.group(2)), body))
    return found


def read(deck: Path) -> list[BuiltSlide]:
    """Every page of a built deck, in reading order."""
    deck = Path(deck)
    with zipfile.ZipFile(deck) as archive:
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
        rels = archive.read("ppt/_rels/presentation.xml.rels").decode("utf-8")
        file_of = dict(re.findall(r'Id="(rId\d+)"[^>]*Target="slides/(slide\d+\.xml)"', rels))
        order = [file_of[rid] for rid in re.findall(r'<p:sldId[^>]*r:id="(rId\d+)"', presentation)
                 if rid in file_of]
        pages = []
        for number, name in enumerate(order, start=1):
            under = _under(archive, name)
            pages.append(BuiltSlide(number, name, archive.read(f"ppt/slides/{name}").decode("utf-8"),
                                    tuple(shape for part in under for shape in shapes_in(part)), under,
                                    **_charts(archive, name)))
        return pages


def _charts(archive: zipfile.ZipFile, slide: str) -> dict[str, tuple]:
    """The chart parts a page points at, as XML, and the frame of the page that points at each (= both empty for none).

    ファイルが持たない部品は外す。部品を指す枠は、頁の関係 (= `rId`) と枠の `c:chart r:id` で結ぶ。
    """
    try:
        rels = archive.read(f"ppt/slides/_rels/{slide}.rels").decode("utf-8")
    except KeyError:
        return {"charts": (), "chart_frames": ()}
    names = set(archive.namelist())
    frames = {}
    for shape in shapes_in(archive.read(f"ppt/slides/{slide}").decode("utf-8")):
        found = FRAME_OF_CHART.search(shape.xml) if shape.kind == "graphicFrame" else None
        if found:
            frames[found.group(1)] = shape
    parts: dict[str, Shape | None] = {}
    for relationship in RELATIONSHIP.findall(rels):
        target, identity = CHART_OF_SLIDE.search(relationship), RELATIONSHIP_ID.search(relationship)
        if target and f"ppt/charts/{target.group(1)}" in names:
            parts.setdefault(target.group(1), frames.get(identity.group(1)) if identity else None)
    return {"charts": tuple(archive.read(f"ppt/charts/{chart}").decode("utf-8") for chart in parts),
            "chart_frames": tuple(parts.values())}


def _under(archive: zipfile.ZipFile, slide: str) -> tuple[str, ...]:
    """What the page sits on, as XML: its own layout, then that layout's master.

    ⚠ **頁ごとに別のレイアウトに乗る。**前の世代はレイアウトを全部混ぜて 1 つの
    「ロゴの位置」を決めていたので、レイアウトごとにロゴの位置が違うテンプレートでは
    見当違いの枠と比べていた。
    """
    parts: list[str] = []
    try:
        rels = archive.read(f"ppt/slides/_rels/{slide}.rels").decode("utf-8")
    except KeyError:
        return ()
    for layout in re.findall(r'Target="\.\./slideLayouts/(slideLayout\d+\.xml)"', rels):
        try:
            parts.append(archive.read(f"ppt/slideLayouts/{layout}").decode("utf-8"))
        except KeyError:
            continue
        try:
            layout_rels = archive.read(
                f"ppt/slideLayouts/_rels/{layout}.rels").decode("utf-8")
        except KeyError:
            continue
        for master in re.findall(r'Target="\.\./slideMasters/(slideMaster\d+\.xml)"',
                                 layout_rels):
            try:
                parts.append(archive.read(f"ppt/slideMasters/{master}").decode("utf-8"))
            except KeyError:
                continue
    return tuple(parts)


def slide_size(deck: Path) -> tuple[int, int]:
    """The deck's page size in EMU."""
    with zipfile.ZipFile(Path(deck)) as archive:
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
    match = re.search(r'<p:sldSz[^>]*cx="(\d+)"[^>]*cy="(\d+)"', presentation)
    if not match:
        raise ValueError("the deck does not declare a slide size")
    return int(match.group(1)), int(match.group(2))


def first_slide_number(deck: Path) -> int:
    """The number PowerPoint prints on the deck's first page (= `firstSlideNum`, 1 when the deck does not say).

    刷られる番号は `開始 + 頁の位置 - 1` で、隠した頁も数に入れる。開始が 0 の資料は、番号の無い表紙の次が 1 になる。
    """
    with zipfile.ZipFile(Path(deck)) as archive:
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
    said = FIRST_NUMBER.search(presentation)
    return int(said.group(1)) if said else 1

"""Everything that can be placed on a page, as data.

頁に積まれる物は全部ここの形で、焼く層 (= `write/`) はこの形だけを読む。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

from ..geometry import Rect, pt
from .scales import Scale


#: 図形の名前の頭 (= `pam:<印か部品の名前>:<位置>:<番号>`。人が付けた名前や、PowerPoint が付ける名前と見分ける)
TAG_HEAD = "pam"
#: 名前の区切り (= 印・部品の名前・位置は、これを含まない)
NAME_SEPARATOR = ":"
#: 重ねた部品の位置が通る鍵 (= 位置の中にこれが入っていれば、その図形は下の部品に重ねた物)
LAYERS_KEY = "layers"


@dataclass(frozen=True)
class Element:
    """Anything placed on the page. `rect` always came from dividing the frame.

    図形の名前は `shape_name` で、`pam:<印か部品の名前>:<位置>:<番号>`。**印** (`tag`) は、検査が書き出した pptx の上で
    見分ける要素の印 (= `"cell-part"`)。**部品の名前** (`part`) と **位置** (`where`) は、マスの部品を置く口
    (`core/rows.py` の `place_cell`) が、その部品が描いた要素全部に付ける (= 位置は宣言の木の道。`name_tag` が読む)。
    どれも空なら、名前の頭は要素の種類 (`kind`)、位置は空になる。
    """

    kind: str
    rect: Rect
    tag: str = field(default="", kw_only=True)
    part: str = field(default="", kw_only=True)
    where: str = field(default="", kw_only=True)

    def label(self) -> str:
        """What the name of this element's shapes starts with: its tag, else the part that drew it, else its kind."""
        return self.tag or self.part or self.kind


class ShapeName(NamedTuple):
    """What a shape's name says: the label (= a tag, a part's name or an element's kind), where in the declaration, and the number."""

    label: str
    where: str
    number: int

    @property
    def laid_over(self) -> bool:
        """Whether the shape belongs to a part laid over another one (= its place runs through `layers`)."""
        return LAYERS_KEY in self.where.split(".")


def shape_name(label: str, where: str, number: int) -> str:
    """The name a shape of an element is written with: `pam:<label>:<where>:<number>` (= its place among the page's elements, from 1)."""
    return NAME_SEPARATOR.join((TAG_HEAD, label, where, str(number)))


def name_tag(name: str) -> ShapeName | None:
    """The label, the place and the number a shape's name carries (= the parts of `shape_name`); None for a shape no element names."""
    head, *rest = name.split(NAME_SEPARATOR)
    if head != TAG_HEAD or len(rest) != 3 or not rest[0] or not rest[2].isdigit():
        return None
    return ShapeName(rest[0], rest[1], int(rest[2]))


@dataclass(frozen=True)
class Lead:
    """Words set in front of a text on its first line, in their own size and colour (= the small words beside a title).

    同じ段落の run として書く (= 別の枠に置かない)。大きさの違う字を別々の枠で縦の中央に揃えると、字の下の線
    (= ベースライン) が揃わない。道具は書体の縦の寸法を持たないので、揃えるのは描く側 (= PowerPoint) に任せる。
    `width` は字と、後に続く字との間の空きを足した幅で、段落のぶら下げの字下げになる (= 続く字の 1 行目はここから
    始まり、折れた行もここに揃う)。太字で置く。
    """

    text: str
    size: float
    colour: str
    width: int


@dataclass(frozen=True)
class Text(Element):
    text: str
    size: float
    colour: str
    bold: bool = False
    align: str = "left"
    #: この字だけの書体 (= 等幅の行)。空なら案件の書体
    family: str = ""
    #: 行ごとに「•」を付ける (= 段落の書式。折り返した行は点の分だけ字下げされる。`bullet_indent`)
    bullets: bool = False
    #: 字を枠の縦の中央に置く (= 書き出しが `anchor="ctr"` で書く)。字が 1 つだけのカードと札は、枠を箱の内側
    #: いっぱいに取ってこれで中央に置く ― 字の高さから枠の上端を計算すると、隣の箱と字の大きさが違う時に
    #: 上端が丸めの分だけずれる。種類で縦の寄せが決まる字 (= 帯・題・ラベルなど) は、これを使わない
    middle: bool = False
    #: 1 行目の頭に並べる字 (= 題の左の小さい字)。無ければ None
    lead: Lead | None = None


#: 文字の枠が上下に自分で取る余白 (= pptx の既定。左右は `Spacing.text_inset`)。字を縦の中央に置く側 (= `Page.boxes`)
#: と、枠を書く側 (= `write/pptx/`) が同じ値を使う。枠の上端から字の頭までの距離
TEXT_INSET_Y = 45720


def bullet_indent(size: float) -> int:
    """How far the words of a bullet stand in from the edge: one em, the bullet's own width and the gap after it.

    数える側 (= 折り返しの幅) と書く側 (= 段落の字下げ) が同じ値を使う。
    """
    return pt(size)


@dataclass(frozen=True)
class Fill(Element):
    colour: str
    #: 枠の色。空なら枠を引かない
    outline: str = ""
    dashed: bool = False
    #: 太い枠 (= 強調)
    heavy: bool = False
    #: 角を丸める (= 目次の章のカード)
    rounded: bool = False


@dataclass(frozen=True)
class Line(Element):
    """A line from one point to another: straight, or bent at right angles. `rect` is the box round everything it draws.

    ⚠ **矢印は線の端の形で描く。**プリセットの矢印の図形 1 つで PowerPoint が修復を言い出した実例が
    在る (= 流れ図の向きを字で置く理由)。直線の端に付ける矢じりは線の書式で、図形の種類を増やさない。
    """

    start: tuple[int, int]
    end: tuple[int, int]
    colour: str
    #: 終わりの端に矢じりを付ける
    arrow: bool = False
    #: 始まりと終わりの間の曲がり角 (= 順に。各点は**始まりからの (右, 下) の距離**で持つ ― 頁の本体を下げる時に
    #: 始まりと一緒に動く)。空なら真っすぐ。始まりから終わりまで、横と縦を交互に進む
    corners: tuple[tuple[int, int], ...] = ()
    #: 別の線と交わって、この線が跳び越す所 (= 始まりからの (右, 下) の距離。線の上の点)。空なら跳ばない
    hops: tuple[tuple[int, int], ...] = ()
    #: 跳び越しの半円の半径
    hop: int = 0
    #: 始まりと終わりが付く箱とその辺 (= 箱の矩形と、辺の番号 0 右・1 下・2 左・3 上)。辺の真ん中から出入りする
    #: 曲がる線だけが書く。人が箱を動かすと、線がその辺の接続点に付いて来る
    begins_on: tuple[Rect, int] | None = None
    ends_on: tuple[Rect, int] | None = None
    #: 点線 (= 構想の段の流れ)
    dashed: bool = False

    def points(self) -> list[tuple[int, int]]:
        """The line's points from the start to the end, corners included, on the slide."""
        x, y = self.start
        return [self.start, *((x + dx, y + dy) for dx, dy in self.corners), self.end]

    def hop_points(self) -> list[tuple[int, int]]:
        """Where the line hops, on the slide."""
        x, y = self.start
        return [(x + dx, y + dy) for dx, dy in self.hops]


@dataclass(frozen=True)
class Ellipse(Element):
    """A circle (or an ellipse) filling `rect`, its ground let through by `clear` (= 0 is solid)."""

    colour: str
    outline: str = ""
    #: 下の物が透けて見える割合 (= 重なった所が濃く見える)
    clear: float = 0.0


@dataclass(frozen=True)
class Polygon(Element):
    """A filled shape of straight edges through `points`, in order (= a curve is drawn as many short edges).

    `rect` is the box round the points. 点は頁の上の位置 (= 最後の点から最初の点へは自動で閉じる)。
    """

    points: tuple[tuple[int, int], ...]
    colour: str
    #: 枠の色。空なら枠を引かない
    outline: str = ""


@dataclass(frozen=True)
class Figure(Element):
    source: Path
    aspect: float
    #: 絵に渡した枠 (= 名を除いた残り。絵は縦横比を保ってこの中に置かれ、`rect` はその置かれた所)。アイコンは持たない
    frame: Rect | None = None


#: 意図して空けた表のセルに付ける印 (= セルの拡張 `a:ext` の `uri`)。同じ空でも、組んだ後に人が字を消したセルには付かない。
#: 組んだ資料に入るので、道具の名前を入れない (= 目次の木の名前空間 `urn:deck-outline:1` と同じ形)
BLANK_CELL = "urn:deck-cell:blank"


class Mark(str):
    """A status mark in a table cell (= a Harvey ball, or good / partly / bad): one character.

    文字のまま表を通るので、幅も高さもほかのセルと同じ数え方で測られ、寄せもほかのセルと同じ。
    印であることだけを型で持ち、置く時に、印の字形を持つ書体で書く。
    """


class Shade(str):
    """Words in a table cell that stand on a ground as deep as the cell says (= `level` quarters of the accent).

    印と同じく、字のまま表を通る (= 幅も高さもほかのセルと同じに測られる)。濃さだけを持ち、置く時に
    地の色と、その上で読める字の色が決まる。
    """

    level: int

    def __new__(cls, words: str, level: int) -> "Shade":
        cell = super().__new__(cls, words)
        cell.level = level
        return cell


@dataclass(frozen=True)
class Table(Element):
    rows: tuple[tuple[str, ...], ...]
    header: bool = True
    highlight: dict[tuple[int, int], str] = field(default_factory=dict)
    #: 列ごとの幅 (= 中身の長さで配る。空なら均等)
    widths: tuple[int, ...] = ()
    #: 状態の印が入っているセル (= 行, 列)
    marks: frozenset[tuple[int, int]] = frozenset()
    #: 地の濃さを言ったセル: (行, 列) → 4 分の幾つか (= 0 は持たない)
    shades: dict[tuple[int, int], int] = field(default_factory=dict)
    #: 全部の列をまたぐ区切りの行: 行 → (地の色, 字の色)。行の中身は、区切りの字だけの 1 つのセル
    bands: dict[int, tuple[str, str]] = field(default_factory=dict)
    #: 行ごとの高さ (= セルが部品を持つ表だけが書く。空なら、どの行も 1 段の高さで書き、PowerPoint が字の折れで伸ばす)
    heights: tuple[int, ...] = ()
    #: 値の列 (= 見出しの列を除く列) の字を中央に寄せる (= グラフの棒を揃えた表。棒と数字が縦に並ぶ)。偽なら左寄せ
    centre_values: bool = False
    #: 意図して空けたセル (= `Blank`): (行, 列)。書き出しが印 `BLANK_CELL` を付け、空のセルの検査が数えない
    blanks: frozenset[tuple[int, int]] = frozenset()
    #: 下のマスを自分に結合したセル: (行, 列) → 何行ぶんか (= 2 以上)。結合した側のセルは字も地も持たず、この表が言う
    spans: dict[tuple[int, int], int] = field(default_factory=dict)


@dataclass(frozen=True)
class Series:
    """One series of a chart, as it is drawn (= every colour and format already decided)."""

    name: str
    #: 項目ごとの値。None は「この項目には無い」(= 棒も数字も出ない)。点のグラフでは、点ごとの y
    values: tuple[float | None, ...]
    #: 塗りの色 (= 折れ線は線と点の色)。空なら描かない (= 滝グラフの、棒を浮かせるための台)
    colour: str = ""
    #: 項目ごとの塗り (= 1 つだけ目立たせる項目): (項目の番号, 色)
    points: tuple[tuple[int, str], ...] = ()
    #: 値の数字の書式 (= 表計算の書式)。空なら数字を出さない
    number_format: str = ""
    #: 値の数字の色。空ならグラフの字の色 (= 棒の中に置く数字は、地の上で読める方の色を書く)
    label_colour: str = ""
    #: 棒の枠の色。空なら枠を引かない (= 積み上げた段の境)
    outline: str = ""
    #: 点のグラフ (= `scatter`) の、点ごとの x (= `values` が y)。項目のグラフでは空
    xs: tuple[float, ...] = ()
    #: 点のグラフの、名前を付けた点の字 (= 点の横に置く言葉)。付けない点は持たない
    labels: tuple["Label", ...] = ()
    #: 点の印の大きさ (pt)。0 なら書き出す側の既定
    mark: float = 0
    #: この系列の描き方 (= `column` か `line`)。空ならグラフの描き方 (= 棒と折れ線を組み合わせたグラフだけが書く)
    kind: str = ""
    #: 右の第 2 の値の軸に載せる (= 軸の名前はグラフの `y2_title`)
    y2: bool = False
    #: 点ごとの誤差棒の長さ (= ± の幅)。1 つなら全部の点が同じ幅、項目と同じ数なら点ごと。空なら付けない
    error: tuple[float, ...] = ()
    #: 近似線の種類 (= `c:trendlineType` の値)。空なら引かない
    trend: str = ""
    #: 目標の線 (= 値が全部同じで、点も数字も持たない破線の折れ線。名前は凡例に出る)
    target: bool = False
    #: 泡のグラフ (= `bubble`) の、点ごとの大きさ (= 泡の面積。`values` が y、`xs` が x)。ほかのグラフでは空
    sizes: tuple[float, ...] = ()


@dataclass(frozen=True)
class Label:
    """Words set beside one point of a chart of points (= its name, and its numbers under it)."""

    #: 何番目の点か
    index: int
    #: 言葉。改行で行を分ける
    text: str
    #: 点の左に置く (= 右に置くと、グラフの縁を越える点)
    left: bool = False
    #: 言葉の大きさ (pt)。0 ならグラフの字と同じ
    size: float = 0


@dataclass(frozen=True)
class Callout:
    """A few words pointing at one point of a chart: where they sit, and the thin line to the point."""

    text: str
    words: Rect
    #: 言葉から点へ引く細い線。言葉が点のすぐそばに在れば要らない (= None)
    line: Rect | None = None
    #: 言葉の寄せ。点を指す言葉は点の真上 (= 中央)、項目の名前の下に添える 1 行は軸に揃える (= 右)
    align: str = "center"
    #: 言葉の大きさと色。0 と空はグラフの字と同じ (= 添え書きだけ、小さく灰にする)
    size: float = 0
    colour: str = ""


@dataclass(frozen=True)
class Pinned:
    """The plot of a chart held in one place, so where a point falls can be worked out beforehand.

    ふつうのグラフは、描く範囲も値の軸の目盛りも PowerPoint が決める (= 数字を直せば付いて動く)。
    注記を持つグラフだけは、言葉と線を点に合わせて置くので、両方を道具が決めて書き出す。
    """

    #: 描く範囲 (= 軸と凡例を除いた、棒や線の入る矩形)。グラフの枠に対する比で x, y, 幅, 高さ
    inner: tuple[float, float, float, float]
    #: 値の軸の端から端と、目盛りの間
    low: float
    high: float
    step: float
    #: 項目どうしの間 (= 棒 1 本の幅に対する百分率)
    gap: int = 150


@dataclass(frozen=True)
class Bands:
    """The two value axes of a chart with a second one, held so that each amount is drawn in a band of its own.

    左の軸の系列 (= 棒か最初の折れ線) は描く範囲の下の帯に、第 2 の軸の折れ線は上の帯に収まる (= 折れ線の数字が、
    棒やその数字に重ならない)。どちらの軸も、端から端と目盛りの間を道具が決めて書く。
    """

    #: 左の値の軸の端から端と、目盛りの間
    low: float
    high: float
    step: float
    #: 右の第 2 の値の軸の端から端と、目盛りの間
    second_low: float
    second_high: float
    second_step: float


@dataclass(frozen=True)
class Plane:
    """The plot of a chart of points held in one place, so where a point falls can be worked out beforehand.

    `Pinned` の、2 本とも値の軸のグラフ版 (= 点の横の言葉や、行ごとの言葉の場所を、道具が計算する)。
    """

    #: 描く範囲 (= 軸の字や凡例を除いた矩形)。グラフの枠に対する比で x, y, 幅, 高さ
    inner: tuple[float, float, float, float]
    #: 横の軸と縦の軸 (= 端から端と目盛りの間、対数か、数字の書式は、軸が持つ)
    x: Scale
    y: Scale
    #: 縦の軸を上から数える (= 最初の行が上)。横の軸の字は上に出る
    down: bool = False


#: グラフの描き方 (= 書き出すグラフの種類)。滝グラフは `stacked` で描く
PLOTS = ("bar", "column", "line", "stacked")


@dataclass(frozen=True)
class Chart(Element):
    """A chart a person can edit: its numbers travel inside the deck, and PowerPoint redraws from them."""

    #: 描き方 (= `bar`・`column`・`line`・`area`・`stacked_area`・`stacked`・`pie`・`donut`・`scatter`・`bubble`・
    #: `radar`・`histogram`)。棒と折れ線を
    #: 組み合わせたグラフは、ここが元の描き方で、違う系列は自分の `kind` を持つ
    plot: str = "column"
    categories: tuple[str, ...] = ()
    series: tuple[Series, ...] = ()
    #: グラフの中の字の大きさと色、軸の線の色
    size: float = 12
    colour: str = "000000"
    line: str = "000000"
    #: 凡例を出すか、値の軸 (= 目盛りの数字) を出すか
    legend: bool = False
    axis: bool = False
    #: グラフそのものの枠。注記を持つグラフは、`rect` のうち注記の言葉の場所を除いた残り (= 無ければ `rect`)
    frame: Rect | None = None
    pinned: Pinned | None = None
    callouts: tuple[Callout, ...] = ()
    #: 横の軸と縦の軸の名前 (= 単位も含む。横棒は値の軸が横)。空なら書かない
    x_title: str = ""
    y_title: str = ""
    #: 値の軸 (= 端から端と目盛りの間、対数か、数字の書式は、軸が持つ)。在れば値の軸と目盛りの線を出す
    #: (= 無ければ軸は PowerPoint が決め、目盛りの線は引かない)
    scale: Scale | None = None
    #: 点のグラフの目盛りの線の色。空なら線は引かない
    grid: str = ""
    #: 点のグラフの描く範囲と軸を道具が決めて書く時の値 (= 無ければ PowerPoint が決める)
    plane: Plane | None = None
    #: 右の第 2 の値の軸の名前 (= 単位も含む。`y2` の系列を持つグラフだけが書く)
    y2_title: str = ""
    #: 2 本の値の軸の範囲 (= 第 2 の軸を持つグラフだけ。無ければ描く側が決める)
    bands: Bands | None = None
    #: 表の列に揃えたグラフ (= `align_to`)。項目の名前を出さず、項目を区間の真ん中に置く (= `crossBetween` を
    #: `between` と書く)。描く範囲は `pinned` が持つ
    aligned: bool = False
    #: 100% に揃えて積む (= 積み上げの縦棒と積んだ面だけ。数字は書いた値のまま、棒の長さが割合)
    percent: bool = False


@dataclass(frozen=True)
class Bar(Element):
    """A shape that carries its own words: one shape, so a person can drag it whole."""

    text: str
    size: float
    colour: str
    #: 塗りの色。空なら塗らない
    fill: str = ""
    #: 枠の色。空なら枠を引かない
    outline: str = ""
    dashed: bool = False
    align: str = "center"
    bold: bool = False
    #: 形 (= `SHAPES`)。矩形のほかは、道のりの段の矢羽根と、人の声の吹き出し
    shape: str = "rect"
    #: 太い枠 (= 強調)
    heavy: bool = False
    #: 文字の左に空ける幅 (= 名前の前に置いたアイコンのぶん)
    lead: int = 0
    #: 文字を図形の上端から置く時の、字の帯の高さ (= 上の余白の下から。図形の下に段を持つ棒)。None は縦の真ん中
    words: int | None = None


#: 文字を持つ図形の形。`home` は左が平らで右が尖る矢羽根 (= 道のりの最初の段)、`chevron` は
#: 左が切り欠かれて右が尖る矢羽根 (= 2 段目から)
SHAPES = ("rect", "home", "chevron", "voice")


@dataclass(frozen=True)
class Diamond(Element):
    """A point in time. `rect` is the square the diamond sits in."""

    colour: str


@dataclass(frozen=True)
class Tick(Element):
    """A point in time that is done. `rect` is the square the tick sits in."""

    colour: str

"""The one shape a part a cell of `compose` holds has, and the table the parts are registered in.

**部品 1 つ = `cells/` の file 1 本と、`cells/__init__.py` の登録 1 行。**組み方 (= `core/rows.py`) は部品の名前を
知らず、ここの口だけを呼ぶ。部品の名前ごとに if を足していく形だった間は、部品を 1 つ足すたびに、高さを測る所・
置く所・読みの検査の 3 か所を直すことになった。

呼ぶのは組み方 (`core/rows.py`)・頁の凡例の数え方 (`core/frame.py`)・部品の展開 (`project/files/recipes.py`)。
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, NamedTuple, Protocol

from ...geometry import Rect
from ...parts.page import Page
from .read import Spec


@dataclass(frozen=True)
class PartTraits:
    """What the way rows are laid out has to know of a part, beyond what it reads and draws.

    `keeps_height` = 自分の高さのままマスに置かれ、`valign` で縦の位置を選べる。`stops_short` = 段が自分の高さより
    低い時に止める (= 切り詰めて置くと字が箱からはみ出す)。`narrows` = 格子の幅の探索で細くできる (= 字を折る・
    並べる部品。ほかは渡された幅を使う)。`fills_cell` = 頁の高さを使う資料で、置かれたマスの高さを使い切る。
    `obstacle_is_drawn` = 矢印のよけ先を、マスでなく描いた箱にする (= 箱の余りは空きとして横切れる)。
    `aligns_beside` = 同じ段のカードに、字をこの部品の見出しと同じ上端から置かせる (= 見出しどうしが同じ高さに並ぶ)。
    `called_bare` = 濃い地の箱の中に直に置いた時に、止める文が呼ぶ名前 (= "" は部品の名前)。
    `grounds_inside` = 中の段が、部品の描く箱の地の上に在る (= カード・入れ物。中の字はその箱の地で読む)。中の段を
    持ち、これが偽の部品は、自分では何も描かない (= 入れ子の段。中の段は外の地の上に在る)。
    """

    keeps_height: bool = False
    stops_short: bool = False
    narrows: bool = False
    fills_cell: bool = False
    obstacle_is_drawn: bool = False
    aligns_beside: bool = False
    called_bare: str = ""
    grounds_inside: bool = False


class LaidCell(NamedTuple):
    """One cell of the page as it is laid: its id, its rect, whether it holds nothing, and the frame its part drew.

    頁の組み方が、置いたマスごとに 1 つ足す (= 頁のマスの並び。入れ子の段の中のマスも足す)。`drawn` は部品が描いた
    枠で、矢印 (`links`) が付き、後から描く部品が id で引く (= `core/rows.py` の `drawn_frame`)。描く前と、マスその
    ものに描いた部品では、マスの矩形。
    """

    cell_id: str | None
    rect: Rect
    blank: bool
    drawn: Rect


@dataclass(frozen=True)
class Room:
    """How a part is placed in its cell: what the row around it is, and where a part of its own height stands.

    `own_row` = 段が中身の言葉ぶんの高さの段か (= その段のカードは段の高さに揃える)。`by_panel` = 同じ段に入れ物が
    在るか (= カードの字を入れ物の見出しと同じ上端から置く)。`seen` = 頁のマスの並び (= 入れ子の段が自分のマスを
    足す。`links` が読み、後から描く部品が描いた枠を id で引く)。`stood` = 自分の高さを持つ部品が立つ矩形 (= マスの
    中の `valign` の位置。高さを持たない部品にはマスそのもの)。`floor` = マスを含む段の並びの枠の下端 (= 下に続く物の
    読み方が、置いた所からここまでを使う)。
    """

    own_row: bool
    by_panel: bool
    seen: list[LaidCell]
    stood: Rect
    floor: int


class Part(Protocol):
    """A thing one cell holds: the key that names it, the keys only it reads, how it is read, measured and drawn.

    口のうち `fit`・`natural_width`・`aligns_beside`・`blank`・`own_ground`・`inner_rows`・`with_inner_rows` と `keys`・`traits` は、
    書かなければここの物 (= 空にならない・自分の地を持たない・中に段を持たない) を継ぐ。止める文には、どのマスかの
    前置き (`what`) を付けない (= 組み方が 1 か所で付ける)。
    """

    #: 宣言の鍵 (= マスに `card = …` と書く名前)
    name: str
    #: マスの中で、この部品だけが読む鍵と、ほかの部品のマスに書かれた時に止める文の述語
    #: (= "belongs to a figure"。文は「`<鍵>` <述語>, and this cell holds <部品>」)
    keys: Mapping[str, str] = MappingProxyType({})
    traits: PartTraits = PartTraits()

    def read(self, spec: Spec, cell: dict, what: str) -> Any:
        """What the cell wrote for this part, checked; a mistake is a PageTypeError.

        測る前に止める物だけをここで確かめる。描く時にだけ読む部品 (= グラフ・輪・型) は、書かれた物をそのまま返す
        (= 確かめは描く時)。
        """
        ...

    def measure(self, page: Page, spec: Spec, read: Any, width: int, what: str) -> int | None:
        """How tall the part is for its own words at `width`; None when it takes whatever height it is given."""
        return None

    def fit(self, page: Page, spec: Spec, read: Any, width: int, what: str) -> int | None:
        """The height a part that takes the height it is given asks for at `width`, only when its width decides one.

        渡された高さを使う部品が、幅から決まる高さを持つ時だけ書く (= 絵は幅 ÷ 縦横比)。既定は None。読むのは、
        残りの高さを配れない箱 (= 流れ図のノード) の中の段だけ。
        """
        return None

    def floor(self, page: Page, spec: Spec, read: Any, width: int, what: str) -> int | None:
        """The lowest a part that takes the height it is given stands at `width`, None for a part with no floor.

        幅から高さが決まる部品 (= `fit` を書く部品) のうち、これより低くなると止まる物が書く (= 絵は `figure_floor` と名の
        分。入れ子の段はその合計)。残りを比で分ける組み方 (`core/rows.py` の `_by_fit`) は、段をこの高さより低く配らない。
        書かない部品は、どこまでも縮む物として数える。
        """
        return None

    def least(self, page: Page, spec: Spec, read: Any, width: int, what: str) -> int | None:
        """The lowest a part of its own height can be brought when its row does not fit, None for a part that is not brought down.

        自分の高さを持つ部品のうち、中の絵を縮められる箱 (= `fit` を書いたカード) と、その箱を持つ入れ子の段だけが書く
        (= 字と自分の高さの段と、絵に 0 を配った時の高さ)。入らない時、組み方 (`core/rows.py` の `stack`) が、高さと下限の
        差の比で配って縮める。書かない部品は縮めない。
        """
        return None

    def overflow_hint(self, page: Page, spec: Spec, read: Any, width: int, what: str) -> str | None:
        """What to say after the stop of a part of its own height that does not fit its row, so the one who writes it knows what to cut.

        書かなければ None (= 高さの数字だけを言う)。一覧のように、行の数や折れた行が高さを決める部品が、数えた中身を言う
        (= `place_cell` が、止める文の後ろに付ける)。
        """
        return None

    def natural_width(self, page: Page, spec: Spec, read: Any, what: str) -> int | None:
        """The width the part takes for its own words when its cell says `weight = "content"`; None for a part that has none.

        字を持つ部品 (= 文章) だけが書く。中身の一番長い行が折れずに入る幅で、書かない部品のマスに `weight = "content"`
        を書けば、組み方が止める。
        """
        return None

    def draw(self, page: Page, spec: Spec, read: Any, rect: Rect, what: str, room: Room) -> Rect | None:
        """Draw the part in its cell `rect`; the box drawn, where an arrow ends (= None when that is the cell itself)."""
        ...

    def aligns_beside(self, read: Any) -> bool:
        """Whether the cards beside this part in its row set their words from the top, level with its heading.

        既定は性質の `aligns_beside` (= 入れ物は常に)。中身で決まる部品 (= 段を持つ時だけ字を上に置くカード) が書く。
        """
        return self.traits.aligns_beside

    def blank(self, read: Any) -> bool:
        """Whether the cell holds nothing to see (= space a link may cross, and words may stand over)."""
        return False

    def own_ground(self, read: Any) -> bool:
        """Whether the part reads on a deep ground it stands on straight (= it has a ground of its own, or no words)."""
        return False

    def inner_rows(self, cell: dict) -> list[list]:
        """The rows the cell holds inside this part, as written: one list of rows for each box that holds some.

        箱を 1 つ持つ部品 (= カード・入れ物・入れ子の段) は 1 つの並びを返す。段を持たない箱と、並びでない書き方は
        数えない (= 何も持たなければ [])。
        """
        return []

    def with_inner_rows(self, cell: dict, rows: list[list]) -> dict:
        """A copy of the cell with the rows inside this part replaced, box by box (= the pair of `inner_rows`)."""
        return cell


#: 登録した部品 (= 名前から部品。並びは登録の順で、止める文の部品の並びはこの順から作る)
PARTS: dict[str, Part] = {}


def register(part: Part) -> Part:
    """Add a part to the table a cell is read with (= `cells/__init__.py` calls it, once a part)."""
    PARTS[part.name] = part
    return part


def holding(cell: dict) -> list[Part]:
    """Every part a cell names, in the order they are registered (= more than one is a mistake the layout says)."""
    return [part for part in PARTS.values() if part.name in cell]


def held(cell: dict) -> Part:
    """The part a cell holds, for a cell the layout has read already (= it holds exactly one)."""
    return next(part for part in PARTS.values() if part.name in cell)

"""The one shape a part a cell of `compose` holds has, and the table the parts are registered in.

**部品 1 つ = `cells/` の file 1 本と、`cells/__init__.py` の登録 1 行。**組み方 (= `core/rows.py`) は部品の名前を
知らず、ここの口だけを呼ぶ。部品の名前ごとに if を足していく形だった間は、部品を 1 つ足すたびに、高さを測る所・
置く所・読みの検査の 3 か所を直すことになった。

呼ぶのは組み方 (`core/rows.py`)・頁の凡例の数え方 (`core/frame.py`)・部品の展開 (`project/files/recipes.py`)。
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Mapping, Protocol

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
    """

    keeps_height: bool = False
    stops_short: bool = False
    narrows: bool = False
    fills_cell: bool = False
    obstacle_is_drawn: bool = False
    aligns_beside: bool = False
    called_bare: str = ""


@dataclass(frozen=True)
class Room:
    """How a part is placed in its cell: what the row around it is, and where a part of its own height stands.

    `own_row` = 段が中身の言葉ぶんの高さの段か (= その段のカードは段の高さに揃える)。`by_panel` = 同じ段に入れ物が
    在るか (= カードの字を入れ物の見出しと同じ上端から置く)。`seen` = 頁のマスの並び (= 入れ子の段が自分のマスを
    足す。`links` が読む)。`stood` = 自分の高さを持つ部品が立つ矩形 (= マスの中の `valign` の位置。高さを持たない
    部品にはマスそのもの)。
    """

    own_row: bool
    by_panel: bool
    seen: list
    stood: Rect


class Part(Protocol):
    """A thing one cell holds: the key that names it, the keys only it reads, how it is read, measured and drawn.

    口のうち `fit`・`aligns_beside`・`blank`・`own_ground`・`inner_rows`・`with_inner_rows` と `keys`・`traits` は、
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

    def inner_rows(self, cell: dict) -> list:
        """The rows the cell holds inside this part, as written (= [] when none, or when they are not a list)."""
        return []

    def with_inner_rows(self, cell: dict, rows: list) -> dict:
        """A copy of the cell with the rows inside this part replaced (= the pair of `inner_rows`)."""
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

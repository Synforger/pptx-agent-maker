"""The body written as rows of cells, nested as deep as it needs: `compose`.

**型は組み方の短縮形で、組み方そのものではない。**型だけで頁を組んでいた間は、型が想定して
いない組み方 (= 上に目標を 1 枚、下に柱を 2 枚) を書くたびに道具を直すことになり、直すまでは
指定の方を曲げて組んでいた。ここでは本体を**段 (= 上から下) とマス (= 左から右)** の入れ子で
書き、マスには部品を 1 つ置く。部品は今の型そのものも含む (= 線表を 1 マスに丸ごと入れる)。

守っているものは型の頁と同じ 3 つ:

* **座標を書く口は無い** ― 段とマスは枠を割るだけなので、頁からはみ出すことも、物どうしが
  重なることも、割り方の上で起きない
* **大きさと色は `layout/tokens/` の 1 か所から** ― 段とマスの間も、決まった間隔しか取れない
* **知らないキーは拒む** ― どの段のどのマスかを付けて言う

高さの決まり:

* カード・表・文章・要点だけの段は、**中身の言葉ぶんの高さ**になる (= 頁の高さを配らない)。
  同じ段のカードは、その段で一番高いカードに揃う
* 絵や型の入った段、`weight` を書いた段は、**残りの高さを `weight` の比で分け合う**
* そういう段の中に置いたカードや文章は、自分の高さのまま上に寄る
* **頁の高さを使う資料** (= `[theme] box_height = "page"`) では、カードを持つ段は、残りを取る段が無ければ、
  **残りの高さを等しく受ける** (= 字の分の高さに足す。字の多い段は字の少ない段より高いまま)。絵や型の段と
  `weight` を書いた段が残りを取るなら、カードの段は字の分のまま。カードは、置かれたマスの高さを使い切る。
  文章・表・要点は、自分の高さのまま上に寄る
* 自分の高さを持つ部品 (= 文章・表・要点・声・木・凡例と、図のマスの絵) がマスより低い時は、`valign`
  (= `"top"` `"middle"` `"bottom"`。書かなければ上端) で縦の位置を決める。表のような頁で、行の名前の文字を
  同じ段のカードの字と同じ高さに並べる時に使う。カードと入れ物はマスの高さを使い切るので書けない
* 図のマスの `inset` (= cm) は、絵の左右に取る内側の余白 (= 書かなければ 0 で、絵はマスの横幅いっぱい)。
  隣のマスとの間は変えずに、絵だけを細くする
* 表のマスの `table_columns = [1, 2, 2]` (= 列の数と同じ数の比。格子の `columns` と同じ読み方) は、列の幅を字の量でなく
  その比で割る。1 つの表を区切りごとに 2 つのマスに割った時に、上と下の列を揃える
* 同じ段のマスとマスの間は使い方の `gap_x`、段と段の間は `gap_y` (= 書かなければどちらも `gap_m`)。
  横の間だけ広げ、縦は詰める頁に使う。入れ物の中の段とマスも同じ 2 つを使う
* **空の文章 (`text = ""`) のマスは高さを取らない** (= 段の高さは同じ段のほかのマスで決まる。段の全部が空なら 0)。
  何も描かず、矢印が横切れる空きになる
* **入れ物 (`panel`)** は、中の段を同じ決まりで割る (= 中は自分の段とマスの入れ子)。入れ物の高さは、
  見出しの分と中の段の高さの合計。中に絵や型の段が在れば、入れ物は残りを取る。頁の高さを使う資料では、
  入れ物もカードと同じに、置かれたマスの高さを使い切り、中のカードはその中の高さを使う
* **入れ物と同じ段のカード**は、字を入れ物の見出しと同じ上端から置く (= `outlined` の資料でも縦の中央に置かない。
  見出しどうしが同じ高さに並ぶ)
* 残りを分け合う段の中で高さが足りずに止まった時は、外の段が取っている高さも言う (= 動かせるのはそちら)

格子 (= `grid`) の頁は、本体を段でなく**格子**で組む (= 部門をまたぐ流れ図のように、段のマスでは書けない並び):

* `grid = { columns = [1, 3, 3], rows = [1, 1] }` が列と行の幅と高さの比 (= `weight` と同じ読み方。本体を比で
  分け合い、列の間は `gap_x`、行の間は `gap_y`)
* マスは `[[cells]]`。`at = [行, 列]` (= 1 から) と `span = [行の数, 列の数]` (= 書かなければ `[1, 1]`) が格子の
  どこを覆うか。中に置ける物は段のマスと同じ。マスどうしが重なれば、どのマスとどのマスかを言って止める。
  マスの中身 (= 箱・文字・表・凡例のどれも) は、覆う範囲の四方から同じ幅 (= `gap_m` の半分) だけ内側に置く。
  **箱 (= カードと入れ物) はそこを使い切り、文章・表・要点は自分の高さのまま上に寄る** (= 行をまたぐ箱は、
  またぐどの行の箱とも向き合うので、矢印が引ける。隣り合う箱の間は、その幅の 2 つ分と列や行の間)
* 背景は `[[backdrops]]` (= `at`・`span`・`tone`)。覆う範囲いっぱいの地 (= 内側に寄せない) を、マスより下の層に敷く。
  背景どうしは重ねられない
* 格子のマスは、中に格子を持てる (= `grid` と `cells` と任意の `backdrops`。`cells/grid.py`)。入れ子は 2 段まで
* `rows` と `grid` は同じ頁に書けない。`cells` は `grid` と対で書く。`backdrops` は格子の頁では `at`・`span` で
  覆う範囲を、段の頁では `from`・`to` で覆う段を書く (= 段の頁の背景は `core/rows.py` の `stack`)
* マスの中身が入らずに止まる時は、止まる文の終わりに**入る `columns` の比を 1 組**添える (= `columns = [1.2, 1, 0.8] fits`)。
  書いた比に近く、頁の写しで組み直して入ることを確かめた物だけを言う。見つからない時は、そう言う (= 行・字・中身の側を直す)

マスの `legend = true` は、その頁で使った地の名前の凡例 (= 頁の下の凡例と同じ中身) を、そのマスの中に縦に
並べる。1 つの頁に 1 つまで。そのマスを持つ頁は、頁の下の凡例を出さない。

頁の `dotted_legend = "構想の流れ"` は、点線 (= `tentative = true` の矢印かカード) の意味。書けば、凡例の
終わりに点線の見本とその言葉を 1 項足す (= 見本の線は、矢印の点線と同じ色と太さ。頁の下でもマスの中でも同じ)。
点線の無い頁と、凡例の出ない頁に書いたら止める。書かなければ今までのまま。

⚠ **この型は図を要る頁として扱う** (= 図解を 1 つも持たない頁は組めない)。図を要らないのは、目次 (`agenda`) と、頼んだ人が
図は要らないと言った頁 (= `no_figure` にその言葉を書く) だけ。カードだけで組む頁 (= 目標と柱) は、`no_figure` に書く。
型を `compose` の段への展開として登録する時 (= `expansion`) は、その型の登録の `figure` がそのまま頁の規則になる
(= 展開しても、図の規則は変わらない)。

ここに在るのは頁の型の登録・型の展開の登録 (`expansion`)・`links` だけ。段とマスの組み方は `core/rows.py`、マスに置ける部品は `cells/` に
1 file ずつ (= 部品の口は `core/part.py`)。
"""

from __future__ import annotations

from typing import Callable, Iterable

from ...geometry import Rect
from ...parts.page import Page
from .. import cells  # noqa: F401 (= 読むと、マスに置ける部品が登録される)
from ..core.frame import legend_cells
from ..core.read import Spec
from ..core.registry import OWNS, PageTypeError, register
from ..core.grid import lay_grid
from ..core.rows import stack
from . import arrange


@register("compose", needs=[], takes=["rows", "grid", "cells", "backdrops", "links", "dotted_legend", "detour"])
def _compose(page: Page, spec: Spec, area: Rect) -> None:
    """Rows top to bottom (or cells on a grid), cells left to right, one part in each cell (or more rows); then the links."""
    gridded = _way(spec)
    if legend_cells(spec) > 1:
        raise PageTypeError("compose: two cells hold the legend — `legend = true` is on one cell of a page")
    seen: list[tuple[str | None, Rect, bool, Rect]] = []   # (= id, the cell, holds nothing, where an arrow ends)
    if gridded:
        lay_grid(page, spec, area, seen)
    else:
        stack(page, spec, spec.get("rows"), area, "compose", seen, backdrops=spec.get("backdrops"))
    named: dict[str, Rect] = {}
    for name, _cell, _blank, ends in seen:
        if name is None:
            continue
        if name in named:
            raise PageTypeError(f"compose: two cells have the id {name!r} — an id names one cell")
        named[name] = ends
    if spec.get("links") is not None:
        arrange.links(page, spec, spec.get("links"), named, [cell for _name, cell, _blank, _ends in seen],
                      [cell for _name, cell, blank, _ends in seen if blank], "compose")


def expansion(name: str, *, needs: Iterable[str], takes: Iterable[str] = (), figure: bool,
              owns: Iterable[str] = ()) -> Callable[[Callable[[Spec], dict]], Callable[[Spec], dict]]:
    """Register a page type as a short way to write a `compose` page: what the page wrote, turned into rows, laid out as `compose`.

    受け取る関数は、頁が書いた物 (`Spec`) から `compose` の宣言 (= `rows` か `grid` と `cells`) を返す。型は自分の鍵 (`needs`・
    `takes`) と、図の規則 (`figure`。書き落とさないよう必須) を持ち、組むのは `compose` の道 1 本。カード・表・読み方・要点は、
    どの型でも頁の共通の処理が先に置くので、返す宣言には入れない。`owns` は、頁の下に続く物 (= `table`・`points`・`note`) の
    うち、型が自分の段に置く物 (= 頁は置かない。表が本体の `board`)。
    """
    def decorate(expand: Callable[[Spec], dict]) -> Callable[[Spec], dict]:
        def filler(page: Page, spec: Spec, area: Rect) -> None:
            _compose(page, Spec(expand(spec), spec.asset, spec.aspect, spec.theme), area)

        register(name, needs=needs, takes=takes, figure=figure)(filler)
        OWNS[name] = frozenset(owns)
        return expand

    return decorate


def _way(spec: Spec) -> bool:
    """Whether the body is laid out on a grid (= otherwise in rows); a page writes one way, whole."""
    rows, grid = "rows" in spec.data, "grid" in spec.data
    if rows and grid:
        raise PageTypeError("compose: `rows` and `grid` are two ways to lay out the body — a page writes one: "
                            "rows of cells, or cells on a grid")
    if "cells" in spec.data and not grid:
        raise PageTypeError("compose: `cells` are placed on a grid — write `grid = { columns = [1, 1], "
                            "rows = [1, 1] }`, or write the body as rows")
    if grid and "cells" not in spec.data:
        raise PageTypeError("compose: `grid` is filled by `cells` — write [[cells]], each with its `at` (= [row, column])")
    if not rows and not grid:
        raise PageTypeError("compose: missing rows — this type is not that page without it "
                            "(= or a `grid` with its `cells`)")
    return grid

"""A chart drawn from its numbers, which a person can still edit in PowerPoint: `chart`.

**伝えたいことが図を決める。**比べるなら棒、移り変わりなら折れ線 (= 量の積み重なりなら面)、内訳なら積み上げ、
1 つの全体の割合なら円かドーナツ、増減の積み重ねなら滝グラフ、2 つの量の関係なら点 (= 散布図)、区分ごとの分布を
1 件ずつ見せるなら点の列 (= `strip`)、同じ項目の 2 つの量なら棒と折れ線を 2 本の値の軸で ― これで足りる。絵で貼ったグラフは、数字が 1 つ変わるたびに描き直しになり、渡した先では誰も直せない。ここで書くグラフは
数字を deck の中に持ち、PowerPoint の「データの編集」で直せる。

見た目は決まっている (= 頁が選べるのは、どの 1 つを目立たせるかだけ):

* **目を集めるのは 1 つ。**`highlight` に書いた系列か項目だけが差し色で、ほかは灰
* **値の数字は棒に付ける。**目盛りの線は引かず、数字を付けたグラフは値の軸も出さない
  (= 同じ数を 2 度見せない)。`labels = false` なら数字を付けず、値の軸が出る
* **値の軸を隠したグラフは、0 から立つ** (= 棒の高さが値の比になる。近い値ばかりのグラフで、描く側の自動が
  下限を 0 より上に取り、軸が見えないまま棒の比が値の比と食い違った)
* **値の軸の範囲を書いたグラフ (= `scale`) だけは、値の軸と目盛りの線を出す** (= 数字は棒に付けたまま)。
  5 段階の評価のように、読み手が「どの範囲のどこか」を目で測るグラフ。下限が 0 でない時は棒が途中から立つので、
  それが分かるよう軸は必ず出る
* **項目ごとの数が 1 桁から 4 桁に広がる比べは、値の軸を対数にする** (= `axis = "log"` と `ticks`。点の列と同じ
  書き方。横棒と縦棒だけ)。対数の軸に 0 は無いので、棒は軸のいちばん小さい目盛りから立ち、範囲の外の値と 0 以下の
  値は止める。値の軸と目盛りの線は、`scale` を書いたグラフと同じに出る
* **凡例は系列が 2 つ以上の時だけ**
* **軸の名前は `x` (= 横の軸) と `y` (= 縦の軸) に、単位も含めて書く** (= 横棒は値の軸が横)。値の数字を棒に
  付けて値の軸を隠したグラフでも、名前だけは出る。値の軸の名前が無いグラフは、検査 `unnamed_axis` が知らせる
* **負の値を持つグラフは、項目の名前を軸の外側の端に置く** (= 0 の所に置くと、負の棒と数字が名前に重なる。
  0 の線は引いたまま)
* 字の大きさは本文の大きさ、書体は頁と同じ

数は manifest に書くか、素材の folder の CSV から読む (= `data = "x.csv"`。1 列目が項目、2 列目からが
系列、1 行目が系列の名前)。

小さな棒だけを並べる図 (= `bare`) は数字も値の軸も出さず、棒と項目の名前だけを描く。横棒は、項目の名前の下に
1 行の説明 (= `notes`) を添えられる。

点のグラフ (= `scatter`) だけは数の形が違う ― 項目を持たず、系列は点 (= x と y の 1 組) の集まり。軸が何かを
言わない散布図は読めないので、軸の名前 (= `x` と `y`) を必ず書く。CSV は 1 列目が x、2 列目からが系列の y。

グラフの 1 点を指す注記は `callouts` に、**どの項目のどの系列か**で書く (= 座標は書かない)。点の位置は
道具が計算し、言葉をグラフの外 (= 縦のグラフは上、横棒は右) に、細い線を点まで置く。そのために、
注記を持つグラフだけは、描く範囲と値の軸を道具が決めて書き出す。

散布図の点は名前を持てる (= `[x, y, "名前"]`。点の横に名前と数字が出る) し、`grid` で薄い格子を引ける。点の列
(= `strip`) は行ごとに点を並べる ― 横は対数の軸、行の名前は左、説明 (= `notes`) は右。名前の付いた散布図と点の列は、
言葉を点に合わせて置くために、描く範囲と軸を道具が決めて書き出す。

**組み合わせてよいのは、同じ項目について 2 つの量を見せる時だけ (= 量と率・件数と累計)。2 つの量は、それぞれの
軸に名前と単位を持つ。**縦棒か折れ線のグラフの系列に、描き方 (= `kind = "column"` か `"line"`) と、右の第 2 の
値の軸に載せるか (= `on = "y2"`。載せられるのは折れ線だけ ― 縦棒を 2 本の軸に載せると重なる) を書く。第 2 の軸の
名前はグラフの `y2` (= `x`・`y` と同じ読み方)。描き方を混ぜたグラフは第 2 の軸を持ち、第 2 の軸は値の数字を
付けていても目盛りを出す (= 2 つの尺度を目で分ける)。2 本の軸の範囲は道具が決め、左の軸の系列を描く範囲の
下の帯に、第 2 の軸の折れ線を上の帯に置く (= 折れ線の数字が棒に重ならない。`bands`)。系列は自分の `unit` を持てる (= 書かなければグラフの
`unit`)。第 2 の軸を持つグラフは `scale`・`axis`・`ticks`・`callouts`・`notes` を書けない (= どちらの軸の話か
決まらない)。CSV (= `data`) には描き方と軸を書く所が無いので、組み合わせは manifest に系列を書く。数は 1 つの
埋め込みの表に全部の系列が入り、PowerPoint で直せる。

円とドーナツ (= `pie`・`donut`) は系列が 1 つで、項目が切れ目。切れ目に項目の名前と割合 (%) が付き (= 円は外、
ドーナツは輪の上)、凡例は出さない。`highlight` の 1 つ (= 書かなければ最初の切れ目) が差し色で、ほかは灰の濃淡。
切れ目は 6 つまで (= 7 つ目からは小さい物を「その他」に畳む)。面 (= `area`) は折れ線と同じ書き方で、積んだ面は
`kind = "stacked_area"`。

**棒と線に足せる物。**積み上げ (= `stacked`・`stacked_area`) は `percent = true` で 100% に揃う (= 数字は書いた値のまま、
長さが割合。値の軸は必ず出る)。系列の `error` は誤差棒 (= 全部の点の ± の幅 1 つか、項目ごとの並び。横棒・縦棒・折れ線)、
`trend` は近似線 (= `"linear"`・`"exponential"`・`"logarithmic"`・`"polynomial"`・`"power"`・`"moving_average"`。縦棒と折れ線)。
グラフの `target` は値の軸に引く破線 (= 数 1 つか `{ value, name }` の並び。凡例に名前が出る。縦棒・折れ線・面・積み上げ)。

**pptx の種類。**`radar` は項目ごとに 1 本の軸を持つ放射状のグラフ (= 輪が値の軸。項目は 3 つ以上。数字は
`labels = true` を書いた時だけ付く。`scale` で輪の範囲を書ける)。`bubble` は点のグラフの点が大きさを持つ形 (= 系列は
`points = [[x, y, 大きさ], …]`。軸の名前 `x`・`y` は点のグラフと同じに必須)。`histogram` は 1 つの系列の生の数
(= `series = [{ name, values }]`) を `bins` 個の同じ幅の区間 (= 書かなければ数の平方根を切り上げ。2 から 24) に数えた、
棒が接する縦棒。数は区間ごとの度数が表に入る。
"""

from __future__ import annotations

from ....geometry import Rect
from ....parts.elements import Chart
from ....parts.page import Page
from ....parts.scales import MOST_TICKS
from ...core.read import Spec
from ...core.registry import PageTypeError, register
from .aligned import place_aligned
from .bands import held_bands
from .bars import KEYS, KINDS, plain, read_plan, readable, waterfall
from .drawn import DRAWN_KINDS
from .numbers import SERIES_KEYS
from .pointing import CALLOUT_KEYS, place_pointed
from .slices import MOST_SLICES, SLICED, slices
from .points import MARK, hold_plane, label_points, read_points
from .strip import RING_OVER, STRIP_MARK, place_strip

#: 外から読まれる名前 (= 一覧の説明と、試験が使う定数)
__all__ = ("CALLOUT_KEYS", "KEYS", "KINDS", "MARK", "MOST_SLICES", "MOST_TICKS", "RING_OVER", "SERIES_KEYS",
           "STRIP_MARK", "place_chart")


@register("chart", needs=["chart"])
def _chart(page: Page, spec: Spec, area: Rect) -> None:
    """One chart holding the body."""
    place_chart(page, spec, spec.get("chart"), area, "chart")


def place_chart(page: Page, spec: Spec, written, rect: Rect, what: str, *,
                aligned: list[tuple[int, int]] | None = None) -> None:
    """Read a chart as written and put it in `rect` (= as a page's body, or in a cell of a compose).

    `aligned` は、項目を揃える表の値の列 (= (左端, 幅) の並び。マスの `align_to` を組み方が引いた物)。
    """
    theme, palette = page.theme, page.theme.palette
    # どのグラフも同じ: 字は本文の大きさと色、軸の線は区切りの線の色
    look = dict(size=theme.type.body, colour=palette.ink, line=palette.rule)
    kind = written.get("kind") if isinstance(written, dict) else None
    if isinstance(kind, str) and kind in DRAWN_KINDS:
        if aligned is not None:
            raise PageTypeError(f"{what}: `align_to` takes a column or a line chart, and this is a {kind}")
        DRAWN_KINDS[kind](page, spec, written, rect, what, look)
        page.drew_a_diagram()  # 数字を形で見せているので、グラフと同じに図解に数える
        return
    if aligned is not None:
        place_aligned(page, spec, written, rect, aligned, what, look)
        return
    if isinstance(written, dict) and written.get("kind") == "strip":
        place_strip(page, spec, written, rect, what, look)
        return
    if isinstance(written, dict) and written.get("kind") in ("scatter", "bubble"):
        points = read_points(page, spec, written, what, sized=written["kind"] == "bubble")
        series = points.series
        plane = hold_plane(page, rect, points, what) if points.named else None
        if plane:
            series = label_points(series, points, plane, page, rect, what)
        page.chart(Chart("chart", rect, written["kind"], (), series, legend=len(series) > 1, axis=True,
                         x_title=points.titles[0], y_title=points.titles[1],
                         grid=page.theme.palette.rule if points.grid else "", plane=plane, **look))
        return
    plan = read_plan(spec, written, what)
    if plan.kind in SLICED:
        page.chart(Chart("chart", rect, plan.kind, plan.categories, slices(page, plan, what), **look))
        return
    series, legend = (waterfall(page, plan, what) if plan.kind == "waterfall" else plain(page, plan, what))
    if plan.legend is not None:
        legend = plan.legend
    readable(page, plan, rect, legend, what)
    frame, pinned, callouts = (place_pointed(page, plan, rect, legend, what) if plan.callouts or plan.notes
                               else (None, None, ()))
    page.chart(Chart(
        "chart", rect, "stacked" if plan.kind == "waterfall" else plan.kind, plan.categories, series,
        legend=legend, axis=plan.axis, frame=frame, pinned=pinned, callouts=callouts, scale=plan.scale,
        x_title=plan.titles[0], y_title=plan.titles[1], y2_title=plan.y2_title, bands=held_bands(plan),
        percent=plan.percent, **look))

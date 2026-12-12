"""What a chart of categories wrote, checked: `Plan`, which `bars` fills and `numbers` and `pointing` read."""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple

from ....parts.scales import Scale


class Target(NamedTuple):
    """One target line: the value it stands at, and the name the legend gives it."""

    value: float
    name: str


@dataclass(frozen=True)
class Plan:
    """What the manifest wrote, checked."""

    kind: str
    categories: tuple[str, ...]
    #: (名前, 値, 書かれた色の役 ― 書かなければ空)
    series: tuple[tuple[str, tuple[float, ...], str], ...]
    highlight: str
    unit: str
    labels: bool
    totals: tuple[str, ...]
    #: (項目の番号, 系列の番号, 言葉)
    callouts: tuple[tuple[int, int, str], ...] = ()
    #: 値の軸。書かなければ None (= 軸は PowerPoint が決める)
    scale: Scale | None = None
    #: 数字も値の軸も出さない (= 棒と、下の項目の名前だけ)
    bare: bool = False
    #: 横棒の、項目ごとの 1 行の説明 (= 名前の下に置く。言葉の無い項目は空)
    notes: tuple[str, ...] = ()
    #: `highlight` の 1 つを塗る色の役 (= 書かなければ空で、差し色)
    highlight_tone: str = ""
    #: 横の軸と縦の軸の名前 (= `x` と `y`。書かなければ空)
    titles: tuple[str, str] = ("", "")
    #: 凡例を出すか (= `legend`。書かなければ None で、系列が 2 つ以上の時だけ出す)
    legend: bool | None = None
    #: 系列ごとの描き方 (= `column` か `line`。書かない系列は空で、グラフの描き方)。どの系列も書かなければ空
    series_kinds: tuple[str, ...] = ()
    #: 系列ごとに、右の第 2 の値の軸に載せるか (= `y2 = true`)。どの系列も載せなければ空
    on_y2: tuple[bool, ...] = ()
    #: 第 2 の値の軸の名前 (= グラフの `y2`、単位も含む)。軸が無ければ空
    y2_title: str = ""
    #: 系列ごとの単位 (= 系列の `unit`、書かなければグラフの `unit`)。どの系列も書かなければ空
    units: tuple[str, ...] = ()
    #: 100% に揃えて積む (= `percent`)
    percent: bool = False
    #: 目標の線 (= `target`)。無ければ空
    targets: tuple[Target, ...] = ()
    #: 系列ごとの誤差棒の幅 (= 系列の `error`。書かない系列は空)。どの系列も書かなければ空
    errors: tuple[tuple[float, ...], ...] = ()
    #: 系列ごとの近似線の種類 (= 系列の `trend`。書かない系列は空)。どの系列も書かなければ空
    trends: tuple[str, ...] = ()

    def unit_of(self, index: int | None) -> str:
        """The unit printed after the numbers of one series (= its own, or the chart's); the chart's when None."""
        return self.units[index] if self.units and index is not None else self.unit

    @property
    def combined(self) -> bool:
        """Whether the series are drawn in two ways or on two value axes (= bars and a line, or a second axis)."""
        return bool(self.series_kinds or self.on_y2)

    @property
    def axis(self) -> bool:
        """Whether the value axis is drawn: the bars carry their numbers, so it is hidden unless it says a range.

        放射状のグラフと 100% の積みは、いつも出す (= 輪の目盛りが形の読み方で、棒の長さは割合なので軸が割合を言う)。
        """
        if self.kind == "radar" or self.percent:
            return True
        return not self.bare and (not self.labels or self.scale is not None)

"""What a chart of categories wrote, checked: `Plan`, which `bars` fills and `numbers` and `pointing` read."""

from __future__ import annotations

from dataclasses import dataclass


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
    #: 値の軸の (下限, 上限, 目盛りの間)。書かなければ None (= 軸は PowerPoint が決める)。対数の軸は
    #: (最小の目盛り, 最大の目盛り, 10)
    scale: tuple[float, float, float] | None = None
    #: 値の軸が対数 (= `axis = "log"`)
    log: bool = False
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

    @property
    def axis(self) -> bool:
        """Whether the value axis is drawn: the bars carry their numbers, so it is hidden unless it says a range."""
        return not self.bare and (not self.labels or self.scale is not None)

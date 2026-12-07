"""A pie and a donut: what a chart of shares takes, and each slice's colour.

Called by `bars.read_plan` (to refuse what a chart of shares does not take) and by `place_chart` (to draw its one
series). 内訳の割合を見せるグラフで、系列は 1 つ、項目が切れ目。数字は割合と項目の名前で、切れ目の外に付く
(= ドーナツは輪の上)。凡例は出さない (= 名前は切れ目に付いている)。
"""

from __future__ import annotations

from ....parts.elements import Series
from ....parts.page import Page
from ...core.read import only_keys
from ...core.registry import PageTypeError
from .numbers import standing_colour
from .plan import Plan

#: 切れ目で割合を見せる種類
SLICED = ("pie", "donut")
#: 割合のグラフが読むキー (= 軸も、数字の書式も、注記も持たない)
SLICE_KEYS = ("kind", "categories", "series", "data", "highlight", "highlight_tone")
#: 切れ目の数の上限 (= 7 つ目からは、隣どうしの灰の濃淡も、細い切れ目の名前も読めない)
MOST_SLICES = 6
#: 切れ目に付く割合の書式
SHARE_FORMAT = "0%"


def read_slices(written: dict, kind: str, what: str) -> None:
    """Refuse what a pie or a donut does not take: axes, a unit, callouts, more than one way of reading."""
    only_keys(written, set(SLICE_KEYS), what,
              f" A {kind} shows the shares of one whole: its slices carry their names and their percentages, "
              "and it has no axis.")


def slices(page: Page, plan: Plan, what: str) -> tuple[Series, ...]:
    """The one series of a pie or a donut, each slice in its colour: the one `highlight` names stands out, the rest grey.

    `highlight` を書かなければ、最初の切れ目が主役 (= 縦棒の最初の系列と同じ)。残りは、書いた順に `muted` から
    `rule` までを等分した灰 (= 隣どうしが同じ濃さにならない)。
    ⚠ **切れ目は 6 つまで。**7 つ目からは小さい物を「その他」に畳む (= 細い切れ目は、名前も割合も読めない)。
    ⚠ **負の値と、合計が 0 の数は止める** (= 割合が決まらない)。
    """
    palette = page.theme.palette
    if len(plan.series) != 1:
        raise PageTypeError(f"{what}: a {plan.kind} shows the shares of one whole, from one series, and "
                            f"{len(plan.series)} are written — draw the others as charts of their own")
    name, values, tone = plan.series[0]
    if tone:
        raise PageTypeError(f"{what}: a {plan.kind}'s colours are the rule's (= the one `highlight` names stands out, "
                            "the rest are grey) — take the `tone` off")
    if len(plan.categories) > MOST_SLICES:
        raise PageTypeError(f"{what}: a {plan.kind} has {len(plan.categories)} slices, and {MOST_SLICES} is the most "
                            "that read — fold the smallest into one slice named for the rest (= \"その他\")")
    below = [category for category, value in zip(plan.categories, values) if value < 0]
    if below:
        raise PageTypeError(f"{what}: {', '.join(below)} is below 0 — each slice is a share of the whole")
    if not sum(values):
        raise PageTypeError(f"{what}: the slices add up to 0, and a share of nothing is not a share")
    if plan.highlight and plan.highlight not in plan.categories:
        raise PageTypeError(f"{what}: `highlight` is {plan.highlight!r}, and it names one slice "
                            f"({', '.join(plan.categories)})")
    standing = plan.categories.index(plan.highlight) if plan.highlight else 0
    rest = [index for index in range(len(plan.categories)) if index != standing]
    steps = max(len(rest) - 1, 1)
    painted = {index: _between(palette.muted, palette.rule, number / steps) for number, index in enumerate(rest)}
    painted[standing] = standing_colour(page, plan.highlight_tone)
    return (Series(name, values, palette.muted, points=tuple(sorted(painted.items())), number_format=SHARE_FORMAT,
                   outline=palette.paper),)


def _between(dark: str, light: str, share: float) -> str:
    """A grey `share` of the way from `dark` to `light` (= 0 is `dark`, 1 is `light`)."""
    ends = ([int(colour[index:index + 2], 16) for index in (0, 2, 4)] for colour in (dark, light))
    return "".join(f"{round(low + (high - low) * share):02X}" for low, high in zip(*ends))

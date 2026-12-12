"""The value axis of a chart as a part that can be swapped: `Linear` and `Log`, named in `SCALES`.

A scale reads the keys that say it (= `scale`, or `axis` and `ticks`) and refuses a number it cannot show; it places a
value between the two ends of the axis; and it says how the axis is written out (= its log base, where the other axis
crosses it, the format of its numbers, whether a bar's number sits inside the end of the bar). The chart only receives
a scale, so a new kind of axis is one class here and one row in `SCALES`.

Called by `layout/types/bodies/chart` (to read and to place) and by `write/pptx/` (to write out). This file stands
below the page types, so it refuses with `ScaleError`; the chart turns that into the page's own error, word for word.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import ClassVar, NamedTuple

#: The most ticks a linear axis may have (= finer lines are a pattern on the ground and cannot be read)
MOST_TICKS = 20
#: The keys of a linear axis's range (= where it starts and ends, and the step of its ticks)
SCALE_KEYS = ("from", "to", "step")
#: The kinds of bar chart a log axis is for, as the refusal says them (= a strip is always drawn on a log axis)
_BARS = ("bar", "column")


class ScaleError(ValueError):
    """The manifest does not describe an axis this scale can draw."""


class Value(NamedTuple):
    """One number a chart shows, and where it stands: the index of its category and of its series."""

    category: int
    series: int
    number: float


@dataclass(frozen=True)
class Measured:
    """The numbers of a chart, as an axis has to look at them to say whether they fit.

    `values` runs series by series, each in the order of its categories (= the order a refusal names them in).
    `callouts` and `notes` say the chart has words that work out the axis themselves.
    """

    categories: tuple[str, ...]
    series: tuple[str, ...]
    values: tuple[Value, ...]
    callouts: bool = False
    notes: bool = False


@dataclass(frozen=True)
class Scale:
    """A value axis: where it starts and ends, and the step of its ticks. The kinds below say the rest."""

    low: float
    high: float
    step: float

    #: The name a manifest gives in `axis`
    NAME: ClassVar[str] = ""
    #: The kinds of chart that can have this axis
    KINDS: ClassVar[tuple[str, ...]] = ()
    #: The keys of the manifest this axis reads
    KEYS: ClassVar[tuple[str, ...]] = ()

    @classmethod
    def read(cls, written: dict, kind: str, values: Measured, what: str) -> Scale:
        """The axis as the manifest wrote it, refusing a number that falls outside it."""
        raise NotImplementedError

    def place(self, value: float) -> float:
        """How far along the axis a value stands: 0 at its low end, 1 at its high end."""
        raise NotImplementedError

    @property
    def base(self) -> int | None:
        """The base of a log axis, or None for an axis that is not one."""
        return None

    def cross_low(self) -> bool:
        """Whether the axis of the categories crosses this one at its lowest end (= bars stand on the first tick)."""
        return False

    def number_format(self) -> str:
        """The format of the numbers at the ticks (= a spreadsheet format), or empty to leave them as they come."""
        return ""

    def inside(self, value: float) -> bool:
        """Whether the number of a bar of this value goes inside the end of the bar, not beyond it."""
        return False


@dataclass(frozen=True)
class Linear(Scale):
    """A value axis with a tick at every step, between two numbers the manifest wrote (= `scale`)."""

    NAME: ClassVar[str] = "linear"
    KINDS: ClassVar[tuple[str, ...]] = ("bar", "column", "line", "stacked", "radar")
    KEYS: ClassVar[tuple[str, ...]] = ("axis", "scale")

    @classmethod
    def read(cls, written: dict, kind: str, values: Measured, what: str) -> Linear:
        """The value axis as written: where it starts and ends, and the step of its ticks.

        ⚠ **範囲の外の値は止める。**軸の外へ出た棒は枠で切れ、切れたことは絵から分からない。
        ⚠ **積み上げは 0 から**、**滝グラフと注記付きのグラフは書けない** ― 積み上げは下の段が 0 から立つ前提で
        読まれ、滝グラフは見えない土台の上に立ち、注記付きのグラフは言葉を点に合わせるために軸を自分で決める。
        """
        if "ticks" in written:
            raise ScaleError(f"{what}: `ticks` is for `axis = \"log\"` (= a tick at every power of ten), "
                             f"not {written.get('axis')!r}")
        if "scale" not in written:
            raise ScaleError(f"{what}: `axis = \"linear\"` says where the value axis starts and ends with `scale` "
                             "= { from = 1, to = 5, step = 1 }")
        listed = written["scale"]
        where = f"{what}: `scale`"
        if not isinstance(listed, dict):
            raise ScaleError(f"{where} is {{ from = …, to = …, step = … }} (= where the value axis starts and "
                             f"ends, and the step of its ticks), not {listed!r}")
        _only_keys(listed, SCALE_KEYS, where)
        missing = [key for key in SCALE_KEYS if key not in listed]
        if missing:
            raise ScaleError(f"{where} needs {', '.join(f'`{key}`' for key in missing)} — "
                             "{ from = 1, to = 5, step = 1 } is a scale of five")
        low, high, step = (_number(listed[key], f"{where} `{key}`") for key in SCALE_KEYS)
        if kind not in cls.KINDS:
            if kind == "waterfall":
                raise ScaleError(f"{where}: a waterfall stands on bars that are not drawn, and the axis follows "
                                 "them — it takes no scale")
            raise ScaleError(f"{where} is for {', '.join(cls.KINDS)}, and this is a {kind}")
        _keeps_its_axis(values, where, "scale")
        if not low < high:
            raise ScaleError(f"{where}: `from` ({low}) is below `to` ({high})")
        ticks = (high - low) / step if step > 0 else 0
        if step <= 0 or abs(ticks - round(ticks)) > 1e-9 or round(ticks) > MOST_TICKS:
            raise ScaleError(f"{where}: `step` ({step}) divides {low} to {high} into whole steps, "
                             f"at most {MOST_TICKS} of them")
        if kind == "stacked" and low > 0:
            raise ScaleError(f"{where}: a stacked column is read from 0 — its lowest part would be cut off at {low}")
        if kind == "stacked":
            reach = [(sum(min(value.number, 0) for value in values.values if value.category == index),
                      sum(max(value.number, 0) for value in values.values if value.category == index))
                     for index in range(len(values.categories))]
            outside = [values.categories[index] for index, (down, up) in enumerate(reach)
                       if down < low or up > high]
        else:
            outside = [f"{values.categories[value.category]} ({values.series[value.series]})"
                       if len(values.series) > 1 else values.categories[value.category]
                       for value in values.values if not low <= value.number <= high]
        if outside:
            raise ScaleError(f"{where}: {', '.join(outside)} fall outside {low} to {high} — a bar past the axis "
                             "is cut off where it ends, and nothing shows it was")
        return cls(low, high, step)

    def place(self, value: float) -> float:
        return (value - self.low) / (self.high - self.low)


@dataclass(frozen=True)
class Log(Scale):
    """A value axis with a tick at every power of ten, from the first tick to the last (= `axis = "log"` and `ticks`)."""

    NAME: ClassVar[str] = "log"
    KINDS: ClassVar[tuple[str, ...]] = ("bar", "column", "strip")
    KEYS: ClassVar[tuple[str, ...]] = ("axis", "ticks")

    @classmethod
    def read(cls, written: dict, kind: str, values: Measured, what: str) -> Log:
        """The value axis of bars, or of a strip, on a log axis: from the first tick to the last, a tick at every power of ten.

        ⚠ **対数の軸に 0 は無い。**棒は軸のいちばん小さい目盛りから立ち、範囲の外の値と 0 以下の値は止める
        (= 軸の外へ出た棒は枠で切れ、切れたことは絵から分からない)。
        ⚠ **値は 1 以上で、最小の目盛りより上** (= 1 より小さい値は、単位を小さくして書く。描く側は、1 より小さい値の
        棒の数字を軸の側に置き、項目の名前に重ねた)。最小の目盛りと同じ値の棒は長さ 0 で見えない。目盛りは 1 より
        小さい所から始めてよい (= 最小の値が 1 なら 0.1 から始めて、値 1 の棒に長さを持たせる)。
        ⚠ **点の列の点は、軸の端と同じ値でもよい** (= 点は長さを持たない)。
        """
        where = f"{what}: `axis = \"log\"`"
        if written.get("axis") != cls.NAME:
            owner = "a strip" if kind == "strip" else "a chart with `axis` or `ticks`"
            raise ScaleError(f"{what}: {owner} says what its axis is — `axis = \"log\"` (= a tick at every power "
                             f"of ten), not {written.get('axis')!r}")
        if kind not in cls.KINDS:
            raise ScaleError(f"{where} is for bars and columns ({', '.join(_BARS)}), and this is a {kind}")
        if kind != "strip":
            if "scale" in written:
                raise ScaleError(f"{where}: `ticks` already says where the value axis starts and ends — "
                                 "take the `scale` off")
            _keeps_its_axis(values, where, "`axis`")
        ticks = cls._ticks(written.get("ticks"), what)
        if kind == "strip":
            for value in values.values:
                if not ticks[0] <= value.number <= ticks[-1]:
                    raise ScaleError(f"{what}: series {value.series + 1} ({values.series[value.series]}), "
                                     f"row {values.categories[value.category]!r}: {value.number:g} falls outside "
                                     f"the axis, {ticks[0]:g} to {ticks[-1]:g} — a point past the axis is cut off")
            return cls(ticks[0], ticks[-1], 10)
        found = [(f"{values.categories[value.category]} ({values.series[value.series]}) is {value.number:g}"
                  if len(values.series) > 1 else f"{values.categories[value.category]} is {value.number:g}",
                  value.number) for value in values.values]
        outside = [(said, number) for said, number in found if not (number >= 1 and ticks[0] < number <= ticks[-1])]
        if outside:
            raise ScaleError(
                f"{where}: {', '.join(said for said, _value in outside)} — the bars of this axis take values of 1 "
                f"or more, above its first tick ({ticks[0]:g}) and up to its last ({ticks[-1]:g}). A bar past the "
                "axis is cut off where it ends, a bar equal to the first tick has no length, and a log axis has no 0"
                + (". Write the numbers below 1 in a smaller unit (= seconds as ms) so the smallest is 1 or more"
                   if any(number < 1 for _said, number in outside) else "")
                + (f". Start `ticks` a power of ten lower (= [{ticks[0] / 10:g}, {ticks[0]:g}, …]) so a bar of "
                   f"{ticks[0]:g} has a length"
                   if any(number == ticks[0] >= 1 for _said, number in outside) else ""))
        return cls(ticks[0], ticks[-1], 10)

    @staticmethod
    def _ticks(written, what: str) -> tuple[float, ...]:
        """The ticks of a log axis: every power of ten from the first to the last, which are the ends of the axis.

        ⚠ **対数の軸が目盛りを打てるのは 10 の累乗だけ** (= PowerPoint の対数の軸は、底の累乗ごとに線を引く)。
        1・3・10 のような目盛りは書けない。
        """
        if not isinstance(written, list) or len(written) < 2:
            raise ScaleError(f"{what}: `ticks` is the powers of ten the axis marks, from the smallest to the "
                             "largest — [1, 10, 100], as many as it needs")
        ticks = [_number(tick, f"{what}: `ticks`") for tick in written]
        powers = [round(math.log10(tick)) if tick > 0 else None for tick in ticks]
        if (any(power is None or abs(10.0 ** power - tick) > 1e-9 * tick for power, tick in zip(powers, ticks))
                or any(after - before != 1 for before, after in zip(powers, powers[1:]))):
            raise ScaleError(f"{what}: `ticks` is every power of ten from the smallest to the largest "
                             f"(= [1, 10, 100]), not {written!r} — a log axis marks no other number")
        return tuple(ticks)

    def place(self, value: float) -> float:
        return (math.log10(value) - math.log10(self.low)) / (math.log10(self.high) - math.log10(self.low))

    @property
    def base(self) -> int | None:
        return 10

    def cross_low(self) -> bool:
        return self.low < 1

    def number_format(self) -> str:
        # ⚠ 1 より小さい目盛りは、書式を決めると小数が 0 に丸まるので、そのまま出す
        return "#,##0" if self.low >= 1 else "General"

    def inside(self, value: float) -> bool:
        # ⚠ 対数の軸の 1 (= log が 0) の棒の数字は、LibreOffice が棒の端でなく軸の側に置き、項目の名前に重なる
        return value <= 1


#: The scales a manifest can name in `axis`. A new kind of axis is one class above and one row here.
SCALES: dict[str, type[Scale]] = {"linear": Linear, "log": Log}


def scale_class(written: dict, what: str) -> type[Scale] | None:
    """The scale a chart's keys ask for: the one `axis` names, else the first whose own keys are written, else none.

    `ticks` with no `axis` is the log axis's (= it refuses it, with the way to say the name), and `scale` with
    no `axis` is the linear one's.
    """
    if "axis" in written:
        name = written["axis"]
        if isinstance(name, str) and name in SCALES:
            return SCALES[name]
        names = ' or '.join('`axis = "' + key + '"`' for key in SCALES)
        raise ScaleError(f"{what}: `axis` says which scale the value axis is — {names}, not {name!r}")
    for chosen in SCALES.values():
        if any(key in written for key in chosen.KEYS if key != "axis"):
            return chosen
    return None


def _only_keys(item: dict, allowed: tuple[str, ...], where: str) -> None:
    """Refuse a key nobody reads inside a table of the manifest."""
    unknown = sorted(item.keys() - set(allowed))
    if unknown:
        raise ScaleError(f"{where} does not take {', '.join(unknown)} (= it accepts "
                         f"{', '.join(sorted(allowed))}).")


def _number(value, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ScaleError(f"{where} is {value!r} — a chart is drawn from numbers")
    return value


def _keeps_its_axis(values: Measured, where: str, owner: str) -> None:
    """Stop a chart whose callouts or notes work out the axis, when it also says the axis (= `owner` is the key that does)."""
    if values.callouts:
        raise ScaleError(f"{where}: a chart with callouts works out its own axis to put the words over the "
                         f"points — take the callouts or the {owner} off")
    if values.notes:
        raise ScaleError(f"{where}: a chart with notes works out its own axis to put the notes beside the "
                         f"bars — take the notes or the {owner} off")

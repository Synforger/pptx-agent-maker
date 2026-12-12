"""A histogram (= `kind = "histogram"`): raw numbers counted into bins of one width, drawn as columns that touch.

Called by `bars.read_plan` when the chart is a histogram: this file reads the one series of numbers and counts them;
the chart then travels as columns (= each bin a category, its count the column), so the numbers stay editable in PowerPoint.
The chart is not PowerPoint's own histogram (= a newer chart that python-pptx cannot write).
"""

from __future__ import annotations

import math
from decimal import Decimal

from ...core.read import only_keys
from ...core.registry import PageTypeError
from .numbers import decimal_places, read_number

#: ヒストグラムが読むキー (= 系列は 1 つ、数は生の値。項目も、積み上げも、注記も持たない)
HISTOGRAM_KEYS = ("kind", "series", "bins", "x", "y", "unit", "labels", "legend")
#: 系列が読むキー
HISTOGRAM_SERIES_KEYS = ("name", "values")
#: 区間の数の上限 (= 区間の名前を横に並べて読めるのは、これまで。これより細かい分布は、値を丸めてから数える)
MOST_BINS = 24
#: 数えるのに要る値の最小の数 (= 1 つでは区間の幅が決まらない)
FEWEST_VALUES = 2
#: 区間の端の数を、値の桁より細かく書く桁数 (= 幅が割り切れない時、隣の区間の名前が同じに見えない)
EXTRA_PLACES = 2
#: 区間の名前の、両端をつなぐ字
JOINER = "–"


def read_histogram(written: dict, what: str) -> tuple[list[str], list[tuple[str, tuple[int, ...], str]]]:
    """(the bins' names, [(the series' name, the count in each bin, "")]) of a histogram as written.

    ⚠ **区間の幅は全部同じ**で、最小の値から最大の値までを `bins` 等分する。区間は下の端を含み、上の端を含まない
    (= いちばん上の区間だけ、最大の値を含む)。
    """
    only_keys(written, set(HISTOGRAM_KEYS), what,
              " A histogram counts the numbers of one series into bins: it has no categories and no second series.")
    listed = written.get("series")
    if not isinstance(listed, list) or len(listed) != 1:
        raise PageTypeError(f"{what}: a histogram is drawn from one series of numbers, `series = [{{ name = …, "
                            "values = […] }}]`")
    item = listed[0]
    only_keys(item, set(HISTOGRAM_SERIES_KEYS), f"{what}: series 1")
    name = str(item.get("name", "")).strip()
    if not name:
        raise PageTypeError(f"{what}: series 1 has no `name` — it heads the column of counts a person edits")
    values = item.get("values")
    if not isinstance(values, list) or len(values) < FEWEST_VALUES:
        raise PageTypeError(f"{what}: `values` is the numbers to count, at least {FEWEST_VALUES}")
    numbers = [read_number(value, f"{what}: value {index}") for index, value in enumerate(values, start=1)]
    if min(numbers) == max(numbers):
        raise PageTypeError(f"{what}: every number is {numbers[0]:g}, and bins of no width hold nothing apart")
    bins = read_bins(written.get("bins"), len(numbers), what)
    edges, counts = count_bins(numbers, bins)
    places = decimal_places(numbers) + EXTRA_PLACES
    return [_bin_name(edges[index], edges[index + 1], places) for index in range(bins)], [(name, counts, "")]


def read_bins(written, count: int, what: str) -> int:
    """The number of bins: what `bins` says, else the square root of the number of values, rounded up."""
    if written is None:
        return min(max(math.ceil(math.sqrt(count)), 2), MOST_BINS)
    if isinstance(written, bool) or not isinstance(written, int) or not 2 <= written <= MOST_BINS:
        raise PageTypeError(f"{what}: `bins` is the number of bins, a whole number from 2 to {MOST_BINS}, "
                            f"not {written!r}")
    return written


def count_bins(numbers: list[float], bins: int) -> tuple[tuple[Decimal, ...], tuple[int, ...]]:
    """(the `bins` + 1 edges, how many numbers fall in each bin), worked out in the digits the numbers were written in."""
    exact = [Decimal(str(number)) for number in numbers]
    low, high = min(exact), max(exact)
    width = (high - low) / bins
    edges = tuple(low + width * index for index in range(bins + 1))
    counts = [0] * bins
    for number in exact:
        counts[min(int((number - low) / width), bins - 1)] += 1
    return edges, tuple(counts)


def _bin_name(low: Decimal, high: Decimal, places: int) -> str:
    return f"{_short(low, places)}{JOINER}{_short(high, places)}"


def _short(edge: Decimal, places: int) -> str:
    """An edge written in at most `places` decimal places, with no trailing zeros."""
    text = f"{edge:.{places}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text

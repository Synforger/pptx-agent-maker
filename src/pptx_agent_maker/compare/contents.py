"""Say what a deck gained, lost or moved between two versions, a line each (= not how its pictures differ).

`decks.compare_contents` calls this with the pages `review.pair_pages` matched; `report.render_contents` prints the
lines. Touches no file.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from .._common.page_label import page_label
from ..review import PagePair
from .holdings import PageHoldings, holdings_of

#: 頁の字がこの割合以上減ったら言う (= 言い回しの直しと、中身が落ちたまとめ直しを分ける線)。この repo の履歴の manifest で
#: 書き直した文字列 1733 本の実測は、5% 点が元の 0.80 倍、3 割以上縮んだのが 53 本 (3%)。頁の字は何本もの和なので、
#: 言い回しの直しだけで 3 割減ることは、1 本の時よりさらに少ない
TEXT_LOSS_SHARE = 0.3


def content_changes(pairs: list[PagePair], first_before: int = 1, first_after: int = 1) -> list[str]:
    """The pages added, removed and moved, then what each page both versions have gained or lost (= empty when nothing).

    A page is named by the number printed on it (= `first_before` and `first_after` are the first one of each deck):
    a removed page by its number before, every other by its number after.
    """
    before_count = sum(1 for pair in pairs if pair.built is not None)
    after_count = sum(1 for pair in pairs if pair.edited is not None)
    lines = [] if before_count == after_count else [f"pages {before_count} -> {after_count}"]
    within: list[str] = []
    for pair in pairs:
        if pair.edited is None:
            lines.append(f"removed {page_label(pair.built.number, first_before)}: {holdings_of(pair.built).title}")
            continue
        after = holdings_of(pair.edited)
        label = page_label(pair.edited.number, first_after)
        if pair.built is None:
            lines.append(f"added {label}: {after.title}")
            continue
        if pair.moved:
            lines.append(f"moved {page_label(pair.built.number, first_before)} -> {label}: {after.title}")
        within.extend(f"{label}: {change}" for change in _page_changes(holdings_of(pair.built), after))
    return lines + within


def _page_changes(before: PageHoldings, after: PageHoldings) -> list[str]:
    """What one page gained or lost."""
    lines = [f"{name} {was} -> {now}" for name, was, now in (("pictures", before.pictures, after.pictures),
                                                             ("charts", before.charts, after.charts),
                                                             ("tables", before.tables, after.tables)) if was != now]
    old_kinds, new_kinds = _missing(before.chart_kinds, after.chart_kinds), _missing(after.chart_kinds, before.chart_kinds)
    # 片方だけの種類は、グラフの足し引き (= `charts` と系列の行が言う)
    if old_kinds and new_kinds:
        lines.append(f"chart kind {', '.join(old_kinds)} -> {', '.join(new_kinds)}")
    lines.extend(_named("chart series", len(before.series), len(after.series), before.series, after.series))
    lines.extend(_named("chart categories", len(before.categories), len(after.categories),
                        before.categories, after.categories))
    if before.table_rows != after.table_rows:
        lines.append(f"table rows {before.table_rows} -> {after.table_rows}")
    lines.extend(_named("table columns", before.table_columns, after.table_columns,
                        before.table_headers, after.table_headers))
    if before.characters and before.characters - after.characters >= before.characters * TEXT_LOSS_SHARE:
        lines.append(f"text {before.characters} -> {after.characters} characters")
    return lines


def _named(name: str, was: int, now: int, before: Sequence[str], after: Sequence[str]) -> list[str]:
    """One line for a count of things that have names, with the names that went and came; no line when neither moved."""
    gone, new = _missing(before, after), _missing(after, before)
    if was == now and not gone and not new:
        return []
    said = f"{name} {was} -> {now}"
    if gone:
        said += f", removed: {', '.join(gone)}"
    if new:
        said += f", added: {', '.join(new)}"
    return [said]


def _missing(names: Sequence[str], among: Sequence[str]) -> list[str]:
    """The names that `among` holds fewer times than `names` does, in their order."""
    left = Counter(among)
    missing = []
    for name in names:
        if left[name]:
            left[name] -= 1
        else:
            missing.append(name)
    return missing

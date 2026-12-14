"""Lining up the words of two decks: page by page (= the pages matched by `pages`), place by place (= `places`).

⚠ **番人の差分を照合の根拠にしない** ― 先頭 30 字で切れる差分を信じたせいで、頁後半の
削除が「一致」と出た。ここは全文を取り出して突き合わせる。

⚠ **頁を並び順で突き合わせない** ― 頁を動かした資料は、動いた頁と間の頁が全部別の頁と比べられ、
字の差が偽で埋まる。頁の対応は `pages` が持つ。

⚠ **run の並びだけで突き合わせない** ― 表のマスを直した差が、頁のほかの字の差に紛れる。
場所 (= 図形の名前、表なら行と列) ごとに比べ、場所の中の並びには difflib を使う
(= run の本数が食い違った時点から後ろが全部偽の差分になるのを避ける)。
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass
from pathlib import Path

from ..._common.page_label import page_label
from .pages import PagePair, pair_pages
from .places import Group, groups_of


@dataclass(frozen=True)
class Change:
    """One difference between the built deck and the edited one."""

    page: int
    before: str
    after: str
    #: 字の在った場所 (= 図形の名前、表なら行と列まで)。頁ごと足された・消えた時は空
    place: str = ""

    @property
    def kind(self) -> str:
        if not self.before:
            return "added"
        if not self.after:
            return "removed"
        return "changed"

    def render(self, first_number: int = 1) -> str:
        """The change as a line, its page named by the number printed on it (= `first_number` is the deck's first)."""
        where = page_label(self.page, first_number) + (f": {self.place}" if self.place else "")
        if self.kind == "added":
            return f"{where}: + {self.after!r}"
        if self.kind == "removed":
            return f"{where}: - {self.before!r}"
        return f"{where}: {self.before!r} -> {self.after!r}"


def changes(built: Path, edited: Path) -> list[Change]:
    """Every run that differs, page by page (= the pages as `pair_pages` matches them), place by place."""
    found: list[Change] = []
    for pair in pair_pages(Path(built), Path(edited)):
        found.extend(_pair_changes(pair))
    return found


def _pair_changes(pair: PagePair) -> list[Change]:
    """The differences of one pair of pages: its places, or the whole page when it was added or removed."""
    if pair.built is None and pair.edited is not None:
        return [Change(pair.edited.number, "", f"(a whole page: {' / '.join(pair.edited.texts()[:2])})")]
    if pair.edited is None and pair.built is not None:
        return [Change(pair.built.number, f"(a whole page: {' / '.join(pair.built.texts()[:2])})", "")]
    return place_changes(pair.edited.number, groups_of(pair.built), groups_of(pair.edited))


def place_changes(page: int, before: list[Group], after: list[Group]) -> list[Change]:
    """The words that differ between two readings of one page, each with its place (= places only one side has are added or removed)."""
    was, now = {group.key: group for group in before}, {group.key for group in after}
    found: list[Change] = []
    for group in after:
        old = was.get(group.key)
        found.extend(page_changes(page, list(old.texts) if old else [], list(group.texts), group.place))
    found.extend(change for group in before if group.key not in now
                 for change in page_changes(page, list(group.texts), [], group.place))
    return found


def page_changes(page: int, before: list[str], after: list[str], place: str = "") -> list[Change]:
    """The runs that differ between the words of one place before and after (= a whole page when `place` is empty)."""
    found: list[Change] = []
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            for old, new in zip(before[i1:i2], after[j1:j2]):
                found.append(Change(page, old, new, place))
            for old in before[i1 + (j2 - j1):i2]:
                found.append(Change(page, old, "", place))
            for new in after[j1 + (i2 - i1):j2]:
                found.append(Change(page, "", new, place))
        elif tag == "delete":
            found.extend(Change(page, old, "", place) for old in before[i1:i2])
        else:
            found.extend(Change(page, "", new, place) for new in after[j1:j2])
    return [c for c in found if c.before.strip() or c.after.strip()]

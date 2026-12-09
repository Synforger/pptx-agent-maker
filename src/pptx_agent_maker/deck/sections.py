"""The sections of a deck: which pages open a chapter, read from the agenda pages the manifest declares.

資料の節 (= PowerPoint の標準の「セクション」) の並びを、manifest から決める。節を書く側 (`write/sections.py`)
と、節を読む側 (= 常駐のプレビューのサイドバー) は、PowerPoint の節の XML だけで約束している。

節は目次が始める:

* 章を 1 つだけ光らせた目次 (= `highlight = N` か `[N]`) の頁で節が始まり、名前はその目次の N 番目の章の名前
* 同じ章を光らせた目次が続いても (= 中の段ごとの目次、`highlight_item`) 節は切らない。別の章を光らせた時だけ新しい節
* 章を光らせない目次と、2 つ以上光らせた目次は、その目次の頁の題を名前にした節を始める
* 最初の目次より前の頁は、最初の頁の題を名前にした 1 つの節
* 複製と輸入の頁は、目次かどうかを読まず、今の節に入る
* 目次が 1 枚も無い資料は節を持たない (= 空の並びを返す)

⚠ **目次の宣言を読むのはここだけ** (`_chapter_of`、`_chapter_name`)。目次の型の宣言の形が変わる時は、ここを
`checks/declared/section_agenda.py` の `_chapters` と同じ読み方に追従させる。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from ..project.files.manifest import Entry, Manifest

#: 題が読めない頁 (= 複製と輸入の頁の題を、焼いた資料からも読めなかった時) の節の名前
UNNAMED = "Untitled"


@dataclass(frozen=True)
class Section:
    """One section: its name, the position of its first page (= 1-based) and how many pages it holds."""

    name: str
    first: int
    count: int


def sections(manifest: Manifest, built_title: Callable[[int], str] | None = None) -> list[Section]:
    """The sections of the deck `manifest` describes, in reading order (= empty when the deck has no agenda page).

    `built_title` は、複製と輸入の頁の題を焼いた資料から読む口 (= 頁の位置から題)。manifest から読めない題が
    要る時 (= 最初の目次より前の節の名前が、複製した表紙の題の時) だけ呼ぶ。
    """
    if not any(_is_agenda(entry) for entry in manifest.entries):
        return []
    opened: list[tuple[str, int]] = []
    chapter: int | None = None
    for position, entry in enumerate(manifest.entries, start=1):
        if not _is_agenda(entry):
            if not opened:
                opened.append((_title_of(entry, position, built_title), position))
            continue
        here = _chapter_of(entry.data)
        if here is not None and here == chapter:
            continue
        chapter = here
        name = _chapter_name(entry.data, here) if here is not None else ""
        opened.append((name or _title_of(entry, position, built_title), position))
    ends = [first for _, first in opened[1:]] + [len(manifest.entries) + 1]
    return [Section(name, first, end - first) for (name, first), end in zip(opened, ends)]


def _is_agenda(entry: Entry) -> bool:
    """Whether the page is an agenda page the manifest declares (= a copied or imported page is never read)."""
    return entry.kind == "declare" and entry.data.get("type") == "agenda"


def _chapter_of(data: dict) -> int | None:
    """The one chapter an agenda marks as in hand (= None when it marks none, or two or more)."""
    here = data.get("highlight")
    if isinstance(here, (list, tuple)) and len(here) == 1:
        here = here[0]
    if not isinstance(here, int) or isinstance(here, bool) or here < 1:
        return None
    return here


def _chapter_name(data: dict, chapter: int) -> str:
    """The name of the chapter an agenda marks (= `buckets` is a list of `[name, [items]]`)."""
    buckets = data.get("buckets") or []
    return str(buckets[chapter - 1][0]) if chapter <= len(buckets) else ""


def _title_of(entry: Entry, position: int, built_title: Callable[[int], str] | None) -> str:
    """The title a page carries: a declared page's from the manifest (= with the words swapped in), else the built deck's."""
    if entry.kind == "declare":
        title = str(entry.data.get("title", ""))
        for old, new in entry.replace:
            # 差し替えは文字の並びの全体が一致した時だけ効く (= 焼くときと同じ決まり)
            title = new if title == old else title
        if title:
            return title
    return (built_title(position) if built_title else "") or UNNAMED

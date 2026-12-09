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

節は 1 段しか持てないので、目次が持つ親子 (= 章 → 小項目 → 頁) は木 (`outline`) で持つ。木の 1 段目が節 (`sections_of`):

* 1 段目は節と同じ区切りと名前。章を 1 つ光らせた目次の節は `chapter`、それ以外は `group`
* 2 段目: 章の中で `highlight_item = k` の目次の頁から `part` が始まり、名前はその章の `buckets` の k 番目の小項目の名前。
  次の `highlight_item` の目次か、同じ章の `highlight_item` の無い目次か、章の終わりまで続く。章を始める目次の頁と、
  最初の `part` より前の頁、`part` を閉じた目次の後の頁は、章の直下に並ぶ
* 小項目の下の名前 (= 下の段) は木に入れない

木を書く側 (`write/sections.py`) と読む側 (= 常駐のプレビューのサイドバー) は、pptx の `customXml` の XML だけで約束している。

⚠ **目次の宣言を読むのはここだけ** (`_chapter_of`、`_chapter_name`、`_item_name`、`_part_name`)。目次の型の宣言の形が
変わる時は、ここを `checks/declared/section_agenda.py` の `_chapters` と同じ読み方に追従させる。
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from ..project.files.manifest import Entry, Manifest

#: 題が読めない頁 (= 複製と輸入の頁の題を、焼いた資料からも読めなかった時) の節の名前
UNNAMED = "Untitled"


#: 木の節の種類: 章を 1 つ光らせた目次で始まる節、章の中の小項目、それ以外の節 (= 光らせない目次・最初の目次より前)
CHAPTER = "chapter"
PART = "part"
GROUP = "group"


@dataclass(frozen=True)
class Node:
    """One node of the outline: a name, a kind (`chapter`, `part` or `group`) and what it holds in reading order.

    `members` は頁の位置 (= 1-based の `int`) と、下の段の `Node`。
    """

    name: str
    kind: str
    members: tuple[Node | int, ...]


@dataclass
class _Open:
    """A node still being filled while the manifest is read."""

    name: str
    kind: str
    members: list[_Open | int] = field(default_factory=list)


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
    return sections_of(outline(manifest, built_title))


def sections_of(nodes: Sequence[Node]) -> list[Section]:
    """The sections an outline's first level is: each node's name, the position of its first page and its page count."""
    found = []
    for node in nodes:
        pages = _pages(node)
        found.append(Section(node.name, pages[0], len(pages)))
    return found


def outline(manifest: Manifest, built_title: Callable[[int], str] | None = None) -> list[Node]:
    """The outline of the deck `manifest` describes: its sections, and the parts of each chapter (= empty with no agenda page).

    頁は 1-based の位置で持ち、全部の頁がちょうど 1 回、頁の順で出る。
    """
    if not any(_is_agenda(entry) for entry in manifest.entries):
        return []
    opened: list[_Open] = []
    chapter: int | None = None
    part: _Open | None = None
    for position, entry in enumerate(manifest.entries, start=1):
        if not _is_agenda(entry):
            if not opened:
                opened.append(_Open(_title_of(entry, position, built_title), GROUP))
            (part or opened[-1]).members.append(position)
            continue
        here = _chapter_of(entry.data)
        if here is not None and here == chapter:
            name = _part_name(entry.data, here)
            part = _Open(name or _title_of(entry, position, built_title), PART) if name is not None else None
            if part is not None:
                opened[-1].members.append(part)
            (part or opened[-1]).members.append(position)
            continue
        chapter = here
        name = _chapter_name(entry.data, here) if here is not None else ""
        opened.append(_Open(name or _title_of(entry, position, built_title), GROUP if here is None else CHAPTER))
        opened[-1].members.append(position)
        part = None
    return [_freeze(node) for node in opened]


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


def _item_name(data: dict, chapter: int, item: int) -> str:
    """The name of item `item` of chapter `chapter` (= an item is a name, or `[name, [the names under it]]`)."""
    buckets = data.get("buckets") or []
    items = buckets[chapter - 1][1] if chapter <= len(buckets) else []
    if item > len(items):
        return ""
    found = items[item - 1]
    return str(found[0]) if isinstance(found, (list, tuple)) else str(found)


def _part_name(data: dict, chapter: int) -> str | None:
    """The name of the part an agenda of the chapter in hand starts (= None when it marks no item, so it starts none)."""
    item = data.get("highlight_item")
    if not isinstance(item, int) or isinstance(item, bool) or item < 1:
        return None
    return _item_name(data, chapter, item)


def _pages(node: Node) -> list[int]:
    """The positions of every page under a node, in order."""
    return [page for member in node.members for page in (_pages(member) if isinstance(member, Node) else [member])]


def _freeze(node: _Open) -> Node:
    """The finished node an opened one has become."""
    return Node(node.name, node.kind, tuple(_freeze(member) if isinstance(member, _Open) else member
                                             for member in node.members))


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

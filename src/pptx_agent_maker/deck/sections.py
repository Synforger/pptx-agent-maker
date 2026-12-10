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

頁を並べ替えた時に目次の小項目を付いて行かせる所もここ (`followed`)。manifest の文字に書き戻すのは
`project/files/reorder.py`。

* 頁が別の章へ動いたら、元の章の小項目のうち、名前がその頁の題か札の `|` の後ろと同じ物を、動いた先の章へ移す。
  位置は、先の章で頁に当たる小項目の並びが頁の並びと同じになる所 (当たる物が無ければ最後)
* 同じ章の中で動いたら、頁に当たる小項目を頁の並びに揃える
* 次の物は動かさない: 頁に当たらない小項目、`highlight_item` の目次が指す小項目 (= 段の名前で、1 枚の頁の名前ではない)、
  元の章に同じ名前の頁がまだ残る小項目、先の章に同じ名前が既に在る小項目

付録の目次を埋める所もここ (`with_appendix`)。`appendix = true` の目次の頁は、章を 1 つ光らせた最初の目次と同じ
中身と見た目で、最後の章 (= 付録) を光らせる。付録の目次を持つ資料では、カードで描く目次の全部が付録の章を一覧にだけ出す
(= `list_only`。目次が自分で書いていれば、そちらのまま)。

札を並びから振る所もここ (`numbered`。manifest の `kicker = "auto"`)。章の中の目次でない頁に
「章の番号-章の中で目次を除いて何枚目 | 章の名前」を振る。自分で `kicker` を書いた頁はそのまま (= 番号は数える)。
章の外の頁 (= 表紙など) と目次の頁には振らない。

⚠ **目次の宣言を読むのはここだけ** (`_chapter_of`、`_chapter_name`、`_item_name`、`_part_name`)。目次の型の宣言の形が
変わる時は、ここを `checks/declared/section_agenda.py` の `_chapters` と同じ読み方に追従させる。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from ..layout.types.bodies.skeleton import SUMMARY
from ..project.files.manifest import Entry, Manifest

#: 題が読めない頁 (= 複製と輸入の頁の題を、焼いた資料からも読めなかった時) の節の名前
UNNAMED = "Untitled"


#: 付録の目次が手本の目次から受け取る鍵 (= 題と中身と見た目。光らせる章は受け取らない)
_TAKEN_AFTER = ("title", "buckets", "look", "list_marks", "numbers")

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


def with_appendix(entries: Sequence[Entry]) -> tuple[Entry, ...]:
    """The pages, with each appendix agenda filled in and the appendix kept off the cards of every agenda."""
    if not any(_is_appendix(entry) for entry in entries):
        return tuple(entries)
    model = next((entry.data for entry in entries if _is_agenda(entry) and not _is_appendix(entry)
                  and _chapter_of(entry.data) is not None and entry.data.get("buckets")), None)
    if model is None:
        raise ValueError("an agenda with appendix = true takes after the first agenda that highlights one chapter, "
                         "and the deck has none")
    appendix = _short(str(model["buckets"][-1][0]))
    found = []
    for position, entry in enumerate(entries, start=1):
        if _is_agenda(entry):
            data = dict(entry.data)
            if _is_appendix(entry):
                own = sorted(data.keys() & {"highlight", "highlight_item"})
                if own:
                    raise ValueError(f"page {position}: an agenda with appendix = true marks the last chapter "
                                     f"by itself — take out {' and '.join(own)}")
                data = {**{key: model[key] for key in _TAKEN_AFTER if key in model}, **data}
                data["highlight"] = len(data["buckets"])
            buckets = data.get("buckets") or []
            # 付録の目次は付録のカードを光らせるので、付録を左の一覧にだけ出すのは、ほかの目次だけ
            if (not _is_appendix(entry) and data.get("look") == "cards" and len(buckets) > 1
                    and _short(str(buckets[-1][0])) == appendix):
                data.setdefault("list_only", [len(buckets)])
            entry = replace(entry, data=data)
        found.append(entry)
    return tuple(found)


def numbered(entries: Sequence[Entry]) -> tuple[Entry, ...]:
    """The pages, each declared page of a chapter given the kicker its place makes, unless it writes its own."""
    found = []
    counted: dict[int, int] = {}
    here: tuple[int, str] | None = None
    for entry in entries:
        if _is_agenda(entry):
            chapter = _chapter_of(entry.data)
            here = None if chapter is None else (chapter, _short(_chapter_name(entry.data, chapter)))
        elif here is not None:
            chapter, name = here
            counted[chapter] = counted.get(chapter, 0) + 1
            if entry.kind == "declare" and "kicker" not in entry.data:
                entry = replace(entry, data={**entry.data, "kicker": f"{chapter}-{counted[chapter]} | {name}"})
        found.append(entry)
    return tuple(found)


class ItemOrder(NamedTuple):
    """The items of one agenda page after a page moved.

    `chapters` は章ごとの小項目の並びで、小項目は動かす前に居た場所 `(章, 何番目)` (= どちらも 0 始まり)。
    `highlight_item` は、指している小項目の番号がずれた後の値 (= 指していなければ None)。
    """

    chapters: tuple[tuple[tuple[int, int], ...], ...]
    highlight_item: int | None


def followed(manifest: Manifest, source: int, target: int) -> dict[int, ItemOrder]:
    """How the agendas' items change when the page at `source` moves to `target` (both count from 0).

    The keys are the agenda pages' positions before the move; a page whose items stay as they are is left out.
    """
    count = len(manifest.entries)
    if source == target or not (0 <= source < count and 0 <= target < count):
        return {}
    moved = manifest.entries[source]
    if _is_agenda(moved):
        return {}
    entries = list(manifest.entries)
    entries.insert(target, entries.pop(source))
    left, joined = _chapters_of_pages(manifest.entries)[source], _chapters_of_pages(entries)[target]
    names = _page_names(moved, left)
    if left is None or joined is None or not names:
        return {}
    # 章ごとの、目次でない頁の位置と名前 (= 動かした後の並び)
    pages: dict[str, list[tuple[int, set[str]]]] = {}
    for position, (entry, chapter) in enumerate(zip(entries, _chapters_of_pages(entries))):
        if chapter is not None and not _is_agenda(entry):
            pages.setdefault(chapter, []).append((position, _page_names(entry, chapter)))
    parts = {(_short(_chapter_name(entry.data, chapter)), part) for entry in manifest.entries if _is_agenda(entry)
             and (chapter := _chapter_of(entry.data)) is not None
             and (part := _part_name(entry.data, chapter))}

    def place(chapter: str, item: str) -> int | None:
        """The position of the first page of the chapter the item names (= None when it names none, or a part)."""
        if (chapter, item) in parts:
            return None
        return next((position for position, said in pages.get(chapter, []) if item in said), None)

    found: dict[int, ItemOrder] = {}
    for position, entry in enumerate(manifest.entries):
        buckets = entry.data.get("buckets") if _is_agenda(entry) else None
        if not buckets:
            continue
        titles = [_short(str(chapter[0])) for chapter in buckets]
        if left not in titles or joined not in titles:
            continue
        here, there = titles.index(left), titles.index(joined)
        items = [[str(item[0] if isinstance(item, (list, tuple)) else item) for item in chapter[1]]
                 for chapter in buckets]
        order = [[(number, index) for index in range(len(chapter))] for number, chapter in enumerate(items)]

        def name(ref: tuple[int, int]) -> str:
            return items[ref[0]][ref[1]]

        if here != there:
            taken = [ref for ref in order[here]
                     if name(ref) in names and (left, name(ref)) not in parts and place(left, name(ref)) is None
                     and name(ref) not in items[there]]
            for ref in taken:
                order[here].remove(ref)
                order[there].insert(_slot([place(joined, name(other)) for other in order[there]], target), ref)
        elif any(place(left, name(ref)) is not None and name(ref) in names for ref in order[here]):
            slots = [index for index, ref in enumerate(order[here]) if place(left, name(ref)) is not None]
            arranged = sorted((order[here][index] for index in slots), key=lambda ref: place(left, name(ref)))
            for index, ref in zip(slots, arranged):
                order[here][index] = ref

        chapter, item = _chapter_of(entry.data), entry.data.get("highlight_item")
        marked = None
        if chapter is not None and _part_name(entry.data, chapter):
            marked = order[chapter - 1].index((chapter - 1, item - 1)) + 1
        if order != [[(number, index) for index in range(len(chapter))] for number, chapter in enumerate(items)]:
            found[position] = ItemOrder(tuple(map(tuple, order)), marked)
    return found


def _slot(places: list[int | None], position: int) -> int:
    """Where among items standing at `places` one for the page at `position` goes, keeping the pages' order."""
    later = next((index for index, place in enumerate(places) if place is not None and place > position), None)
    if later is not None:
        return later
    return max((index + 1 for index, place in enumerate(places) if place is not None), default=len(places))


def _chapters_of_pages(entries: Sequence[Entry]) -> list[str | None]:
    """The chapter each page stands in, by its name (= None before the first agenda and under one that marks no chapter)."""
    found: list[str | None] = []
    current: str | None = None
    for entry in entries:
        if _is_agenda(entry):
            chapter = _chapter_of(entry.data)
            current = _short(_chapter_name(entry.data, chapter)) or None if chapter is not None else None
        found.append(current)
    return found


def _page_names(entry: Entry, chapter: str | None) -> set[str]:
    """What an agenda's item may call a declared page: its title, and the short name after `|` in its kicker.

    札の後ろが章の名前そのものの時 (= 並びから振った札) は、頁の名前に数えない。
    """
    if entry.kind != "declare":
        return set()
    title, kicker = (_swapped(entry, key) for key in ("title", "kicker"))
    short = re.split(r"[|｜]", kicker, maxsplit=1)[1].strip() if re.search(r"[|｜]", kicker) else ""
    return {title.strip(), "" if short == chapter else short} - {""}


def _short(chapter: str) -> str:
    """A chapter's name without the summary written after it."""
    return chapter.split(SUMMARY, 1)[0].strip()


def _swapped(entry: Entry, key: str) -> str:
    """A declared page's words under `key`, with the words the manifest swaps in."""
    words = str(entry.data.get(key, ""))
    for old, new in entry.replace:
        # 差し替えは文字の並びの全体が一致した時だけ効く (= 焼くときと同じ決まり)
        words = new if words == old else words
    return words


def _is_agenda(entry: Entry) -> bool:
    """Whether the page is an agenda page the manifest declares (= a copied or imported page is never read)."""
    return entry.kind == "declare" and entry.data.get("type") == "agenda"


def _is_appendix(entry: Entry) -> bool:
    """Whether the page is the agenda that opens the appendix."""
    return _is_agenda(entry) and entry.data.get("appendix") is True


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
    if entry.kind == "declare" and (title := _swapped(entry, "title")):
        return title
    return (built_title(position) if built_title else "") or UNNAMED

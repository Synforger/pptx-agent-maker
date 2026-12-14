"""Which page of the edited deck is which page of the built one: by the id PowerPoint keeps for a page, then by how near their words are.

`compare` (= 字の差)・`frames` (= 図形の枠の差)・`parts` (= 部品の層の slide) が、同じ対応で頁を組にするための物。

⚠ **並び順の zip で突き合わせない。**頁を 1 つ動かすと、その間の頁が全部ずれて別の頁と比べられ、字の差が
偽で埋まる。slide の file 名 (`slide4.xml`) も当てにならない (= PowerPoint は保存のたびに表示の順で振り直す)。
`p:sldId` の id は頁を動かしても、保存し直しても変わらない。
"""

from __future__ import annotations

import difflib
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

from ..._common.page_label import page_label
from ..._common.slide import BuiltSlide, read
from .places import groups_of

#: id で決まらなかった頁を字の近さで結ぶ時の下限 (= 2 つの頁の字の並びが似ている割合)。見本の 5 頁の資料での実測は、
#: 雛形が同じで中身が違う別の頁どうしが 0.54、表のマスを 4 つ直した同じ頁が 0.69。別の頁の実測 × 1.1。
#: 下回る頁は足された頁と消えた頁として出す (= どちらに倒しても頁の字は全部出る。落ちるのは「同じ頁の直し」という読みだけ)
MIN_SIMILARITY = 0.6

_RELATIONSHIPS = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_SLIDE_ID = re.compile(r"<p:sldId\b([^>]*)>")
_ID = re.compile(r'(?<![\w:])id="(\d+)"')
_RELATION_ID = re.compile(r'\br:id="([^"]+)"')


@dataclass(frozen=True)
class PagePair:
    """A page of the built deck and the page of the edited deck that is it; one side is None for a page that was added or removed."""

    built: BuiltSlide | None
    edited: BuiltSlide | None
    #: 動かした頁か (= 組んだ版と直した版で、頁の並びの中の位置が頁の動きで変わった)
    moved: bool = False


@dataclass(frozen=True)
class Move:
    """One page the person moved: its place in the built deck, and its place in the edited one."""

    built_page: int
    edited_page: int

    def render(self, built_first: int = 1, edited_first: int = 1) -> str:
        """The move as a line, each page named by the number printed on it in its own deck."""
        return f"moved: {page_label(self.built_page, built_first)} -> {page_label(self.edited_page, edited_first)}"


def has_pages(deck: Path) -> bool:
    """Whether the package lists its pages (= a zip with only slide members, as a test writes one, does not)."""
    with zipfile.ZipFile(Path(deck)) as archive:
        return "ppt/presentation.xml" in archive.namelist()


def pair_pages(built: Path, edited: Path) -> list[PagePair]:
    """Every page of both decks as a pair: the edited pages in their order (= each with its built page, or none), then the built pages that are gone."""
    if not (has_pages(built) and has_pages(edited)):
        return []
    ours, theirs = read(Path(built)), read(Path(edited))
    our_ids, their_ids = _ids(Path(built)), _ids(Path(edited))
    ours_by_id = {our_ids[page.name]: page for page in ours if page.name in our_ids}
    found: dict[int, BuiltSlide] = {}
    taken: set[int] = set()
    for page in theirs:
        mine = ours_by_id.get(their_ids.get(page.name, ""))
        if mine is not None and mine.number not in taken:
            found[page.number] = mine
            taken.add(mine.number)
    nearest = _by_words([page for page in ours if page.number not in taken],
                        [page for page in theirs if page.number not in found])
    found.update(nearest)
    taken.update(mine.number for mine in nearest.values())
    stay = _stay(sorted((number, mine.number) for number, mine in found.items()))
    pairs = [PagePair(found.get(page.number), page, page.number in found and page.number not in stay)
             for page in theirs]
    return pairs + [PagePair(page, None) for page in ours if page.number not in taken]


def moves(built: Path, edited: Path) -> list[Move]:
    """The pages the person moved, each once (= the pages between it and where it went did not move)."""
    return [Move(pair.built.number, pair.edited.number) for pair in pair_pages(Path(built), Path(edited))
            if pair.moved and pair.built is not None and pair.edited is not None]


def slide_names(built: Path, edited: Path) -> dict[str, str] | None:
    """For each page of the edited deck that is a page of the built one, the file of its slide in the edited deck -> in the built deck.

    None when a deck does not list its pages (= the slide files are then taken by their names).
    """
    if not (has_pages(built) and has_pages(edited)):
        return None
    return {pair.edited.name: pair.built.name for pair in pair_pages(built, edited)
            if pair.built is not None and pair.edited is not None}


def _ids(deck: Path) -> dict[str, str]:
    """The id each slide file has in the deck's list of pages (= `p:sldId id`), which a move and a save keep."""
    with zipfile.ZipFile(deck) as archive:
        presentation = archive.read("ppt/presentation.xml").decode("utf-8")
        file_of = {relation.get("Id"): relation.get("Target", "").rsplit("/", 1)[-1]
                   for relation in ET.fromstring(archive.read("ppt/_rels/presentation.xml.rels"))
                   .iterfind(f"{_RELATIONSHIPS}Relationship")
                   if relation.get("Target", "").startswith("slides/")}
    found: dict[str, str] = {}
    for attributes in _SLIDE_ID.findall(presentation):
        slide_id, relation = _ID.search(attributes), _RELATION_ID.search(attributes)
        if slide_id and relation and relation.group(1) in file_of:
            found[file_of[relation.group(1)]] = slide_id.group(1)
    return found


def _by_words(left: list[BuiltSlide], right: list[BuiltSlide]) -> dict[int, BuiltSlide]:
    """The pages id did not decide, matched nearest first: edited page number -> built page (= those below `MIN_SIMILARITY` stay unmatched)."""
    words = {id(page): [text for group in groups_of(page) for text in group.texts] for page in (*left, *right)}
    scored = sorted(((difflib.SequenceMatcher(None, words[id(mine)], words[id(page)], autojunk=False).ratio(),
                      -abs(mine.number - page.number), mine, page) for mine in left for page in right),
                    key=lambda row: row[:2], reverse=True)
    found: dict[int, BuiltSlide] = {}
    taken: set[int] = set()
    for similarity, _, mine, page in scored:
        if similarity < MIN_SIMILARITY:
            break
        if page.number not in found and mine.number not in taken:
            found[page.number] = mine
            taken.add(mine.number)
    return found


def _stay(order: list[tuple[int, int]]) -> set[int]:
    """The edited pages that keep their order among the paired ones: the longest run that rises in the built deck too.

    頁を 1 つ 2 つ前へ動かすと、間の頁は番号がずれるだけで動いていない。動いたのは、この列に入らない頁。
    `order` は (直した版の頁, 組んだ版の頁) を直した版の順に並べた物。
    """
    tails: list[int] = []  # 長さ k+1 の列の、いちばん小さい末尾の位置
    before: list[int | None] = []
    for index, (_, built_page) in enumerate(order):
        slot = _first_not_below(tails, order, built_page)
        before.append(tails[slot - 1] if slot else None)
        if slot == len(tails):
            tails.append(index)
        else:
            tails[slot] = index
    stay: set[int] = set()
    index = tails[-1] if tails else None
    while index is not None:
        stay.add(order[index][0])
        index = before[index]
    return stay


def _first_not_below(tails: list[int], order: list[tuple[int, int]], value: int) -> int:
    """The first slot of `tails` whose page is not below `value` (= where `value` lands in the longest rising run)."""
    low, high = 0, len(tails)
    while low < high:
        middle = (low + high) // 2
        if order[tails[middle]][1] < value:
            low = middle + 1
        else:
            high = middle
    return low

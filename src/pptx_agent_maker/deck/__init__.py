"""Building a deck out of pages that already exist.

    _internal/        見本が持つ見た目と、型の頁が乗るレイアウト (= 部品を触る最下層は根の `_common/archive.py`)
    pages/slides.py   テンプレートの複製 / 過去デッキからの輸入
    pages/text.py     文言の置換
    pages/swap.py     絵と表の中身の入れ替え (= 人が整えた頁の形はそのまま)

⚠ **宣言しなかった頁は、閉じるときに消える。**旧世代では「表示から外す」だけで部品が
残り、それが PowerPoint の修復ダイアログの主因だった。掃除を呼ぶ手順にすると忘れるので、
**残す頁を宣言する**形にしてある ― 宣言が順序であり、宣言されなかったものは消える。
"""

from __future__ import annotations

import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .pages import slides as _slides
from .pages import text as _text
from .._common.archive import NUMBER_FRAME, Archive
from .pages.text import ReplacementMissed

__all__ = ["Deck", "Slide", "ReplacementMissed", "build"]


def build(workspace, manifest):
    """Assemble the deck a manifest describes (= `deck.build.build`)."""
    from .build import build as _build

    return _build(workspace, manifest)


class Slide:
    """One page in the deck being built."""

    def __init__(self, archive: Archive, name: str) -> None:
        self._archive = archive
        self.name = name

    @property
    def path(self) -> Path:
        return self._archive.slide(self.name)

    def replace(self, old: str, new: str, *, count: int = 1) -> "Slide":
        """Swap exact words. Missing text raises rather than passing silently."""
        _text.replace(self.path, old, new, count=count)
        return self

    def swap_pictures(self, files: list[Path]) -> "Slide":
        """New pictures into the page's pictures, in reading order (= `pages/swap.py`)."""
        from .pages.swap import swap_pictures
        swap_pictures(self._archive, self.name, files)
        return self

    def swap_tables(self, grids: list) -> "Slide":
        """New cells into the page's tables, in reading order, same shape only."""
        from .pages.swap import swap_tables
        swap_tables(self.path, grids)
        return self

    def blank_pictures(self, scratch: Path) -> int:
        """Every picture becomes a plain grey one of the same proportions (= `pages/swap.py`)."""
        from .pages.swap import blank_pictures
        return blank_pictures(self._archive, self.name, scratch)

    def forget_descriptions(self) -> int:
        """Drop the alt text shapes carry."""
        return _text.forget_descriptions(self.path)

    def words(self) -> list[str]:
        """Every run on the page — what `replace` can match."""
        return _text.words(self.path)

    def drop_marks(self) -> int:
        """Remove the red call-out frames (= a red line, no words) that came with a page imported from an earlier deck."""
        return _text.drop_annotation_marks(self.path)


class Deck:
    """A deck assembled from a specimen, page by page."""

    def __init__(self, archive: Archive) -> None:
        self._archive = archive
        self._pages: list[Slide] = []

    @classmethod
    @contextmanager
    def open(cls, specimen: Path | str, destination: Path | str) -> Iterator["Deck"]:
        """Unpack a specimen deck, hand it over, then write out what was declared."""
        specimen, destination = Path(specimen), Path(destination)
        with tempfile.TemporaryDirectory() as workdir:
            archive = Archive.unpack(specimen, Path(workdir) / "unpacked")
            deck = cls(archive)
            yield deck
            deck._settle()
            archive.pack(destination)

    def keep(self, page_number: int) -> Slide:
        """Keep the specimen's Nth page as it is, in this position (= no duplicate)."""
        order = self._archive.order_of()
        if not 1 <= page_number <= len(order):
            raise IndexError(f"the specimen has {len(order)} pages; asked for {page_number}")
        page = Slide(self._archive, order[page_number - 1])
        self._pages.append(page)
        return page

    @property
    def specimen_pages(self) -> int:
        """How many pages the deck being built from had to begin with."""
        return len(self._archive.order_of())

    def copy(self, page_number: int) -> Slide:
        """Duplicate the specimen's Nth page (= reading order, 1-based)."""
        order = self._archive.order_of()
        if not 1 <= page_number <= len(order):
            raise IndexError(f"the specimen has {len(order)} pages; asked for {page_number}")
        page = Slide(self._archive, _slides.duplicate(self._archive, order[page_number - 1]))
        self._pages.append(page)
        return page

    def bring(self, source: Path | str, page_number: int,
              relayout: str | None = None) -> Slide:
        """Import the Nth page of another deck, media and all.

        `relayout` は宣言で組んだ頁を持ち込むとき、乗せるレイアウトの部品の名前 (= 白紙に描いてあるので、
        どのレイアウトの上に乗っていたかを引き継がせない。名前は `Under.layout`)。過去デッキからの輸入では
        None ― その頁は元のレイアウトの上で作られている。

        ⚠ **赤い注目マークを落とすのは、過去デッキから輸入した頁だけ。**宣言で組んだ頁にも掛けていた間は、
        案件が色の役をその赤に決めると、その色の箱が全部、何も言わずに消えた ― 宣言の頁の図形は
        全部、いま書いた人が置いた物。道具が組んだ頁を人が直した版 (= 取り込みが凍らせた頁。図形が `pam:` の名前を
        持つ) も同じで、何も落とさない。マークは線が赤で字を持たない図形だけ (= `drop_annotation_marks`)。
        """
        page = Slide(self._archive, _slides.import_from(self._archive, Path(source), page_number,
                                                        relayout=relayout))
        if not relayout:
            page.drop_marks()
        self._pages.append(page)
        return page

    @property
    def pages(self) -> list[Slide]:
        """The pages declared so far, in the order they will read."""
        return list(self._pages)

    def _count_after_the_cover(self) -> None:
        """Start the count at 0 when the first page carries no number and a later one does.

        表紙は番号を出さない頁として作られる (= 頁番号の枠を持たない)。数え始めが 1 のままだと、表紙が
        1 頁目に数えられ、表紙の次の頁に「2」が出る。0 から数えれば、番号の出る最初の頁が 1 になる。

        ⚠ **見本が数え始めを自分で書いている資料は、そのまま** (= テンプレートを作った人の決め)。1 枚目が
        番号を持つ資料 (= 表紙の無い、1 枚目から本文の資料) も、1 から数えるまま。
        """
        if self._archive.counts_from() is not None:
            return
        numbered = [bool(NUMBER_FRAME.search(page.path.read_text(encoding="utf-8"))) for page in self._pages]
        if any(numbered) and not numbered[0]:
            self._archive.count_from(0)

    def _settle(self) -> None:
        """Keep what was declared, in the order declared; remove everything else."""
        if not self._pages:
            raise ValueError("a deck with no pages is not a deck")
        kept = [page.name for page in self._pages]
        for name in self._archive.slide_names():
            if name not in kept:
                self._archive.unregister_slide(name)
        self._archive.set_order(kept)
        self._count_after_the_cover()
        self._archive.drop_unreferenced_media()
        self._archive.drop_unreferenced_parts()

"""Where the pictures of a deck's pages stand and what they are called (= judgement only; `pages` writes them).

`pages` が書く絵と PDF の名前と置き場を決める。読み書きはしない。頁の絵の名前は、PowerPoint が頁に刷る番号で付ける
(= 表紙に番号を付けない資料は表紙が `p00.png`)。人は刷られた番号で頁を言うので、絵の名前と話す番号が同じになる。
"""

from __future__ import annotations

from pathlib import Path

#: 番号の桁の下限 (= 表紙が 0 の資料で `p00`、`p01` と並べる)。頁が増えて桁が足りなくなれば桁を増やす
MIN_DIGITS = 2


def picture_names(first_number: int, count: int) -> list[str]:
    """The file name of each of `count` pages, in reading order: `p` and the number PowerPoint prints on it.

    隠した頁も数に入る (= 刷られる番号は `開始 + 頁の位置 - 1`)。桁は一番大きい番号に合わせ、並べ替えが番号順になる。
    """
    digits = max(MIN_DIGITS, len(str(first_number + count - 1)))
    return [f"p{first_number + position:0{digits}d}.png" for position in range(count)]


def pictures_folder(pages: Path, deck: Path) -> Path:
    """The folder one deck's pictures and PDF stand in: the project's `pages` folder, and the deck's name under it."""
    return pages / deck.stem


def pdf_name(deck: Path) -> str:
    """The file name of a deck's PDF."""
    return f"{deck.stem}.pdf"


def summary(pdf: Path, folder: Path, names: list[str], first_number: int) -> list[str]:
    """The lines `pages` prints: where the PDF and the pictures are, and which number the first page carries."""
    return [f"pdf       {pdf}",
            f"pictures  {folder}  ({names[0]} .. {names[-1]}, {len(names)} pages)",
            f"the numbers are the ones PowerPoint prints (the first page = {first_number})"]

"""Compare the pages of two versions of a deck.

    page_difference.py   1 頁の比べた結果 (= 違う画素の数、または片方に頁が無い)
    holdings.py          1 頁が持つ絵・グラフ・表・字の数と名前 (= 判定)
    contents.py          2 つの版で足した・消えた・動いた物を行にする (= 判定)
    pictures.py          2 つの資料の頁の絵を重ねて、違う画素を数える (= 判定)
    report.py            結果を 1 頁 1 行と「変わった頁 N / 全 M」と中身の差の行にする。書体が無い時の 1 行も (= 判定)
    asked_pages.py       頼まれた頁と変わった頁を突き合わせる (= 判定。`compare --asked`)
    bake.py              前後の資料を 1 つの process で頁ごとの絵に描く (= プレビューと同じ LibreOffice と pdftoppm)
    decks.py             2 つの資料を描いて比べる。頁が持つ物も読んで比べる
    fonts.py             資料が名指した書体と、この機械に無い書体 (= 読み書き。`fc-match` を呼ぶ)
    font_match.py        `fc-match` の答えから、書体が入っているかを決める (= 判定)

⚠ 描くのに LibreOffice (`soffice`) と poppler (`pdftoppm`) が要る。プレビューが見つけるのと同じ所から見つける。
"""

from __future__ import annotations

from .asked_pages import AskedPages, parse_page_numbers, render_asked, sort_by_asked
from .contents import content_changes
from .decks import compare_contents, compare_decks
from .fonts import fonts_named, missing_fonts
from .page_difference import PageDifference
from .pictures import compare_pictures, count_differing_pixels
from .report import changed_count, render_contents, render_font_note, render_report

__all__ = ["PageDifference", "compare_decks", "compare_contents", "content_changes", "render_contents",
           "compare_pictures", "count_differing_pixels",
           "changed_count", "render_report", "render_font_note", "fonts_named", "missing_fonts",
           "AskedPages", "parse_page_numbers", "sort_by_asked", "render_asked"]

"""How tall boxes of words stand, and the height they share (= `card_height`, `spread`), and the `align_rows` a flow and a roadmap both read."""

from __future__ import annotations

from ...parts.page import Page, card_text
from .read import Spec
from .registry import PageTypeError


def card_height(page: Page, cards, width: int, columns: int) -> int:
    """How tall the tallest card has to be for its own words.

    ⚠ **カードに頁の高さを配らない** ― 3 行のカードが 12cm の枠に入ると、字のうしろに
    その差ぶんの空きが残る (= 焼いて初めて出た)。

    ⚠ **行数は箱が実際に折る数で数える** (= `wraps`)。全角 1 文字ぶんで数えていた間は、
    英数字の短い見出しが 2 行と数えられ、箱の中に 1 行ぶんの空白ができた。
    """
    s, ty = page.theme.spacing, page.theme.type
    columns = max(columns, 1)
    column = (width - s.gap_m * (columns - 1)) // columns
    inner = max(column - 2 * s.pad - 2 * s.text_inset, 1)   # 文字が使える幅
    tallest = 0
    for card in cards:
        # アイコンの在る箱は、文字がアイコンの右に寄るぶん狭く、アイコンより低くはならない
        room = max(inner - (s.icon + s.gap_s if card.style.icon else 0), 1)
        head, body = card_text(page.theme, card, room)
        tall = head + (s.gap_s if head and body else 0) + body
        tallest = max(tallest, tall, s.icon if card.style.icon else 0)
    return tallest + 2 * s.pad


def spread(extra: int, count: int) -> list[int]:
    """`extra` shared out equally among `count` boxes, the last taking what rounding leaves.

    `box_height = "page"` の資料で、字の分の高さを超えたぶんを箱へ配る 1 か所 (= 流れ・道のり・カード・
    組み立ての段のどれも、同じ配り方)。字の分に等しく足すので、字の多い箱は字の少ない箱より高いまま。
    """
    share, left = divmod(max(extra, 0), count)
    return [share] * (count - 1) + [share + left]


def aligned_rows(spec: Spec, what: str) -> bool:
    aligned = spec.get("align_rows", False)
    if not isinstance(aligned, bool):
        raise PageTypeError(f"{what}: `align_rows` is true or false, not {aligned!r}")
    return aligned

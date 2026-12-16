"""One table of sizes, colours and type. Pages reference it; they never pick their own.

**デザインが毎回変わるのは、頁が自分で寸法と色を決めるから。**同じ役割の頁を
別の週に書くと、書いた人 (や私) の気分で 2 pt ずれ、灰色が 3 種類に増える。
ここを 1 枚に閉じ込め、頁からは名前でしか触れないようにする。

An entire deck's look is this file. Change a token, every page moves together.

A project may set three things for its own through `theme_from` at the bottom: the
typeface, the palette, and how large the type is — by saying what the deck is for
(`use`), and, role by role, with a size of its own. Margins and spacing stay here: a
project that can move its own margins is a project whose pages change shape from one
round to the next.
"""

from pptx_agent_maker.layout.geometry import pt
from pptx_agent_maker.layout.tokens._error import ThemeError
from pptx_agent_maker.layout.tokens._fonts import MARK_FACE, MONO_FACE, advance
from pptx_agent_maker.layout.tokens._palette import ALLOWED, LARGE_BOLD, LARGE_SIZE, SHADE_LOOKS, Palette, READABLE, READABLE_LARGE, allowed_pairs, contrast, reading_floor
from pptx_agent_maker.layout.tokens._settings import theme_from
from pptx_agent_maker.layout.tokens._spacing import Band, Blank, Merge, Spacing, Under, divides, merged_rows, table_column_count
from pptx_agent_maker.layout.tokens._theme import DEFAULT, SLIDE_16_9, Theme
from pptx_agent_maker.layout.tokens._type import BAND_LOOKS, BAND_WASHES, BAR_LOOKS, BOX_HEIGHTS, CAPTION_LOOKS, CARD_LOOKS, DERIVED, KICKERS, LEADING, LEADINGS, PAPER, ROLES, SIZED, SPACED, STATEMENT_SCALE, STRONG_LINES, TABLE_LOOKS, TENTATIVE_LOOKS, TIGHTENED, Type, USES

__all__ = [
    "ALLOWED",
    "BAND_LOOKS",
    "BAND_WASHES",
    "BAR_LOOKS",
    "BOX_HEIGHTS",
    "Band",
    "Blank",
    "CAPTION_LOOKS",
    "CARD_LOOKS",
    "DEFAULT",
    "DERIVED",
    "KICKERS",
    "LARGE_BOLD",
    "LARGE_SIZE",
    "LEADING",
    "LEADINGS",
    "MARK_FACE",
    "MONO_FACE",
    "Merge",
    "PAPER",
    "Palette",
    "READABLE",
    "READABLE_LARGE",
    "ROLES",
    "SHADE_LOOKS",
    "SIZED",
    "SLIDE_16_9",
    "SPACED",
    "STATEMENT_SCALE",
    "STRONG_LINES",
    "Spacing",
    "TABLE_LOOKS",
    "TENTATIVE_LOOKS",
    "TIGHTENED",
    "Theme",
    "ThemeError",
    "Type",
    "USES",
    "Under",
    "advance",
    "allowed_pairs",
    "contrast",
    "divides",
    "merged_rows",
    "pt",
    "reading_floor",
    "table_column_count",
    "theme_from",
]

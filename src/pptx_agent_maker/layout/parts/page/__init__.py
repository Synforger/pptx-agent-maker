"""A page is declared by stacking and dividing, never by coordinates.

頁は上から順に「帯を置く」「残りを割る」だけで組む。**座標を書く口が無い**ので、
枠から出ることも、兄弟が重なることも起こらない ― 後から探す検査ではなく、
置き方の側で閉じている。

置ける物は意義を 1:1 で説明できる最小セットだけ:

* `title_bar` ― その頁が何の頁か (= 題と、その上か左に置く小さい字)
* `band` ― 条件の宣言 (= 上) と結論 (= 下)
* `box` ― 並ぶカード
* `panel` ― 他の箱を中に持つ箱 (= 見出しと線を左上に置く。中の割り方は呼ぶ側)
* `figure` ― 実物の絵。縦横比は必ず保つ
* `table` ― 小さい表 (= 頁の主役にはしない)
* `note` ― 表や図の読み方 1〜2 行
* `points` ― 読み手に渡す要点の並び
* `caption` ― 置いた物の下に付く短い名
* `marker` ― 段と段の間の向き (= 文字で置く)
* `bar` ― 期間を占める棒 (= 文字を自分で持つ 1 つの図形)
* `span` ― 期間の性格を示す帯
* `period` ― 期間の名前 (= 列の見出しの枠)
* `stripe` ― 列を 1 つおきに塗る薄い地
* `diamond` ― 時点の印
* `tick` ― 済んだ時点の印 (= ✔)
* `rule` ― 区切りの細い線
* `label` ― 棒や印の隣、列の頭に付く 1 行の名前
* `lane` ― レーンの名前
* `chart` ― 数字から描くグラフ (= 人が PowerPoint で数字を直せる)
* `footer` ― 出所
* `sticker` ― 頁の性格を言う札 (= 暫定・イメージ。題の帯の右端に 1 つ)

⚠ **図解を 1 つも持たない頁は組めない** (= 表と文章だけの頁を人に見せない。例外は `types.skeleton()` の型)。
"""

from __future__ import annotations

from ._kinds import CARD_ALIGNS, VOICE_WIDTH, Card, Held, LaidTable, PageFullError, Panel, Voice, card_text
from ._page import Page

__all__ = [
    "CARD_ALIGNS",
    "VOICE_WIDTH",
    "Card",
    "Held",
    "LaidTable",
    "Page",
    "PageFullError",
    "Panel",
    "Voice",
    "card_text",
]

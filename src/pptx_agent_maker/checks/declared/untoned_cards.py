"""A card with no `tone`, in a project that names its own grounds (= told without stopping a build: forgetting a colour's name is a matter of taste).

案件が `[theme.grounds]` で地に名前 (= 意味) を付けている資料では、カードの地の色が意味を運ぶ。`tone` を書き
忘れたカードは道具の既定の薄い地 (= `box`) になり、案件が名付けた地のどれかと見分けがつかないことがある
(= 既定の薄い橙が、案件の橙の地と同じに見えた)。名前を宣言していない案件では、地は意味を運ばないので見ない。

見るのは宣言で組む頁のカード (= `cards` の並びと、`compose` のマスや入れ物の中の `card`)。輪 (`ring`) と木
(`tree`) の箱はカードと同じ書き方で、同じに数える (= 木は根と、`children` の下の子の全部。箱が `rows` で持つ中の段の
カードも)。箱が `tone` を書けるかは、組む側の木の箱の鍵 (`TREE_KEYS`) が決める。`["見出し", "本文"]` の書き方は
`tone` を持てないので、名前を宣言した案件では当たる (= 表の書き方にして `tone` を書く)。
"""

from __future__ import annotations

from ...layout.types.bodies.arrange import TREE_KEYS
from ..finding import Finding

NAME = "untoned_cards"
#: a hit is reported and ends neither `build` nor `check` with 1 (= `checks.stopping`)
STOPS = False


#: 箱の「地の役」と、箱の中に別の宣言 (= 中の段・子の箱) を持つ鍵 (= 組む側の木の箱の鍵から引く)
TONE = "tone"
CHILDREN = "children"


def _box(box) -> int:
    """How many boxes under `box` say no `tone`: the box itself, the rows it holds, and its children."""
    count = 0 if isinstance(box, dict) and TONE in box else 1
    if not isinstance(box, dict):
        return count
    for key in TREE_KEYS:
        if key == CHILDREN and isinstance(box.get(key), list):
            count += sum(_box(child) for child in box[key])
        elif key in box and key != TONE:
            count += _untoned(box[key])
    return count


def _untoned(written) -> int:
    """How many cards (= the boxes of `cards`, `card`, `ring` and `tree`) under `written` say no `tone`."""
    count = 0
    if isinstance(written, dict):
        for key, value in written.items():
            if key in ("cards", "ring") and isinstance(value, list):
                count += sum(_box(card) for card in value)
            elif key in ("card", "tree"):
                count += _box(value)
            else:
                count += _untoned(value)
    elif isinstance(written, list):
        count += sum(_untoned(value) for value in written)
    return count


def run(manifest, theme=None, config: dict | None = None) -> list[Finding]:
    """A project may switch the check off (= `[checks] untoned_cards = false`)."""
    if (config or {}).get(NAME, True) is False or theme is None or not theme.ground_names():
        return []
    findings: list[Finding] = []
    for number, entry in enumerate(manifest.entries, start=1):
        if entry.kind != "declare":
            continue
        count = _untoned(entry.data)
        if count:
            findings.append(Finding(
                NAME, number, str(entry.data.get("title", ""))[:60],
                f"{count} card{'s' if count > 1 else ''} with no `tone` — in a project that names its grounds "
                "(`[theme.grounds]`), a card without one takes the plain ground `box`; write the tone it means"))
    return findings

"""A card or a box whose body runs long at the width of its box (= told without stopping a build).

カードと箱の本文は、読み手が図を見ながら拾う言葉。行が続くと本文は読まれず、頁は字の壁になる。行の数は、
置いた箱の字の幅で折って数える (= 改行も数える)。見るのは宣言で組む頁の、カードの本文の全部 (= `cards`、
`compose` のマスと入れ物の中の `card`、流れ図と道のりのノード、輪と木の箱)。

止めないのは、箇条書きの本文や、字を読ませる頁では長くてよいことがあるため。目次の頁は見ない (= 本文は章の
中身の一覧)。言うのは行の数だけで、言葉が要るかは測れない。

`LIMIT` は見本の資料の行の数の分布から置いた値で (= ほとんどのカードは 1〜3 行)、案件が
`[checks] long_card = <行の数>` で変えられ、`false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...layout.parts.elements import Text, bullet_indent
from .._internal.laid_pages import LaidPage, laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "long_card"
STOPS = False
#: カードの本文が取ってよい行の数
LIMIT = 4


def _limit(config: dict | None) -> int | None:
    """How many lines a body may run to (= None when the project switched the check off)."""
    said = (config or {}).get(NAME, True)
    if said is False:
        return None
    if said is True:
        return LIMIT
    if isinstance(said, bool) or not isinstance(said, int) or said < 1:
        raise ValueError(f"[checks] {NAME} is {said!r} — the number of lines a card's body may run to (= {LIMIT}), "
                         "or false")
    return said


def body_lines(page: LaidPage) -> list[tuple[int, str]]:
    """(how many lines, the words) of each card's body on the page."""
    found = []
    for each in page.elements:
        if not (isinstance(each, Text) and each.kind == "box_body"):
            continue
        room = each.rect.width - 2 * page.theme.spacing.text_inset
        if each.bullets:
            room -= bullet_indent(each.size)
        found.append((page.theme.wraps(each.text, max(room, 1), each.size, bold=each.bold), each.text))
    return found


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    limit = _limit(config)
    if limit is None:
        return []
    findings: list[Finding] = []
    for page in laid_pages(manifest, theme):
        if page.data.get("type") == "agenda":
            continue
        long = [(lines, text) for lines, text in body_lines(page) if lines > limit]
        if not long:
            continue
        lines, text = max(long, key=lambda found: found[0])
        head = text.split("\n")[0][:20]
        findings.append(Finding(
            NAME, page.number, page.title,
            f"{len(long)} card{'s' if len(long) > 1 else ''} with a body over {limit} lines, the longest {lines} "
            f"(= \"{head}…\") — cut the words, or give the box more width"))
    return findings

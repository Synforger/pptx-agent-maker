"""Small notes piled on a page: a footer over 2 lines, or a footer beside 2 more notes (= told without stopping).

頁の下の注と絵の下の注は、読み手が最後まで読まない小さな字で、並ぶほど図の場所を取る。数える注は、`footer`、
読み方 (= `note` と `role = "reading"`)、文になっている絵の下の説明 (= 句点を持つか、3 行以上)。絵の名前
(= 2 行までの短い説明) は数えない。

止めないのは、社外に出す資料の出典のように、削れない注があるため。注が要るかどうかは測れない。
案件が `[checks] many_notes = false` で外せる。
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ...layout.parts.elements import Text
from .._internal.laid_pages import LaidPage, laid_pages
from ..finding import Finding

if TYPE_CHECKING:
    from ...layout.tokens import Theme
    from ...project.files.manifest import Manifest

NAME = "many_notes"
STOPS = False
#: 頁の下の注が取ってよい行の数
FOOTER_LINES = 2
#: `footer` のある頁で、これだけ注が並べば言う
NOTES_BESIDE = 2
#: これより行の多い絵の下の説明は、名前でなく注
NAME_LINES = 2


def _lines(page: LaidPage, each: Text) -> int:
    room = max(each.rect.width - 2 * page.theme.spacing.text_inset, 1)
    return page.theme.wraps(each.text, room, each.size, bold=each.bold)


def _is_note(page: LaidPage, each: Text) -> bool:
    if each.kind == "note":
        return True
    return each.kind == "caption" and ("。" in each.text or each.text.rstrip().endswith(".") or _lines(page, each) > NAME_LINES)


def run(manifest: Manifest, theme: Theme | None = None, config: dict | None = None) -> list[Finding]:
    if (config or {}).get(NAME, True) is False:
        return []
    findings: list[Finding] = []
    for page in laid_pages(manifest, theme):
        texts = [each for each in page.elements if isinstance(each, Text)]
        footers = [each for each in texts if each.kind == "footer"]
        if not footers:
            continue
        said = []
        lines = max(_lines(page, each) for each in footers)
        if lines > FOOTER_LINES:
            said.append(f"the footer runs to {lines} lines")
        notes = sum(_is_note(page, each) for each in texts)
        if notes >= NOTES_BESIDE:
            said.append(f"{notes} more notes stand beside the footer")
        if said:
            findings.append(Finding(
                NAME, page.number, page.title,
                f"{' and '.join(said)} — keep what a reader cannot do without, and put the reading in the figure"))
    return findings

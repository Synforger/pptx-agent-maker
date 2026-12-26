"""The declared pages of a manifest as they are laid out, for the checks that need widths, frames and neighbours.

絵の枠も箱の幅も、頁を組まないと決まらない。ここは `task frames` と同じ道 (= `deck/build.py` の `declared_page` と
`placed_elements`) で宣言の頁を組み、焼かずに置かれた要素を返す。要素は宣言の中の道 (= `where`) を持つので、
マス・入れ物・`layers`・recipe を展開した後の中まで、同じ 1 つの並びで読める。

呼ぶのは `declared/` の、置かれた物を見る検査。案件は manifest の file の場所から引く (= 一番近い上の
`workspace.toml`)。file を持たない manifest と、案件が引けない manifest は、頁を返さない。組めない頁も返さない
(= 組めない理由を言うのは `build`。`build` の後の検査では、全部の頁が組める)。
"""

from __future__ import annotations

from dataclasses import dataclass

from ...layout.parts.elements import Element
from ...layout.tokens import Theme
from ...project.files.manifest import ManifestError
from ...project.files.workspace import Workspace, WorkspaceError


@dataclass(frozen=True)
class LaidPage:
    """One declared page: its number in the manifest, what it wrote, its look and what was placed on it."""

    number: int
    data: dict
    theme: Theme
    elements: tuple[Element, ...]

    @property
    def title(self) -> str:
        return str(self.data.get("title", ""))[:60]


#: 直前に組んだ 1 回分 (= 同じ manifest と見た目を、検査ごとに組み直さない)
_last: list = []


def laid_pages(manifest, theme: Theme | None) -> list[LaidPage]:
    """Every declared page of the manifest, laid out (= empty when the manifest names no file of a project)."""
    if _last and _last[0] is manifest and _last[1] is theme:
        return _last[2]
    source = getattr(manifest, "source", None)
    if source is None or theme is None:
        return []
    try:
        workspace = Workspace.holding(source)
    except WorkspaceError:
        return []
    # 組む側は検査を呼ぶ側でもあるので、読み込みの輪を作らないようにここで引く
    from ...deck.build import declared_page, placed_elements

    pages = []
    for number, entry in enumerate(manifest.entries, start=1):
        if entry.kind != "declare":
            continue
        try:
            page = declared_page(workspace, manifest, entry, number, theme)
            elements = tuple(placed_elements(page, number))
        except ManifestError:
            continue
        pages.append(LaidPage(number, entry.data, page.theme, elements))
    _last[:] = [manifest, theme, pages]
    return pages

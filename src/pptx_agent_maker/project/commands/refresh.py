"""Handing an existing project what a newer toolkit carries.

`init` は、その時のツールが持つ task の口と手順書を案件へ**写す**。写した物は案件に残るので、
ツールを更新しても**既存の案件には新しい task も新しい手順書も届かない** ― 案件で起動した
エージェントは、ツールにある口を知らないまま古い手順で組む。

ここはツールが持つ file だけを最新に置き換える。案件の file (= manifest、設定、テンプレート、
素材、焼いたデッキ、recipe、`Taskfile.project.yml`) には触らない (`Taskfile.project.yml` は無ければ
雛形を置くだけ)。置き換える前の版は `.deck/replaced/<時刻>/` に控える。
古い名前の状態の folder (= `state_folder.py` の `PREVIOUS_STATE`) だけを持つ案件は、ここが 1 回の改名で `.deck/` へ移す
(= ほかの命令は移さず、古い folder をそのまま読み書きする)。両方在る時は何も書かずに言って止まる。

⚠ **手で直した file は、黙って置き換えない。**前に書いた時の指紋 (= `owned_record`) と今の file が
違えば、新しい版で消える行を見せて止まる。記録の無い案件は、今の file が道具の配った版 (= `owned_history`)
のどれかと同じなら、手は入っていない。`force` で控えを取って置き換える。
"""

from __future__ import annotations

import filecmp
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..files.state_folder import PREVIOUS_STATE, STATE, both_exist, move_previous, state_folder
from .lost_lines import lost_lines
from .owned_history import known_versions
from .owned_record import fingerprint, load, owned_files, save
from .scaffold import TEMPLATE

#: 案件の持ち物。無ければ雛形を置き、在れば触らない
PROJECT_TASKFILE = "Taskfile.project.yml"


@dataclass(frozen=True)
class Refreshed:
    """What a `refresh` did: what it replaced, what it added, where the old ones went, what it stopped on."""

    changed: list[str]
    added: list[str]
    kept: Path | None
    #: 手が入っていて置き換えなかった file と、新しい版で消える行 (= 空でない時は何も書いていない)
    held: dict[str, list[str]]
    #: 古い名前の状態の folder を `.deck/` へ移した時 True
    moved_state: bool = False


def stale(root: Path | str) -> list[str]:
    """The toolkit's own files the project holds in another version, or lacks (= what `refresh` would put down).

    ⚠ **版の文字では比べない。**ツールの中身が変わっても版の文字は同じことがあり、案件の手順書が古いまま
    「up to date」と言った。比べるのは中身。
    """
    root = Path(root)
    changed = _differing(root)
    if not (root / PROJECT_TASKFILE).is_file():
        changed.append(PROJECT_TASKFILE)
    if state_folder(root).name == PREVIOUS_STATE:
        changed.append(PREVIOUS_STATE)
    return changed


def refresh(root: Path | str, *, force: bool = False) -> Refreshed:
    """Replace the toolkit's own files in a project, unless a person edited one and `force` is not given."""
    root = Path(root)
    if both_exist(root):
        raise RuntimeError(f"refresh stopped, and wrote nothing: this project holds both {PREVIOUS_STATE}/ and "
                           f"{STATE}/ — keep the one with the pages and the record you want in {STATE}/, "
                           f"and remove the other, then run `task refresh` again")
    changed = _differing(root)
    held = {} if force else _held(root, changed)
    if held:
        return Refreshed([], [], None, held)

    moved_state = move_previous(root)
    kept = root / STATE / "replaced" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for relative in changed:
        target = root / relative
        if target.is_file():
            (kept / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, kept / relative)
    # ⚠ 案件の足し場を先に置く (= 新しい Taskfile.yml はこれを読み込むので、無いまま置くと task が動かない)
    added = _place_project_taskfile(root)
    for relative in changed:
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(TEMPLATE / relative, target)
    save(root, TEMPLATE)
    return Refreshed(changed, added, kept if kept.exists() else None, {}, moved_state)


def _differing(root: Path) -> list[str]:
    """The owned files the project lacks or holds with other content."""
    return [relative for relative in owned_files(TEMPLATE)
            if not (root / relative).is_file()
            or not filecmp.cmp(TEMPLATE / relative, root / relative, shallow=False)]


def _held(root: Path, differing: list[str]) -> dict[str, list[str]]:
    """The files a person edited, with the lines a newer version would drop from each.

    - 指紋が在り、今の file と同じ → 書いたまま (= 置き換えてよい)
    - 指紋が在り、今の file と違う → 手が入っている
    - 指紋が無い (= 記録より前の案件) → 道具が配った版のどれとも違えば、手が入っている
    """
    record = load(root)
    held: dict[str, list[str]] = {}
    for relative in differing:
        target = root / relative
        if not target.is_file():
            continue
        lost = lost_lines(target.read_text(encoding="utf-8", errors="replace"),
                          (TEMPLATE / relative).read_text(encoding="utf-8", errors="replace"))
        current = fingerprint(target)
        edited = current != record[relative] if relative in record else current not in known_versions(relative)
        if edited:
            held[relative] = lost
    return held


def _place_project_taskfile(root: Path) -> list[str]:
    """Put the project's own Taskfile down when it has none; leave one that is there alone."""
    target = root / PROJECT_TASKFILE
    if target.is_file():
        return []
    shutil.copy2(TEMPLATE / PROJECT_TASKFILE, target)
    return [PROJECT_TASKFILE]

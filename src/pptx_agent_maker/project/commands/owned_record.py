"""The record of what `init` and `refresh` last wrote of the toolkit's own files in a project.

誰が呼ぶか: `scaffold.create` (= 写した時) と `refresh` (= 置き換える前に読み、置き換えた後に書く)。
file ごとの中身の指紋 (sha256) を 1 本の json に持つ。指紋が今の file と違えば、その file は書いた後に
人が手を入れている。
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ..files.state_folder import STATE, placed

#: ツールが持ち、案件が持たない file (= プロジェクトテンプレートからの相対 path)
TOOL_OWNED = ("Taskfile.yml", "_README.md", ".claude/skills/deck")
RECORD = f"{STATE}/owned.json"


def owned_files(template: Path) -> list[str]:
    """Every file the toolkit owns in `template`, as a path from its root, in a fixed order."""
    found: list[str] = []
    for owned in TOOL_OWNED:
        source = template / owned
        files = sorted(p for p in source.rglob("*") if p.is_file()) if source.is_dir() else [source]
        found.extend(file.relative_to(template).as_posix() for file in files)
    return found


def fingerprint(path: Path) -> str:
    """The sha256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(root: Path) -> dict[str, str]:
    """What was recorded for a project; empty when nothing was, or the record cannot be read."""
    try:
        data = json.loads(placed(root, RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(relative): str(digest) for relative, digest in data.items()}


def save(root: Path, template: Path) -> None:
    """Record the fingerprint of each owned file of `template`, which the project now holds.

    ⚠ 呼ぶのは、案件の file が template の物と同じになった後だけ (= 同じでない file の指紋を書くと、
    手の入った file を「書いたまま」と読む)。
    """
    record = {relative: fingerprint(template / relative) for relative in owned_files(template)}
    text = json.dumps(record, indent=2, sort_keys=True) + "\n"
    target = placed(root, RECORD)
    if target.is_file() and target.read_text(encoding="utf-8") == text:
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")

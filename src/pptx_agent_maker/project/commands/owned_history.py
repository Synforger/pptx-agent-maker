"""Which versions of the toolkit's own project files the toolkit has handed out.

誰が呼ぶか: `refresh` (= 記録の無い案件の file が、道具が配った版そのままかを見分ける)。表の真値は
`owned_history.json` で、`task owned-history` が git の履歴から書く。
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

TABLE = Path(__file__).with_name("owned_history.json")


def known_versions(relative: str) -> frozenset[str]:
    """The sha256 of every version of a toolkit-owned file that was handed out; empty for a path it never owned."""
    return _table().get(relative, frozenset())


@cache
def _table() -> dict[str, frozenset[str]]:
    try:
        data = json.loads(TABLE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {relative: frozenset(versions) for relative, versions in data.items()}

"""Write the table of every version of the toolkit's own project files that was ever handed out.

`task owned-history` が呼ぶ。`refresh` は、記録の無い案件の file が「道具が配った版」かをこの表で見分ける
(= `src/pptx_agent_maker/project/commands/owned_history.json`)。

表は path ごとに、git の履歴にある全部の版と、今の checkout の版の sha256 を持つ。型の持ち物を変えたら、
その commit の前にこれを流す (= 今の版が表に無いと、試験が赤になる)。履歴を読むので、浅い clone では流せない。
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from pptx_agent_maker.project.commands.owned_history import TABLE  # noqa: E402
from pptx_agent_maker.project.commands.owned_record import owned_files  # noqa: E402
from pptx_agent_maker.project.commands.scaffold import TEMPLATE  # noqa: E402


def main() -> int:
    if _git("rev-parse", "--is-shallow-repository").strip() == "true":
        print("error: this clone is shallow, so the history of the template is not all here", file=sys.stderr)
        return 1
    table = {relative: _versions(relative) for relative in owned_files(TEMPLATE)}
    TABLE.write_text(json.dumps(table, indent=2) + "\n", encoding="utf-8")
    for relative, versions in table.items():
        print(f"{len(versions):4d}  {relative}")
    print(f"wrote {TABLE.relative_to(ROOT)}")
    return 0


def _versions(relative: str) -> list[str]:
    """The sha256 of each version a file had in the history (the file followed across renames), and of its version now."""
    path = (TEMPLATE / relative).relative_to(ROOT).as_posix()
    listed = _git("log", "--follow", "--format=%x00%H", "--name-only", "--", path).split("\x00")
    found = {hashlib.sha256((ROOT / path).read_bytes()).hexdigest()}
    for entry in listed:
        if not entry.strip():
            continue
        commit, *names = entry.split()
        shown = subprocess.run(["git", "show", f"{commit}:{names[0]}"], cwd=ROOT, capture_output=True)
        if shown.returncode == 0:  # その commit が消した版は、中身が無い
            found.add(hashlib.sha256(shown.stdout).hexdigest())
    return sorted(found)


def _git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True, check=True).stdout


if __name__ == "__main__":
    sys.exit(main())

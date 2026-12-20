"""The name of the folder the toolkit keeps its state in, beside a project's own files.

誰が呼ぶか: 状態の folder を読み書きする所の全部 (= 台帳・頁の絵・控え・案件の記録・移し替え・一覧から外す名前)。
名前を持つのはここ 1 か所で、使う側は名前を書かない。名前は道具の名前を含まない (= 会社の folder に置いても、
名前の表で止められない)。
"""

from __future__ import annotations

from pathlib import Path

#: ツールが案件の folder に置く唯一の folder。**案件の持ち物と同じ階層に散らさない** ―
#: 直下に並ぶのはマニフェストと焼いたデッキと素材だけ、という形を守る。
STATE = ".deck"
#: この名前の前の版が置いていた folder。`refresh` が `STATE` へ移す
PREVIOUS_STATE = ".pptx-agent-maker"


def state_folder(root: Path | str) -> Path:
    """The state folder of the project at `root`: the previous one while a project holds only that, else `STATE`.

    ⚠ **古い名前の folder だけを持つ案件は、`refresh` が移すまで、その folder を読み書きし続ける。**
    新しい名前だけを見ると、台帳が無い案件として焼いた資料を「手で直された」と読む。
    """
    root = Path(root)
    previous = root / PREVIOUS_STATE
    if previous.is_dir() and not (root / STATE).exists():
        return previous
    return root / STATE


def placed(root: Path | str, relative: str) -> Path:
    """`relative` under `root`, where a path that starts in the state folder follows `state_folder`."""
    head, _, rest = relative.partition("/")
    if head == STATE:
        return state_folder(root) / rest
    return Path(root) / relative


def both_exist(root: Path | str) -> bool:
    """True when a project holds the state folder and the previous one (= `refresh` moves neither)."""
    root = Path(root)
    return (root / PREVIOUS_STATE).exists() and (root / STATE).exists()


def move_previous(root: Path | str) -> bool:
    """Rename the previous state folder to `STATE` in one step; False when there is nothing to move.

    ⚠ 呼ぶ前に `both_exist` を見る (= 両方在る時に動かすと、どちらかの資料を失う)。
    """
    root = Path(root)
    previous = root / PREVIOUS_STATE
    if not previous.exists() or (root / STATE).exists():
        return False
    previous.rename(root / STATE)
    return True

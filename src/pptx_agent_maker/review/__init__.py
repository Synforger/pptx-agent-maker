"""The round trip with the person reading the deck.

    ledger.py        ツールが最後に焼いたものを覚える (= 手編集を上書きしない)
    diff/parts.py    2 つのデッキを部品単位で全量突き合わせる (= 落とさない層)
    diff/pages.py    2 つのデッキの頁を `p:sldId` の id で結ぶ (= 動いた頁を言い、ほかの層の頁の対応になる)
    diff/places.py   頁の字を場所つきで取り出す (= 図形の名前、表なら行と列)
    diff/compare.py  結んだ頁の文言を場所ごとに全文で突き合わせる (= 読める形に翻訳する層)
    diff/frames.py   結んだ頁の図形の位置と大きさの差を全部出す
    take/fold.py     手編集を退避し、manifest に戻せる形で出す
    take/apply.py    手編集を manifest に取り込み、焼き直して同じに読めることを確かめる
    history.py       取り込んだ直しを頁ごとに 1 行ずつ残す (= 何がどう直ったかと、前後の版の在処)

⚠ **人が直した版を、ツールが黙って消さない。**これが守れなかったとき、復元できる控えが
どこにも無かった。退避は自動で、消せない場所に置く。
"""

from __future__ import annotations

from .diff.compare import Change, changes
from .diff.frames import FrameChange, frame_changes
from .diff.pages import Move, PagePair, moves, pair_pages
from .diff.parts import Inventory, Part, compare as compare_parts, render as render_parts
from .take.fold import as_manifest_entries, fold, keep_safe
from .ledger import last_machine_build, remember, touched_by_hand

__all__ = ["Change", "changes", "FrameChange", "frame_changes", "Move", "moves", "PagePair", "pair_pages",
           "fold", "as_manifest_entries", "keep_safe",
           "remember", "touched_by_hand", "last_machine_build",
           "Inventory", "Part", "compare_parts", "render_parts"]

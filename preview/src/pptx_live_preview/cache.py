"""Content-addressed store for one deck's rendered pages.

絵をその中身の hash で名付けて貯め、「何頁目がどの絵か」の一覧だけを別に持つ。
ここから 2 つが同時に落ちてくる:

* 再起動しても焼き直さない (= 元の .pptx が同じなら前回の一覧をそのまま使う)
* URL が中身と 1 対 1 になる (= 版番号を URL に足す小細工が要らず、
  ブラウザの永続キャッシュが常に正しい)

置き場は一時フォルダではなくユーザーのキャッシュ配下。プロセスの寿命と
絵の寿命を切り離すのがこの構造の要点で、一時フォルダに戻すと上の 2 つが消える。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .platform_root import tool_folder


OWNER_ONLY = 0o700


def digest(data: bytes) -> str:
    """Short content hash used for both file names and cache-busting URLs."""
    return hashlib.sha256(data).hexdigest()[:16]


def deck_key(pptx: Path) -> str:
    """Stable per-deck folder name: readable stem plus a hash of the full path.

    stem だけだと別フォルダの同名デッキが同じ置き場を共有してしまう。
    hash だけだと中を覗いたときにどのデッキか分からない。
    """
    stem = "".join(c if c.isalnum() or c in "-_" else "-" for c in pptx.stem)[:40]
    return f"{stem}-{hashlib.sha256(str(pptx).encode()).hexdigest()[:12]}"


def cache_root() -> Path:
    """Base cache directory: XDG_CACHE_HOME if set, else the platform root's, else ~/.cache."""
    # 個別の変数 (= XDG_CACHE_HOME) が在る時は、それが根より強い。
    base = os.environ.get("XDG_CACHE_HOME")
    if base:
        return Path(base) / "pptx-live-preview"
    pages = tool_folder("cache")
    if pages is not None:
        return pages / "pages"
    return Path.home() / ".cache" / "pptx-live-preview"


def private_cache_root() -> Path:
    """The base cache directory, made readable by its owner alone (it holds decks' pages and names)."""
    root = cache_root()
    root.mkdir(parents=True, exist_ok=True)
    try:
        root.chmod(OWNER_ONLY)
    except OSError:  # a folder of someone else's, or a file system without modes: still usable
        pass
    return root


@dataclass(frozen=True)
class Render:
    """What is currently on hand for a deck."""

    at: float
    source: str  # 元 .pptx の hash (= これが同じなら焼き直す必要がない)
    pages: tuple[str, ...]  # 頁順の画像 hash
    numbers: tuple[int, ...] = ()  # 頁に刷られる番号 (= 画面の札。頁と同じ長さ、無ければ位置の通し番号)
    hidden: tuple[bool, ...] = ()  # 隠した頁か (= 頁と同じ長さ)
    keys: tuple[str | None, ...] = ()  # 頁の中身の鍵 (= 頁と同じ長さ。同じ鍵の頁は同じ絵。None は毎回描く頁。無ければ空)

    def to_json(self) -> dict:
        return {"at": self.at, "source": self.source, "pages": list(self.pages),
                "numbers": list(self.numbers), "hidden": list(self.hidden), "keys": list(self.keys)}

    @staticmethod
    def from_json(d: dict) -> "Render":
        return Render(at=d["at"], source=d["source"], pages=tuple(d["pages"]),
                      numbers=tuple(d.get("numbers", ())), hidden=tuple(d.get("hidden", ())),
                      keys=tuple(d.get("keys", ())))


class DeckCache:
    """Per-deck page store: the images, plus which page is which."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.pages_dir = root / "pages"
        self.thumbs_dir = root / "thumbs"
        self.index_path = root / "render.json"
        self.pages_dir.mkdir(parents=True, exist_ok=True)
        self.thumbs_dir.mkdir(parents=True, exist_ok=True)
        self.current: Render | None = self._load()

    def _load(self) -> Render | None:
        try:
            raw = json.loads(self.index_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        try:
            return Render.from_json(raw)
        except (KeyError, TypeError):
            return None  # 壊れた索引は捨てて焼き直す (= 実害は再描画 1 回分)

    def _save(self) -> None:
        tmp = self.index_path.with_suffix(".json.tmp")
        payload = self.current.to_json() if self.current else {}
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, self.index_path)  # 索引の書き換えは原子的に (= 途中を読ませない)

    def matches_source(self, source: str) -> bool:
        """True when what is on hand already came from this exact .pptx."""
        return self.current is not None and self.current.source == source

    def page_path(self, page_hash: str) -> Path:
        return self.pages_dir / f"{page_hash}.jpg"

    def thumb_path(self, page_hash: str) -> Path:
        return self.thumbs_dir / f"{page_hash}.jpg"

    def has_picture(self, page_hash: str) -> bool:
        """Whether both pictures of a page (full size and small) are in the store."""
        return self.page_path(page_hash).is_file() and self.thumb_path(page_hash).is_file()

    def adopt(self, source: str, pages: list[Path], thumbs: list[Path], *,
              numbers: tuple[int, ...] = (), hidden: tuple[bool, ...] = (),
              keys: tuple[str | None, ...] = ()) -> Render:
        """Move freshly rendered images into the store and record what they are.

        絵は hash 名で置くので、同じ中身が既にあれば捨てて既存を使う。頁が
        入れ替わっただけの更新では 1 枚も増えない。
        """
        drawn = {i: (page, thumbs[i] if i < len(thumbs) else None) for i, page in enumerate(pages)}
        return self.adopt_partly(source, len(pages), drawn, {}, numbers=numbers, hidden=hidden, keys=keys)

    def adopt_partly(self, source: str, count: int, drawn: Mapping[int, tuple[Path, Path | None]],
                     kept: Mapping[int, str], *, numbers: tuple[int, ...] = (), hidden: tuple[bool, ...] = (),
                     keys: tuple[str | None, ...] = ()) -> Render:
        """Record a deck of `count` pages, some drawn now and the others keeping a picture the store already has.

        `drawn` maps a position to its new full-size and small pictures, `kept` maps a position to the hash of the
        picture it keeps; every position is in one of them.
        """
        hashes: list[str] = []
        for position in range(count):
            if position in kept:
                hashes.append(kept[position])
                continue
            page, thumb = drawn[position]
            h = digest(page.read_bytes())
            hashes.append(h)
            dest = self.page_path(h)
            if not dest.exists():
                shutil.move(str(page), dest)
            if thumb is not None:
                tdest = self.thumb_path(h)
                if not tdest.exists():
                    shutil.move(str(thumb), tdest)

        self.current = Render(at=time.time(), source=source, pages=tuple(hashes),
                              numbers=numbers, hidden=hidden, keys=tuple(keys))
        self._save()
        self._prune()
        return self.current

    def _prune(self) -> None:
        """Drop images the current render does not refer to."""
        live = set(self.current.pages) if self.current else set()
        for folder in (self.pages_dir, self.thumbs_dir):
            for img in folder.glob("*.jpg"):
                if img.stem not in live:
                    img.unlink(missing_ok=True)

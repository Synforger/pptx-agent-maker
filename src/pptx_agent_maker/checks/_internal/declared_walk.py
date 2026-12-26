"""Walking a page's declaration: every table of keys under it, however deep it sits.

呼ぶのは、置く前の書き方でしか読めない物を見る検査 (= `declared/shade_order.py`。`shade = 0` は、置いた表には
残らない)。
"""

from __future__ import annotations

from typing import Iterator


def tables_of_keys(written) -> Iterator[dict]:
    """Every dict under `written`, itself included, in the order written."""
    if isinstance(written, dict):
        yield written
        written = list(written.values())
    if isinstance(written, list):
        for value in written:
            yield from tables_of_keys(value)

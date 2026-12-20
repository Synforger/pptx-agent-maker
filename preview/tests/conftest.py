"""Keep every test's page store inside its own tmp directory, and run the tests marked `release_only` only when a version is cut.

キャッシュの既定の置き場は利用者のキャッシュ配下なので、何も指定しないテストは
実際の ~/.cache に書き込んでしまう。全テストで置き場を tmp に向けておく。

`release_only` の印の試験 (= 画面なしの Chrome を動かす重い試験) は、版を切る時だけ流す。版を切る時とは、
`FULL_RUN_REASON=release` を置いて流した時と、CI が main へ向かう PR (= develop → main の昇格) を流す時
(= GitHub Actions が PR の行き先を `GITHUB_BASE_REF` に置く)。手元の `task ci` と普段の PR の CI では飛ばす。
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
import tempfile
from pathlib import Path

import pytest

from pptx_live_preview.render import fontconfig_file

#: 版を切る時の流し方の名前 (= 器の試験の関所が読む `FULL_RUN_REASON` の値)
RELEASE_REASON = "release"
#: 版を切る PR の行き先の branch
RELEASE_BRANCH = "main"


def is_release_run(environ: Mapping[str, str]) -> bool:
    """Whether this run cuts a version: `FULL_RUN_REASON=release`, or the CI of a pull request into main."""
    return environ.get("FULL_RUN_REASON") == RELEASE_REASON or environ.get("GITHUB_BASE_REF") == RELEASE_BRANCH


def pytest_configure(config):
    config.addinivalue_line("markers", "release_only: run only when a version is cut (FULL_RUN_REASON=release, "
                                       "or the CI of a pull request into main)")


def pytest_collection_modifyitems(config, items):
    if is_release_run(os.environ):
        return
    skip = pytest.mark.skip(reason="release_only: runs when a version is cut (FULL_RUN_REASON=release)")
    for item in items:
        if "release_only" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def shared_fontconfig(tmp_path_factory):
    """One fontconfig settings file for the whole run on macOS, so the list of typefaces is built once, not per test."""
    if sys.platform != "darwin":
        return None
    return str(fontconfig_file(tmp_path_factory.mktemp("fontconfig")))


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch, shared_fontconfig):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg-cache"))
    if shared_fontconfig is not None:
        monkeypatch.setenv("FONTCONFIG_FILE", shared_fontconfig)


@pytest.fixture
def short_folder():
    """A folder with a short path (= a unix socket's path holds about 100 bytes, which pytest's folders can pass)."""
    with tempfile.TemporaryDirectory(prefix="pl") as folder:
        yield Path(folder)

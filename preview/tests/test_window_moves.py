"""A window tells the server each time it changes its project or deck, and the server writes one line for it.

The line is what says, afterwards, which road took a window to a deck it was not on: see `moved_line` and the
`api/moved` path of the server.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from pptx_live_preview import state as st
from pptx_live_preview.server import QuietThreadingHTTPServer, make_handler, moved_line


def _body(**fields) -> bytes:
    said = {"reason": "first-deck", "via": "newest", "frame": "/?only=m",
            "from": {"project": "m", "deck": "report"}, "to": {"project": "m", "deck": "weekly"}}
    return json.dumps({**said, **fields}).encode()


def test_a_move_is_one_line_with_the_road_and_both_ends():
    line = moved_line(_body(), "browser")
    assert line is not None and "\n" not in line
    assert ("choice move reason=first-deck via=\"newest\" project=\"m\"->\"m\" "
            "deck=\"report\"->\"weekly\" frame=\"/?only=m\" by=browser") in line


def test_a_name_with_a_line_break_stays_in_its_line():
    line = moved_line(_body(to={"project": "m", "deck": "a\nchoice opened project=x"}), "browser")
    assert line is not None and "\n" not in line


def test_a_long_name_is_cut():
    line = moved_line(_body(frame="/?only=" + "m" * 5000), "browser")
    assert line is not None and len(line) < 600


def test_no_deck_before_or_after_is_told_as_null():
    line = moved_line(_body(**{"from": {"project": None, "deck": None}}), "headless")
    assert line is not None and 'project=null->"m" deck=null->"weekly"' in line and line.endswith("by=headless")


@pytest.mark.parametrize("body", [b"x", b"[]", b"{}", b'{"reason": 1, "from": {}, "to": {}}',
                                  b'{"reason": "x", "from": [], "to": {}}'])
def test_a_body_that_is_not_a_move_gives_no_line(body):
    assert moved_line(body, "browser") is None


def test_the_server_answers_a_move_and_changes_nothing(tmp_path, capsys):
    (tmp_path / "w1.pptx").write_bytes(b"x")
    deckset = st.DeckSet(tmp_path)
    server = QuietThreadingHTTPServer(("127.0.0.1", 0), make_handler(deckset))
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        sent = urllib.request.Request(base + "/api/moved", data=_body(), method="POST")
        with urllib.request.urlopen(sent, timeout=5) as answer:
            assert answer.status == 204
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(urllib.request.Request(base + "/api/moved", data=b"x", method="POST"), timeout=5)
        assert caught.value.code == 400
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(base + "/api/moved", timeout=5)
        assert caught.value.code == 405, "a GET changes nothing and says to use POST"
    finally:
        server.shutdown()
    assert "choice move reason=first-deck" in capsys.readouterr().err

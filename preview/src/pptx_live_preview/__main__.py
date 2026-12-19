"""CLI: watch a .pptx (or a folder of .pptx files) and live-reload rendered slides.

Save the deck (or regenerate it from a script) and the browser page re-renders
automatically. Rendering uses LibreOffice + pdftoppm; the page refreshes over
Server-Sent Events. Point at a folder to get every .pptx inside it from a single
URL (new decks appearing in the folder show up without a restart).
"""

from __future__ import annotations

import argparse
import sys
import threading
import traceback
import webbrowser
from pathlib import Path

from .editor import Editor
from .render import DEFAULT_DPI
from .server import QuietThreadingHTTPServer, make_handler
from .state import DeckSet, watch


def serve(deckset: DeckSet, port: int, no_open: bool, editor: Editor | None = None) -> int:
    """Show `deckset` until interrupted. With an `editor`, the page list can reorder the decks it can build."""
    what = f"folder {deckset.source}" if deckset.is_folder else deckset.source.name
    server = start(deckset, port, editor)
    _host, bound_port = server.server_address
    url = f"http://127.0.0.1:{bound_port}/"

    print(f"pptx-live-preview serving {what}")
    print(f"  open: {url}")
    print("  edit a deck and save — pages update automatically. Ctrl-C to stop.")
    if not no_open:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopping.")
    finally:
        server.shutdown()
        deckset.close()
    return 0


def start(deckset: DeckSet, port: int, editor: Editor | None = None) -> QuietThreadingHTTPServer:
    """Take the port first, then draw the decks and watch them behind it.

    ⚠ **The page answers before the first drawing ends.** A start redraws every deck that changed since the last
    one, and a large deck on a busy machine takes minutes (= up to the conversion's deadline): drawing first left
    the port closed that long, and the page behind the proxy said 502. The page shows each deck as it is drawn.
    """
    server = QuietThreadingHTTPServer(("127.0.0.1", port), make_handler(deckset, editor))
    threading.Thread(target=_first_drawing, args=(deckset,), daemon=True).start()
    return server


def _first_drawing(deckset: DeckSet) -> None:
    """Draw every deck at once (= not waiting for a save to settle), say which failed, then watch them."""
    print(f"scanning {deckset.source} ...")
    try:
        deckset.rescan_and_rerender(force=True)
    except Exception:  # the watch draws again; a failed first round must not leave the decks unwatched
        traceback.print_exc()
    names = deckset.deck_names()
    print(f"found {len(names)} deck(s): {', '.join(names) or '(none yet)'}")
    for name in names:
        deck = deckset.deck(name)
        if deck is not None and deck.error:
            print(f"warning: {name}: {deck.error}", file=sys.stderr)
    watch(deckset)


def main(argv: list[str] | None = None, *, editor: Editor | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="pptx-live-preview",
        description="Watch a .pptx (or a folder of .pptx files) and live-reload rendered slides in the browser.",
    )
    parser.add_argument("path", type=Path, help="path to a .pptx, or a folder containing .pptx files")
    parser.add_argument("--port", type=int, default=0, help="port (0 = auto)")
    parser.add_argument("--dpi", type=int, default=DEFAULT_DPI,
                        help=f"render DPI (default {DEFAULT_DPI})")
    parser.add_argument("--no-open", action="store_true", help="do not open a browser")
    # A folder can hold a .pptx that is not a built deck — a template the decks
    # are grown from, say. Naming it here keeps it out of the list without the
    # preview having to know what it is.
    parser.add_argument("--skip", action="append", default=[], metavar="NAME",
                        help="a file name (without .pptx) to leave out; repeatable")
    args = parser.parse_args(argv)

    path = args.path.expanduser().resolve()
    if not path.exists():
        print(f"error: not found: {path}", file=sys.stderr)
        return 1

    return serve(DeckSet(path, args.dpi, skip=args.skip), args.port, args.no_open, editor)


if __name__ == "__main__":
    raise SystemExit(main())

# pptx-live-preview

> Live-reloading local preview for PowerPoint decks: save the pptx, see it re-render in the browser.

Point it at a `.pptx` (or a folder of them) and open the printed URL. Every save — whether you
edited the deck by hand or regenerated it from a script — re-renders the slides and refreshes the
page on its own. Useful when a build pipeline produces decks and you want to watch the result
without opening PowerPoint on every iteration.

## Quick start

```bash
# Prerequisites: LibreOffice (soffice) and poppler (pdftoppm) on PATH.
# `task doctor` diagnoses the toolchain floor.
# `uv run` builds the environment from the repository root the first time.
uv run pptx-live-preview path/to/deck.pptx     # one deck
uv run pptx-live-preview path/to/deck-folder/  # every deck in the folder, as tabs
```

Options: `--port` (0 = pick a free one), `--dpi` (default 200), `--no-open` (do not launch a browser).

The preview answers only to loopback names. To reach it through a reverse proxy or `tailscale serve`,
write the name you open into `allowed-hosts.txt` — see [setup](docs/setup/).

## Reviewing a deck

The page is built for reading a deck end to end, not just for watching it reload.

- **Page list** down the left: click to jump; the current page follows your scrolling. Each page
  is labelled with the number PowerPoint prints on it (so a deck that starts counting at 0 after its
  cover reads the same here), and a hidden page is drawn too, marked `hidden`
- **The page list as a tree of chapters**: the deck's outline (the chapters and parts the toolkit writes into the
  `.pptx`, or, for a deck without one, its PowerPoint sections as one level) is shown like the sidebar of a Sphinx
  document. A chapter or part is one row: a ▸/▾ mark, its name and its page count, with each level indented and a thin
  line beside its children. Pressing the mark opens or closes it; pressing the name jumps to its first page and opens
  it. A node that holds a single page (a cover, say) is just that page. The chapters above the page you are on open
  by themselves when the page changes, the rest stay as you left them (remembered per deck). A page is its printed
  number with the kicker over the title, or with the title alone when it has no kicker; rebuilding the deck redraws
  the list
- **Each window keeps its own view**: the project, the deck, the page and the open chapters of a window are kept in
  that window (its `sessionStorage`), so another window choosing something else never moves it, and a reload comes
  back to the same place. Only a window that has nothing of its own yet starts from what was chosen last: the
  project the preview last switched to, the deck last opened, and the chapters last left open. If the project or the
  deck it kept is gone, it starts the same way
- **A window follows the newest version**: when a deck is written under a new name each round (`w1.pptx`, then
  `w2.pptx`), a window that is looking at the newest version of its deck moves to the next one as soon as it is
  drawn, at the same page and with the same chapters open. A window that was opened on an older version on purpose
  stays on it. Which decks are versions of one deck comes from the tool that builds them (the rounds started with
  `round --from`, and the names one manifest wrote one after the other); decks it does not know are told by the same
  cover title and the same first-level chapters. A deck written again under the same name is redrawn in place, at
  the page the window was at
- **A deck is called by its cover**: the list, the deck's field at the top and the window's title show the title of
  the deck's first page, with the file name small beside it in the list; a deck whose first page has no title is shown
  by its file name. Choosing a deck, remembering it and the `#` of the address still go by the file name
- **Parts are not decks**: when the preview is started by the toolkit, a `.pptx` that a manifest of the project takes
  pages from (`kind = "import"`) and that no manifest writes is left out of the list, like the project's template
- **Moving pages**: when the preview was started by a tool that built the deck and can build it again, an `edit`
  button stands above the list. While editing, drag a page up or down, into another chapter too: with a mouse by
  any part of its row, with a finger by the grip at its right end. A line shows where the page will go. The list
  changes at once and nothing is built yet, so move as many pages as you like. Press `done` to save: the moves are
  sent together, the deck is built once, and the list says `rebuilding…` until it has been built and drawn again.
  Moves that cannot be built put the pages back and say why. `cancel` leaves the deck as it was. Opening another deck
  while editing saves too, and a reload or a closed tab asks before the moves are lost. The preview itself never
  writes a `.pptx`
- **Open in PowerPoint**: on a preview running on a Mac with PowerPoint, the `open` button at the top opens the deck
  on screen there. Pressed from a phone or another computer, it still opens on the Mac the preview runs on. The first
  press makes macOS ask, on that Mac, to let the preview control PowerPoint (System Settings > Privacy & Security >
  Automation)
- **Zoom** (`f`) fills the screen with one page, the way it will be presented
- **Compare** (`c`) puts two decks side by side, each with its own page track underneath, so decks
  grown from one skeleton can be lined up against each other page by page
- **Speaker notes** (`n`) in a side pane, read straight from the `.pptx`
- **Deck switching** from the menu at the top left, or `Ctrl`+`←` / `Ctrl`+`→`

Keys: `←` `→` (or `PgUp` / `PgDn`) move a page, `Home` / `End` jump to the ends, typing digits
followed by `Enter` goes to the page that prints that number, `Space` goes back from an overlay, `?` lists the lot.

## How it works

LibreOffice converts the deck to PDF, then pdftoppm rasterises each page to JPEG twice: full size
for reading, small for the page tracks of the compare view. Its user profile — where it keeps settings and what it works
out about the machine — is kept under the cache directory rather than rebuilt per conversion, which
saves the start-up work on every deck; one profile per concurrent conversion,
since two processes cannot share one. Rasterising is split into page ranges across processes —
pdftoppm walks pages one at a time otherwise (byte-identical output).

The first conversion starts one soffice and keeps it running; later ones ask it over a private socket, which
saves its start-up on every deck (about 2 s on an idle machine, several times that on a busy one). It ends after ten
idle minutes, with the preview, or when a conversion passes its deadline. Where soffice cannot run its script, each
conversion starts a soffice of its own, as before; `PPTX_LIVE_PREVIEW_CONVERTER=spawned` asks for that everywhere.

Pages come out at 2667 x 1500 for a 16:9 deck, which is what a Retina display needs to show one at
1280 CSS pixels without stretching; 110dpi used to leave it upscaled. The extra resolution costs
a little render time and roughly doubles the bytes of a page, though only pages actually
looked at are fetched. Pages are fetched as they come into view — the browser's own
lazy loading is no help here, because it measures distance against the outermost scroller and this
page scrolls an inner region, so it considers every page visible. Doing it by hand, the first load fetches only the
pages on screen. The browser subscribes to Server-Sent Events and refreshes
when a new render lands. The watcher polls the file's modification time twice before rendering, so
a deck that is still being written is never picked up half-finished.

Rendered pages are kept in a store under your cache directory, named by the hash of their own
content. Two things fall out of that: a restart reuses the pages instead of re-rendering them
(seconds instead of a minute for a folder of large decks), and every image URL is immutable, so the
browser cache is always right. A deck whose bytes have not changed skips rendering entirely — including the
LibreOffice step — so a build that rewrites an unchanged deck costs nothing. The refresh button is
the one path that ignores the store and re-renders regardless.

A deck that changed is not drawn again whole. Each page has a key: a hash of what decides its picture (its slide and
everything the slide points to, the number it prints, what is true of the whole deck, the settings it is drawn with).
A page whose key the deck had when it was last drawn keeps its picture, and LibreOffice is given a copy of the deck in
which only the other pages are filled in, so moving three pages of a 38-page deck draws three pages and moving
pages that print no number draws none. A page that prints the date, or whose picture depends on a file outside the deck,
is always drawn, and the refresh button draws every page.

In folder mode, decks render concurrently (capped, since each conversion costs a core and a few
hundred MB). PowerPoint lock files (`~$*.pptx`) are skipped; every other `.pptx` in the folder is
treated as a deck.

## Documentation

- For users — [`docs/`](docs/) (setup / troubleshooting / reference)
- For contributors — [`docs/internals/`](docs/internals/)
- What works today and what is planned — [`ROADMAP.md`](ROADMAP.md)

## License

Apache-2.0 — see [`LICENSE`](../LICENSE). Third-party dependencies are listed in
[`THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md); vulnerability reporting is described in
[`SECURITY.md`](../SECURITY.md).

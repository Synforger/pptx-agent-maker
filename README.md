# pptx-agent-maker

> Build slide decks by **declaring structure, not coordinates** — so the same kind of page comes
> out the same way every week, and an agent writing one cannot put anything outside the page.

## Why

Decks built week after week from the same skeleton drift. Pages that should look identical are
written again from scratch, the layout wanders, and a one-line fix costs a rebuild-and-look round
trip. Looking back over a long-running weekly deck, the pattern was always the same: a page copied
whole one week, rewritten from nothing a few weeks later, and a pile of page scripts that were
never rendered at all.

Every one of those pages placed its shapes by writing EMU coordinates. The complaint was never
"this is wrong" — it was *"I hate that the design keeps changing"* and *"a new arrangement is
cognitive load; the same shape is what lets me compare across weeks."*

## What is different here

**A page picks a type and fills it in.** There is no call that takes a coordinate — not in the
manifest, and not inside the types either.

```toml
[[pages]]
kind = "declare"
type = "figure"
kicker = "02 | results"
title = "Where the wait comes from"
condition = "Same request mix, three builds, one build per column"
cards = [["Cold start", "..."], ["Warm cache", "..."]]
figure = "latency.png"
caption = "p95 by endpoint"
table = [["build", "p95"], ["A", "120 ms"], ["B", "340 ms"]]
note = "blue = within budget / red = over"
conclusion = "Most of the wait is the first read after a deploy"
footer = "measured on the load test of the day"
```

The order of a page is settled and never varies: **title → condition → cards → body → table →
reading → conclusion → footer.** A band left unwritten is simply not taken. The type decides one
thing — what goes in the body — and there are ten of them (`figure`, `figures`, `figure_grid`,
`flow`, `roadmap`, `timeline`, `chart`, `cards`, `board`, `agenda`). Cards, a table and the reading
can be added to any of them. One more, `compose`, writes the body as rows of cells instead, one part
in each cell — a card, a picture (with marks that name points on it), a table, words (set very large,
or monospaced for code), a chart, a ring, a tree, overlapping circles, or one of those types — for a
page none of them lays out; cells can be joined by arrows. A `chart` is drawn from its numbers, which travel inside the deck: a person can
still edit them in PowerPoint.

Naming a few positions and asking people to use them does not hold: the previous generation did
exactly that, and values with no name piled up right beside the ones that had them.

Four things then hold **by construction**, not by a checker run afterwards:

- **Nothing leaves the page.** A rectangle can only be divided, and a division stays inside its parent.
- **Siblings never overlap.** They are cut from the same area.
- **The same declaration gives the same coordinates.** A page built twice is the same page.
- **Images keep their aspect ratio.** `fit` is the only way one is placed.

And four things are refused outright, because no one managed to hold them by discipline:

- a page with **no figure**, except the agenda. A chart, a picture, or a shape that shows how things relate
  (a timeline's bars, overlapping circles, boxes joined by three arrows or more across rows and columns) counts;
  words in boxes, cards, tables and boxes joined by arrows in a single row or column do not, so `cards` takes
  a `figure` of its own, and `board`, `flow` and `roadmap` are set beside a picture or a chart
- an **empty table cell** (write a dash; a blank reads as a value nobody filled in)
- type **below the floor** (10pt on a deck to be read, 14pt on one to be shown)
- a **table taller than the space given** — PowerPoint grows the frame instead of shrinking the
  table, so the page silently overflows. The height a table will occupy is known before it is placed.

## The other rule: a deck project lives outside this repo

The toolkit is here. Manifests, assets and built decks live in a workspace that this repo only
points at. Data cannot enter a commit, so it cannot enter a push.

## Three layers

- **the toolkit** — this repository: the vocabulary of the page (eleven types, and the pieces and
  arrangements a compose cell is built from) and the machinery.
  Installed **once per machine**
- **the template** — `src/pptx_agent_maker/templates/project/`: where a project starts (its look,
  an example manifest, and its entry point). It **ships with the toolkit**, so an installed
  copy can lay down a project too
- **a project** — what `init` lays down: data, declarations and a look. **The toolkit is not in it**

**A new type is added to the toolkit**, and every project has it at once: there is nothing to
distribute. What a project owns is its look and the order of its pages, and those differ by project.

**A project grows its own parts.** A cell it writes again and again — a big figure with its meaning
under it, a quote, a named picture — is kept once in its `recipes.toml` as `[parts.<name>]` and
placed with `part = "<name>"` (a new project starts with eleven samples to rewrite). A part that turns
up in two projects is lifted into the company template (`lift --part`). The toolkit changes only
when a piece or an arrangement is missing, and those are few, so it stops growing.

A project stands on its own — its `Taskfile.yml` is the door to the toolkit.

```bash
pipx install --editable .               # install the toolkit and its live preview, once: a pull of this checkout updates both
pptx-agent-maker init <project-dir> --specimen <look.pptx | a folder holding one>
cd <project-dir> && task build -- example
```

Installed without `--editable`, the machine runs the copy made at install time, and a pull of the
checkout changes nothing until the toolkit is installed again. A project keeps the copies of the
toolkit's tasks and deck skill `init` made; `build` says when they differ from the toolkit's, and
`task refresh` takes the new ones.

## The look belongs to the project, the layout to the toolkit

A project sets its own **typeface and colours** in `[theme]` in its `workspace.toml`, and pages
built from a type come out in them. It also says what the deck is for — `use = "read"` or
`"present"` — and the type sizes follow from that, with a size of its own per role if it needs one.
A deck, and a page inside it, may name a use of its own (a page packed to be read in the middle of
a deck made to be shown), and a project may name uses of its own; a page picks a use by name and
never writes a size. A third use, `"sheet"`, is a page read on one sheet of paper: smaller type,
with what stands round it tightened by the same ratio.
**Margins and spacing are the toolkit's**, and so is the floor under the type; a project moves
them only inside a use it names, which a page then picks by that name: the same kind of page keeping the same shape from one round
to the next is worth more, and the generation that left that open produced a different page every
week.

The template ships with **one specimen, baked in the toolkit's own look**, so a project can build
a deck the moment it is created. To use a project's own look, **replace that one file** — copied
pages, pages built from a type and the master a person sees in PowerPoint all take it from there.
`[theme]` is the exception laid on top, for when a specimen's palette does not line up with what
the toolkit means by each colour; only what is written there is overridden.

A page built from a type sits on the layout whose part is named `slideLayout1.xml` — by its part
name, not by the order of the specimen's pages. Some exporters make that part a cover; then name a
specimen page in `workspace.toml` (`[theme] layout_of_page = 3`) and the pages built from types sit
on the layout that page sits on. **If that layout has a title placeholder, the page's title is
written into it** — the colour, the typeface and the weight are the template's — **at the height of
that placeholder**, so it stands where a copied page's title does, and **the title and its sticker
stop short of what that layout prints** (a logo in a corner). A rule the template draws under its
title stays the only rule there. If a line the layout draws would run through the title's type,
the build stops and names the line rather than strike the title through. How large the title is
and how the rest of the page is divided stay the toolkit's. **In a template
that numbers its pages** (its slides carry the slide-number placeholder) **a page built from a
type carries the layout's slide-number placeholder too**, so its number stands where a copied
page's does and looks the same. A first page that carries no number (a cover) is not counted:
the page after it is 1.

## Try it

```bash
uv sync               # builds .venv from .python-version and uv.lock; `uv run` does the same on first use
task test:unit
```

## Use it from an agent

The repository is also a Claude Code plugin. It carries one skill, `making-decks`, which tells an
agent how to go about a deck: which instructions to read first, where a new rule of craft goes, and
how to edit a `.pptx` the toolkit did not build. Install the toolkit itself first (the lines under
"Three layers"); the plugin adds the instructions, not the commands.

```bash
claude plugin marketplace add Synforger/pptx-agent-maker
claude plugin install pptx-agent-maker@pptx-agent-maker
```

From a checkout, add the folder instead: `claude plugin marketplace add <path to this checkout>`.
The skill is `/pptx-agent-maker:making-decks`, and Claude loads it on its own when a task is about
slides. A pull of the checkout reaches the agent at the next session, or at `/reload-plugins`.

## Layout of this repository

```
src/pptx_agent_maker/
├── layout/    dividing the frame — the only place coordinates exist
├── write/     turning a declared page into a file
├── deck/      copying a specimen page, importing one from an earlier deck
├── checks/    reading a built deck back, one check per file
├── review/    keeping a person's edit, and taking it back into the manifest
├── compare/   which pages differ between two versions of a deck, by the pixels
├── project/   pointing at a deck project that lives outside this repo
└── _common/   what more than two of the above stand on (a pptx's parts as files, a built slide read back)
templates/     the skeleton a deck project is created from (it ships with a specimen)
tests/         the suite, in the same tree as src/ and scripts/, beside the corpus and the mutant tables
preview/       the live preview, installed with the toolkit (vendored with its own history, git subtree)
```

A project is created outside the repo and the toolkit is pointed at it:

```bash
python3 -m pptx_agent_maker init <project-dir>    # lay down the project skeleton
python3 -m pptx_agent_maker build <project-dir> w1   # build a deck from a manifest
python3 -m pptx_agent_maker build <project-dir> w1 --out try.pptx   # a trial build: write there, leave the real deck alone
python3 -m pptx_agent_maker check <project-dir> w1   # read the built file back
python3 -m pptx_agent_maker preview <project-dir>    # watch output/ in a browser
python3 -m pptx_agent_maker preview <folder>         # every project under it, chosen at the top
python3 -m pptx_agent_maker preview                  # what ~/.config/pptx-agent-maker/preview.toml offers
#   …/?only=<label> shows that one project with no chooser, whatever other pages pick
python3 -m pptx_agent_maker review <project-dir> w1 --apply  # take a PowerPoint edit back in
python3 -m pptx_agent_maker compare before.pptx after.pptx   # which pages differ, by the pixels (= ends with 1 when one does; --asked 3,5-7 tells the pages asked for from the rest)
```

A `workspace.toml` that points inside this repository is refused, and a missing asset stops the
build rather than being passed on as a path.

Files are grouped by role, not by type: a directory should say what is in it before you open
anything. `preview/` keeps its own README, tests and Taskfile, and is updated with
`git subtree pull`.

## Status

Every layer is in place and covered: declaring a page, writing it to pptx, copying a specimen,
importing a page from an earlier deck, building a deck from one manifest, reading the built file
back through thirteen checks, protecting a hand edit, and watching the result in a browser.

## License

Apache-2.0 — see [LICENSE](LICENSE). The bundled preview under `preview/` is part of this
repository and ships under the same license.

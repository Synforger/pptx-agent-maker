'use strict';

/* What the page calls a deck: the title of its first page, or its file name when that page has none.

   The file name stays the deck's key (choosing it, remembering it, the `#` of the address); only what is shown
   changes. `deck` is an entry of the list `api/decks` gives: { name, title }. */

const deckLabel = (deck) => (deck && deck.title) || (deck ? deck.name : '');

/* The title of the window: the deck's own title first, then the project's display name when decks of several projects
   are looked at together, else the preview's name. The old form (project or folder name, then the preview's) stays
   for a deck with no title of its own. */
function windowTitle(deck, project, projectTitle) {
  const preview = 'pptx-live-preview';
  if (deck && deck.title) return deck.title + ' · ' + (project !== null && projectTitle ? projectTitle : preview);
  return projectTitle ? projectTitle + ' · ' + preview : null;
}

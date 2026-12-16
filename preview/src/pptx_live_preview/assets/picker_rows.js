'use strict';

/* The rows of the deck picker, and the deck the window is on while the list lacks it.

   A deck that is written again cannot be read for a few seconds, and the list leaves it out. The window keeps it
   (series_follow.js, app.js `loadDecks`), so the picker keeps it too: the row stays where it was, chosen, and is
   marked as being rebuilt. A picker that showed another deck as chosen, or none, made the person pick one of the
   others. `decks` is the list `api/decks` gives; `seen` is what this file's `seenDeck` returned the time before. */

/* The word beside a deck that is chosen and not in the list. */
const REBUILDING = 'rebuilding';

/* Where the window's deck stands in the list and what the list said of it, as it was last read.

   Read the list again with the deck in it and the answer is its entry now; read it without the deck and the
   answer stays what it was (a deck the list never had is `{ name }` at the end). A window with no deck has none. */
function seenDeck(decks, active, seen) {
  if (active === null || active === undefined) return null;
  const index = decks.findIndex((deck) => deck.name === active);
  if (index >= 0) return { deck: decks[index], index };
  if (seen && seen.deck.name === active) return seen;
  return { deck: { name: active }, index: decks.length };
}

/* The rows of the picker: the list in its order, and the window's deck in its old place when the list lacks it.
   A row is { deck, rebuilding }. */
function pickerRows(decks, active, seen) {
  const rows = decks.map((deck) => ({ deck, rebuilding: false }));
  if (active === null || active === undefined || decks.some((deck) => deck.name === active)) return rows;
  const place = Math.min(seen ? seen.index : decks.length, decks.length);
  rows.splice(place, 0, { deck: seen ? seen.deck : { name: active }, rebuilding: true });
  return rows;
}

'use strict';

/* Which deck a window moves to when a newer version of the deck it looks at appears.

   The list says, for each deck, the key its versions share (`series`) and when it was written (`modified`).
   A window that looks at the newest version of its series goes to the next one; a window that looks at an older
   version, on purpose, stays where it is. app.js asks this file each time the list is read. */

/* A deck that is drawn and can be looked at: a version that is not drawn yet is not moved to. */
const isDrawn = (deck) => deck.slides > 0 && !deck.error;

/* The newest of the decks of `series` (= written last; the name decides a tie), among the drawn ones and `keep`. */
function newestOfSeries(decks, series, keep) {
  let newest = null;
  for (const deck of decks) {
    if (deck.series !== series || !(isDrawn(deck) || deck.name === keep)) continue;
    const later = newest === null || deck.modified > newest.modified
      || (deck.modified === newest.modified && deck.name > newest.name);
    if (later) newest = deck;
  }
  return newest;
}

/* The name of the deck the window at `active` moves to when the list changes from `before` to `after`, or null.

   The series is looked up by the key the list gives `active` now (a key can change between two readings, when what
   decides it is recorded in between), while whether `active` was the newest is read from the list before. */
function followedDeck(before, after, active) {
  const was = before.find((deck) => deck.name === active);
  if (!was || !was.series) return null;
  const newestBefore = newestOfSeries(before, was.series, active);
  if (!newestBefore || newestBefore.name !== active) return null;
  const now = after.find((deck) => deck.name === active);
  const series = now && now.series ? now.series : was.series;
  const newest = newestOfSeries(after, series, active);
  if (!newest || newest.name === active) return null;
  return !now || newest.modified > now.modified ? newest.name : null;
}

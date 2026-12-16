'use strict';

/* Tells the server each time this window changes the project or the deck it looks at, and by which road.

   The server writes one line for it in its log, beside the lines for what a window chose. Where a window is found
   on another deck than the one it was on, the lines say which road took it there and what it came from. app.js
   calls `noteMove` at every place it changes `S.project` or `S.active`. Nothing here may stop the window. */

/* The roads a window changes what it looks at by. The server's log line carries the word as it is. */
const MOVE_REASONS = Object.freeze({
  /* The window made a choice: the person chose in the picker or the project list, stepped with a key, or the
     address's `#` named a deck. */
  PICKER: 'user-picker',
  STEP: 'user-step',
  PROJECT_CHOICE: 'user-project',
  HASH: 'hash',
  /* The window moved to the next version of the deck it looked at (series_follow.js). */
  FOLLOW: 'follow',
  /* The window had no deck, and took one: `via` says from where (its own memory, what the server last had opened, or
     the deck written last). A deck that is not in the list now is not left for another. */
  FIRST_DECK: 'first-deck',
  /* The window took its project when it started: from its address (`?only=`), from what it remembered, or from
     the server's default project. */
  PROJECT_ONLY: 'project-only',
  PROJECT_MEMORY: 'project-memory',
  PROJECT_DEFAULT: 'project-default',
});

/* The project and the deck the window looks at now (= what `noteMove` is given before and after a change). */
const looking = () => ({ project: S.project, deck: S.active });

/* Tells the server that the window went from `before` to `after` by `reason`. `via` says where the new deck or
   project came from when the road has more than one source. A move that changes neither is not told. */
function noteMove(reason, before, after, via) {
  if (before.project === after.project && before.deck === after.deck) return;
  const body = JSON.stringify({
    reason,
    via: via || null,
    frame: location.pathname + location.search,
    from: before,
    to: after,
  });
  try {
    fetch(BASE + 'api/moved', { method: 'POST', body, keepalive: true }).catch(() => {});
  } catch (e) { /* the window goes on without the line */ }
}

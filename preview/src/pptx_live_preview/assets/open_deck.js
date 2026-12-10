'use strict';

/* The open button: asks the server to open the deck on screen in PowerPoint, on the server's machine.
   app.js binds it and shows it when api/meta says the server can do that. */

/* A reason takes longer to read than a deck's name. */
const OPEN_FAILURE_MS = 6000;

/* Returns why the deck was not opened, or an empty string once it was. */
async function postOpen(url) {
  let answer;
  try {
    answer = await fetch(url, CHANGE);
  } catch (e) {
    return 'The preview did not answer. Check that it is still running.';
  }
  if (answer.ok) return '';
  try {
    return (await answer.json()).error;
  } catch (e) {
    return 'The deck was not opened (' + answer.status + ').';
  }
}

async function openDeck() {
  if (S.active === null) return;
  const failure = await postOpen(at('api/decks/' + encodeURIComponent(S.active) + '/open'));
  if (failure) toast(failure, OPEN_FAILURE_MS); else toast('opened in PowerPoint');
}

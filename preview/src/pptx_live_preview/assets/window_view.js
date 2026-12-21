'use strict';

/* What one window looks at: its project, its deck, its page and which outline nodes are open.
   app.js asks this file for them when the window starts and tells it each time the window changes one.

   A window keeps its view in its own storage (sessionStorage: one per browser window). Another window,
   reloading or choosing something else, never changes it. What a window does is also written to the shared
   storage (localStorage), under the window's address, as the start of a window that has nothing of its own yet:
   a window made again at the same address (= the client's frame for one tab, after the app was started again)
   comes back to what it looked at. */

const VIEW_KEY = 'pptx-live-preview.window-view';
/* The shared place the outline's open nodes were kept in before windows had a view of their own. */
const OUTLINE_OPEN_KEY = 'pptx-live-preview.outline-open';

/* A storage that holds its values while the window is open, for a window the browser gives no storage. */
function memoryStorage() {
  const values = new Map();
  return {
    getItem: (key) => (values.has(key) ? values.get(key) : null),
    setItem: (key, value) => { values.set(key, String(value)); },
  };
}

/* `name` is 'sessionStorage' or 'localStorage'. Some browsers throw when the page only asks for it. */
function storageNamed(name) {
  try {
    const storage = window[name];
    storage.getItem(VIEW_KEY);
    return storage;
  } catch (e) {
    return memoryStorage();
  }
}

/* The deck and the page are looked up by project and deck together (the project is null when there is one). */
const viewKey = (project, deck) => JSON.stringify([project, deck]);

/* `own` is the window's storage and `shared` the one every window of the browser reads. `place` is the address the
   window was opened at (= without the `#`): what it looks at is also kept in `shared` under it, so a window that is
   made again at the same address (= the app that holds it was started again, and the window's own storage went with
   it) comes back to what it looked at, not to what another window chose last. The window's own storage is keyed by
   the address too: frames at other addresses in one page (= the client keeps one frame for each tab's address)
   share that storage, and without the address one frame's choice was read by another. */
function createWindowView(own, shared, place) {
  const placeKey = VIEW_KEY + ':' + (place || '');
  const parsed = (storage, key) => {
    try { return JSON.parse(storage.getItem(key)) || null; } catch (e) { return null; }
  };
  const read = () => {
    const kept = parsed(own, placeKey);
    if (kept) return kept;
    // A window with nothing of its own takes what the last window at its address looked at, and keeps it as its own
    const left = parsed(shared, placeKey);
    if (left) {
      try { own.setItem(placeKey, JSON.stringify(left)); } catch (e) { /* read from the shared place again next time */ }
    }
    return left || {};
  };
  const write = (view) => {
    const text = JSON.stringify(view);
    try { own.setItem(placeKey, text); } catch (e) { /* the window keeps what it holds in memory */ }
    try { shared.setItem(placeKey, text); } catch (e) { /* only this window keeps it */ }
  };
  const change = (field, key, value) => {
    const view = read();
    view[field] = { ...view[field], [key]: value };
    write(view);
  };
  const outlineKey = (project, deck) => OUTLINE_OPEN_KEY + ':' + viewKey(project, deck);

  return {
    /* The project this window chose last, or null when it has not chosen one. */
    project() {
      return read().project || null;
    },

    setProject(project) {
      write({ ...read(), project });
    },

    /* The deck this window had open in `project`, or null. */
    deck(project) {
      return (read().decks || {})[viewKey(project, null)] || null;
    },

    setDeck(project, deck) {
      change('decks', viewKey(project, null), deck);
    },

    /* The page (1 based) this window was at in the deck, or null. */
    page(project, deck) {
      return (read().pages || {})[viewKey(project, deck)] || null;
    },

    setPage(project, deck, page) {
      change('pages', viewKey(project, deck), page);
    },

    /* The keys of the open outline nodes of the deck. A window with nothing of its own starts from the
       shared ones, and keeps what it read, so what another window does later does not reach it. */
    opened(project, deck) {
      const known = (read().opened || {})[viewKey(project, deck)];
      if (known) return new Set(known);
      let started = [];
      try { started = JSON.parse(shared.getItem(outlineKey(project, deck)) || '[]'); } catch (e) { /* none */ }
      change('opened', viewKey(project, deck), started);
      return new Set(started);
    },

    /* Whether this window folded its page list away (wide screens). A window with nothing of its own starts as
       the last window at its address left it. */
    stripHidden() {
      return read().stripHidden === true;
    },

    setStripHidden(hidden) {
      write({ ...read(), stripHidden: hidden === true });
    },

    setOpened(project, deck, keys) {
      change('opened', viewKey(project, deck), [...keys]);
      try { shared.setItem(outlineKey(project, deck), JSON.stringify([...keys])); } catch (e) { /* not kept */ }
    },
  };
}

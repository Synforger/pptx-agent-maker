'use strict';

/* Moving pages in the page list: the edit button, dragging a row, and sending the move.
   Folded into the page before app.js. It only declares; app.js owns the state (`S`) and calls in here. */

const DRAG_START_PX = 4;          // a press that travels less than this is not a drag
const DRAG_SCROLL_EDGE_PX = 40;   // this close to the top or bottom of the list, the list scrolls under the drag
const DRAG_SCROLL_STEP_PX = 8;    // ... by this much a frame
const DROP_LINE_MARGIN_PX = 8;    // the drop line stops this far short of the list's right edge
const HELD_ROW_LIFT_PX = 18;      // the held row floats this far above the pointer, clear of the drop line and a finger

/* The page in the hand; null while nothing is held. */
let drag = null;

/* ---------- the list as it will be after a move ---------- */

function movedList(list, source, target) {
  const out = list.slice();
  out.splice(target, 0, ...out.splice(source, 1));
  return out;
}

/* The tree after a move. The moved page joins the node of the page now before it, which is where the
   toolkit puts it (a chapter begins at its agenda page). The rebuilt deck replaces this guess. */
function movedTree(tree, source, target) {
  const positionAfter = (old) => {
    const closedUp = old > source ? old - 1 : old;
    return closedUp >= target ? closedUp + 1 : closedUp;
  };
  const without = (items) => items.flatMap((item) => {
    if (!item.items) return item.page === source ? [] : [{ page: positionAfter(item.page) }];
    const inner = without(item.items);
    return inner.length ? [{ ...item, items: inner }] : [];
  });
  if (!tree.length) return tree;
  const rest = without(tree);
  const neighbour = target > 0 ? target - 1 : 1;
  const put = (items) => items.some((item, i) => {
    if (item.items) return put(item.items);
    if (item.page !== neighbour) return false;
    items.splice(target > 0 ? i + 1 : i, 0, { page: target });
    return true;
  });
  if (!put(rest)) rest.push({ page: target });
  return rest;
}

function withPageMoved(detail, source, target) {
  const moved = { ...detail, tree: movedTree(detail.tree || [], source, target) };
  // What belongs to a page travels with it. The printed numbers belong to the positions and stay.
  for (const field of ['pages', 'hidden', 'notes', 'titles', 'kickers']) {
    if (detail[field]) moved[field] = movedList(detail[field], source, target);
  }
  return moved;
}

/* ---------- a move on its way ---------- */

const moveKey = (deck) => JSON.stringify([S.project, deck]);

/* The detail to show for a deck just fetched: the moved list stays up until the server has drawn it. */
function detailToShow(deck, fetched) {
  const pending = S.pending.get(moveKey(deck));
  if (!pending) return fetched;
  if (!pending.isWritten || (fetched && fetched.moving)) return pending.shown;
  S.pending.delete(moveKey(deck));
  return fetched;
}

/* Whether the open deck is being rebuilt after a move, made here or on another screen. */
function isMoving() {
  const detail = current();
  return S.pending.has(moveKey(S.active)) || Boolean(detail && detail.moving);
}

/* Returns why the move failed, or an empty string once the deck has been written. */
async function postMove(url, source, target) {
  let answer;
  try {
    answer = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ source, target }),
    });
  } catch (e) {
    return 'The preview did not answer. Check that it is still running.';
  }
  if (answer.ok) return '';
  try {
    return (await answer.json()).error;
  } catch (e) {
    return 'The move was refused (' + answer.status + ').';
  }
}

function showMoved() {
  renderStage();
  renderStrip();
  renderNotes();
}

async function sendMove(source, target) {
  const deck = S.active;
  const key = moveKey(deck);
  const before = current();
  const pending = { shown: withPageMoved(before, source, target), isWritten: false };
  const url = at('api/decks/' + encodeURIComponent(deck) + '/move');
  S.pending.set(key, pending);
  S.moveError = '';
  S.details[deck] = pending.shown;
  showMoved();
  revealPage(target + 1);  // a page dropped into a closed chapter stays in sight

  const failure = await postMove(url, source, target);
  if (failure) S.pending.delete(key); else pending.isWritten = true;
  if (key !== moveKey(S.active)) return;  // another deck is open by now
  if (failure) {
    S.moveError = failure;
    S.details[deck] = before;
    showMoved();
  }
  await loadDetail({ keepPage: true });
}

/* ---------- the edit button and what stands beside it ---------- */

function renderEditBar() {
  if (!S.editable) S.editing = false;
  if (!S.editing) cancelDrag();
  const moving = isMoving();
  $('editBtn').hidden = !S.editable;
  $('editBtn').setAttribute('aria-pressed', String(S.editing));
  $('moveBusy').hidden = !moving;
  $('moveError').hidden = !S.moveError;
  $('moveError').textContent = S.moveError;
  $('stripBar').hidden = !S.editable && !moving && !S.moveError;
  $('filmstrip').classList.toggle('editing', S.editing);
  $('filmstrip').classList.toggle('moving', moving);
}

function toggleEdit() {
  S.editing = !S.editing;
  S.moveError = '';
  renderEditBar();
}

/* ---------- dragging ---------- */

/* A drop leaves a gap number: the page goes before the page at that position (the count of pages = at the end).
   The gaps on either side of the held page would leave it where it is. */
const isSamePlace = (gap, source) => gap === null || gap === source || gap === source + 1;

const pageRowAt = (page) => $('filmstrip').querySelector('.pageRow[data-page="' + (page + 1) + '"]');
const shownRows = () => [...$('filmstrip').querySelectorAll('.pageRow, .nodeRow')]
  .filter((row) => row.getClientRects().length);

/* The gap under the pointer, or null off the list. */
function gapAt(x, y) {
  const box = $('filmstrip').getBoundingClientRect();
  if (x < box.left || x > box.right || y < box.top || y > box.bottom) return null;
  const rows = shownRows();
  const row = rows.find((r) => y < r.getBoundingClientRect().bottom) || rows[rows.length - 1];
  const rect = row.getBoundingClientRect();
  const isLowerHalf = y > rect.top + rect.height / 2;
  if (row.classList.contains('pageRow')) return Number(row.dataset.page) - 1 + (isLowerHalf ? 1 : 0);
  // The row of a chapter or part: above its middle is before the node. Below it is inside an open node,
  // after the page that begins it, and at the end of a closed one.
  const node = row.parentElement;
  const first = Number(node.dataset.first);
  if (!isLowerHalf) return first;
  return node.classList.contains('open') ? first + 1 : Number(node.dataset.last) + 1;
}

/* The row that stands for a page on screen: its own, or that of the outermost closed node around it. */
function rowShowing(page) {
  let shown = pageRowAt(page);
  for (let node = shown.parentElement.closest('.node'); node; node = node.parentElement.closest('.node')) {
    if (!node.classList.contains('open')) shown = node.querySelector(':scope > .nodeRow');
  }
  return shown;
}

/* The line is drawn under the page that will come before the dropped one, indented as that page is,
   so it shows which chapter the page goes into. */
function placeDropLine() {
  drag.line.hidden = isSamePlace(drag.gap, drag.source);
  if (drag.line.hidden) return;
  const row = drag.gap === 0 ? shownRows()[0] : rowShowing(drag.gap - 1);
  const box = row.getBoundingClientRect();
  const stripBox = $('filmstrip').getBoundingClientRect();
  const edge = drag.gap === 0 ? box.top : box.bottom;
  drag.line.hidden = edge < stripBox.top || edge > stripBox.bottom;
  drag.line.style.top = (edge - 1) + 'px';
  drag.line.style.left = box.left + 'px';
  drag.line.style.width = (stripBox.right - DROP_LINE_MARGIN_PX - box.left) + 'px';
}

function followPointer() {
  drag.ghost.style.left = (drag.x - drag.offsetX) + 'px';
  drag.ghost.style.top = (drag.y - drag.ghost.offsetHeight - HELD_ROW_LIFT_PX) + 'px';
  drag.gap = gapAt(drag.x, drag.y);
  placeDropLine();
}

function scrollUnderDrag() {
  const strip = $('filmstrip');
  const box = strip.getBoundingClientRect();
  const top = box.top + $('stripBar').offsetHeight;
  let step = 0;
  if (drag.y < top + DRAG_SCROLL_EDGE_PX) step = -DRAG_SCROLL_STEP_PX;
  if (drag.y > box.bottom - DRAG_SCROLL_EDGE_PX) step = DRAG_SCROLL_STEP_PX;
  if (step && drag.x >= box.left && drag.x <= box.right) {
    strip.scrollTop += step;
    followPointer();
  }
  drag.frame = requestAnimationFrame(scrollUnderDrag);
}

function liftRow() {
  const box = drag.row.getBoundingClientRect();
  drag.offsetX = drag.startX - box.left;
  drag.ghost = drag.row.cloneNode(true);
  drag.ghost.classList.add('dragGhost');
  drag.ghost.classList.remove('current');
  drag.ghost.style.width = box.width + 'px';
  document.body.append(drag.ghost);
  drag.line = document.createElement('div');
  drag.line.className = 'dropLine';
  document.body.append(drag.line);
  drag.row.classList.add('lifted');
  drag.frame = requestAnimationFrame(scrollUnderDrag);
}

function grabPage(e) {
  if (!S.editing || drag || e.button !== 0 || isMoving()) return;
  const row = e.target.closest('.pageRow');
  if (!row) return;
  // A mouse takes a row anywhere. A finger takes it by the grip, so that the rest of the row still scrolls the list.
  if (e.pointerType === 'touch' && !e.target.closest('.grip')) return;
  e.preventDefault();
  drag = {
    pointerId: e.pointerId, row, source: Number(row.dataset.page) - 1,
    startX: e.clientX, startY: e.clientY, x: e.clientX, y: e.clientY,
    ghost: null, line: null, gap: null, frame: 0,
  };
  window.addEventListener('pointermove', dragPage);
  window.addEventListener('pointerup', dropPage);
  window.addEventListener('pointercancel', cancelDrag);
}

function dragPage(e) {
  if (!drag || e.pointerId !== drag.pointerId) return;
  drag.x = e.clientX;
  drag.y = e.clientY;
  if (!drag.ghost) {
    if (Math.hypot(drag.x - drag.startX, drag.y - drag.startY) < DRAG_START_PX) return;
    liftRow();
  }
  followPointer();
}

function dropPage(e) {
  if (!drag || e.pointerId !== drag.pointerId) return;
  const { source, gap } = drag;
  cancelDrag();
  if (!isSamePlace(gap, source)) sendMove(source, gap > source ? gap - 1 : gap);
}

/* Let go of the held page without moving it. */
function cancelDrag() {
  if (!drag) return;
  window.removeEventListener('pointermove', dragPage);
  window.removeEventListener('pointerup', dropPage);
  window.removeEventListener('pointercancel', cancelDrag);
  cancelAnimationFrame(drag.frame);
  if (drag.ghost) drag.ghost.remove();
  if (drag.line) drag.line.remove();
  drag.row.classList.remove('lifted');
  drag = null;
}

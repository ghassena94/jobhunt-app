// T135 — "I did this". A sentence of the user's own text is a fact only when they tick it: the app does not guess
// from the wording what somebody did. This file is the tick list under a text box — the server splits the text
// (POST /api/sentences: deterministic, no AI) and checks every tick again when it is sent; a hint ("looks like a
// plan") only warns. Nothing is ever ticked for the user.
import { $, esc, toast } from './util.js';
import { state } from './state.js';
import { api } from './api.js';
import { allDone, leftNote, needsSplit, reword, settle, stated, tickAll } from './tickcore.js';

export { stated };

// One list: `items` — what the server made of the text; `on` — the ticked pieces; `editing` — the row being reworded.
// `splitOf` — the text the items were made of (T151: a list older than its text is split again before anything is sent).
export const newTicks = () => ({ items: [], on: [], editing: null, text: '', splitOf: '' });


const WORDS = {
  cv: ['Did you do something you wrote here?', 'Tick it — only a ticked sentence may become a fact on your CV and be offered for your bullet bank. The rest is an instruction for the AI. Nothing is ticked for you: a grey “I did this” is a question, not a claim.', 'I did this'],
  letter: ['Is something you wrote here a fact about you?', 'Tick it — only a ticked sentence may be stated as a fact (a start date, a meeting, something you did). The rest tells the AI how to write.', 'This is a fact'],
  focus: ['Is something in this line a fact about you?', 'The line tells the AI what the profile is for — it states nothing by itself. Tick a sentence only if it is a fact (when you can start, what you do now). What you want, plan or like stays unticked.', 'This is a fact'],
  said: ['Tick what you did', 'Only ticked sentences become the entry: a plan, an idea’s text or a colleague’s part stays unticked. You can reword a sentence (✎) — it is your text.', 'I did this'],
};

export function tickBox(id, ticks, kind = 'cv') {
  const [title, note, label] = WORDS[kind];
  // T190: no fact check — everything the user writes counts, so there is nothing to tick
  if (!ticks || !ticks.items.length || state.meta?.fact_check === false) return `<div class="ticks" id="${id}" data-ticks="${kind}" hidden></div>`;
  const all = allDone(ticks), left = leftNote(ticks);
  const row = (item, n) => (ticks.editing === n
    ? `<li class="tick editing"><input class="inp" data-tick-text="${n}" value="${esc(item.text)}" maxlength="2000" aria-label="Reword this sentence">
        <button class="btn sm pri" data-tick-save="${n}">Save</button> <button class="btn sm" data-tick-cancel>Cancel</button></li>`
    : `<li class="tick ${item.tickable === false ? 'cut' : ''}"><label><input type="checkbox" data-tick="${n}" ${ticks.on.includes(item.text) && item.tickable !== false ? 'checked' : ''} ${item.tickable === false ? 'disabled' : ''}>
        <span class="ttext">${esc(item.text)}</span> <span class="tlabel">${label}</span></label>
        ${item.hint ? `<span class="chip warn" title="${item.tickable === false ? 'A sentence cut off here can not be ticked: finish or reword it first.' : 'A hint only — it decides nothing. Tick the sentence if it is something you did.'}">${esc(item.hint_text)}</span>` : ''}
        <button class="btn sm ghost" data-tick-edit="${n}" title="Reword this sentence before you tick it — it changes your text above.">✎</button></li>`);
  return `<div class="ticks" id="${id}" data-ticks="${kind}">
      <div class="thead"><b>${title}</b>${kind === 'said' ? ` <label class="tall"><input type="checkbox" data-tick-all ${all ? 'checked' : ''}> All of this is done</label>` : ''}</div>
      <p class="note">${note}</p>
      <ul class="plain">${ticks.items.map(row).join('')}</ul>
      ${kind === 'said' && left ? `<p class="note amber tleft">${left} row${left === 1 ? '' : 's'} left out — tick ${left === 1 ? 'it' : 'them'} yourself if true. “All of this is done” does not tick a row with a hint (a plan, somebody else’s work, a “not”, a question).</p>` : ''}
    </div>`;
}

function redraw(id, ticks) {
  const box = $('#' + id);
  if (box) box.outerHTML = tickBox(id, ticks, box.dataset.ticks);
}

// After typing: split the text again (debounced) and redraw only the list — the text box keeps its cursor.
const timers = {};
export function refreshTicks(id, ticks, text, delay = 400) {
  clearTimeout(timers[id]);
  ticks.text = text;
  timers[id] = setTimeout(async () => {
    let items = [];
    if (text.trim()) {
      try { items = (await api('POST', '/sentences', { text: text.slice(0, 4000) })).sentences; } catch { return; }
    }
    if (ticks.text !== text) return;                       // typed on since
    settle(ticks, text, items);                            // a tick stays only on a piece that is still shown
    redraw(id, ticks);
  }, delay);
}

// T151 — what is sent with a request, asked for at the moment of the click: when the list is older than the text
// (the user pressed Generate within the 400 ms above), the text is split first — and if a tick's piece is gone, nothing
// is sent: the user sees the list and presses again. Returns the ticked pieces, or null (stop: said in a toast).
export async function sendable(id, ticks, text) {
  if (!ticks) return [];
  text = text || '';
  if (needsSplit(ticks, text)) {
    clearTimeout(timers[id]);
    let items = [];
    if (text.trim()) {
      try { items = (await api('POST', '/sentences', { text: text.slice(0, 4000) })).sentences; }
      catch { toast('Your ticks could not be checked — try again'); return null; }
    }
    const dropped = settle(ticks, text, items);
    redraw(id, ticks);
    if (dropped.length) {
      toast('Your text changed after you ticked — look at the list again, then press once more');
      $('#' + id)?.scrollIntoView({ block: 'center' });
      return null;
    }
  }
  return stated(ticks, text);
}

// A click or a change inside the list `id`. `setText(text)`: the user reworded a sentence — their text box follows.
// Returns true when the event was the list's.
export function tickEvent(e, id, ticks, getText, setText) {
  const t = e.target;
  if (!ticks || !t.closest || !t.closest('#' + id)) return false;
  const item = n => ticks.items[Number(n)];
  if (e.type !== 'click') return false;                  // a tick is a click (mouse or keyboard) on its checkbox
  if (t.dataset.tick !== undefined) {
    if (item(t.dataset.tick).tickable === false) return true;
    const piece = item(t.dataset.tick).text;
    ticks.on = t.checked ? [...new Set([...ticks.on, piece])] : ticks.on.filter(p => p !== piece);
    redraw(id, ticks);
    return true;
  }
  if (t.dataset.tickAll !== undefined) {
    tickAll(ticks, t.checked);                             // T148: never a row with a hint
    redraw(id, ticks);
    return true;
  }
  if (t.dataset.tickEdit !== undefined) { ticks.editing = Number(t.dataset.tickEdit); redraw(id, ticks); $(`#${id} [data-tick-text]`)?.focus(); return true; }
  if (t.dataset.tickCancel !== undefined) { ticks.editing = null; redraw(id, ticks); return true; }
  if (t.dataset.tickSave !== undefined) {
    const before = getText();
    const text = reword(ticks, item(t.dataset.tickSave), $(`#${id} [data-tick-text]`).value, before);     // T151: that piece, at its place
    if (text === before) { redraw(id, ticks); return true; }
    setText(text);                                         // the reworded sentence is unticked: the user ticks what it became
    refreshTicks(id, ticks, text, 0);
    return true;
  }
  return false;
}

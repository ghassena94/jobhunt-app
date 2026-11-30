// T135 — "I did this". A sentence of the user's own text is a fact only when they tick it: the app does not guess
// from the wording what somebody did. This file is the tick list under a text box — the server splits the text
// (POST /api/sentences: deterministic, no AI) and checks every tick again when it is sent; a hint ("looks like a
// plan") only warns. Nothing is ever ticked for the user.
import { $, esc } from './util.js';
import { api } from './api.js';

const flat = text => String(text || '').replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim();
const within = (piece, text) => flat(text).includes(flat(piece));

// One list: `items` — what the server made of the text; `on` — the ticked pieces; `editing` — the row being reworded.
export const newTicks = () => ({ items: [], on: [], editing: null, text: '' });

// What is sent with a request: the ticked pieces that are still in the text.
export const stated = (ticks, text) => (ticks ? ticks.on.filter(piece => within(piece, text)) : []);

const WORDS = {
  cv: ['Did you do something you wrote here?', 'Tick it — only a ticked sentence may become a fact on your CV and be offered for your bullet bank. The rest is an instruction for the AI. Nothing is ticked for you.', 'I did this'],
  letter: ['Is something you wrote here a fact about you?', 'Tick it — only a ticked sentence may be stated as a fact (a start date, a meeting, something you did). The rest tells the AI how to write.', 'This is a fact'],
  said: ['Tick what you did', 'Only ticked sentences become the entry: a plan, an idea’s text or a colleague’s part stays unticked. You can reword a sentence (✎) — it is your text.', 'I did this'],
};

export function tickBox(id, ticks, kind = 'cv') {
  const [title, note, label] = WORDS[kind];
  if (!ticks || !ticks.items.length) return `<div class="ticks" id="${id}" data-ticks="${kind}" hidden></div>`;
  const all = ticks.items.every(i => ticks.on.includes(i.text));
  const row = (item, n) => (ticks.editing === n
    ? `<li class="tick editing"><input class="inp" data-tick-text="${n}" value="${esc(item.text)}" maxlength="2000" aria-label="Reword this sentence">
        <button class="btn sm pri" data-tick-save="${n}">Save</button> <button class="btn sm" data-tick-cancel>Cancel</button></li>`
    : `<li class="tick"><label><input type="checkbox" data-tick="${n}" ${ticks.on.includes(item.text) ? 'checked' : ''}>
        <span class="tlabel">${label}</span> <span class="ttext">${esc(item.text)}</span></label>
        ${item.hint ? `<span class="chip warn" title="A hint only — it decides nothing. Tick the sentence if it is something you did.">${esc(item.hint_text)}</span>` : ''}
        <button class="btn sm ghost" data-tick-edit="${n}" title="Reword this sentence before you tick it — it changes your text above.">✎</button></li>`);
  return `<div class="ticks" id="${id}" data-ticks="${kind}">
      <div class="thead"><b>${title}</b>${kind === 'said' ? ` <label class="tall"><input type="checkbox" data-tick-all ${all ? 'checked' : ''}> All of this is done</label>` : ''}</div>
      <p class="note">${note}</p>
      <ul class="plain">${ticks.items.map(row).join('')}</ul>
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
    ticks.items = items;
    ticks.on = ticks.on.filter(piece => within(piece, text));
    ticks.editing = null;
    redraw(id, ticks);
  }, delay);
}

// The piece `old` of `text`, replaced by `now` — whatever spaces and line breaks the text has inside it.
function reworded(text, old, now) {
  const pattern = flat(old).split(' ').map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/'/g, "['’‘]")).join('\\s+');
  return text.replace(new RegExp(pattern), () => now);
}

// A click or a change inside the list `id`. `setText(text)`: the user reworded a sentence — their text box follows.
// Returns true when the event was the list's.
export function tickEvent(e, id, ticks, getText, setText) {
  const t = e.target;
  if (!ticks || !t.closest || !t.closest('#' + id)) return false;
  const item = n => ticks.items[Number(n)];
  if (e.type !== 'click') return false;                  // a tick is a click (mouse or keyboard) on its checkbox
  if (t.dataset.tick !== undefined) {
    const piece = item(t.dataset.tick).text;
    ticks.on = t.checked ? [...new Set([...ticks.on, piece])] : ticks.on.filter(p => p !== piece);
    redraw(id, ticks);
    return true;
  }
  if (t.dataset.tickAll !== undefined) {
    ticks.on = t.checked ? ticks.items.map(i => i.text) : [];
    redraw(id, ticks);
    return true;
  }
  if (t.dataset.tickEdit !== undefined) { ticks.editing = Number(t.dataset.tickEdit); redraw(id, ticks); $(`#${id} [data-tick-text]`)?.focus(); return true; }
  if (t.dataset.tickCancel !== undefined) { ticks.editing = null; redraw(id, ticks); return true; }
  if (t.dataset.tickSave !== undefined) {
    const old = item(t.dataset.tickSave).text, typed = flat($(`#${id} [data-tick-text]`).value);
    const end = /[.;!?]$/.exec(old);                     // the sentence keeps its end: the next one must not run into it
    const now = typed && end && !/[.;!?]$/.test(typed) ? typed + end[0] : typed;
    const was = ticks.on.includes(old);
    ticks.editing = null;
    if (!now || now === old) { redraw(id, ticks); return true; }
    const text = reworded(getText(), old, now);
    ticks.on = ticks.on.filter(p => p !== old).concat(was ? [now] : []);
    setText(text);
    refreshTicks(id, ticks, text, 0);
    return true;
  }
  return false;
}

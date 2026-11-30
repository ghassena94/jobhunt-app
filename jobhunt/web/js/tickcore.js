// T135 — the tick list's rules, without the page (tested with node: tests/test_review16.py, tests/test_iteration17.py).
// One rule keeps the page honest: a tick exists only as long as its sentence is one of the pieces SHOWN. A tick the
// user cannot see is never sent.
export const flat = text => String(text || '').replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim();
const within = (piece, text) => flat(text).includes(flat(piece));
const canTick = item => item.tickable !== false;         // a piece cut off at "not" / "and" can not be ticked (T143)

// What is sent with a request: the ticked pieces that are shown, can be ticked and still stand in the text.
export const stated = (ticks, text) => (ticks ? ticks.on.filter(piece => ticks.items.some(i => i.text === piece && canTick(i)) && within(piece, text)) : []);

// The text was split again: a tick stays only on a piece that is still one of the pieces.
export function resplit(ticks, items) {
  ticks.items = items;
  ticks.on = ticks.on.filter(piece => items.some(i => i.text === piece && canTick(i)));
  ticks.editing = null;
  ticks.askedAll = false;
}

// T151 — Generate pressed before the list has followed the text (it follows 400 ms after the last key): the text is
// split first. `needsSplit`: is the list older than the text? `settle`: the list is now of `text`; returns the ticks
// that were dropped because their piece is gone — the page then stops and shows the list instead of sending.
export const needsSplit = (ticks, text) => !!ticks && ticks.splitOf !== text;
export function settle(ticks, text, items) {
  const before = ticks.on;
  ticks.text = text;
  resplit(ticks, items);
  ticks.splitOf = text;
  return before.filter(piece => !ticks.on.includes(piece));
}

// T148 — "All of this is done" ticks the rows without a hint only: a row that looks like a plan, somebody else's
// work, a "not" or a question is the user's to tick, one by one. A hinted row they ticked themselves stays ticked.
// Returns how many rows were left out (`leftOut`: the hinted rows that can be ticked and are not).
export const leftOut = ticks => ticks.items.filter(i => canTick(i) && i.hint && !ticks.on.includes(i.text)).length;
export const allDone = ticks => {
  const plain = ticks.items.filter(i => canTick(i) && !i.hint);
  return plain.length > 0 && plain.every(i => ticks.on.includes(i.text));
};
// What the list says under "All of this is done": how many rows it left out — only after the user asked for "all"
// (also when every row has a hint: the box then stays unticked, and the note says why).
export const leftNote = ticks => (ticks.askedAll ? leftOut(ticks) : 0);
export function tickAll(ticks, on) {
  ticks.askedAll = !!on;
  if (!on) { ticks.on = []; return 0; }
  const plain = ticks.items.filter(i => canTick(i) && !i.hint).map(i => i.text);
  ticks.on = [...new Set([...ticks.on.filter(piece => ticks.items.some(i => i.text === piece && canTick(i))), ...plain])];
  return leftOut(ticks);
}

// The user reworded a piece (`item`: {text, start, end} of the split, or the piece's text) to `typed`: their text with
// THAT stretch replaced — the place the server gave while the text is still the one that was split; else the first
// stretch that is the whole piece (whatever spaces and line breaks it has inside; never a part of a longer word or
// sentence part: "Tom built the API" is not replaced inside "Tom built the API tests"). The sentence keeps its end.
// The reworded sentence is NOT ticked — it says something else now, and it may fall into two pieces; the user ticks
// what it became.
export function reword(ticks, item, typed, text) {
  const old = typeof item === 'string' ? item : item.text;
  typed = flat(typed);
  const end = /[.;!?]$/.exec(old);
  const now = typed && end && !/[.;!?]$/.test(typed) ? typed + end[0] : typed;
  ticks.editing = null;
  if (!now || now === old) return text;
  ticks.on = ticks.on.filter(p => p !== old);
  if (typeof item !== 'string' && Number.isInteger(item.start)) {
    const signs = Array.from(text);                        // the server counts signs, not UTF-16 units: an emoji is one
    if (flat(signs.slice(item.start, item.end).join('')) === flat(old)) {
      return signs.slice(0, item.start).join('') + now + signs.slice(item.end).join('');
    }
  }
  const words = flat(old).split(' ').map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/'/g, "['’‘]")).join('\\s+');
  const whole = new RegExp(`(?<![\\p{L}\\p{N}_])${words}(?![\\p{L}\\p{N}_])(?!\\s+[\\p{L}\\p{N}])`, 'u');     // not the start of a longer piece
  const found = whole.exec(text) || new RegExp(`(?<![\\p{L}\\p{N}_])${words}(?![\\p{L}\\p{N}_])`, 'u').exec(text);
  return found ? text.slice(0, found.index) + now + text.slice(found.index + found[0].length) : text;
}

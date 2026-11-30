// T135 — the tick list's rules, without the page (tested with node: tests/test_review16.py).
// One rule keeps the page honest: a tick exists only as long as its sentence is one of the pieces SHOWN. A tick the
// user cannot see is never sent.
export const flat = text => String(text || '').replace(/[’‘]/g, "'").replace(/\s+/g, ' ').trim();
const within = (piece, text) => flat(text).includes(flat(piece));

// What is sent with a request: the ticked pieces that are shown and still stand in the text.
export const stated = (ticks, text) => (ticks ? ticks.on.filter(piece => ticks.items.some(i => i.text === piece) && within(piece, text)) : []);

// The text was split again: a tick stays only on a piece that is still one of the pieces.
export function resplit(ticks, items) {
  ticks.items = items;
  ticks.on = ticks.on.filter(piece => items.some(i => i.text === piece));
  ticks.editing = null;
}

// The user reworded the piece `old` to `typed`: their text with that stretch replaced (whatever spaces and line
// breaks it has inside; the sentence keeps its end). The reworded sentence is NOT ticked — it says something else
// now, and it may fall into two pieces; the user ticks what it became.
export function reword(ticks, old, typed, text) {
  typed = flat(typed);
  const end = /[.;!?]$/.exec(old);
  const now = typed && end && !/[.;!?]$/.test(typed) ? typed + end[0] : typed;
  ticks.editing = null;
  if (!now || now === old) return text;
  const pattern = flat(old).split(' ').map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/'/g, "['’‘]")).join('\\s+');
  ticks.on = ticks.on.filter(p => p !== old);
  return text.replace(new RegExp(pattern), () => now);
}

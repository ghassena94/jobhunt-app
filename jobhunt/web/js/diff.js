// Word-level diff of two rich-text strings (longest common subsequence), as escaped HTML.
import { esc } from './util.js';

const words = s => String(s ?? '').replace(/\*\*/g, '').split(/(\s+)/).filter(w => w !== '');

export function wordDiff(before, after) {
  const a = words(before), b = words(after);
  const n = a.length, m = b.length;
  const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--)
    for (let j = m - 1; j >= 0; j--)
      L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const out = [];
  const push = (kind, w) => {
    const last = out[out.length - 1];
    if (last && last.kind === kind) last.text += w; else out.push({ kind, text: w });
  };
  let i = 0, j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) { push('same', a[i]); i++; j++; }
    else if (L[i + 1][j] >= L[i][j + 1]) push('del', a[i++]);
    else push('ins', b[j++]);
  }
  while (i < n) push('del', a[i++]);
  while (j < m) push('ins', b[j++]);
  return out.map(p => p.kind === 'same' ? esc(p.text) : `<${p.kind}>${esc(p.text)}</${p.kind}>`).join('');
}

// Rich text for display: escaped, **bold** as <b>.
export const rich = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');

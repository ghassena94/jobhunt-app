// Small DOM helpers. Every dynamic string goes through esc() before it reaches innerHTML.
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const ENT = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ENT[c]);

// Only http(s) links may become an href; anything else (javascript:, data:) is dropped.
export const safeUrl = u => (/^https?:\/\//i.test(String(u ?? '')) ? String(u) : '');

export function toast(text) {
  const el = $('#toast');
  el.textContent = text;
  el.classList.add('show');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove('show'), 2600);
}

export function initials(company) {
  return (company || '?').replace(/\(.*?\)/g, '').trim().split(/\s+/).slice(0, 2)
    .map(w => w[0] || '').join('').toUpperCase() || '?';
}

export function ago(iso) {
  const mins = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60000));
  if (Number.isNaN(mins)) return '';
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  if (mins < 60 * 24) return `${Math.round(mins / 60)} h ago`;
  return `${Math.round(mins / 1440)} d ago`;
}

// The application facts (Settings) a letter or the form answers were written with.
const FACT_LABEL = { earliest_start: 'start', hours_per_week: 'hours per week', pay: 'pay', notice: 'notice' };
export function factsNote(doc) {
  const facts = Object.entries(doc?.facts || {});
  return facts.length
    ? `<p class="note facts-note"><span class="chip fact">from your settings</span> ${facts.map(([k, v]) => `${esc(FACT_LABEL[k] || k)}: <b>${esc(v)}</b>`).join(' · ')}</p>`
    : '<p class="note facts-note">No application facts were used. Put your start date, hours and pay into <a href="#/settings">Settings → Application facts</a> once and every letter and form answer may state them.</p>';
}

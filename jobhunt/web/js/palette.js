// The command palette (⌘K / Ctrl K): type a few letters, go to any page or job, or switch between day and night.
import { $, esc, initials } from './util.js';
import { addJobDialog } from './addjob.js';
import { state, tone } from './state.js';

const PAGES = [['🏠', 'Home', '#/home'], ['🪐', 'Universe', '#/universe'], ['💼', 'All jobs', '#/jobs/all'], ['📬', 'From alerts', '#/jobs/alerts'], ['🔖', 'Saved', '#/saved'], ['⏳', 'In progress', '#/progress'],
               ['📋', 'Pipeline', '#/pipeline'], ['📄', 'CVs', '#/cvs'], ['🗄', 'Archived', '#/archived'], ['⚙️', 'Settings', '#/settings'], ['＋', 'Add a job', addJobDialog]];
const flip = () => document.dispatchEvent(new Event('jobhunt:theme'));
const modeRow = () => document.documentElement.dataset.theme === 'day' ? ['🌙', 'Night mode', flip] : ['☀️', 'Day mode', flip];
const MOST = 9;

// Every typed word must be somewhere in the text; a match at the start of the title or company ranks first.
export function search(query, leads) {
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  const rank = j => {
    const title = j.title.toLowerCase(), company = j.company.toLowerCase(), all = `${title} ${company} ${(j.location || '').toLowerCase()}`;
    if (!words.every(w => all.includes(w))) return -1;
    return (company.startsWith(words[0]) ? 8 : 0) + (title.startsWith(words[0]) ? 4 : 0) + (j.saved ? 2 : 0) - (j.hidden ? 20 : 0) + 30;
  };
  return leads.map(j => [rank(j), j]).filter(([r]) => r >= 0).sort((a, b) => b[0] - a[0] || a[1].alert_age - b[1].alert_age || b[1].id - a[1].id).map(([, j]) => j);
}

let close = null;
export function openPalette() {
  if (close || $('.modal-back')) return;
  const before = document.activeElement, back = document.createElement('div');
  back.className = 'pal-back';
  back.innerHTML = `<div class="pal" role="dialog" aria-modal="true" aria-label="Go to">
    <input class="pal-in" placeholder="Go to a job, a company, a page…" role="combobox" aria-expanded="true" aria-controls="pal-list" aria-autocomplete="list" autocomplete="off" spellcheck="false">
    <div class="pal-list" id="pal-list" role="listbox"></div><div class="pal-foot"><span>↑↓ choose</span><span>↵ open</span><span>esc close</span></div></div>`;
  document.body.append(back);
  const input = $('.pal-in', back), list = $('.pal-list', back);
  let rows = [], on = 0;
  const mark = () => {
    list.querySelectorAll('.pal-row').forEach((r, i) => { r.classList.toggle('on', i === on); r.setAttribute('aria-selected', String(i === on)); if (i === on) r.scrollIntoView({ block: 'nearest' }); });
    if (rows.length) input.setAttribute('aria-activedescendant', `pal-${on}`); else input.removeAttribute('aria-activedescendant');
  };
  const show = () => {
    const q = input.value.trim().toLowerCase();
    const pages = [...PAGES, modeRow()].filter(([, name]) => name.toLowerCase().includes(q)).map(([icon, name, to]) => ({ to, html: `<span class="pal-i">${icon}</span><b>${esc(name)}</b>` }));
    const found = search(q, state.leads), jobs = found.slice(0, MOST).map(j => ({ to: `#/lead/${j.id}/posting`,
      html: `<span class="pal-i ${tone(j.category)}"><span class="ava">${esc(initials(j.company))}</span></span><b>${esc(j.title)}</b><span>${esc(j.company)}${j.hidden ? ' · archived' : j.application_status ? ' · ' + esc(j.application_status) : ''}</span>` }));
    rows = [...pages, ...jobs];
    on = 0;
    list.innerHTML = rows.map((r, i) => `<div class="pal-row" id="pal-${i}" role="option" data-i="${i}">${r.html}</div>`).join('')
      + (found.length > MOST ? `<p class="note">+ ${found.length - MOST} more, keep typing</p>` : '') || '<p class="note">Nothing found.</p>';
    mark();
  };
  close = () => { document.removeEventListener('keydown', keys, true); back.remove(); close = null; if (before?.isConnected) before.focus?.({ preventScroll: true }); };
  const go = row => { if (!row) return; close(); if (typeof row.to === 'function') row.to(); else location.hash = row.to; };
  const keys = e => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (rows.length) { on = (on + (e.key === 'ArrowDown' ? 1 : -1) + rows.length) % rows.length; mark(); } }
    else if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); go(rows[on]); }
    else if (e.key === 'Tab') e.preventDefault();                       // the only field stays in focus
  };
  document.addEventListener('keydown', keys, true);
  input.addEventListener('input', show);
  list.addEventListener('pointermove', e => { const r = e.target.closest('.pal-row'); if (r && Number(r.dataset.i) !== on) { on = Number(r.dataset.i); mark(); } });
  back.addEventListener('click', e => { const r = e.target.closest('.pal-row'); if (r) go(rows[Number(r.dataset.i)]); else if (e.target === back) close(); });
  show();
  input.focus();
}

document.addEventListener('keydown', e => {
  if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'k') { e.preventDefault(); if (close) close(); else openPalette(); }
});
document.addEventListener('click', e => { if (e.target.closest?.('#open-palette')) openPalette(); });
if (!/Mac|iPhone|iPad/.test(navigator.platform)) { const k = $('#open-palette .n'); if (k) k.textContent = 'Ctrl K'; }

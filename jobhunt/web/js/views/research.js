// Research — the markdown reports of the reports folder, rendered without any raw HTML (md.js).
import { $, esc } from '../util.js';
import { api } from '../api.js';
import { markdown } from '../md.js';

let reports = null, current = null, error = '';

function paint(main) {
  const top = '<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div>';
  const pick = reports && reports.length > 1
    ? `<select class="sel" id="report-pick" aria-label="Report">${reports.map(r => `<option value="${esc(r.name)}" ${current && r.name === current.name ? 'selected' : ''}>${esc(r.title)}</option>`).join('')}</select>` : '';
  const meta = current ? reports.find(r => r.name === current.name) : null;
  main.innerHTML = `${top}<h2 style="margin-top:6px">Research ${pick}${meta ? `<span class="count">${esc(meta.name)} · ${esc(String(meta.updated_at).slice(0, 10))}</span>` : ''}</h2>
    ${error ? `<div class="empty">${esc(error)}</div>`
      : !reports ? '<div class="empty">Loading…</div>'
      : !reports.length ? '<div class="empty">No report yet. Put a markdown file into the <code>reports</code> folder next to the app.</div>'
      : current ? `<article class="report">${markdown(current.markdown)}</article>` : '<div class="empty">Loading…</div>'}`;
}

async function open(main, name) {
  try { current = await api('GET', `/reports/${encodeURIComponent(name)}`); error = ''; }
  catch (e) { error = e.message; }
  if (location.hash.startsWith('#/research')) paint(main);
}

export function renderResearch(main) {
  paint(main);
  api('GET', '/reports').then(r => {
    reports = r.reports;
    error = '';
    const keep = current && reports.some(x => x.name === current.name) ? current.name : reports[0]?.name;
    if (keep) return open(main, keep);
    current = null;
    if (location.hash.startsWith('#/research')) paint(main);
  }, e => { error = e.message; paint(main); });
}

document.addEventListener('change', e => {
  if (e.target.id === 'report-pick') open($('#main'), e.target.value);
});

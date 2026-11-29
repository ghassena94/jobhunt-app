// CVs — the general CV, the bullet bank, the three base CVs and every tailored CV as PDF previews.
// Base documents are compiled by the app on first view and cached until their .tex changes.
import { esc } from '../util.js';
import { api } from '../api.js';

const KIND = { general: 'General', bank: 'Bullet bank', base: 'Base CV', tailored: 'Tailored' };
let docs = null, error = '';

function card(c) {
  const pdf = esc(c.pdf_url);
  return `<div class="cv ${esc(c.kind)}">
    <div class="pv"><iframe title="${esc(c.title)}" src="${pdf}#toolbar=0&amp;navpanes=0&amp;view=FitH" loading="lazy"></iframe></div>
    <div class="b"><span class="tag">${esc(KIND[c.kind] || c.kind)}${c.category && c.kind === 'tailored' ? ` · ${esc(c.category)}` : ''}</span>
      <b>${esc(c.title)}</b><span class="note">${esc(c.kind === 'tailored' ? `Saved ${String(c.updated_at).slice(0, 10)}` : c.description)}</span>
      <span class="note"><code>${esc(c.path)}</code></span>
      <div class="acts"><a class="btn pri" href="${pdf}" target="_blank" rel="noopener">Open PDF ↗</a>${c.lead_id ? `<a class="btn" href="#/lead/${c.lead_id}/cv">Open job</a>` : ''}</div></div></div>`;
}

function paint(main) {
  const top = '<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div><h2 style="margin-top:6px">CVs</h2>';
  if (error) { main.innerHTML = `${top}<div class="empty">${esc(error)}</div>`; return; }
  if (!docs) { main.innerHTML = `${top}<div class="empty">Loading…</div>`; return; }
  const base = docs.filter(c => c.kind !== 'tailored'), tailored = docs.filter(c => c.kind === 'tailored');
  main.innerHTML = `${top}
    <p class="note">Read-only previews of your CV repo. Base documents are compiled here when you open this page (the first time takes a few seconds each) and again whenever their <code>.tex</code> changes. Edit them in Overleaf.</p>
    ${base.length ? `<div class="grid cvs">${base.map(card).join('')}</div>` : '<div class="empty">No CV found in your CV repo — check the path in Settings.</div>'}
    <h2>Tailored CVs <span class="count">${tailored.length} saved</span></h2>
    ${tailored.length ? `<div class="grid cvs">${tailored.map(card).join('')}</div>` : '<p class="note">None yet — make a CV for a job and press “Save to applications”.</p>'}`;
}

export function renderCvs(main) {
  paint(main);
  api('GET', '/cvs').then(r => { docs = r.cvs; error = ''; }, e => { error = e.message; })
    .then(() => { if (location.hash.startsWith('#/cvs')) paint(main); });
}

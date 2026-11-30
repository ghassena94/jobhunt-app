// CVs — the general CV, the bullet bank, the three base CVs and every tailored CV as PDF previews.
// Base documents are compiled by the app on first view and cached until their .tex changes.
import { esc, revealButton } from '../util.js';
import { api } from '../api.js';

const KIND = { general: 'General', bank: 'Bullet bank', base: 'Base CV', tailored: 'Tailored' };
let docs = null, error = '', hygiene = null;

// T168: a read-only look at the bullet bank — numbers several bullets state, bullets that say nearly the same.
// Nothing here changes master_cv.tex: what to merge, reword or keep is yours to decide (in Overleaf).
function hygieneHtml() {
  const h = hygiene;
  if (!h || h.error) return h?.error ? `<div class="hyg" id="bank-hygiene"><h2>Bullet bank check</h2><p class="note">${esc(h.error)}</p></div>` : '';
  const where = w => `${esc(w.entry)}: ${esc(w.text)}`;
  const conflicts = h.similar.filter(p => p.conflict.length), twins = h.similar.filter(p => !p.conflict.length);
  const pair = p => `<div class="pair ${p.conflict.length ? 'conflict' : ''}"><span><b>${esc(p.a.entry)}</b> — ${esc(p.a.text)}</span><span><b>${esc(p.b.entry)}</b> — ${esc(p.b.text)}</span>
    <span class="note">${p.similarity}% of the words are the same${p.conflict.length ? ` · the numbers differ: ${esc(p.conflict.join(' / '))}` : ''}</span></div>`;
  return `<div class="hyg" id="bank-hygiene"><h2>Bullet bank check <span class="count">${h.bullets} bullets in ${esc(h.file)} · read-only</span></h2>
    <p class="note">A report, not a rule: the app never edits your bank. A number told by three bullets reads like one result counted three times — an interviewer will ask which is which. Decide in Overleaf what to merge, reword or keep.</p>
    ${h.numbers.length ? `<p class="note"><b>Numbers that more than one bullet states</b></p>${h.numbers.map(n => `<details><summary><b>${esc(n.number)}</b> — in ${n.count} bullets</summary><ul>${n.where.map(w => `<li>${where(w)}</li>`).join('')}</ul></details>`).join('')}` : '<p class="note">No number is stated by more than one bullet.</p>'}
    ${conflicts.length ? `<p class="note" style="margin-top:12px"><b>Nearly the same bullet with different numbers</b> — which one is right?</p>${conflicts.map(pair).join('')}` : ''}
    ${twins.length ? `<p class="note" style="margin-top:12px"><b>Nearly identical bullets</b> — mark them as wordings of one point in the bank (<code>% variant</code>) or drop one</p>${twins.map(pair).join('')}` : ''}
    ${!conflicts.length && !twins.length ? '<p class="note">No two bullets say nearly the same.</p>' : ''}</div>`;
}
const ats = {};                       // document name → its ATS report (T40), asked once the list is there

function atsChip(a) {
  if (a === undefined) return '<span class="note">Reading the PDF back…</span>';
  if (a === null) return '';
  const errors = a.findings.filter(f => f.severity === 'error');
  const notes = a.findings.filter(f => f.severity !== 'error');
  const note = notes.length ? `<span class="note atsnote" title="${esc(notes.map(f => `${f.message} ${f.excerpt}`).join(' · '))}">${esc(notes.map(f => (f.rule === 'ligature' ? `ligature signs: ${f.excerpt}` : f.message)).join(' · '))}</span>` : '';
  return a.ok ? `<span class="chip ats ok" title="A machine reads this PDF as the page shows it">ATS-readable ✓ · ${a.lines_found}/${a.lines_total} lines</span>${note}`
    : `<span class="chip ats bad" title="${esc(errors.map(f => `${f.message} ${f.excerpt}`).join(' · '))}">⚠ ATS: ${errors.length} problem${errors.length === 1 ? '' : 's'} — ${esc(errors[0]?.excerpt || errors[0]?.message || '')}</span>`;
}

async function checkAll(main) {      // one after another: each may compile a document first
  for (const c of docs || []) {
    if (c.name in ats) continue;
    try { ats[c.name] = (await api('GET', `/cvs/${encodeURIComponent(c.name)}/ats`)).ats; } catch { ats[c.name] = null; }
    const slot = main.querySelector(`[data-ats="${CSS.escape(c.name)}"]`);
    if (slot) slot.innerHTML = atsChip(ats[c.name]);
  }
}

function card(c) {
  const pdf = esc(c.pdf_url);
  return `<div class="cv ${esc(c.kind)}">
    <div class="pv"><iframe title="${esc(c.title)}" src="${pdf}#toolbar=0&amp;navpanes=0&amp;view=FitH" loading="lazy"></iframe></div>
    <div class="b"><span class="tag">${esc(KIND[c.kind] || c.kind)}${c.category && c.kind === 'tailored' ? ` · ${esc(c.category)}` : ''}</span>
      <b>${esc(c.title)}</b><span class="note">${esc(c.kind === 'tailored' ? `Saved ${String(c.updated_at).slice(0, 10)}` : c.description)}</span>
      <span class="note"><code>${esc(c.path)}</code></span>
      <span class="atsline" data-ats="${esc(c.name)}">${atsChip(ats[c.name])}</span>
      <div class="acts"><a class="btn pri" href="${pdf}" target="_blank" rel="noopener">Open PDF ↗</a>${c.lead_id ? `<a class="btn" href="#/lead/${c.lead_id}/cv">Open job</a>` : ''}${c.kind === 'tailored' ? revealButton(String(c.path).replace(/^application_cvs\//, '').replace(/\/[^/]+$/, '')) : ''}</div></div></div>`;
}

function paint(main) {
  const top = '<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div><h2 style="margin-top:6px">CVs</h2>';
  if (error) { main.innerHTML = `${top}<div class="empty">${esc(error)}</div>`; return; }
  if (!docs) { main.innerHTML = `${top}<div class="empty">Loading…</div>`; return; }
  const base = docs.filter(c => c.kind !== 'tailored'), tailored = docs.filter(c => c.kind === 'tailored');
  main.innerHTML = `${top}
    <p class="note">Read-only previews of your CV repo. Base documents are compiled here when you open this page (the first time takes a few seconds each) and again whenever their <code>.tex</code> changes. Edit them in Overleaf.</p>
    ${base.length ? `<div class="grid cvs">${base.map(card).join('')}</div>` : '<div class="empty">No CV found in your CV repo — check the path in Settings.</div>'}
    ${hygieneHtml()}
    <h2>Tailored CVs <span class="count">${tailored.length} saved</span></h2>
    ${tailored.length ? `<div class="grid cvs">${tailored.map(card).join('')}</div>` : '<p class="note">None yet — make a CV for a job and press “Save to applications”.</p>'}`;
}

export function renderCvs(main) {
  paint(main);
  api('GET', '/bank/hygiene').then(r => { hygiene = r; }, e => { hygiene = { error: e.message }; })
    .then(() => { if (location.hash.startsWith('#/cvs') && docs) paint(main); });
  api('GET', '/cvs').then(r => { docs = r.cvs; error = ''; }, e => { error = e.message; })
    .then(() => { if (location.hash.startsWith('#/cvs')) { paint(main); checkAll(main); } });
}

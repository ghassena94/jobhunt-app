// Fit tab — the AI's reading of the posting against the bullet bank. Advice only: nothing here
// can add a fact to a CV, and every string is escaped.
import { $, esc, toast } from '../util.js';
import { act, api } from '../api.js';
import { patchLead, state, targetName, targets } from '../state.js';

const WS = { yes: ['✓ Working-student role', ''], no: ['✕ Not a working-student role', 'warn'], unclear: ['? Not clear if working students can apply', 'warn'] };
const list = (items, cls = '') => items.length ? `<ul class="plain ${cls}">${items.map(i => `<li>${esc(i)}</li>`).join('')}</ul>` : '<p class="note">None found.</p>';

// `use` (the CV studio): a keyword the bank has and this CV does not use is a button — one click
// writes it into the feedback box.
export function keywordChips(coverage, labels, use = false) {
  if (!coverage || !coverage.items.length) return '<p class="note">No keywords.</p>';
  // ≈ : there, but not as the posting writes it — another word form or the other language
  const how = i => i.translation ? ` — there in the other language as “${i.translation}”: a recruiter finds it, a keyword search for the posting’s word does not`
    : i.form ? ' — in another word form (e.g. “automatisiert” for “Automatisierung”): a strict keyword search would not find it' : '';
  const text = i => `${esc(i.keyword)}${i.translation ? ` ≈ ${esc(i.translation)}` : i.form ? ' ≈' : ''}`;
  const chip = i => use && i.status === 'in_bank_not_in_cv'
    ? `<button class="chip kw ${esc(i.status)} ${i.form || i.translation ? 'wform' : ''} use" data-use-keyword="${esc(i.keyword)}" data-use-as="${esc(i.translation || '')}" title="${esc((labels[i.status] || '') + how(i) + ' — click to ask for it in the feedback box (nothing is sent yet)')}">+ ${text(i)}</button>`
    : `<span class="chip kw ${esc(i.status)} ${i.form || i.translation ? 'wform' : ''}" title="${esc((labels[i.status] || '') + how(i))}">${text(i)}</span>`;
  return `<div class="chips">${coverage.items.map(chip).join('')}</div>`;
}

export function renderFitTab(body, ctx) {
  const a = ctx.detail.analysis, posting = ctx.detail.posting, lead = ctx.detail.lead;
  const connected = !!state.meta?.provider?.connected;
  const button = `<button class="btn ${a ? '' : 'pri'}" id="fit-run" ${!posting || !connected || ctx.analysing ? 'disabled' : ''}>${ctx.analysing ? 'Analysing…' : a ? 'Analyse again' : 'Analyse fit'}</button>`;
  const hint = !posting ? `<p class="note amber">The analysis reads the job posting — <a href="#/lead/${lead.id}/posting">paste or fetch it first</a>.</p>`
    : !connected ? '<p class="note amber">Connect an AI in <a href="#/settings">Settings</a> first.</p>' : '';
  const auto = ctx.detail.auto_analysis || {};
  const autoNote = auto.pending ? '<div class="okbox" id="fit-auto">Analysing this saved job in the background… the score appears here and on the card.</div>'
    : auto.error ? `<div class="errbox soft" id="fit-auto">The automatic analysis did not work: ${esc(auto.error)}</div>` : '';
  if (!a) {
    body.innerHTML = `<div class="panel"><div class="tag">Fit analysis</div>${autoNote}
      <p class="note">Checks the posting against your bullet bank: is it a working-student role, which must-haves you cover, which you do not, and which keywords an applicant tracking system will look for.</p>
      ${hint}${ctx.fitError ? `<div class="errbox">${esc(ctx.fitError)}</div>` : ''}<div class="acts" style="margin-top:10px">${button}</div></div>`;
    return;
  }
  const [wsLabel, wsCls] = WS[a.working_student] || WS.unclear;
  const tone = a.score >= 70 ? 'good' : a.score >= 40 ? 'mid' : 'low';
  const fits = targets().some(t => t.key === a.category_suggestion) ? a.category_suggestion : '';
  const suggest = !targets().length ? ''
    : !fits ? '<p class="note">The AI thinks this job fits none of your targets.</p>'
    : fits !== lead.category
      ? `<p class="note">The AI suggests the target <b>${esc(targetName(fits))}</b> (this job is under ${esc(targetName(lead.category))}). <button class="btn" id="fit-category" data-category="${esc(fits)}">Move it there</button></p>`
      : `<p class="note">Target: ${esc(targetName(lead.category))}, as the AI suggests.</p>`;
  body.innerHTML = `<div class="fit">
    <div class="panel fithead">
      <div class="score ${tone}"><b>${esc(a.score)}</b><span>fit / 100</span></div>
      <div class="fitsum"><p class="rationale">${esc(a.summary)}</p>
        <div class="okbox ${wsCls}">${wsLabel}${a.hours_per_week ? ` · ${esc(a.hours_per_week)} h/week` : ''}${a.working_student_evidence ? `<div class="note">“${esc(a.working_student_evidence)}”</div>` : ''}</div>
        ${a.languages_required.length ? `<p class="note">Languages: ${esc(a.languages_required.join(', '))}</p>` : ''}
        ${suggest}</div>
    </div>
    ${a.red_flags.length ? `<div class="panel"><div class="tag">Red flags</div>${list(a.red_flags, 'flags')}</div>` : ''}
    <div class="cols2">
      <div class="panel"><div class="tag">Must-haves you cover (${a.matched.length})</div>${list(a.matched, 'yes')}</div>
      <div class="panel"><div class="tag">Must-haves your bank does not show (${a.gaps.length})</div>${list(a.gaps, 'no')}
        ${a.gaps.length ? '<p class="note">These are never written into a CV. If you do have one of them, add a bullet to <code>master_cv.tex</code> first.</p>' : ''}</div>
    </div>
    ${a.nice_to_have.length ? `<div class="panel"><div class="tag">Nice to have</div>${list(a.nice_to_have)}</div>` : ''}
    <div class="panel"><div class="tag">Keywords of the posting</div>
      ${keywordChips(a.keyword_coverage, { in_bank: 'In your bullet bank', not_in_bank: 'Not in your bullet bank' })}
      <p class="note legend">Colours: <span class="kw in_bank">■ in your bank</span> <span class="kw not_in_bank">■ not in your bank</span> · A CV made after this analysis is checked against these keywords.</p></div>
    <div class="panel">${hint}${ctx.fitError ? `<div class="errbox">${esc(ctx.fitError)}</div>` : ''}
      <div class="acts" style="align-items:center">${button}<a class="btn pri" href="#/lead/${lead.id}/cv">Make CV</a><span class="note">${esc(a.model || '')} · ${esc((a.created_at || '').slice(0, 10))}</span></div></div>
  </div>`;
}

export async function fitClick(e, ctx, rerender, reloadDetail) {
  if (e.target.id === 'fit-run') {
    const leadId = ctx.leadId;
    Object.assign(ctx, { analysing: true, fitError: '' });
    rerender();
    let error = '';
    try { await api('POST', `/leads/${leadId}/analysis`, {}); } catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return true;
    Object.assign(ctx, { analysing: false, fitError: error });
    if (!error) { await reloadDetail(); ctx.version = null; ctx.versionId = null; toast('Fit analysis ready'); }
    rerender();
    return true;
  }
  if (e.target.id === 'fit-category') {
    const lead = await act(patchLead(ctx.leadId, { category: e.target.dataset.category }));
    if (!lead) return true;
    ctx.category = lead.category;
    await reloadDetail();
    toast(`Moved to ${targetName(lead.category)}`);
    rerender();
    return true;
  }
  return false;
}

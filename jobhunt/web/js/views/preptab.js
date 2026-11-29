// Prep tab — interview questions tied to the bullets of the bank that answer them. Advice only;
// every string is escaped (rich() escapes and only turns **x** into <b>).
import { languageNote } from '../language.js';
import { esc, toast } from '../util.js';
import { api } from '../api.js';
import { state } from '../state.js';
import { rich } from '../diff.js';

export function renderPrepTab(body, ctx) {
  const p = ctx.detail.docs?.interview_prep, lead = ctx.detail.lead;
  const connected = !!state.meta?.provider?.connected;
  const button = `<button class="btn ${p ? '' : 'pri'}" id="prep-run" ${!connected || ctx.prepping ? 'disabled' : ''}>${ctx.prepping ? 'Preparing…' : p ? 'Prepare again' : 'Prepare interview'}</button>`;
  const hint = !connected ? '<p class="note amber">Connect an AI in <a href="#/settings">Settings</a> first.</p>'
    : !ctx.detail.posting ? `<p class="note amber">No posting yet — the sheet is made from the job title only. <a href="#/lead/${lead.id}/posting">Paste the posting</a> for better questions.</p>` : '';
  const error = ctx.prepError ? `<div class="errbox">${esc(ctx.prepError)}</div>` : '';
  if (!p) {
    body.innerHTML = `<div class="panel"><div class="tag">Interview prep</div>
      <p class="note">Likely questions for this job, each with the bullets of your bank you can answer from, questions you can ask, and the gaps to read up on before the interview.</p>
      ${hint}${error}${languageNote(ctx, 'prepLanguageView')}<div class="acts" style="margin-top:10px">${button}</div></div>`;
    return;
  }
  const question = (q, i) => `<li class="prepq">
      <div class="q"><span class="n">${i + 1}</span><b>${esc(q.question)}</b></div>
      ${q.why ? `<p class="note">Why they ask: ${esc(q.why)}</p>` : ''}
      ${q.talking_points ? `<p>${esc(q.talking_points)}</p>` : ''}
      ${q.unverified?.length ? `<p class="note amber">⚠ Not in your bullet bank: ${q.unverified.map(u => `<b>${esc(u)}</b>`).join(', ')} — the AI wrote this; say it only if it is true.</p>` : ''}
      ${q.bullets.length ? `<ul class="plain yes">${q.bullets.map(b => `<li>${rich(b.text)} <span class="note">— ${esc(b.entry)}</span></li>`).join('')}</ul>`
        : '<p class="note amber">No bullet of your bank answers this one directly — think of an example before the interview.</p>'}
    </li>`;
  body.innerHTML = `<div class="fit">
    <div class="panel"><div class="tag">Likely questions (${p.questions.length})</div>
      ${p.questions.length ? `<ol class="prep">${p.questions.map(question).join('')}</ol>` : '<p class="note">None.</p>'}</div>
    <div class="cols2">
      <div class="panel"><div class="tag">Questions you can ask</div>
        ${p.questions_to_ask.length ? `<ul class="plain">${p.questions_to_ask.map(q => `<li>${esc(q)}</li>`).join('')}</ul>` : '<p class="note">None.</p>'}</div>
      <div class="panel"><div class="tag">Gaps to prepare (${p.gaps.length})</div>
        ${p.gaps.length ? `<ul class="plain no">${p.gaps.map(g => `<li><b>${esc(g.topic)}</b> — ${esc(g.how_to_prepare)}${g.unverified?.length ? ` <span class="note amber">⚠ Not in your bullet bank: ${g.unverified.map(u => `<b>${esc(u)}</b>`).join(', ')}</span>` : ''}</li>`).join('')}</ul>` : '<p class="note">The posting asks for nothing your bank does not show.</p>'}</div>
    </div>
    <div class="panel">${hint}${error}
      <div class="acts" style="align-items:center">${button}<span class="note">${esc(p.model || '')} · ${esc((p.created_at || '').slice(0, 10))} · ${p.language === 'de' ? 'German' : 'English'} · green bullets are quoted from your bullet bank</span></div>${p.language && p.language !== ctx.detail.language?.choices?.auto?.language ? languageNote(ctx, 'prepLanguageView') : ''}</div>
  </div>`;
}

export async function prepClick(e, ctx, rerender) {
  if (e.target.id !== 'prep-run') return false;
  const leadId = ctx.leadId;
  Object.assign(ctx, { prepping: true, prepError: '' });
  rerender();
  let r = null, error = '';
  try { r = await api('POST', `/leads/${leadId}/interview-prep`, {}); } catch (err) { error = err.message; }
  if (ctx.leadId !== leadId) return true;
  Object.assign(ctx, { prepping: false, prepError: error });
  if (r) { ctx.detail.docs.interview_prep = r.interview_prep; toast('Interview prep ready'); }
  rerender();
  return true;
}

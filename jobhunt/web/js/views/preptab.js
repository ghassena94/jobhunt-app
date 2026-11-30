// Prep tab — interview questions tied to the bullets of the bank that answer them. Advice only;
// every string is escaped (rich() escapes and only turns **x** into <b>).
import { languageNote } from '../language.js';
import { esc, toast } from '../util.js';
import { api } from '../api.js';
import { refreshMeta, state } from '../state.js';
import { rich } from '../diff.js';

// T122 — the CV you send, line by line: the question each bullet invites and the STAR story to have ready. The
// sheet belongs to one CV version — the one that was saved for the application (the CV you send), else the newest;
// another version can be chosen (T131). It is read once per version, without an AI request.
function cvPrepPanel(body, ctx, connected) {
  const versions = ctx.detail.versions || [], saved = versions.filter(x => x.saved_folder);
  const sent = saved[saved.length - 1], v = versions.find(x => x.id === ctx.cvPrepPick) || sent || versions[versions.length - 1];
  const pick = versions.length > 1 ? `<div class="acts" id="cvprep-versions" style="align-items:center;margin:6px 0"><span class="note">For which CV?</span>
      ${versions.map(x => `<button class="btn sm ${x.id === v.id ? 'pri' : ''}" data-cvprep-version="${x.id}" ${ctx.cvPrepping ? 'disabled' : ''} title="${x.saved_folder ? 'Saved to your applications — the CV you send' : 'Not saved'}">v${x.n}${x.saved_folder ? ' · saved' : ''}</button>`).join('')}
      <span class="note">${sent ? (v.id === sent.id ? 'the CV you saved for this application' : `not the one you saved (v${sent.n})`) : 'none is saved yet — the newest is taken'}</span></div>` : '';
  if (!v) return `<div class="panel" id="cvprep"><div class="tag">Your CV, line by line</div>
      <p class="note">Make a CV for this job first — then you can prepare the story behind each of its bullets.</p></div>`;
  if (ctx.cvPrepFor !== v.id) {
    Object.assign(ctx, { cvPrepFor: v.id, cvPrep: undefined });
    const leadId = ctx.leadId;
    api('GET', `/cv-versions/${v.id}/interview-prep`).then(r => r.prep, () => null).then(prep => {
      if (ctx.leadId !== leadId || ctx.cvPrepFor !== v.id) return;
      ctx.cvPrep = prep;
      if (ctx.tab === 'prep' && body.isConnected) renderPrepTab(body, ctx);
    });
  }
  const p = ctx.cvPrep;
  const button = `<button class="btn ${p ? '' : 'pri'}" id="cvprep-run" ${!connected || ctx.cvPrepping ? 'disabled' : ''}>${ctx.cvPrepping ? 'Preparing…' : p ? `Prepare CV v${v.n} again — 1 AI request` : `Prepare my CV v${v.n}, line by line — 1 AI request`}</button>`;
  const error = ctx.cvPrepError ? `<div class="errbox">${esc(ctx.cvPrepError)}</div>` : '';
  if (!p) return `<div class="panel" id="cvprep"><div class="tag">Your CV v${v.n}, line by line</div>${pick}
      <p class="note">An interviewer reads your CV and asks about its lines. For every bullet of CV v${v.n}: the question it invites and the story (situation, task, action, result) you must be able to tell. Bullets you stated in a comment are marked — nothing but your own memory backs them.</p>
      ${error}<div class="acts" style="margin-top:10px">${p === undefined ? '<span class="note">Loading…</span>' : button}</div></div>`;
  const explain = p.stories.filter(s => s.from_comment).length;
  const star = (label, text) => `<li><b>${label}</b> ${esc(text)}</li>`;
  const story = (s, i) => `<li class="prepq ${s.from_comment ? 'explain' : ''}">
      <div class="q"><span class="n">${i + 1}</span><div><div class="cvline">${rich(s.text)} <span class="note">— ${esc(s.entry)}</span></div>
        ${s.from_comment ? '<span class="chip warn" title="You stated this in a comment. It is not in your bullet bank, so the app could check it against nothing but your own words.">⚠ be ready to explain — from your comment</span>' : ''}</div></div>
      <p><b>${esc(s.question)}</b></p>
      ${s.follow_up ? `<p class="note">Then: ${esc(s.follow_up)}</p>` : ''}
      <ul class="plain star">${star('S', s.situation)}${star('T', s.task)}${star('A', s.action)}${star('R', s.result)}</ul>
      ${s.unverified?.length ? `<p class="note amber">⚠ Not in your bullet bank: ${s.unverified.map(u => `<b>${esc(u)}</b>`).join(', ')} — the AI wrote this; say it only if it is true.</p>` : ''}
    </li>`;
  return `<div class="panel" id="cvprep"><div class="tag">Your CV v${p.version_n}, line by line (${p.stories.length})</div>${pick}
      ${explain ? `<p class="note amber">${explain} bullet${explain === 1 ? ' is' : 's are'} from a comment, not from your bullet bank — be ready to explain ${explain === 1 ? 'it' : 'them'} in detail.</p>` : ''}
      <p class="note">“Have ready” means: the CV line does not say it — recall it yourself; the app does not invent it.</p>
      <ol class="prep">${p.stories.map(story).join('')}</ol>
      ${error}<div class="acts" style="align-items:center;margin-top:10px">${button}<span class="note">${esc(p.model || '')} · ${esc((p.created_at || '').slice(0, 10))} · ${p.language === 'de' ? 'German' : 'English'}</span></div></div>`;
}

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
      ${hint}${error}${languageNote(ctx, 'prepLanguageView')}<div class="acts" style="margin-top:10px">${button}</div></div>${cvPrepPanel(body, ctx, connected)}`;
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
    ${cvPrepPanel(body, ctx, connected)}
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
  const chosen = e.target.closest?.('[data-cvprep-version]');
  if (chosen) {                                  // another CV version: its stored sheet is read, nothing is sent to the AI
    Object.assign(ctx, { cvPrepPick: Number(chosen.dataset.cvprepVersion), cvPrepError: '' });
    rerender();
    return true;
  }
  if (e.target.id === 'cvprep-run') {
    const leadId = ctx.leadId, versionId = ctx.cvPrepFor;
    Object.assign(ctx, { cvPrepping: true, cvPrepError: '' });
    rerender();
    let r = null, error = '';
    try { r = await api('POST', `/cv-versions/${versionId}/interview-prep`, {}); } catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return true;
    Object.assign(ctx, { cvPrepping: false, cvPrepError: error });
    if (r && ctx.cvPrepFor === versionId) { ctx.cvPrep = r.prep; toast('Your CV, line by line, is ready'); }
    refreshMeta().catch(() => {});
    rerender();
    return true;
  }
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

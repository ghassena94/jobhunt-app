// T183 (IDEAS #158): the company's own posting for a job whose only link is LinkedIn. LinkedIn is never read, so the
// app looks where the company lists the job itself — its public job board. Every request is behind a click, no AI is
// involved, and nothing is stored about the job until the user says "This is the job".
import { $, esc, safeUrl, toast } from '../util.js';
import { act, api } from '../api.js';

const BOARDS = 'Personio, join.com, Ashby, Greenhouse, SmartRecruiters, Lever, Recruitee';
const ORIGIN = { leads: 'from your other leads of this company', confirmed: 'you confirmed a job there', user: 'you pasted it' };

// One candidate: what the board calls the job, where, and the two things one can do with it.
export function candidateRows(cp, leadId) {
  return (cp.candidates || []).map(c => `<li class="cp-cand"><span class="cp-what"><b>${esc(c.title)}</b>
      <span class="note">${[c.location, c.employment.replaceAll('_', ' '), c.board].filter(Boolean).map(esc).join(' · ')}${c.student ? '' : ' · <span class="amber">not listed as a student job</span>'}</span></span>
    <span class="tacts"><a class="btn" href="${esc(safeUrl(c.url))}" target="_blank" rel="noopener noreferrer">Open ↗</a>
      <button class="btn pri" data-cp-choose data-lead="${esc(leadId)}" data-url="${esc(c.url)}" title="Stores this link with the job and fetches the posting from it. No AI request.">This is the job</button></span></li>`).join('');
}

export function companyPostingPanel(d, ctx) {
  const cp = d.company_posting;
  if (cp?.link) {       // a page was picked: say which, and offer the way back (a wrong pick)
    return `<div class="panel" id="company-link" style="margin-bottom:12px"><div class="tag">The company’s own posting</div>
      <p class="note" style="margin:0">You picked <a href="${esc(safeUrl(cp.link))}" target="_blank" rel="noopener noreferrer">${esc(cp.link)}</a> as this job’s page at the company.
        <button class="btn sm" id="cp-unlink" title="Takes the link away from this job. The posting text below stays until you replace or empty it.">Not the right job — remove the link</button></p></div>`;
  }
  if (!cp || !cp.eligible || d.posting) return '';
  const s = cp.source, link = s ? safeUrl(s.url) : '';
  return `<div class="panel" id="company-posting" data-state="${esc(cp.state)}" style="margin-bottom:12px">
    <div class="tag">The company’s own posting</div>
    <p class="note">${d.lead.url ? 'This job’s only link is LinkedIn, which the app never reads.' : 'This job has no link the app can read.'} The same job is usually on the company’s own job board. The app can look there (${BOARDS}): a few requests to public pages, <b>no AI request</b>, and nothing is stored until you say which job it is.</p>
    ${s ? `<p class="note" id="cp-source-line">Careers page of ${esc(cp.company)}: <a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(s.host)}</a> <span class="chip">${esc(s.name)}</span> — ${esc(ORIGIN[s.origin] || s.origin)}.</p>` : ''}
    ${cp.message ? `<div class="okbox ${cp.state === 'found' ? '' : 'warn'}" id="cp-message">${esc(cp.message)}</div>` : ''}
    ${cp.candidates.length ? `<ul class="cp-list" id="cp-candidates">${candidateRows(cp, d.lead.id)}</ul>` : ''}
    ${ctx.cpError ? `<div class="errbox soft">${esc(ctx.cpError)}</div>` : ''}
    <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
      <button class="btn ${cp.candidates.length ? '' : 'pri'}" id="cp-search" ${ctx.cpBusy ? 'disabled' : ''} title="Asks the company's job board — or the public boards under the company's name. At most one request per site (and its robots.txt), remembered for a day. LinkedIn is never requested.">${ctx.cpBusy ? 'Searching…' : cp.state === 'unknown' ? 'Search the company’s job board' : 'Search again'}</button>
      ${cp.requests ? `<span class="note">${cp.requests} request${cp.requests === 1 ? '' : 's'} just now</span>` : ''}
    </div>
    <div class="cp-paste"><input class="inp" id="cp-url" type="url" inputmode="url" maxlength="1000" placeholder="https://… the company’s careers page — or this job’s page there" value="${esc(ctx.cpUrl || '')}">
      <button class="btn" id="cp-remember" title="Remembered for every job of ${esc(cp.company)}: the next search looks there">Remember as careers page</button>
      <button class="btn" id="cp-is-job" title="Stores this link with the job and fetches the posting from it">This is the job’s page</button></div>
  </div>`;
}

// "This is the job": the link becomes the job's first link and the posting is fetched from it. Resolves with the answer.
export async function chooseCompanyPosting(leadId, url) {
  const r = await act(api('POST', `/leads/${leadId}/company-posting/choose`, { url }));
  if (!r) return null;
  toast(r.posting ? `Posting stored — ${r.posting.text.length} characters${r.auto_analysis ? ' · analysing the fit…' : ''}` : 'Link stored — its page could not be read: paste the posting');
  document.dispatchEvent(new Event('jobhunt:leads'));
  return r;
}

// Clicks of the panel. `hooks`: { render, reload } of the drawer. Returns true when the click was the panel's.
export async function companyPostingClick(e, ctx, hooks) {
  const leadId = ctx.leadId;
  if (e.target.id === 'cp-unlink') {
    const r = await act(api('DELETE', `/leads/${leadId}/company-posting/link`));
    if (!r || ctx.leadId !== leadId) return true;
    toast('Link removed — the posting text is still there: replace or empty it if it was the wrong job');
    await hooks.reload().catch(() => { ctx.detail.company_posting = r.company_posting; });
    document.dispatchEvent(new Event('jobhunt:leads'));
    hooks.render();
    return true;
  }
  if (e.target.id === 'cp-search') {
    Object.assign(ctx, { cpBusy: true, cpError: '' });
    hooks.render();
    let r = null;
    try { r = await api('POST', `/leads/${leadId}/company-posting/search`, {}); } catch (err) { ctx.cpError = err.message; }
    if (ctx.leadId !== leadId) return true;
    ctx.cpBusy = false;
    if (r) ctx.detail.company_posting = r;
    hooks.render();
    return true;
  }
  if (e.target.id === 'cp-remember' || e.target.id === 'cp-is-job') {
    const url = ($('#cp-url')?.value || '').trim();
    ctx.cpUrl = url;
    if (!/^https?:\/\//i.test(url)) { toast('Paste a link that starts with https://'); $('#cp-url')?.focus(); return true; }
    if (e.target.id === 'cp-remember') {
      const r = await act(api('PUT', `/leads/${leadId}/company-posting/source`, { url }));
      if (!r) return true;
      Object.assign(ctx, { cpUrl: '' });
      ctx.detail.company_posting = r;
      toast(`Remembered for ${r.company} — “Search” looks there now`);
      hooks.render();
      return true;
    }
    e.target.dataset.cpChoose = '';
    e.target.dataset.url = url;
    e.target.dataset.lead = leadId;
  }
  if (e.target.matches?.('[data-cp-choose]') && String(e.target.dataset.lead) === String(leadId)) {
    e.target.disabled = true;
    const r = await chooseCompanyPosting(leadId, e.target.dataset.url);
    if (ctx.leadId !== leadId) return true;
    if (!r) { e.target.disabled = false; return true; }
    Object.assign(ctx, { cpUrl: '', postingDraft: null, fetchError: r.problem || '' });
    await hooks.reload().catch(() => { ctx.detail.posting = r.posting; ctx.detail.company_posting = r.company_posting; });
    hooks.render();
    return true;
  }
  return false;
}

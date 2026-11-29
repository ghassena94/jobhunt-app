// Lead drawer (deep link #/lead/<id>/<tab>): CV studio, Posting, Fit, Cover letter, Prep, Activity.
import { $, esc, safeUrl, toast } from './util.js';
import { act, api } from './api.js';
import { CATEGORY, leadById, refreshApplications, refreshLead, state } from './state.js';
import { renderCvTab, stopPolling } from './views/cvtab.js';
import { fitClick, renderFitTab } from './views/fittab.js';
import { letterClick, letterInput, renderLetterTab } from './views/lettertab.js';
import { prepClick, renderPrepTab } from './views/preptab.js';

const TABS = [['cv', 'CV'], ['posting', 'Posting'], ['fit', 'Fit'], ['letter', 'Cover letter'], ['prep', 'Prep'], ['activity', 'Activity']];
export const ctx = { leadId: null, tab: 'cv', detail: null };     // the open drawer

function header(lead, active, backHash) {
  const url = safeUrl(lead.url);
  return `<div class="dh">
      <div><h3>${esc(lead.title)}</h3>
        <div class="meta" style="margin-top:6px"><span>${esc(lead.company)}</span><span>· ${esc(lead.location)}</span><span>· ${esc(CATEGORY[lead.category] || lead.category)}</span>${url ? `<span>· <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open posting ↗</a></span>` : ''}</div></div>
      <a class="btn x" href="${esc(backHash)}" aria-label="Close" style="margin-left:auto">✕</a>
    </div>
    <div class="tabs">${TABS.map(([t, label]) => `<a class="tab ${t === active ? 'on' : ''}" href="#/lead/${lead.id}/${t}">${label}</a>`).join('')}</div>
    <div class="dbody" id="dbody"><div class="empty">Loading…</div></div>`;
}

export async function reloadDetail() {
  ctx.detail = await api('GET', `/leads/${ctx.leadId}`);
  await Promise.all([refreshLead(ctx.leadId), refreshApplications()]);
  return ctx.detail;
}

export function wsBanner(p) {
  const c = p?.ws_check;
  if (!c) return '';
  if (!c.ok) return `<div class="okbox warn" id="ws-banner"><b>Check before you spend time on it</b><ul class="plain">${c.reasons.map(r => `<li>${esc(r)}</li>`).join('')}</ul></div>`;
  return c.hours ? `<div class="okbox" id="ws-banner">✓ Fits a working student: ${esc(c.hours)}</div>` : '';
}

function renderPosting(body) {
  const p = ctx.detail.posting;
  const typed = ctx.postingDraft ?? (p ? p.text : '');
  body.innerHTML = `<div class="panel">
    <div class="tag">Job posting text</div>
    ${wsBanner(p)}
    <p class="note">The text of the job ad. It is used to tailor the CV and is treated as untrusted data. Fetching works on many company sites; LinkedIn and most job boards block it — then open the job page and paste the text.</p>
    ${ctx.fetchError ? `<div class="errbox soft">${esc(ctx.fetchError)}</div>` : ''}
    <textarea id="posting-text" class="ta tall" placeholder="Paste the job posting here…">${esc(typed)}</textarea>
    <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
      <button class="btn pri" id="posting-save">Save posting</button>
      <button class="btn" id="posting-fetch" ${ctx.fetching ? 'disabled' : ''}>${ctx.fetching ? 'Fetching…' : 'Fetch from job link'}</button>
      <span class="note">${p ? `${esc(p.source)}${p.url ? ` from ${esc(hostOf(p.url))}` : ''} · ${esc((p.fetched_at || '').slice(0, 10))} · ${p.text.length} characters` : 'No posting saved yet.'}</span>
    </div></div>`;
}

const hostOf = u => { try { return new URL(u).hostname; } catch { return ''; } };
const localDay = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? String(iso).slice(0, 10) : d.toLocaleDateString('sv'); };
const STATUSES = ['to-apply', 'applied', 'interview', 'offer', 'rejected', 'ghosted'];
const EVENT = { letter_saved: 'Cover letter saved', cv_saved: 'CV saved', status: 'Status', pushed: 'Pushed to GitHub', note: 'Note', next_step: 'Next step', follow_up: 'Follow-up date' };

function renderActivity(body) {
  const d = ctx.detail, a = d.application;
  const board = state.applications.find(x => x.lead_id === ctx.leadId);
  const applied = a && a.status !== 'to-apply';
  body.innerHTML = `<div class="panel">
    <div class="tag">Application</div>
    ${a ? '' : '<p class="note">Not tracked yet. Mark it applied, or pick a status and save — it is added to <code>tracker.md</code>.</p>'}
    ${board?.possibly_ghosted ? `<div class="okbox warn">No news for ${board.days_quiet} days. Follow up once more, or set the status to <b>ghosted</b>.</div>` : ''}
    ${board?.follow_up_due ? '<div class="okbox warn">⏰ The follow-up date has come. After you followed up, move the date forward.</div>' : ''}
    <div class="ctlrow">${applied ? `<span class="chip app">${esc(a.status)}</span>` : '<button class="btn pri" id="act-applied">Mark applied today</button>'}
      ${a?.folder ? `<span class="note">Folder: <code>application_cvs/${esc(a.folder)}</code></span>` : ''}</div>
    <div class="form">
      <label>Status<select class="sel" id="act-status">${a ? '' : '<option value="">—</option>'}${STATUSES.map(s => `<option ${a && a.status === s ? 'selected' : ''}>${s}</option>`).join('')}</select></label>
      <label>Applied on<input class="inp" type="date" id="act-applied-on" value="${esc(a?.applied_on || '')}"></label>
      <label>Follow up on<input class="inp" type="date" id="act-follow" value="${esc(a?.follow_up_on || '')}"></label>
      <label class="wide">Next step<input class="inp" id="act-next" maxlength="300" placeholder="e.g. Tech interview on Tuesday" value="${esc(a?.next_step || '')}"></label>
      <label class="wide">Notes<textarea class="ta" id="act-notes" placeholder="Contacts, salary range, impressions…">${esc(a?.notes || '')}</textarea></label>
    </div>
    <div class="acts" style="margin-top:10px"><button class="btn pri" id="act-save">Save</button></div>
  </div>
  <div class="panel" style="margin-top:12px">
    <div class="tag">Timeline</div>
    ${d.events.length ? `<ul class="timeline">${[...d.events].reverse().map(e => `<li><span class="note">${esc(localDay(e.at))}</span> <b>${esc(EVENT[e.kind] || e.kind)}</b>${e.detail ? ` — ${esc(e.detail)}` : ''}</li>`).join('')}</ul>` : '<p class="note">Nothing yet.</p>'}
  </div>`;
}

async function saveApplication(changes, message) {
  const r = await act(api('PUT', `/leads/${ctx.leadId}/application`, changes));
  if (!r) return;
  await reloadDetail();
  toast(message);
  renderTab();
}

function renderTab() {
  const body = $('#dbody');
  if (!body || !ctx.detail) return;
  if (ctx.tab !== 'cv') stopPolling();
  if (ctx.tab === 'posting') renderPosting(body);
  else if (ctx.tab === 'fit') renderFitTab(body, ctx);
  else if (ctx.tab === 'letter') renderLetterTab(body, ctx);
  else if (ctx.tab === 'prep') renderPrepTab(body, ctx);
  else if (ctx.tab === 'activity') renderActivity(body);
  else renderCvTab(body, ctx);
}

export function openDrawer(id, tab, backHash) {
  const lead = leadById(id);
  const drawer = $('#drawer'), back = $('#drawer-back');
  if (!lead) { closeDrawer(); return false; }
  const active = TABS.some(([t]) => t === tab) ? tab : 'cv';
  const sameLead = ctx.leadId === lead.id && ctx.detail && !drawer.hidden;
  ctx.tab = active;
  drawer.hidden = false;
  back.hidden = false;
  back.dataset.back = backHash;
  if (sameLead) {                      // only the tab changed: keep what the user typed
    drawer.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.getAttribute('href').endsWith('/' + active)));
    renderTab();
    return true;
  }
  stopPolling();
  Object.assign(ctx, { leadId: lead.id, detail: null, versionId: null, version: null, run: null, sub: 'changes',
                       comment: '', feedback: '', category: lead.category, published: null,
                       postingDraft: null, fetching: false, fetchError: '', analysing: false, fitError: '',
                       language: 'auto', letterDraft: null, letterComment: '', letterLanguage: 'auto', lettering: false,
                       letterError: '', prepping: false, prepError: '' });
  drawer.innerHTML = header(lead, active, backHash);
  reloadDetail().then(() => { if (ctx.leadId === lead.id) renderTab(); })
    .catch(e => { const b = $('#dbody'); if (b) b.innerHTML = `<div class="empty">${esc(e.message)}</div>`; });
  return true;
}

export function closeDrawer() {
  stopPolling();
  $('#drawer').hidden = true;
  $('#drawer-back').hidden = true;
  ctx.leadId = null;
  ctx.detail = null;
}

$('#drawer').addEventListener('click', async e => {
  if (ctx.tab === 'fit' && ctx.detail && await fitClick(e, ctx, renderTab, reloadDetail)) return;
  if (ctx.tab === 'letter' && ctx.detail && await letterClick(e, ctx, renderTab)) return;
  if (ctx.tab === 'prep' && ctx.detail && await prepClick(e, ctx, renderTab)) return;
  if (e.target.id === 'act-applied') return saveApplication({ status: 'applied' }, 'Marked applied — follow-up in 7 days');
  if (e.target.id === 'act-save') {
    const status = $('#act-status').value;
    if (!status) return toast('Pick a status first');
    return saveApplication({ status, applied_on: $('#act-applied-on').value, follow_up_on: $('#act-follow').value,
                             next_step: $('#act-next').value, notes: $('#act-notes').value }, 'Application saved');
  }
  if (e.target.id === 'posting-fetch') {
    const leadId = ctx.leadId;
    Object.assign(ctx, { fetching: true, fetchError: '' });
    renderTab();
    let r = null, error = '';
    try { r = await api('POST', `/leads/${leadId}/posting/fetch`, {}); } catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return;
    Object.assign(ctx, { fetching: false, fetchError: error });
    if (r) { ctx.detail.posting = r.posting; ctx.postingDraft = null; await refreshLead(leadId); toast('Posting fetched'); document.dispatchEvent(new Event('jobhunt:leads')); }
    return renderTab();
  }
  if (e.target.id !== 'posting-save') return;
  const text = $('#posting-text').value;
  const r = await act(api('PUT', `/leads/${ctx.leadId}/posting`, { text }));
  if (!r) return;
  ctx.detail.posting = r.posting;
  Object.assign(ctx, { postingDraft: null, fetchError: '' });
  await refreshLead(ctx.leadId);
  document.dispatchEvent(new Event('jobhunt:leads'));
  toast(r.posting ? 'Posting saved' : 'Posting removed');
  renderTab();
});

$('#drawer').addEventListener('input', e => {
  if (e.target.id === 'posting-text') ctx.postingDraft = e.target.value;
  if (ctx.tab === 'letter' && ctx.detail) letterInput(e, ctx);
});

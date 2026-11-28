// Lead drawer (deep link #/lead/<id>/<tab>): CV studio, Posting, Activity.
import { $, esc, safeUrl, toast } from './util.js';
import { act, api } from './api.js';
import { CATEGORY, leadById, refreshLead, state } from './state.js';
import { renderCvTab, stopPolling } from './views/cvtab.js';

const TABS = [['cv', 'CV'], ['posting', 'Posting'], ['activity', 'Activity']];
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
  await refreshLead(ctx.leadId);
  return ctx.detail;
}

function renderPosting(body) {
  const p = ctx.detail.posting;
  body.innerHTML = `<div class="panel">
    <div class="tag">Job posting text</div>
    <p class="note">Paste the full text of the job ad. It is used to tailor the CV and is treated as untrusted data.</p>
    <textarea id="posting-text" class="ta tall" placeholder="Paste the job posting here…">${esc(p ? p.text : '')}</textarea>
    <div class="acts" style="margin-top:10px;align-items:center">
      <button class="btn pri" id="posting-save">Save posting</button>
      <span class="note">${p ? `${esc(p.source)} · ${esc((p.fetched_at || '').slice(0, 10))} · ${p.text.length} characters` : 'No posting saved yet.'}</span>
    </div></div>`;
}

function renderActivity(body) {
  const d = ctx.detail, a = d.application;
  body.innerHTML = `<div class="panel">
    <div class="tag">Application</div>
    <p>${a ? `Status: <span class="chip app">${esc(a.status)}</span>` : 'No application yet — make a CV and save it to applications.'}</p>
    <div class="tag" style="margin-top:14px">Timeline</div>
    ${d.events.length ? `<ul class="timeline">${d.events.map(e => `<li><span class="note">${esc(e.at.slice(0, 10))}</span> ${esc(e.kind)}${e.detail ? ` — ${esc(e.detail)}` : ''}</li>`).join('')}</ul>` : '<p class="note">Nothing yet.</p>'}
  </div>`;
}

function renderTab() {
  const body = $('#dbody');
  if (!body || !ctx.detail) return;
  if (ctx.tab !== 'cv') stopPolling();
  if (ctx.tab === 'posting') renderPosting(body);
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
                       comment: '', feedback: '', category: lead.category });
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
  if (e.target.id !== 'posting-save') return;
  const text = $('#posting-text').value;
  const r = await act(api('PUT', `/leads/${ctx.leadId}/posting`, { text }));
  if (!r) return;
  ctx.detail.posting = r.posting;
  toast(r.posting ? 'Posting saved' : 'Posting removed');
  renderTab();
});

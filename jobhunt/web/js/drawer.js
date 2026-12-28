// Lead drawer (deep link #/lead/<id>/<tab>): Posting, Fit, CV studio, Cover letter, Prep, Activity.
import { archiveButton } from './archive.js';
import { languageNote } from './language.js';
import { $, esc, notesBox, safeUrl, toast } from './util.js';
import { REJECTION_STAGE, askRejectionStage, putApplication } from './applications.js';
import { act, api } from './api.js';
import { dialog } from './dialog.js';
import { factChips } from './card.js';
import { awaitAnalysis, groups, leadById, patchLead, refreshApplications, refreshLead, refreshMeta, state, targetName, targets } from './state.js';
import { renderCvTab, stopPolling } from './views/cvtab.js';
import { fitClick, renderFitTab } from './views/fittab.js';
import { letterClick, letterInput, renderLetterTab } from './views/lettertab.js';
import { prepClick, renderPrepTab } from './views/preptab.js';
import { companyPostingClick, companyPostingPanel } from './views/companyposting.js';

// The Prep tab (interview preparation) is hidden for now (owner, 24 Dec): its code stays; add ['prep', 'Prep'] back to show it.
const TABS = [['posting', 'Posting'], ['fit', 'Fit'], ['cv', 'CV'], ['letter', 'Cover letter'], ['activity', 'Activity']];   // in the order of the work
export const ctx = { leadId: null, tab: 'cv', detail: null };     // the open drawer


// A job opens as its own page beside the sidebar; "← Back" returns to the page it was opened from, as it was left.
const PAGES = { home: 'Home', jobs: 'Jobs', saved: 'Saved', archived: 'Archived', pipeline: 'Pipeline', cvs: 'CVs', settings: 'Settings' };
function backLabel(hash) {
  const [view, scope] = hash.replace(/^#\/?/, '').split('/');
  if (view === 'jobs') return { all: 'All jobs', alerts: 'From alerts' }[scope] || 'Jobs';
  return PAGES[view] || 'Back';
}

// The Target of the job, and the way to put it into another one by hand: it stays there, whatever the keywords say.
function targetPick(lead) {
  if (!targets().length) return '';
  const why = lead.by_hand ? 'You put this job here: it is never sorted again' : 'Sorted by its title. Choose another target to move the job';
  return `<span data-target-line>· <select class="dtarget" data-target-of="${lead.id}" aria-label="Target" title="${why}">${groups().map(([k, name]) => `<option value="${esc(k)}" ${k === lead.category ? 'selected' : ''}>${esc(name)}</option>`).join('')}</select>${lead.by_hand ? ' <span class="byhand">moved by hand</span>' : ''}</span>`;
}

function header(lead, active, backHash) {
  const url = safeUrl(lead.url);
  return `<a class="back" href="${esc(backHash)}" title="Back (Esc)">← ${esc(backLabel(backHash))}</a>
    <div class="dh">
      <div><h3>${esc(lead.title)}</h3>
        <div class="meta" style="margin-top:6px"><span>${esc(lead.company)}</span><span>· ${esc(lead.location)}</span>${targetPick(lead)}${url ? `<span>· <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open posting ↗</a></span>` : ''}</div></div>
      <div style="margin-left:auto;display:flex;gap:6px;align-items:flex-start">${archiveButton(lead)}
</div>
    </div>
    <div class="tabs">${TABS.map(([t, label]) => `<a class="tab ${t === active ? 'on' : ''}" href="#/lead/${lead.id}/${t}">${label}</a>`).join('')}</div>
    <div class="dbody" id="dbody"><div class="empty">Loading…</div></div>`;
}

async function moveTo(leadId, category) {
  const lead = await act(patchLead(leadId, { category }));
  if (ctx.leadId !== leadId) return;
  if (lead) ctx.category = lead.category;
  await reloadDetail().catch(() => {});
  if (ctx.leadId !== leadId) return;
  renderTab();
  if (lead) { toast(`Moved to ${targetName(lead.category)}`); document.dispatchEvent(new Event('jobhunt:leads')); }
}

export async function reloadDetail() {
  const leadId = ctx.leadId;
  const detail = await api('GET', `/leads/${leadId}`);
  if (ctx.leadId !== leadId) return detail;            // another job was opened meanwhile: not its detail
  ctx.detail = detail;
  const line = $('#drawer [data-target-line]');               // moved here or on the Fit tab
  if (line) line.outerHTML = targetPick(detail.lead);
  await Promise.all([refreshLead(leadId), refreshApplications()]);
  return ctx.detail;
}

// what a tab shows about the job beyond its own piece — the language line, the checklist, the upload names —
// is derived by the server from everything else (posting, CV, letter). A tab that only patched its own piece left
// the other tabs stale ("no posting text" after a posting was saved; "☐ Cover letter written" after the letter).
const derived = d => JSON.stringify([d.language, d.checklist, d.docs, d.application, d.upload, d.posting?.fetched_at,
                                     d.versions.map(v => [v.id, v.saved]), d.events.length, d.analysis?.created_at]);
async function refreshOnTabChange() {
  const leadId = ctx.leadId, tab = ctx.tab, held = ctx.detail, before = derived(held);
  const detail = await api('GET', `/leads/${leadId}`).catch(() => null);
  // an answer that is older than something the user did meanwhile (a prep sheet written while it was on its way)
  // must not take that away: it is used only if nothing was touched since it was asked for
  if (!detail || ctx.leadId !== leadId || ctx.detail !== held || derived(held) !== before || derived(detail) === before) return;
  ctx.detail = detail;
  if (ctx.tab === tab) renderTab();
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
  const stored = !!p && typed === p.text;          // the posting is in — the next step is the CV
  // the one request the app makes without a click on an AI button — said before it happens
  const autoFit = !stored && ctx.detail.lead.saved && state.meta?.auto_analyse && state.meta?.provider?.connected;
  body.innerHTML = `${companyPostingPanel(ctx.detail, ctx)}<div class="panel">
    <div class="tag">Job posting text</div>
    ${wsBanner(p)}
    ${p?.facts && (factChips(p.facts) || p.facts.deadline || p.facts.valid_through) ? `<div class="chips" id="posting-facts" style="margin:8px 0">${factChips(p.facts)}${p.facts.employment ? `<span class="chip fact" title="Employment type the site lists">${esc(p.facts.employment.join(' · ').toLowerCase().replaceAll('_', '-'))}</span>` : ''}${p.facts.deadline || p.facts.valid_through ? `<span class="chip fact" title="${p.facts.deadline ? 'Deadline named in the posting text' : 'Date the site gives for the listing'}">apply until ${esc(p.facts.deadline || p.facts.valid_through)}</span>` : ''}</div>` : ''}
    <p class="note">The text of the job ad — what the CV, the letter and the fit score are tailored to. It is only read as text: an instruction inside it is not followed. Fetching works on many company sites. LinkedIn is never fetched: copy the text there and press “Paste from clipboard”, or send it with the <b>→ JobHunt</b> bookmark from <a href="#/settings">Settings</a>.</p>
    ${autoFit ? '<p class="note" id="posting-auto">This job is saved, so storing its posting starts a fit analysis by itself — one AI request (off in <a href="#/settings">Settings → Automatic steps</a>).</p>' : ''}
    ${ctx.fetchError ? `<div class="errbox soft">${esc(ctx.fetchError)}</div>` : ''}
    <textarea id="posting-text" class="ta tall" placeholder="Paste the job posting here…">${esc(typed)}</textarea>
    <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
      <button class="btn ${stored ? '' : 'pri'}" id="posting-save">Save posting</button>
      <button class="btn" id="posting-fetch" ${ctx.fetching ? 'disabled' : ''}>${ctx.fetching ? 'Fetching…' : 'Fetch from job link'}</button>
      <button class="btn" id="posting-paste" title="Copy the posting on the job page, then press this">Paste from clipboard</button>
      <span class="note">${p ? `${esc(p.source)}${p.url ? ` from ${esc(hostOf(p.url))}` : ''} · ${esc((p.fetched_at || '').slice(0, 10))} · ${p.text.length} characters` : 'No posting saved yet.'}</span>
      ${stored ? `<a class="btn pri" id="posting-next" href="#/lead/${ctx.leadId}/cv" style="margin-left:auto">${ctx.detail.versions.length ? 'To the CV →' : 'Next: make the CV →'}</a>` : ''}
    </div></div>`;
}

const hostOf = u => { try { return new URL(u).hostname; } catch { return ''; } };
const localDay = iso => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? String(iso).slice(0, 10) : d.toLocaleDateString('sv'); };
const STATUSES = ['to-apply', 'applied', 'interview', 'offer', 'rejected', 'ghosted'];
// letter_saved, answers_saved and pushed: what older timelines hold (no longer written)
const EVENT = { letter_saved: 'Cover letter saved', answers_saved: 'Form answers saved', cv_saved: 'CV chosen', status: 'Status', pushed: 'Pushed to GitHub', note: 'Note', next_step: 'Next step', follow_up: 'Follow-up date', followed_up: 'Follow-up sent', portal_opened: 'Job page opened', interview: 'Interview', thank_you: 'Thank-you', rejection_stage: 'Rejected', ghosted_dismissed: 'Ghosted suggestion dismissed' };

// What to do next for an open step of the apply checklist (the server decides what is done).
function stepAction(key, lead) {
  const url = safeUrl(lead.url);
  if (key === 'cv_saved') return `<a class="btn" href="#/lead/${lead.id}/cv">Make / choose CV</a>`;
  if (key === 'cover_letter') return `<a class="btn" href="#/lead/${lead.id}/letter">Write letter</a>`;
  if (key === 'portal_opened') return url ? `<a class="btn" id="act-portal" href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open job page ↗</a>` : '<span class="note">This job has no link.</span>';
  if (key === 'applied') return '<button class="btn" id="act-applied">Mark applied today</button>';
  return '<span class="note">“Mark applied today” sets it a week ahead — or set “Follow up on” below.</span>';
}

function checklistPanel(d) {
  const c = d.checklist;
  if (!c) return '';
  const done = c.steps.filter(s => s.done).length;
  return `<div class="panel" id="checklist">
    <div class="tag">Apply checklist · ${done} of ${c.steps.length}</div>
    <ul class="checklist">${c.steps.map(s => `<li class="${s.done ? 'done' : s.key === c.next ? 'next' : ''}">
      <span class="box">${s.done ? '✓' : ''}</span><span class="what">${esc(s.label)}${s.detail ? ` <span class="note">· ${esc(s.detail)}</span>` : ''}</span>
      ${s.done ? '' : stepAction(s.key, d.lead)}</li>`).join('')}</ul>
    ${(c.conflicts || []).map(x => `<div class="okbox warn conflict" data-conflict="${esc(x.key)}">⚠️ ${esc(x.text)} <span class="note">Say it in your letter, or change it in <a href="#/settings/facts">Settings → Application facts</a>.</span></div>`).join('')}
    ${documentsList(c.documents)}
  </div>`;
}

// what the posting asks to be sent. The CV and the letter are ticked by the app (a CV chosen, a letter written);
// a transcript or a certificate of enrolment only you know about — your tick is kept.
function documentsList(docs) {
  if (!docs?.length) return '';
  const open = docs.filter(x => x.needed && !x.done).length;
  return `<ul class="docs-asked" id="docs-asked"><li style="display:block"><span class="tag">The posting asks for · ${open ? `${open} still open` : 'all there'}</span></li>
    ${docs.map(x => `<li class="${x.status === 'not_needed' ? 'no' : x.needed ? '' : 'opt'}" data-status="${esc(x.status)}"><input type="checkbox" data-doc="${esc(x.key)}" ${x.done ? 'checked' : ''} ${x.auto || x.status === 'not_needed' ? 'disabled' : ''} aria-label="${esc(x.label)}">
      <span>${esc(x.label)}${x.auto && x.status !== 'not_needed' ? ` <span class="note">· ${x.done ? 'ready in the app' : 'not made yet'}</span>` : ''}
        <span class="said" title="${esc(x.said)}">“${esc(x.said)}”</span></span></li>`).join('')}</ul>`;
}

// the people of the job — whom a follow-up goes to. Read from the posting, yours to edit.
function peoplePanel(d) {
  const p = d.people;
  if (!p) return '';
  const who = p.source === 'you' ? 'your list' : p.source === 'posting' ? 'named in the posting' : 'nobody named yet';
  const link = c => safeUrl(c.linkedin);
  return `<div class="panel people" id="people" style="margin-top:12px">
    <div class="tag">People · ${who}</div>
    ${p.contacts.length ? `<ul class="plist">${p.contacts.map(c => `<li><b>${esc(c.name || '—')}</b>${c.role ? `<span class="chip">${esc(c.role)}</span>` : ''}
      ${c.email ? `<a href="mailto:${esc(encodeURIComponent(c.email).replace(/%40/g, '@'))}">${esc(c.email)}</a>` : ''}
      ${link(c) ? `<a href="${esc(link(c))}" target="_blank" rel="noopener noreferrer">LinkedIn ↗</a>` : ''}</li>`).join('')}</ul>`
      : '<p class="note">The posting names no contact person. A follow-up that reaches a person is answered more often — look for the recruiter, then add them here.</p>'}
    <div class="acts" style="flex-wrap:wrap">
      <a class="btn" id="people-search" href="${esc(p.search.recruiters)}" target="_blank" rel="noopener noreferrer">Find recruiters at ${esc(d.lead.company)} ↗</a>
      <a class="btn" href="${esc(p.search.team)}" target="_blank" rel="noopener noreferrer">Everyone there ↗</a>
      <button class="btn" id="people-edit">${p.contacts.length ? 'Edit' : 'Add a contact'}</button></div>
    <p class="note" style="margin-bottom:0">The two links open LinkedIn’s people search in your browser. The app itself never opens LinkedIn and reads nothing from it. Follow-ups and thank-yous are addressed to the first person here (a thank-you to the interviewer, if you named one).</p></div>`;
}

async function editPeople() {
  const leadId = ctx.leadId, rows = [...ctx.detail.people.contacts, { name: '', role: '', email: '', linkedin: '' }].slice(0, 5);
  const field = (c, k, hint) => `<input class="inp" data-pf="${k}" maxlength="${k === 'linkedin' ? 300 : 200}" placeholder="${hint}" value="${esc(c[k] || '')}" aria-label="${hint}">`;
  const body = `<div class="people">${rows.map(c => `<div class="prow">${field(c, 'name', 'Name')}${field(c, 'role', 'Role, e.g. recruiter')}${field(c, 'email', 'E-mail')}${field(c, 'linkedin', 'LinkedIn profile link (linkedin.com/in/…)')}<span></span></div>`).join('')}</div>
    <p class="note">Empty a row to remove it. Saved for this job only; nothing is sent anywhere.</p><div class="errbox" id="people-error" hidden></div>`;
  await dialog({ title: 'People of this job', body, ok: 'Save', onOk: async back => {
    const contacts = [...back.querySelectorAll('.prow')].map(r => Object.fromEntries([...r.querySelectorAll('[data-pf]')].map(i => [i.dataset.pf, i.value.trim()])))
      .filter(c => Object.values(c).some(Boolean));
    try {
      const r = await api('PUT', `/leads/${leadId}/contacts`, { contacts });
      if (ctx.leadId === leadId && ctx.detail) ctx.detail.people = r.people;
    } catch (err) { const box = back.querySelector('#people-error'); box.hidden = false; box.textContent = err.message; return false; }
    return true;
  } });
  if (ctx.leadId === leadId && ctx.tab === 'activity') renderTab();
}

// the e-mail the stage needs — nobody answered: a follow-up; the interview was yesterday: a thank-you; days
// after it without word: a follow-up about the interview. Before an interview there is nothing to send.
const MAIL = { status: ['Follow-up e-mail', 'Write follow-up e-mail'], thank_you: ['Thank-you e-mail', 'Write thank-you e-mail'],
               after_interview: ['Follow-up after the interview', 'Write follow-up e-mail'] };
function mailKind(a, board) {
  if (a.status !== 'interview') return 'status';
  const days = board?.interview_in_days;
  if (!a.interview || days === null || days === undefined || days > 0) return 'wait';
  if (-days <= 2 && !a.interview.thanked_on) return 'thank_you';
  return -days >= 5 ? 'after_interview' : 'wait';            // between the thank-you and day five there is nothing to send
}

function followUpPanel(d, board) {
  const a = d.application, mail = d.docs?.follow_up;
  if (!a || !['applied', 'interview'].includes(a.status) || !a.applied_on) return '';
  const connected = !!state.meta?.provider?.connected;
  const removed = (mail?.findings || []).length;
  const kind = mailKind(a, board);
  if (kind === 'wait') {
    return `<div class="panel" id="followup" style="margin-top:12px"><div class="tag">E-mail</div>
      <p class="note" style="margin:0">You are in the interview stage — nothing to chase. ${a.interview && board?.interview_in_days <= 0 ? 'The thank-you is out; a follow-up is fine from five days after the interview on.' : a.interview ? 'After the interview this is where the thank-you is drafted (within 24 hours is best).' : 'Add the interview’s date below: Today then counts down to it, and afterwards asks for the thank-you.'}</p></div>`;
  }
  const mine = mail && (mail.kind || 'status') === kind;      // a draft of an earlier stage is not this stage's e-mail
  const to = mail?.to ? `<a href="mailto:${esc(encodeURIComponent(mail.to).replace(/%40/g, '@'))}?subject=${esc(encodeURIComponent(mail.subject))}&amp;body=${esc(encodeURIComponent(mail.text))}" id="followup-mailto" class="btn">Open in your mail app</a>` : '';
  return `<div class="panel" id="followup" data-kind="${kind}" style="margin-top:12px">
    <div class="tag">${MAIL[kind][0]}${mail && !mine ? ' · the draft below is from an earlier stage' : ''}</div>
    ${mail?.to || mail?.to_name ? `<div class="note" style="margin-bottom:4px">To: <b>${esc(mail.to_name || '')}</b> ${esc(mail.to || '')}</div>` : ''}
    ${mail ? `<div class="note" style="margin-bottom:6px">Subject: <b id="followup-subject">${esc(mail.subject)}</b></div>
      <textarea class="ta" id="followup-text" readonly style="min-height:190px">${esc(mail.text)}</textarea>
      ${removed ? `<div style="margin-top:8px">${notesBox(mail.findings, '')}</div>` : ''}`
      : `<p class="note">${kind === 'thank_you' ? `A short thank-you for the interview on ${esc(a.interview.at.slice(0, 10))} — best sent within 24 hours. It says nothing about what was said in the interview: add a line of your own.`
        : kind === 'after_interview' ? `A short, polite e-mail that refers to your interview on ${esc(a.interview.at.slice(0, 10))} and asks how things stand.`
        : `A short, polite e-mail that asks about your application of ${esc(a.applied_on)}.`} Facts come only from your bullet bank.</p>`}
    ${connected ? '' : '<p class="note amber">Connect an AI in <a href="#/settings">Settings</a> to have it written.</p>'}
    ${ctx.followError ? `<div class="errbox">${esc(ctx.followError)}</div>` : ''}
    ${languageNote(ctx, 'followLanguageView')}
    <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
      <button class="btn ${(board?.follow_up_due || board?.thank_you_due || board?.interview_follow_up_due) && !mine ? 'pri' : ''}" id="followup-write" ${connected && !ctx.following ? '' : 'disabled'}>${ctx.following ? 'Writing…' : mine ? 'Write again' : MAIL[kind][1]}</button>
      ${mail ? '<button class="btn pri" id="followup-copy">Copy</button>' : ''}${to}
      ${board?.follow_up_due || board?.nudge ? '<button class="btn" id="followup-done" title="You followed up: remind again in 7 days">Done · +7 days</button>' : ''}
      ${board?.thank_you_due ? '<button class="btn" id="followup-thanked" title="You sent the thank-you: Today stops asking">Sent</button>' : ''}
      ${board?.interview_follow_up_due ? '<button class="btn" id="followup-asked" title="You followed up after the interview: Today asks again in 7 days">Done · +7 days</button>' : ''}
    </div></div>`;
}

function renderActivity(body) {
  const d = ctx.detail, a = d.application;
  const board = state.applications.find(x => x.lead_id === ctx.leadId);
  const applied = a && a.status !== 'to-apply';
  const iv = a?.interview, days = board?.interview_in_days;
  const showInterview = !!iv || ['applied', 'interview'].includes(a?.status);
  body.innerHTML = `${checklistPanel(d)}${followUpPanel(d, board)}${peoplePanel(d)}<div class="panel" style="margin-top:12px">
    <div class="tag">Application</div>
    ${a ? '' : '<p class="note">Not tracked yet. Mark it applied, or pick a status and save.</p>'}
    ${board?.possibly_ghosted ? `<div class="okbox warn">👻 Probably ghosted: ${esc(board.ghosted_detail)}. Set the status to <b>ghosted</b> if you agree; nothing changes until you do. <button class="btn" id="act-ghost">Mark ghosted</button></div>` : ''}
    ${board?.follow_up_due ? '<div class="okbox warn">⏰ The follow-up date has come. After you followed up, move the date forward.</div>' : ''}
    ${a?.status === 'interview' && iv && days >= 0 ? `<div class="okbox" id="act-interview-note">🎤 Interview ${days === 0 ? 'today' : days === 1 ? 'tomorrow' : `in ${days} days`} — ${esc(iv.at.replace('T', ' at '))}${iv.place ? ` · ${esc(iv.place)}` : ''}${iv.interviewer ? ` · with ${esc(iv.interviewer)}` : ''}.</div>` : ''}
    ${board?.thank_you_due ? '<div class="okbox warn">🎤 Your interview is over — a short thank-you within 24 hours is worth it. Draft it above, then press “Sent”.</div>' : ''}
    ${a?.status === 'interview' && !iv ? '<div class="okbox warn">🎤 In the interview stage, but no date yet — add it below for the countdown and the thank-you.</div>' : ''}
    <div class="ctlrow">${applied ? `<span class="chip app">${esc(a.status)}</span>` : '<span class="chip">not applied yet</span>'} ${targets().length ? `<span class="chip" title="Target">${esc(targetName(d.lead.category))}</span>` : ''}${a?.status === 'rejected' ? (a.rejection_stage ? ` <span class="chip">${esc(REJECTION_STAGE[a.rejection_stage])}</span>` : ' <button class="btn" id="act-stage">Record where you were rejected</button>') : ''}</div>
    <div class="form">
      <label>Status<select class="sel" id="act-status">${a ? '' : '<option value="">—</option>'}${STATUSES.map(s => `<option ${a && a.status === s ? 'selected' : ''}>${s}</option>`).join('')}</select></label>
      <label>Applied on<input class="inp" type="date" id="act-applied-on" value="${esc(a?.applied_on || '')}"></label>
      ${a && !['to-apply', 'applied'].includes(a.status) ? '' : `<label>Follow up on<input class="inp" type="date" id="act-follow" value="${esc(a?.follow_up_on || '')}"></label>`}
      ${showInterview ? `<label>Interview on<input class="inp" type="date" id="act-int-day" value="${esc(iv?.at?.slice(0, 10) || '')}"></label>
      <label>Time<input class="inp" type="time" id="act-int-time" value="${esc(iv?.at?.slice(11) || '')}"></label>
      <label class="wide">Place or link<input class="inp" id="act-int-place" maxlength="300" placeholder="e.g. the video-call link, or Friedrichstr. 1, 5th floor" value="${esc(iv?.place || '')}"></label>
      <label class="wide">Interviewer<input class="inp" id="act-int-who" maxlength="120" placeholder="e.g. Ms Weber — the thank-you is addressed to them" value="${esc(iv?.interviewer || '')}"></label>` : ''}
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
  const r = await putApplication(ctx.leadId, changes);
  if (!r) {                                   // not saved (refused, or the stage question cancelled): the status shown stays true
    if ($('#act-status')) $('#act-status').value = ctx.detail.application?.status || '';
    return;
  }
  await reloadDetail();
  toast(message);
  renderTab();
  await refreshMeta();                                      // the sidebar's counts
  document.dispatchEvent(new Event('jobhunt:leads'));      // the Pipeline behind shows the card where it now is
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
  const sameLead = ctx.leadId === lead.id && ctx.detail && !drawer.hidden;
  // "Make CV" (#/lead/<id>/make) starts where the work starts — the Posting tab while the job has neither a
  // posting nor a CV, else the CV tab. The address then names the real tab.
  const make = tab === 'make';
  // #/lead/<id>/projects opens the CV studio with "Projects for this job" open; …/built-<idea id> also starts
  // "Your own project" from that idea with an empty text. The address then names the real tab.
  const panel = /^(?:projects|built-(\d+))$/.exec(tab || '');
  const openPanel = panel ? { built: panel[1] ? Number(panel[1]) : null } : null;
  if (panel) history.replaceState(null, '', `#/lead/${lead.id}/cv`);
  const firstStep = d => (!d.posting && !d.versions.length ? 'posting' : 'cv');
  const settle = () => {
    if (!make || ctx.leadId !== lead.id || !ctx.detail) return;
    ctx.tab = firstStep(ctx.detail);
    history.replaceState(null, '', `#/lead/${lead.id}/${ctx.tab}`);
    drawer.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.getAttribute('href').endsWith('/' + ctx.tab)));
  };
  const active = make ? (sameLead ? firstStep(ctx.detail) : 'cv') : TABS.some(([t]) => t === tab) ? tab : 'cv';
  ctx.tab = active;
  drawer.hidden = false;
  back.hidden = true;                  // a page, not an overlay: nothing is dimmed
  document.body.classList.add('lead-open');
  back.dataset.back = backHash;
  if (sameLead) {                      // only the tab changed: keep what the user typed
    ctx.openPanel = openPanel;
    settle();
    drawer.querySelectorAll('.tab').forEach(t => t.classList.toggle('on', t.getAttribute('href').endsWith('/' + active)));
    renderTab();
    refreshOnTabChange();
    return true;
  }
  stopPolling();
  Object.assign(ctx, { leadId: lead.id, detail: null, versionId: null, version: null, run: null, sub: 'changes',
                       comment: '', feedback: '', category: lead.category, projects: null, proj: null, past: null, tool: '',
                       postingDraft: null, fetching: false, fetchError: '', cpBusy: false, cpError: '', cpUrl: '', analysing: false, fitError: '',
                       language: 'auto', letterDraft: null, letterComment: '', letterLanguage: 'auto', lettering: false,
                       letterError: '', recipientDraft: null, pdfing: false, pdfError: '', prepping: false, prepError: '', following: false, followError: '',
                       reading: false,
                       // what one job worked out must not show on the next: the language a typed comment asked for (and
                       // the ⚠ "your CV is in …" it drives), the CV prep, the open edit form, the request "Retry" repeats
                       cvLanguageView: null, letterLanguageView: null, prepLanguageView: null, followLanguageView: null,
                       cvPrep: undefined, cvPrepFor: null, cvPrepPick: null, cvPrepping: false, cvPrepError: '',
                       edit: null, lastBody: null });
  ctx.openPanel = openPanel;
  drawer.innerHTML = header(lead, active, backHash);
  reloadDetail().then(() => { if (ctx.leadId === lead.id) { settle(); renderTab(); } })
    .catch(e => { const b = $('#dbody'); if (b) b.innerHTML = `<div class="empty">${esc(e.message)}</div>`; });
  return true;
}

// The automatic fit analysis of a saved job: show it as running, take the result when it arrives.
function analysing(leadId) {
  if (ctx.leadId === leadId && ctx.detail) ctx.detail.auto_analysis = { pending: true, error: null };
  awaitAnalysis(leadId);
}

document.addEventListener('jobhunt:analysis', e => {
  const d = e.detail;
  if (!ctx.detail || ctx.leadId !== d.lead.id) return;
  Object.assign(ctx.detail, { analysis: d.analysis, auto_analysis: d.auto_analysis, lead: d.lead });
  if (d.analysis && !d.auto_analysis.error) toast(`Fit analysis ready: ${d.analysis.score}/100`);
  if (ctx.tab === 'fit') renderTab();
});

export function closeDrawer() {
  stopPolling();
  $('#drawer').hidden = true;
  $('#drawer-back').hidden = true;
  document.body.classList.remove('lead-open');
  ctx.leadId = null;
  ctx.detail = null;
}

$('#drawer').addEventListener('click', async e => {
  if (ctx.tab === 'fit' && ctx.detail && await fitClick(e, ctx, renderTab, reloadDetail)) return;
  if (ctx.tab === 'letter' && ctx.detail && await letterClick(e, ctx, renderTab)) return;
  if (ctx.tab === 'prep' && ctx.detail && await prepClick(e, ctx, renderTab)) return;
  if (e.target.id === 'act-portal') {                 // the link opens by itself; remember that it was used
    const leadId = ctx.leadId;
    api('POST', `/leads/${leadId}/portal-opened`, {}).then(r => {
      if (ctx.leadId !== leadId || !ctx.detail) return;
      Object.assign(ctx.detail, { checklist: r.checklist, events: r.events });
      if (ctx.tab === 'activity') renderTab();
    }).catch(() => {});
    return;
  }
  if (e.target.id === 'followup-write') {
    const leadId = ctx.leadId;
    Object.assign(ctx, { following: true, followError: '' });
    renderTab();
    let r = null, error = '';
    try { r = await api('POST', `/leads/${leadId}/follow-up`, {}); } catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return;
    Object.assign(ctx, { following: false, followError: error });
    if (r) ctx.detail.docs.follow_up = r.follow_up;
    return renderTab();
  }
  if (e.target.id === 'followup-copy') {
    const mail = ctx.detail.docs.follow_up;
    try { await navigator.clipboard.writeText(`Subject: ${mail.subject}\n\n${mail.text}`); toast('Copied — paste it into your e-mail'); }
    catch { $('#followup-text').select(); toast('Select the text and copy it by hand'); }
    return;
  }
  if (e.target.id === 'followup-done') {
    const r = await act(api('POST', `/leads/${ctx.leadId}/application/followed-up`, {}));     // sent: it counts for Ghosted
    if (!r) return;
    await Promise.all([reloadDetail(), refreshMeta()]);       // reloadDetail refreshes the applications too
    toast('Next reminder in 7 days');
    renderTab();
    return document.dispatchEvent(new Event('jobhunt:leads'));
  }
  if (e.target.id === 'followup-thanked' || e.target.id === 'followup-asked') {
    const r = await act(api('POST', `/leads/${ctx.leadId}/application/${e.target.id === 'followup-thanked' ? 'thanked' : 'followed-up'}`, {}));
    if (!r) return;
    await Promise.all([reloadDetail(), refreshApplications()]);
    toast(e.target.id === 'followup-thanked' ? 'Noted — the thank-you is sent' : 'Noted — Today asks again in a week');
    return renderTab();
  }
  if (e.target.id === 'people-edit') return editPeople();
  if (e.target.id === 'act-stage') {                 // a rejection recorded before the stage was asked
    const stage = await askRejectionStage(ctx.leadId);
    return stage ? saveApplication({ rejection_stage: stage }, 'Rejection stage recorded') : toast('Not changed');
  }
  if (e.target.id === 'act-ghost') return saveApplication({ status: 'ghosted' }, 'Marked ghosted');
  if (e.target.id === 'act-applied') return saveApplication({ status: 'applied' }, 'Marked applied — follow-up in 7 days');
  if (e.target.id === 'act-save') {
    const status = $('#act-status').value;
    if (!status) return toast('Pick a status first');
    const changes = { status, applied_on: $('#act-applied-on').value, ...($('#act-follow') ? { follow_up_on: $('#act-follow').value } : {}),
                      next_step: $('#act-next').value, notes: $('#act-notes').value };
    // the interview — a date given for the first time moves the application to "interview"; an emptied date clears it
    const had = ctx.detail.application?.interview, day = $('#act-int-day')?.value || '', time = $('#act-int-time')?.value || '';
    if ($('#act-int-day') && (day || had)) {
      changes.interview = day ? { at: time ? `${day}T${time}` : day, place: $('#act-int-place').value, interviewer: $('#act-int-who').value } : { at: '' };
      if (day && !had && status === ctx.detail.application?.status && ['to-apply', 'applied'].includes(status)) changes.status = 'interview';
    } else if ($('#act-int-day') && time) { return toast('An interview needs its day — pick the date too'); }
    return saveApplication(changes, changes.interview?.at ? 'Saved — the interview is in Today' : 'Application saved');
  }
  if (ctx.tab === 'posting' && ctx.detail && await companyPostingClick(e, ctx, { render: renderTab, reload: reloadDetail })) return;   // the company's own posting
  if (e.target.id === 'posting-paste') {
    let text = '';
    try { text = (await navigator.clipboard.readText()).trim(); }
    catch { $('#posting-text').focus(); return toast('The browser did not allow reading the clipboard — press ⌘V in the box'); }
    if (!text) return toast('The clipboard holds no text — copy the posting first');
    ctx.postingDraft = text;
    renderTab();
    return toast(`${text.length} characters pasted — check them, then “Save posting”`);
  }
  if (e.target.id === 'posting-fetch') {
    const leadId = ctx.leadId;
    Object.assign(ctx, { fetching: true, fetchError: '' });
    renderTab();
    let r = null, error = '';
    try { r = await api('POST', `/leads/${leadId}/posting/fetch`, {}); } catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return;
    Object.assign(ctx, { fetching: false, fetchError: error });
    if (r) { ctx.postingDraft = null; await reloadDetail().catch(() => { ctx.detail.posting = r.posting; }); toast(r.auto_analysis ? 'Posting fetched — analysing the fit…' : 'Posting fetched'); document.dispatchEvent(new Event('jobhunt:leads')); if (r.auto_analysis) analysing(leadId); }
    return renderTab();
  }
  if (e.target.id !== 'posting-save') return;
  const text = $('#posting-text').value;
  const r = await act(api('PUT', `/leads/${ctx.leadId}/posting`, { text }));
  if (!r) return;
  Object.assign(ctx, { postingDraft: null, fetchError: '' });
  await reloadDetail().catch(() => { ctx.detail.posting = r.posting; });      // the language line and the checklist follow the posting
  document.dispatchEvent(new Event('jobhunt:leads'));
  toast(r.auto_analysis ? 'Posting saved — analysing the fit…' : r.posting ? 'Posting saved' : 'Posting removed');
  if (r.auto_analysis) analysing(ctx.leadId);
  renderTab();
});

$('#drawer').addEventListener('input', e => {
  if (e.target.id === 'posting-text') ctx.postingDraft = e.target.value;
  if (ctx.tab === 'letter' && ctx.detail) letterInput(e, ctx);
});

// a document the posting asks for is ready — the tick is kept with the job
$('#drawer').addEventListener('change', async e => {
  if (e.target.dataset?.targetOf) return moveTo(Number(e.target.dataset.targetOf), e.target.value);
  const key = e.target.dataset?.doc;
  if (!key || !ctx.detail) return;
  const leadId = ctx.leadId;
  const r = await act(api('PUT', `/leads/${leadId}/documents`, { key, done: e.target.checked }));
  if (ctx.leadId !== leadId || !ctx.detail) return;
  if (r) ctx.detail.checklist = r.checklist;
  // only the checklist is drawn again: what is typed into the form below stays
  const panel = document.getElementById('checklist');
  if (ctx.tab === 'activity' && panel) panel.outerHTML = checklistPanel(ctx.detail);
});

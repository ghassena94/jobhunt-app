// Pipeline — the applications as a kanban board with the six statuses of tracker.md.
// A card moves by drag and drop or with its status select (keyboard); both call the same API.
import { $, esc, toast } from '../util.js';
import { putApplication } from '../applications.js';
import { act, api } from '../api.js';
import { CATEGORY, refreshApplications, refreshLead, refreshMeta, state } from '../state.js';
import { deadlineChip } from '../card.js';

export const STATUSES = [['to-apply', 'To apply'], ['applied', 'Applied'], ['interview', 'Interview'],
                         ['offer', 'Offer'], ['rejected', 'Rejected'], ['ghosted', 'Ghosted']];

const shortDate = iso => { const [, m, d] = String(iso || '').split('-'); return m && d ? `${Number(d)}.${Number(m)}.` : ''; };

export function appCard(a, { compact = false } = {}) {
  const follow = a.follow_up_on && ['applied', 'interview'].includes(a.status)
    ? `<span class="chip ${a.follow_up_due ? 'due' : ''}" title="Follow-up date">⏰ ${a.follow_up_due ? 'follow up now' : 'follow up ' + esc(shortDate(a.follow_up_on))}</span>` : '';
  return `<div class="kcard ${esc(a.category)}" draggable="${compact ? 'false' : 'true'}" data-app="${a.lead_id}">
    <a class="ktitle" href="#/lead/${a.lead_id}/activity"><b>${esc(a.company)}</b><span>${esc(a.title)}</span></a>
    <div class="chips">
      <span class="chip">${esc(CATEGORY[a.category] || a.category)}</span>
      ${a.applied_on ? `<span class="chip" title="Applied on ${esc(a.applied_on)}">applied ${esc(shortDate(a.applied_on))}${a.days_since_applied ? ` · ${a.days_since_applied} day${a.days_since_applied === 1 ? '' : 's'} ago` : ''}</span>` : ''}
      ${a.nudge ? `<span class="chip due" title="No reply and no follow-up planned">⏰ ${a.nudge >= 14 ? 'two weeks' : 'one week'} without a reply</span>` : ''}
      ${follow}
      ${a.status === 'to-apply' ? deadlineChip(a) : ''}
      ${a.possibly_ghosted ? `<span class="chip due" title="No news for ${a.days_quiet} days">👻 quiet for ${a.days_quiet} days</span>` : ''}
    </div>
    ${a.next_step ? `<div class="note">Next: ${esc(a.next_step)}</div>` : ''}
    <div class="kacts">
      ${compact ? '' : `<select class="sel" data-move="${a.lead_id}" aria-label="Status of ${esc(a.company)}">${STATUSES.map(([s, label]) => `<option value="${s}" ${s === a.status ? 'selected' : ''}>${label}</option>`).join('')}</select>`}
      ${a.follow_up_due || a.nudge ? `<a class="btn" href="#/lead/${a.lead_id}/activity" title="Open a short follow-up e-mail draft">Draft e-mail</a>` : ''}
      ${a.follow_up_due || a.nudge ? `<button class="btn" data-snooze="${a.lead_id}" title="You followed up: remind again in 7 days">Done · +7 days</button>` : ''}
      ${a.possibly_ghosted ? `<button class="btn" data-ghost="${a.lead_id}">Mark ghosted</button>` : ''}
    </div></div>`;
}

// T123: of the applications you sent, how many were answered — per CV category. A hint, not a statistic.
function replyRates() {
  let rows = (state.replyRates || []).filter(r => r.sent);
  if (!rows.length) return '';
  if (rows.length === 2) rows = rows.filter(r => r.category !== 'all');      // one category: "All" would say the same again
  const cell = r => `<span class="chip ${r.category === 'all' ? '' : esc(r.category)}" title="${r.sent} sent · ${r.replied} answered (interview, offer or rejection) · ${r.interviews} interview${r.interviews === 1 ? '' : 's'}"><b>${esc(r.category === 'all' ? 'All' : CATEGORY[r.category] || r.category)}</b> ${r.replied}/${r.sent} answered${r.rate === null ? '' : ` · ${r.rate}%`}${r.interviews ? ` · ${r.interviews} interview${r.interviews === 1 ? '' : 's'}` : ''}</span>`;
  return `<p class="note" id="reply-rates">Replies by CV category: ${rows.map(cell).join(' ')}</p>`;
}

export function renderPipeline(main) {
  const apps = state.applications;
  const due = apps.filter(a => a.follow_up_due).length, ghost = apps.filter(a => a.possibly_ghosted).length;
  main.innerHTML = `<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div>
    <h2 style="margin-top:6px">Pipeline <span class="count">${apps.length} application${apps.length === 1 ? '' : 's'}${due ? ` · ${due} follow-up${due > 1 ? 's' : ''} due` : ''}${ghost ? ` · ${ghost} possibly ghosted` : ''}</span>
      <a class="btn more" href="/api/calendar.ics" download="jobhunt.ics" title="Deadlines of the jobs you saved or want to apply to, and your follow-up dates — open the file in your calendar app. Download it again after changes: the events are updated, not doubled.">📅 Calendar file</a></h2>
    ${replyRates()}
    ${apps.length ? '' : '<div class="empty">No applications yet — save a CV or press “Mark applied” on a job.</div>'}
    <div class="kanban" ${apps.length ? '' : 'hidden'}>${STATUSES.map(([s, label]) => {
      const cards = apps.filter(a => a.status === s);
      return `<section class="kcol" data-status="${s}"><h3>${label} <span>${cards.length}</span></h3>
        <div class="kcards">${cards.map(a => appCard(a)).join('') || '<p class="note">—</p>'}</div></section>`;
    }).join('')}</div>
    <p class="note" style="margin-top:14px">Drag a card to another column or use its status menu. Every change is written to <code>tracker.md</code>; nothing is committed. “To apply” is sorted by deadline: the job that closes first is on top.</p>`;
}

async function change(leadId, body, message) {
  const r = await putApplication(leadId, body);
  if (!r) { document.dispatchEvent(new Event('jobhunt:leads')); return; }     // not changed: the card goes back
  await Promise.all([refreshApplications(), refreshLead(Number(leadId)), refreshMeta()]);
  toast(message);
  document.dispatchEvent(new Event('jobhunt:leads'));
}

const plusDays = n => { const d = new Date(); d.setDate(d.getDate() + n); return d.toLocaleDateString('sv'); };

document.addEventListener('change', e => {
  const id = e.target.dataset?.move;
  if (id) change(id, { status: e.target.value }, `Moved to ${e.target.value}`);
});

document.addEventListener('click', e => {
  const t = e.target.closest('[data-snooze],[data-ghost]');
  if (!t) return;
  if (t.dataset.snooze) change(t.dataset.snooze, { follow_up_on: plusDays(7) }, 'Next reminder in 7 days');
  else change(t.dataset.ghost, { status: 'ghosted' }, 'Marked ghosted');
});

// ---- drag and drop --------------------------------------------------------------------------
let dragged = null;
document.addEventListener('dragstart', e => {
  const card = e.target.closest?.('.kcard[draggable="true"]');
  if (!card) return;
  dragged = card.dataset.app;
  e.dataTransfer.effectAllowed = 'move';
  e.dataTransfer.setData('text/plain', dragged);
  card.classList.add('dragging');
});
document.addEventListener('dragend', e => {
  e.target.closest?.('.kcard')?.classList.remove('dragging');
  document.querySelectorAll('.kcol.over').forEach(c => c.classList.remove('over'));
  dragged = null;
});
document.addEventListener('dragover', e => {
  const col = e.target.closest?.('.kcol');
  if (!col || !dragged) return;
  e.preventDefault();
  document.querySelectorAll('.kcol.over').forEach(c => c !== col && c.classList.remove('over'));
  col.classList.add('over');
});
document.addEventListener('drop', e => {
  const col = e.target.closest?.('.kcol');
  if (!col || !dragged) return;
  e.preventDefault();
  const app = state.applications.find(a => String(a.lead_id) === dragged);
  if (app && app.status !== col.dataset.status) change(dragged, { status: col.dataset.status }, `Moved to ${col.dataset.status}`);
});

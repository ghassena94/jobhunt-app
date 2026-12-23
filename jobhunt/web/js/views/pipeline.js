// Pipeline — the applications as a kanban board with their six statuses.
// A card moves by drag and drop, or with the status on the Job drawer's Activity tab (keyboard).
import { esc, toast } from '../util.js';
import { putApplication } from '../applications.js';
import { CATEGORY, refreshApplications, refreshLead, refreshMeta, state } from '../state.js';

export const STATUSES = [['to-apply', 'To apply'], ['applied', 'Applied'], ['interview', 'Interview'],
                         ['offer', 'Offer'], ['rejected', 'Rejected'], ['ghosted', 'Ghosted']];

const shortDate = iso => { const [, m, d] = String(iso || '').split('-'); return m && d ? `${Number(d)}.${Number(m)}.` : ''; };

const followUpNow = a => !!(a.follow_up_due || a.nudge || a.interview_follow_up_due);
const STAGE = { before_interview: 'Rejected · before interview', after_interview: 'Rejected · after interview' };

// The one line under the position: what needs you now, highlighted — else a quiet word on where it stands
function cardLine(a) {
  const iv = a.interview, days = a.interview_in_days;
  const when = iv ? `${shortDate(iv.at.slice(0, 10))}${iv.at.slice(11) ? ' ' + iv.at.slice(11) : ''}` : '';
  if (a.possibly_ghosted) return ['due', 'Probably ghosted', a.ghosted_detail];
  if (followUpNow(a)) return ['due', 'Follow up now', 'Draft the e-mail on the Activity tab'];
  if (a.thank_you_due) return ['due', 'Send a thank-you', 'Draft it on the Activity tab'];
  if (a.status === 'interview' && !iv) return ['due', 'Interview: add the date', 'Today counts down to it'];
  if (a.status === 'interview' && days != null && days >= 0) return ['due', `Interview ${days === 0 ? 'today' : days === 1 ? 'tomorrow' : when}${days <= 1 && iv.at.slice(11) ? ' ' + iv.at.slice(11) : ''}`, `${iv.at.replace('T', ' ')}${iv.place ? ' · ' + iv.place : ''}`];
  if (a.status === 'rejected') return ['', STAGE[a.rejection_stage] || 'Stage not recorded', ''];
  if (a.status === 'to-apply') {
    const d = a.closes_in_days;
    const close = `Applications close on ${a.closes_on}`;
    if (d != null && d < 0) return ['', `Closed ${shortDate(a.closes_on)}`, close];
    if (d != null && d <= 7) return ['due', d === 0 ? 'Closes today' : d === 1 ? 'Closes tomorrow' : `Closes in ${d} days`, close];
    if (d != null && d <= 14) return ['', `closes in ${d} days`, close];
    return ['', 'not applied yet', ''];
  }
  if (iv && ['interview', 'offer'].includes(a.status)) return ['', `interview was ${when}`, ''];
  if (!a.applied_on) return ['', '', ''];
  const n = a.days_since_applied || 0;
  return ['', n ? `applied ${n} day${n === 1 ? '' : 's'} ago` : 'applied today', `Applied on ${a.applied_on}`];
}

// A card: the company, the position and one line. Everything else is in the Job drawer.
export function appCard(a) {
  const [cls, text, title] = cardLine(a);
  return `<div class="kcard ${esc(a.category)}" draggable="true" data-app="${a.lead_id}">
    <a class="ktitle" href="#/lead/${a.lead_id}/activity"><b>${esc(a.company)}</b><span>${esc(a.title)}</span></a>
    ${text ? `<div class="kline ${cls}"${title ? ` title="${esc(title)}"` : ''}>${esc(text)}</div>` : ''}</div>`;
}

// The rejection log as counts: before any interview, after one — do the CVs get you to interviews?
function rejectionLog() {
  const r = state.rejections;
  if (!r || !(r.before_interview + r.after_interview + r.not_recorded)) return '';
  return `<p class="note" id="rejections">Rejections: <span class="chip">${r.before_interview} before any interview</span> <span class="chip">${r.after_interview} after an interview</span>${r.not_recorded ? ` <span class="chip" title="Rejected before the stage was asked — set it on the job’s Activity tab">${r.not_recorded} stage not recorded</span>` : ''}</p>`;
}

// Of the applications you sent, how many were answered — per CV category. A hint, not a statistic.
function replyRates() {
  let rows = (state.replyRates || []).filter(r => r.sent);
  if (!rows.some(r => r.replied)) return '';                                 // no reply yet: all 0 % says nothing
  if (rows.length === 2) rows = rows.filter(r => r.category !== 'all');      // one category: "All" would say the same again
  const cell = r => `<span class="chip ${r.category === 'all' ? '' : esc(r.category)}" title="${r.sent} sent · ${r.replied} answered (interview, offer or rejection) · ${r.interviews} interview${r.interviews === 1 ? '' : 's'}"><b>${esc(r.category === 'all' ? 'All' : r.category === 'no_cv' ? 'No CV from the app' : CATEGORY[r.category] || r.category)}</b> ${r.replied}/${r.sent} answered${r.rate === null ? '' : ` · ${r.rate}%`}${r.interviews ? ` · ${r.interviews} interview${r.interviews === 1 ? '' : 's'}` : ''}</span>`;
  return `<p class="note" id="reply-rates">Replies by CV category: ${rows.map(cell).join(' ')}</p>`;
}

export function renderPipeline(main) {
  const apps = state.applications;
  const due = apps.filter(followUpNow).length, ghost = apps.filter(a => a.possibly_ghosted).length;
  // On a phone one column is shown at a time (the tabs above the board); first the one that matters most —
  // interviews, else what was sent, else what waits to be sent. The user's choice is kept while the page is open.
  const has = s => apps.some(a => a.status === s);
  const shown = column && (has(column) || !apps.length) ? column : ['interview', 'applied', 'to-apply', 'offer', 'rejected', 'ghosted'].find(has) || 'to-apply';
  main.innerHTML = `<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div>
    <h2 style="margin-top:6px">Pipeline <span class="count">${apps.length} application${apps.length === 1 ? '' : 's'}${due ? ` · ${due} follow-up${due > 1 ? 's' : ''} due` : ''}${ghost ? ` · ${ghost} probably ghosted` : ''}</span></h2>
    ${replyRates()}${rejectionLog()}
    ${apps.length ? '' : '<div class="empty">No applications yet — choose a CV for a job or press “Mark applied” on it.</div>'}
    <div class="ktabs" role="tablist" aria-label="Column" ${apps.length ? '' : 'hidden'}>${STATUSES.map(([s, label]) => `<button class="ktab ${s === shown ? 'on' : ''}" role="tab" aria-selected="${s === shown}" data-kcol="${s}">${label} <span>${apps.filter(a => a.status === s).length}</span></button>`).join('')}</div>
    <div class="kanban" data-show="${shown}" ${apps.length ? '' : 'hidden'}>${STATUSES.map(([s, label]) => {
      const cards = apps.filter(a => a.status === s);
      return `<section class="kcol ${cards.length ? '' : 'is-empty'}" data-status="${s}"><h3>${label} <span>${cards.length}</span></h3>
        <div class="kcards">${cards.map(appCard).join('') || '<p class="note">—</p>'}</div></section>`;
    }).join('')}</div>
    <p class="note" style="margin-top:14px">Drag a card to another column, or open it and change the status on its Activity tab (on a phone: the tabs above show one column at a time). Every change is kept in JobHunt’s database. “To apply” is sorted by deadline: the job that closes first is on top.</p>`;
}

let column = '';                 // the column a phone shows
document.addEventListener('click', e => {
  const tab = e.target.closest?.('[data-kcol]');
  if (!tab) return;
  column = tab.dataset.kcol;
  document.querySelector('.kanban')?.setAttribute('data-show', column);
  document.querySelectorAll('.ktab').forEach(t => { t.classList.toggle('on', t === tab); t.setAttribute('aria-selected', String(t === tab)); });
});

async function change(leadId, body, message) {
  const r = await putApplication(leadId, body);
  if (!r) { document.dispatchEvent(new Event('jobhunt:leads')); return; }     // not changed: the card goes back
  await Promise.all([refreshApplications(), refreshLead(Number(leadId)), refreshMeta()]);
  toast(message);
  document.dispatchEvent(new Event('jobhunt:leads'));
}

// A click anywhere on a card opens its Job drawer, as the title link does
document.addEventListener('click', e => {
  const card = e.target.closest?.('.kcard[data-app]');
  if (card && !e.target.closest('a') && !e.metaKey && !e.ctrlKey) location.hash = `#/lead/${card.dataset.app}/activity`;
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

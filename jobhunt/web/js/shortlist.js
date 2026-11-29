// Apply packs for the shortlist (T38): "Prepare my top 5" on the Saved view. The server runs the
// packs one after another; this panel shows the queue, polls while it runs and can cancel it.
import { $, esc, toast } from './util.js';
import { act, api } from './api.js';
import { dialog } from './dialog.js';
import { refreshLead, refreshToday, state } from './state.js';

const N = 5;
let Q = null;            // GET /pack-queue: { queue, candidates }
let timer = null;
const ICON = { queued: '…', running: '⏳', done: '✓', failed: '✕', skipped: '↷', cancelled: '–' };

function resultText(i) {
  if (i.status === 'done' && i.result) {
    const r = i.result, part = (name, what) => (what === 'made' ? `${name} written` : what === 'kept' ? `${name} kept` : `${name} failed`);
    return [part('CV', r.cv), part('letter', r.letter), part('answers', r.answers)].join(' · ');
  }
  if (i.status === 'running') return 'CV, cover letter and form answers are being written…';
  if (i.status === 'queued') return 'waiting';
  if (i.status === 'cancelled') return 'not started';
  return i.error || i.status;
}

// T44: a job that closes within the week is first in the queue, whatever its score.
const closesText = i => (i.closes_in_days == null || i.closes_in_days > 7 ? ''
  : i.closes_in_days === 0 ? '⏳ closes today' : i.closes_in_days === 1 ? '⏳ closes tomorrow' : `⏳ closes in ${i.closes_in_days} days`);

function itemRow(i) {
  return `<li class="qrow ${esc(i.status)}"><span class="qicon" title="${esc(i.status)}">${ICON[i.status] || ''}</span>
    <span class="twho"><b>${esc(i.company)}</b><span>${esc(i.title)}</span></span>
    <span class="tdetail">${closesText(i) ? `<b class="urgent">${closesText(i)}</b> · ` : ''}${i.fit_score != null ? `fit ${esc(i.fit_score)}/100 · ` : ''}${esc(resultText(i))}</span>
    ${i.status === 'done' ? `<a class="btn pri" href="#/lead/${i.lead_id}/activity">Review &amp; send</a>`
      : i.status === 'failed' ? `<a class="btn" href="#/lead/${i.lead_id}/cv">Open</a>` : '<span></span>'}</li>`;
}

function html() {
  if (!Q) return '';
  const q = Q.queue, running = q.status === 'running', paused = q.status === 'paused', connected = !!state.meta?.provider?.connected;
  const left = Q.candidates.length;
  const startButton = `<button class="btn pri" id="shortlist-start" ${connected && left ? '' : 'disabled'}>⚡ Prepare my top ${Math.min(N, left) || N}</button>`;
  if (!q.items.length) {
    return `<div class="panel shortlist"><div class="shead"><div><div class="tag">Apply packs for your shortlist</div>
      <p class="note">${!connected ? 'Connect an AI in <a href="#/settings">Settings</a> first.'
        : left ? `CV, cover letter and form answers for your ${left === 1 ? 'best saved job' : `${Math.min(N, left)} best saved jobs`} (closing this week first, then by fit score), one after another — you review them when they are ready.`
        : 'Every saved job already has its CV, cover letter and form answers — or nothing is saved yet.'}</p></div>${startButton}</div></div>`;
  }
  const done = q.items.filter(i => i.status === 'done').length;
  const waiting = q.items.filter(i => i.status === 'queued').length;
  const title = running ? `Preparing your shortlist — ${done} of ${q.items.length} ready`
    : paused && q.paused_for === 'budget' ? `Paused — today’s AI budget is used up · ${waiting} pack${waiting === 1 ? '' : 's'} waiting`
    : paused ? `Paused — resume preparing ${waiting} pack${waiting === 1 ? '' : 's'}?`
    : q.status === 'cancelled' ? `Stopped — ${done} of ${q.items.length} ready` : `Shortlist prepared — ${done} of ${q.items.length} ready`;
  return `<div class="panel shortlist"><div class="shead"><div><div class="tag">${esc(title)}</div>
      <p class="note">${q.resumed_at ? `Picked up again after JobHunt was restarted (${esc(String(q.resumed_at).slice(0, 16).replace('T', ' '))} UTC) — nothing was made twice. ` : ''}${running ? 'You can keep working: the packs are made in the background, one job at a time.'
        : paused && q.paused_for === 'budget' ? 'Nothing failed: what was made is kept and the rest waits. Resume tomorrow — or raise the daily limit in <a href="#/settings">Settings → AI budget</a> and press Resume.'
        : paused ? `JobHunt was closed while this shortlist was being prepared${q.stopped_at ? ` (last activity ${esc(String(q.stopped_at).slice(0, 16).replace('T', ' '))} UTC)` : ''}. Nothing is sent to the AI until you say so — up to three AI requests per job.`
        : 'Read each pack before you send it — the fact check is in the CV, Cover letter and Answers tabs.'}</p></div>
      ${running ? '<button class="btn" id="shortlist-cancel" title="The job that is being written finishes; the rest is not started">Cancel the rest</button>'
        : paused ? `<span class="tacts"><button class="btn pri" id="shortlist-resume" ${connected ? '' : 'disabled'}>Resume</button><button class="btn" id="shortlist-cancel" title="The waiting jobs are dropped; nothing is sent to the AI">Don’t</button></span>`
        : left && connected ? startButton : ''}</div>
    <ul class="qlist">${q.items.map(itemRow).join('')}</ul></div>`;
}

function paint() {
  const el = $('#shortlist');
  if (el) el.innerHTML = html();
}

async function poll() {
  clearTimeout(timer);
  const before = new Map((Q?.queue.items || []).map(i => [i.lead_id, i.status]));
  Q = await api('GET', `/pack-queue?n=${N}`).catch(() => Q);
  if (!Q) return;
  const finished = Q.queue.items.filter(i => !['queued', 'running'].includes(i.status) && ['queued', 'running'].includes(before.get(i.lead_id)));
  if (finished.length) {                       // the cards get their "CV v1" chip, Today its "Ready to send" line
    await Promise.all(finished.map(i => refreshLead(i.lead_id).catch(() => null)));
    refreshToday();
    document.dispatchEvent(new Event('jobhunt:leads'));
  }
  paint();
  if (Q.queue.status === 'running' && $('#shortlist')) timer = setTimeout(poll, 2000);
}

// Called by the Saved view after it has drawn `<div id="shortlist">`.
export function mountShortlist() {
  paint();
  poll();
}

async function start() {
  const fresh = await act(api('GET', `/pack-queue?n=${N}`));
  if (!fresh) return;
  Q = fresh;
  if (!Q.candidates.length) { paint(); return toast('No saved job is waiting for its documents'); }
  const facts = state.meta?.application_facts ?? 0;
  const ok = await dialog({
    title: `Prepare ${Q.candidates.length === 1 ? 'this job' : `these ${Q.candidates.length} jobs`}?`,
    ok: 'Start',
    body: `<ol class="plain qpick">${Q.candidates.map(c => `<li><b>${esc(c.company)}</b> — ${esc(c.title)}
        <span class="note">${closesText(c) ? `<b class="urgent">${closesText(c)} — first</b> · ` : ''}${c.fit_score != null ? `fit ${esc(c.fit_score)}/100` : 'no fit score yet'}${c.has_cv ? ' · has a CV (kept)' : ''}</span></li>`).join('')}</ol>
      <p class="note">One job after another: a CV (if the job has none), a cover letter (if it has none) and answers to the three usual form questions — up to three AI requests per job, counted against your plan or key. CV, letter and answers of a job are in one language: the posting’s, or your default in Settings. Start date, hours and pay are written only as stated in <a href="#/settings">Settings → Application facts</a>${facts ? '' : ' (nothing stated yet)'}.</p>`,
  });
  if (!ok) return;
  const r = await act(api('POST', '/pack-queue', { n: Q.candidates.length }));
  if (!r) return;
  Q = { queue: r.queue, candidates: [] };
  paint();
  timer = setTimeout(poll, 800);
}

document.addEventListener('jobhunt:queue', () => { if ($('#shortlist')) poll(); });

document.addEventListener('click', async e => {
  if (e.target.id === 'shortlist-start') return start();
  if (e.target.id === 'shortlist-resume') {       // T51: the click a queue found unfinished at start waits for
    const r = await act(api('POST', '/pack-queue/resume', {}));
    if (!r) return;
    Q = { queue: r.queue, candidates: [] };
    paint();
    refreshToday();
    toast('Going on — the packs are made in the background');
    timer = setTimeout(poll, 800);
    return;
  }
  if (e.target.id !== 'shortlist-cancel') return;
  const wasPaused = Q?.queue.status === 'paused';
  const r = await act(api('DELETE', '/pack-queue'));
  if (!r) return;
  Q = { queue: r.queue, candidates: Q?.candidates || [] };
  paint();
  refreshToday();
  toast(wasPaused ? 'Dropped — nothing was sent to the AI' : 'Stopped — the job that is being written still finishes');
  timer = setTimeout(poll, 1500);
});

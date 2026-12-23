// "Fetch new jobs": read the new job-alert e-mails (LinkedIn, Indeed, Glassdoor, StepStone) and add their jobs. No AI.
// The mailbox is connected once (Gmail address + Google app password, kept in data/settings, 0600); the password never
// comes back from the server.
import { esc, toast } from './util.js';
import { api } from './api.js';
import { dialog } from './dialog.js';
import { loadAll, state } from './state.js';

export const fetchJobsButton = '<button class="btn add" data-fetch-jobs title="Read your new job-alert e-mails (LinkedIn, Indeed, Glassdoor, StepStone) and add the jobs — no AI request" aria-label="Fetch new jobs">📬<span> Fetch new jobs</span></button>';

const SITES = ['LinkedIn', 'Indeed', 'Glassdoor', 'StepStone'];

export async function connectDialog(current = {}) {
  let saved = null;
  const ok = await dialog({
    title: 'Connect your job-alert mailbox', ok: 'Connect',
    body: `<p class="note">JobHunt opens only your Gmail label <b>Job Alerts</b> — never your inbox or other mail — and reads the alert e-mails of LinkedIn, Indeed, Glassdoor and StepStone there, read-only: nothing is marked read, moved or deleted, and no e-mail is stored.</p>
      <ol class="note" style="margin:6px 0 10px 18px;padding:0">
        <li>A Gmail filter puts your alerts under the label “Job Alerts” (Skip the Inbox + Apply the label). For StepStone, add its sender <code>info@jobagent.stepstone.de</code> to that filter — without it the app never sees those e-mails.</li>
        <li>Google needs 2-step verification on for this.</li>
        <li>Open <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noopener">Google → App passwords</a>, create one named “JobHunt”.</li>
        <li>Paste the 16 letters below. It is kept in the app’s <code>data/settings</code> folder, readable only by you — your normal Google password does not work here.</li>
      </ol>
      <p class="note">StepStone only: its e-mails link to a job through a personal tracking link. For each new job that fits, JobHunt asks that link once which job it is (StepStone sees it as a click) and keeps only the job's public address — never the link or the login it carries. “Unsubscribe” and the other links of the e-mail are never opened.</p>
      <div class="form" style="grid-template-columns:1fr">
        <label>Gmail address<input class="inp" id="al-address" type="email" maxlength="254" value="${esc(current.address || '')}" autocomplete="off"></label>
        <label>App password<input class="inp" id="al-password" type="password" maxlength="64" placeholder="xxxx xxxx xxxx xxxx" autocomplete="new-password"></label>
      </div><div id="al-error"></div>`,
    onOk: async back => {
      const fail = text => { back.querySelector('#al-error').innerHTML = `<div class="errbox">${esc(text)}</div>`; return false; };
      const address = back.querySelector('#al-address').value.trim(), app_password = back.querySelector('#al-password').value;
      if (!address || !app_password) return fail('The address and the app password are both needed.');
      try { saved = await api('PUT', '/alerts/account', { address, app_password }); } catch (e) { return fail(e.message); }
    },
  });
  if (ok && saved) toast(`Connected: ${saved.address}`);
  return ok && saved;
}

function summary(r) {
  const parts = SITES.map(s => r.by_source[s] ? `${r.by_source[s]} ${s}` : '').filter(Boolean);
  const head = r.new ? `${r.new} new job${r.new === 1 ? '' : 's'}${parts.length ? ` (${parts.join(' · ')})` : ''}`
    : r.mails ? `No new jobs in ${r.mails} new alert e-mail${r.mails === 1 ? '' : 's'}` : 'No new alert e-mails since the last fetch';
  const bad = Object.entries(r.unreadable || {}).filter(([, n]) => n);
  const ss = r.stepstone || {};
  return head + (r.archived ? ` · ${r.archived} job${r.archived === 1 ? '' : 's'} archived as stale${r.undone != null ? ` (undone: ${r.undone} back)` : ''}` : '') + (bad.length ? ` — ${bad.map(([s, n]) => `${n} ${s} e-mail${n === 1 ? '' : 's'} could not be read`).join(', ')}` : '')
    + (ss.unresolved ? ` — ${ss.unresolved} StepStone job${ss.unresolved === 1 ? '' : 's'} skipped (StepStone did not say which job the link means)` : '')
    + (ss.waiting ? ` — ${ss.waiting} more StepStone job${ss.waiting === 1 ? '' : 's'} wait: fetch again` : '');
}

let running = false;

export async function fetchNewJobs(button) {
  if (running) return;
  running = true;
  const buttons = [...document.querySelectorAll('[data-fetch-jobs]')];
  buttons.forEach(b => { b.disabled = true; b.dataset.label = b.innerHTML; b.innerHTML = '⏳<span> Reading alerts…</span>'; });
  try {
    const before = new Set(state.leads.map(l => l.id));
    let r;
    try { r = await api('POST', '/alerts/fetch'); }
    catch (e) {
      if (e.code === 'not_connected') { running = false; buttons.forEach(b => { b.disabled = false; b.innerHTML = b.dataset.label; }); if (await connectDialog()) return fetchNewJobs(button); return; }
      return toast(e.message);
    }
    await loadAll();
    state.justFetched = new Set(state.leads.filter(l => !before.has(l.id)).map(l => l.id));
    if (r.new) { state.F.sort = 'new'; if (!location.hash.startsWith('#/jobs')) location.hash = '#/jobs/all'; }
    document.dispatchEvent(new Event('jobhunt:leads'));
    toast(summary(r), r.archived ? { label: 'Undo', run: () => undoArchive(r) } : null);
  } finally {
    running = false;
    document.querySelectorAll('[data-fetch-jobs]').forEach(b => { b.disabled = false; if (b.dataset.label) b.innerHTML = b.dataset.label; });
  }
}

// Undo of the fetch's archiving: exactly the jobs it archived as stale come back.
async function undoArchive(r) {
  let done;
  try { done = await api('POST', '/alerts/undo-archive', { batch: r.archive_batch }); } catch (e) { return toast(e.message); }
  await loadAll();                // the meta too: the Archived view and Settings say it was undone
  document.dispatchEvent(new Event('jobhunt:leads'));
  toast(`${done.restored} job${done.restored === 1 ? '' : 's'} back in your lists`);
}

// Settings card
export async function alertsCard() {
  let a = { address: null, connected: false, last: null };
  try { a = await api('GET', '/alerts'); } catch { /* shown as not connected */ }
  const last = a.last ? `Last fetch ${esc((a.last.at || '').slice(0, 16).replace('T', ' '))}: ${esc(summary(a.last))}.` : 'Not fetched yet.';
  return `<div class="panel" id="alerts-card"><div class="tag">Job alerts</div>
    <p class="note">${a.connected ? `Connected: <b>${esc(a.address)}</b>. ${last}` : 'Not connected. “📬 Fetch new jobs” reads your LinkedIn, Indeed, Glassdoor and StepStone alert e-mails — read-only, no AI.'} Only the Gmail label <b>Job Alerts</b> is opened — never your inbox. StepStone alerts need their sender <code>info@jobagent.stepstone.de</code> in the Gmail filter of that label.</p>
    <div class="acts">${a.connected ? '<button class="btn" data-alerts="connect">Change…</button><button class="btn" data-alerts="disconnect">Disconnect</button>'
      : '<button class="btn pri" data-alerts="connect">Connect mailbox…</button>'}</div></div>`;
}

document.addEventListener('click', async e => {
  const undo = e.target.closest('[data-undo-batch]');
  if (undo) { undo.disabled = true; return undoArchive({ archive_batch: undo.dataset.undoBatch }); }
  const fetchBtn = e.target.closest('[data-fetch-jobs]');
  if (fetchBtn) { e.preventDefault(); return fetchNewJobs(fetchBtn); }
  const card = e.target.closest('[data-alerts]');
  if (!card) return;
  const mode = card.dataset.alerts;
  if (mode === 'connect') {
    const current = await api('GET', '/alerts').catch(() => ({}));
    if (!(await connectDialog(current))) return;
  } else if (mode === 'disconnect') {
    try { await api('DELETE', '/alerts/account'); toast('Disconnected — the app password was deleted'); } catch (err) { return toast(err.message); }
  }
  const host = document.querySelector('#alerts-card');
  if (host) host.outerHTML = await alertsCard();
});

// Sync panel (re-import the lead lists — added jobs and job alerts — optionally after a pull) and the "Add job" dialog.
import { $, ago, esc, toast } from './util.js';
import { api } from './api.js';
import { dialog } from './dialog.js';
import { CATEGORY, loadAll } from './state.js';

const LISTS = { berlin: 'Berlin list', remote: 'Remote list', alerts: 'Email alerts', app: 'Added here' };

function statusHtml(st, result) {
  const imp = st.last_import, lists = imp?.stats?.lists || {};
  const rows = Object.keys(LISTS).filter(k => lists[k]).map(k =>
    `<tr><td>${LISTS[k]}</td><td>${lists[k].rows}</td><td>${lists[k].new}</td><td>${lists[k].merged}</td><td>${lists[k].gone}</td></tr>`).join('');
  const pull = result?.pull || (st.git.last_pull ? { ...st.git.last_pull, old: true } : null);
  return `${st.error ? `<div class="errbox">${esc(st.error)}</div>` : ''}
    <p class="note">${imp ? `Last import ${esc(ago(imp.at))}${imp.pulled ? ' (after a pull)' : ''} · ${imp.stats.new} new lead${imp.stats.new === 1 ? '' : 's'}` : 'Not imported yet.'}</p>
    ${rows ? `<table class="mini"><tr><th>List</th><th>Rows</th><th>New</th><th>Merged</th><th>Gone</th></tr>${rows}</table>
      <p class="note">New = first seen in this import · Merged = the same job in another list · Gone = no longer in its list (kept if saved or applied).</p>` : ''}
    <p class="note">Email alerts: ${st.alerts.updated ? `last ingested on ${esc(st.alerts.updated)}` : 'no alerts file'}${st.alerts.seen != null ? ` · ${st.alerts.seen} alert jobs seen so far` : ''}.</p>
    ${pull ? `<div class="okbox ${pull.ok ? '' : 'warn'}">${pull.ok ? '✓ Pulled from GitHub' : 'The pull failed — the lists on this Mac were imported as they are'}${pull.old && pull.at ? ` (${esc(ago(pull.at))})` : ''}<pre class="gitout">${esc(pull.output || '')}</pre></div>` : ''}
    ${st.git.repo ? `<p class="note" id="sync-remote">${st.git.remote ? `Repository: <b>${esc(st.git.remote)}</b>` : 'The CV repo has no git remote — there is nothing to pull from.'}</p>` : '<p class="note">The CV repo is not a git repository, so there is nothing to pull.</p>'}
    <div class="acts" style="margin-top:12px"><button class="btn" data-sync="import">Import again</button>
      <button class="btn pri" data-sync="pull" ${st.git.repo ? '' : 'disabled'}>Pull from GitHub &amp; import</button></div>`;
}

export async function syncDialog() {
  let st;
  try { st = await api('GET', '/import/status'); } catch (e) { return toast(e.message); }
  const done = dialog({ title: 'Sync leads', body: `<div id="sync-body">${statusHtml(st, null)}</div>`, ok: 'Close', cancel: '' });
  const back = document.querySelector('.modal-back');
  back.addEventListener('click', async e => {
    const mode = e.target.dataset?.sync;
    if (!mode) return;
    back.querySelectorAll('[data-sync]').forEach(b => { b.disabled = true; });
    e.target.textContent = mode === 'pull' ? 'Pulling…' : 'Importing…';
    let result = null;
    try {
      result = await api('POST', '/import', { pull: mode === 'pull' });
      st = await api('GET', '/import/status');
      await loadAll();
      document.dispatchEvent(new Event('jobhunt:leads'));
    } catch (err) { toast(err.message); }
    const body = back.querySelector('#sync-body');
    if (body) body.innerHTML = statusHtml(st, result);
  });
  return done;
}

export async function addJobDialog(prefill = {}) {     // prefill: { url, posting } from the bookmarklet
  let created = null;
  const field = (id, label, attrs = '') => `<label class="wide">${label}<input class="inp" id="${id}" ${attrs}></label>`;
  const ok = await dialog({
    title: 'Add a job', ok: 'Add job',
    body: `${prefill.posting ? `<div class="okbox" style="margin-bottom:10px">The text you selected (${prefill.posting.length} characters) is stored as this job's posting.</div>` : ''}<p class="note">For a job you found yourself. It is written to <code>job_leads_app.md</code> in your CV repo; a job that is already in your lists is merged, not duplicated.</p>
      <div class="form" style="grid-template-columns:1fr 1fr">
        ${field('nj-url', 'Link to the posting', `type="url" placeholder="https://…" maxlength="2000" value="${esc(prefill.url || '')}"`)}
        <label>Company<input class="inp" id="nj-company" maxlength="200" required></label>
        <label>Category<select class="sel" id="nj-category">${Object.entries(CATEGORY).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join('')}</select></label>
        ${field('nj-title', 'Job title', 'maxlength="200" required')}
        ${field('nj-location', 'Location / hours', 'maxlength="200" placeholder="e.g. Berlin, hybrid; 20 h"')}
      </div><div id="nj-error"></div>`,
    onOk: async back => {
      const v = id => back.querySelector(id).value.trim();
      const body = { company: v('#nj-company'), title: v('#nj-title'), url: v('#nj-url'), category: v('#nj-category'), location: v('#nj-location') };
      const fail = text => { back.querySelector('#nj-error').innerHTML = `<div class="errbox">${esc(text)}</div>`; return false; };
      if (!body.company || !body.title) return fail('Company and job title are needed.');
      try { created = await api('POST', '/leads', body); } catch (e) { return fail(e.message); }
    },
  });
  if (!ok || !created) return;
  if (prefill.posting) {
    try { await api('PUT', `/leads/${created.lead.id}/posting`, { text: prefill.posting }); } catch (e) { toast(e.message); }
  }
  await loadAll();
  document.dispatchEvent(new Event('jobhunt:leads'));
  toast(prefill.posting ? 'Job added with its posting' : created.created ? 'Job added — paste its posting next' : 'That job was already in your lists — opened it');
  location.hash = `#/lead/${created.lead.id}/posting`;
}

document.addEventListener('click', e => {
  if (e.target.closest('#sync-open')) { e.preventDefault(); syncDialog(); }
  if (e.target.closest('[data-add-job]')) { e.preventDefault(); addJobDialog(); }
});

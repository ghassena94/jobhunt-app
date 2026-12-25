// The "Add job" dialog: a job found outside the alerts goes straight into the app.
import { esc, toast } from './util.js';
import { api } from './api.js';
import { dialog } from './dialog.js';
import { groups, loadAll, targets } from './state.js';

export async function addJobDialog(prefill = {}) {     // prefill: { url, posting } from the bookmarklet
  let created = null;
  const field = (id, label, attrs = '') => `<label class="wide">${label}<input class="inp" id="${id}" ${attrs}></label>`;
  const ok = await dialog({
    title: 'Add a job', ok: 'Add job',
    body: `${prefill.posting ? `<div class="okbox" style="margin-bottom:10px">The text you selected (${prefill.posting.length} characters) is stored as this job's posting.</div>` : ''}<p class="note">For a job you found yourself. A job JobHunt already has (same link, or same company and title) is opened, not added twice.</p>
      <div class="form" style="grid-template-columns:1fr 1fr">
        ${field('nj-url', 'Link to the posting', `type="url" placeholder="https://…" maxlength="2000" value="${esc(prefill.url || '')}"`)}
        <label>Company<input class="inp" id="nj-company" maxlength="200" required></label>
        <label ${targets().length ? '' : 'hidden'}>Target<select class="sel" id="nj-category"><option value="">Sort by its title</option>${groups().map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join('')}</select></label>
        ${field('nj-title', 'Job title', 'maxlength="200" required')}
        ${field('nj-location', 'Location / hours', 'maxlength="200" placeholder="e.g. your city, hybrid; 20 h"')}
      </div><div id="nj-error"></div>`,
    onOk: async back => {
      const v = id => back.querySelector(id).value.trim();
      const body = { company: v('#nj-company'), title: v('#nj-title'), url: v('#nj-url'), category: v('#nj-category') || null, location: v('#nj-location') };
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
  toast(prefill.posting ? 'Job added with its posting' : created.created ? 'Job added — paste its posting next' : 'You already have that job — opened it');
  location.hash = `#/lead/${created.lead.id}/posting`;
}

document.addEventListener('click', e => {
  if (e.target.closest('[data-add-job]')) { e.preventDefault(); addJobDialog(); }
});

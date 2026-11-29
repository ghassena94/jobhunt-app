// Commit & push: show exactly which files would be published, publish only after a confirmation.
import { esc, toast } from './util.js';
import { act, api } from './api.js';
import { dialog } from './dialog.js';

export async function publishDialog(leadId) {
  const st = await act(api('GET', `/git/status${leadId ? `?lead_id=${leadId}` : ''}`));
  if (!st) return null;
  if (!st.repo) { await dialog({ title: 'Commit & push', body: `<p class="note">${esc(st.detail || 'The CV repo is not a git repository.')}</p>`, ok: 'Close', cancel: '' }); return null; }
  if (st.detail) { await dialog({ title: 'Commit & push', body: `<pre class="gitout">${esc(st.detail)}</pre>`, ok: 'Close', cancel: '' }); return null; }
  if (!st.files.length && !st.unpushed) { toast('Nothing to publish — everything from JobHunt is already committed'); return null; }
  // T85: which repository — the one line that matters after a rename
  const where = st.remote ? `<b id="pub-remote">${esc(st.remote)}</b>` : 'GitHub';
  const files = st.files.length
    ? `<p>These ${st.files.length} file${st.files.length > 1 ? 's' : ''} will be committed as <b>“${esc(st.message)}”</b> and pushed to ${where}:</p>
       <ul class="files">${st.files.map(f => `<li>${esc(f)}</li>`).join('')}</ul>`
    : `<p>${st.unpushed} earlier commit${st.unpushed > 1 ? 's are' : ' is'} waiting to be pushed to ${where}.</p>`;
  let result = null;
  const ok = await dialog({
    title: 'Commit & push to GitHub', ok: 'Commit & push',
    body: `${files}<p class="note">Runs <code>git pull --ff-only</code>, <code>add</code> (only these files), <code>commit</code>, <code>push</code>. Other changes in the CV repo stay untouched. If a step fails, nothing further happens.</p><div id="pub-error"></div>`,
    onOk: async back => {
      try {
        result = await api('POST', '/git/commit-push', { lead_id: leadId || null });
      } catch (e) {
        back.querySelector('#pub-error').innerHTML = `<div class="errbox"><b>Not published</b><pre>${esc(e.message)}</pre></div>`;
        return false;
      }
    },
  });
  if (!ok || !result) return null;
  toast(result.pushed ? result.reminder : result.detail);
  return result.pushed ? result : null;
}

// T186: archive a job — no longer available, not for me, or a reason in the user's words — and restore it.
import { esc, toast } from './util.js';
import { act } from './api.js';
import { dialog } from './dialog.js';
import { patchLead } from './state.js';

export const REASON = { gone: 'No longer available', not_for_me: 'Not for me', other: 'Other reason' };

export function archivedLine(j) {
  if (!j.hidden) return '';
  const why = REASON[j.archive_reason] || 'Archived';
  return `<span class="chip archived" title="${esc(j.archive_note || '')}">🗄 ${esc(why)}${j.archived_on ? ` · ${esc(j.archived_on)}` : ''}</span>`;
}

// Returns the changed lead, or null when the user cancelled.
export async function toggleArchive(lead) {
  if (lead.hidden) {
    const r = await act(patchLead(lead.id, { hidden: false }));
    if (r) toast('Restored — the job is back in your lists');
    return r;
  }
  const body = `<p>${esc(lead.title)} · ${esc(lead.company)}</p>
    <div style="display:grid;gap:6px;margin:8px 0">
      ${Object.entries(REASON).map(([k, label], i) => `<label class="ctlrow" style="cursor:pointer"><input type="radio" name="arch-why" value="${k}" ${i === 0 ? 'checked' : ''}> <span>${label}</span></label>`).join('')}
    </div>
    <input id="arch-note" class="inp" maxlength="300" placeholder="Note (optional) — e.g. “sales role”, “posting removed”" style="width:100%">
    <p class="note">Archived jobs leave Today, the five and the lists. Nothing is deleted: “Archived” in Jobs shows them, and Restore brings one back.</p>`;
  let patch = null;
  const ok = await dialog({ title: 'Archive this job', body, ok: 'Archive', onOk: back => {
    patch = { hidden: true, archive_reason: back.querySelector('input[name="arch-why"]:checked')?.value || 'other',
              archive_note: back.querySelector('#arch-note').value.trim() };
  } });
  if (ok !== true || !patch) return null;
  const r = await act(patchLead(lead.id, patch));
  if (r) toast(`Archived — ${REASON[patch.archive_reason].toLowerCase()}`);
  return r;
}

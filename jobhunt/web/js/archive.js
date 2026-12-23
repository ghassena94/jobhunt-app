// Archive a job — no longer available, not for me, or a reason in the user's words — and restore it.
import { esc, toast } from './util.js';
import { act } from './api.js';
import { dialog } from './dialog.js';
import { patchLead, state } from './state.js';

export const REASON = { gone: 'No longer available', not_for_me: 'Not for me', other: 'Other reason' };
// What the app archives by itself: no alert for more than 60 days and never touched
export const ALL_REASONS = { stale: 'Stale', ...REASON };

// One button that says the state — "Archive", or amber "🗄 Archived · <reason>" that turns into "↩ Restore" on hover.
export function archiveButton(j, { short = false } = {}) {
  if (!j.hidden) return `<button class="btn arch" data-hide="${j.id}" title="No longer available, or not for you">Archive</button>`;
  const why = ALL_REASONS[j.archive_reason];
  const tip = [why ? `Archived: ${why}` : 'Archived', j.archived_on ? `since ${j.archived_on}` : '', j.archive_note ? `— ${j.archive_note}` : '', '· click to restore'].filter(Boolean).join(' ');
  return `<button class="btn arch on" data-hide="${j.id}" aria-pressed="true" title="${esc(tip)}"><span class="arch-state">Archived${why && !short ? ` · ${esc(why)}` : ''}</span><span class="arch-undo">↩ Restore</span></button>`;
}

// Every button and card of this job on the page shows the new state at once — no re-render, the card stays where it is.
export function showArchiveState(lead) {
  document.querySelectorAll(`[data-hide="${lead.id}"]`).forEach(b => { b.outerHTML = archiveButton(lead, { short: !!b.closest('.card') }); });
  const count = document.querySelector('#n-archived');
  if (count) count.textContent = state.leads.filter(l => l.hidden).length || '';
  document.querySelectorAll(`.card[data-lead="${lead.id}"]`).forEach(c => c.classList.toggle('is-hidden', !!lead.hidden));
}

export function archivedLine(j) {
  if (!j.hidden) return '';
  const why = ALL_REASONS[j.archive_reason] || 'Archived';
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
    <p class="note">Archived jobs leave Today and the lists. Nothing is deleted: “Archived” in the sidebar shows them, and Restore brings one back.</p>`;
  let patch = null;
  const ok = await dialog({ title: 'Archive this job', body, ok: 'Archive', onOk: back => {
    patch = { hidden: true, archive_reason: back.querySelector('input[name="arch-why"]:checked')?.value || 'other',
              archive_note: back.querySelector('#arch-note').value.trim() };
  } });
  if (ok !== true || !patch) return null;
  const r = await act(patchLead(lead.id, patch));
  if (r) toast(`Archived — ${REASON[patch.archive_reason].toLowerCase()}. Click the button again to restore.`);
  return r;
}

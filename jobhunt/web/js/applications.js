// The one way the page changes an Application. A second application to one company is asked about
// once: the server answers 409 `already_applied`, naming the other one; "yes" repeats the request.
// A rejection needs its Rejection stage: the server answers 422 `rejection_stage_needed`, the page asks
// "before any interview, or after one?" and repeats the request with the answer.
import { esc, toast } from './util.js';
import { act, api } from './api.js';
import { dialog } from './dialog.js';
import { state } from './state.js';
import { celebrate } from './motion.js';

export const REJECTION_STAGE = { before_interview: 'before any interview', after_interview: 'after an interview' };

export async function askRejectionStage(leadId) {
  const had = state.applications.find(a => a.lead_id === Number(leadId));
  const after = !!had && (['interview', 'offer'].includes(had.status) || !!had.interview);
  const body = `<div style="display:grid;gap:6px;margin:4px 0">${Object.entries(REJECTION_STAGE).map(([k, label]) =>
    `<label class="ctlrow" style="cursor:pointer"><input type="radio" name="rej-stage" value="${k}" ${(k === 'after_interview') === after ? 'checked' : ''}> <span>Rejected ${label}</span></label>`).join('')}</div>
    <p class="note">Counted on the Pipeline, so you can see whether your CVs get you to interviews.</p>`;
  let stage = null;
  const ok = await dialog({ title: 'Where were you rejected?', body, ok: 'Mark rejected',
                            onOk: back => { stage = back.querySelector('input[name="rej-stage"]:checked')?.value || null; } });
  return ok === true ? stage : null;
}

// Confetti when this change sent the application or brought the offer — not when only a date or a note changed.
function cheer(leadId, r) {
  const was = state.applications.find(a => a.lead_id === Number(leadId))?.status, now = r?.application?.status;
  if (now !== was && (now === 'offer' || (now === 'applied' && (!was || was === 'to-apply')))) celebrate(now === 'offer');
  return r;
}

export async function putApplication(leadId, body) {
  const path = `/leads/${leadId}/application`;
  try {
    return cheer(leadId, await api('PUT', path, body));
  } catch (e) {
    if (e.code === 'rejection_stage_needed') {
      const stage = await askRejectionStage(leadId);
      if (stage) return putApplication(leadId, { ...body, rejection_stage: stage });
      toast('Not changed');
      return null;
    }
    if (e.code !== 'already_applied') { if (e.code !== 'offline') toast(e.message); return null; }
    const ok = await dialog({ title: 'A second application at this company?', ok: 'Yes, apply here too', cancel: 'No, leave it',
                              body: `<p id="twice">${esc(e.message)}</p><p class="note">Two applications at one company are fine when they are meant — recruiters see both.</p>` });
    return ok ? cheer(leadId, await act(api('PUT', path, { ...body, confirm_duplicate: true }))) : null;
  }
}

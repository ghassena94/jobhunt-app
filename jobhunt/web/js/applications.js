// The one way the page changes an Application. A second application to one company is asked about
// once (T43): the server answers 409 `already_applied`, naming the other one; "yes" repeats the request.
import { esc, toast } from './util.js';
import { act, api } from './api.js';
import { dialog } from './dialog.js';

export async function putApplication(leadId, body) {
  const path = `/leads/${leadId}/application`;
  try {
    return await api('PUT', path, body);
  } catch (e) {
    if (e.code !== 'already_applied') { if (e.code !== 'offline') toast(e.message); return null; }
    const ok = await dialog({ title: 'A second application at this company?', ok: 'Yes, apply here too', cancel: 'No, leave it',
                              body: `<p id="twice">${esc(e.message)}</p><p class="note">Two applications at one company are fine when they are meant — recruiters see both.</p>` });
    return ok ? act(api('PUT', path, { ...body, confirm_duplicate: true })) : null;
  }
}

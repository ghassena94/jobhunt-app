// T104 — "Add to my bullet bank": the user reads and edits the bullet, sees the change to master_cv.tex as a
// diff, and only the second click writes it. Nothing is sent to an AI; nothing is committed.
import { esc, toast } from './util.js';
import { act, api } from './api.js';
import { dialog } from './dialog.js';

const SECTION = { education: 'Education', work: 'Work', projects: 'Projects' };

export function diffHtml(diff) {
  return diff.split('\n').filter(l => !l.startsWith('---') && !l.startsWith('+++')).map(l =>
    `<span class="${l.startsWith('+') ? 'dadd' : l.startsWith('-') ? 'ddel' : l.startsWith('@@') ? 'dat' : ''}">${esc(l)}</span>`).join('\n');
}

// Resolves with the added bullet ({bullet_id, entry_id, text, …}) or null. `start`: {entry_id, text} to begin with.
export async function bankDialog(start = {}) {
  const listed = await act(api('GET', '/bank/entries'));
  if (!listed) return null;
  let draft = { entry_id: start.entry_id || listed.entries[0]?.id || '', text: start.text || '' };
  for (;;) {
    let preview = null;
    const first = await dialog({
      title: 'Add to my bullet bank', ok: 'Preview the change', cancel: 'Cancel',
      body: `<p class="note">Your bullet bank (<code>master_cv.tex</code>) is the only source of facts for every CV, letter and answer. Read the bullet, make it exactly true, and choose where it belongs. <b>**two asterisks**</b> make bold.</p>
        <label class="note" for="bank-entry">Entry</label>
        <select class="sel" id="bank-entry" style="width:100%">${listed.entries.map(e => `<option value="${esc(e.id)}" ${e.id === draft.entry_id ? 'selected' : ''}>${esc(SECTION[e.section] || e.section)} — ${esc(e.title)}${e.subtitle ? ` · ${esc(e.subtitle)}` : ''}</option>`).join('')}</select>
        <label class="note" for="bank-text" style="display:block;margin-top:10px">Bullet <span id="bank-count"></span></label>
        <textarea class="ta" id="bank-text" maxlength="300" placeholder="One bullet, in your own words — what you did, with what, and the result">${esc(draft.text)}</textarea>
        <p class="note">Nothing is written yet: the next step shows the exact change.</p>`,
      onOk: async back => {
        draft = { entry_id: back.querySelector('#bank-entry').value, text: back.querySelector('#bank-text').value };
        preview = await act(api('POST', '/bank/bullets/preview', draft));
        return !!preview;
      },
    });
    if (!first || !preview) return null;
    const second = await dialog({
      title: 'This is added to master_cv.tex', ok: 'Add to bank', cancel: 'Cancel', extra: 'Edit again',
      body: `<p class="note">Into <b>${esc(preview.entry)}</b> — one line, nothing else changes:</p>
        <pre class="diff" id="bank-diff">${diffHtml(preview.diff)}</pre>
        <p class="note">The file is changed on this Mac only. <b>Commit &amp; push</b> will offer <code>master_cv.tex</code> the next time — nothing leaves this Mac before that.</p>`,
    });
    if (second === 'extra') continue;
    if (!second) return null;
    const added = await act(api('POST', '/bank/bullets', start.version_id ? { ...draft, version_id: start.version_id, proposed_id: start.proposed_id } : draft));
    if (!added) return null;
    toast('Added to your bullet bank — every CV from now on can use it');
    return added;
  }
}

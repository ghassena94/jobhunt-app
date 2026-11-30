// T63 — the language a document will be written in, shown before a request is spent. The server decides
// (jobhunt/language.py, one rule for CV, letter, answers, prep and follow-up); this file only shows it.
import { $, esc } from './util.js';
import { api } from './api.js';

const TITLE = 'One rule for the CV, the letter, the answers, the prep sheet and the follow-up: the EN / DE button, else a comment that asks for a language, else (for everything that goes out with a CV) the language of the CV this job already has, else your default in Settings, else the language of the posting.';

// T70: the letter, the answers, the prep sheet and the follow-up follow the job's CV; only the CV tab asks for a CV.
const isDocument = key => key !== 'cvLanguageView';

// `key`: where ctx keeps the answer for the comment typed so far (the comment can ask for a language).
// `label`: what the line is about — on the CV tab, once a CV exists, the NEXT one ("A new CV would be in"): the CV
// shown says its own language itself, so the page never states two languages for one version (T137).
export function languageNote(ctx, key, asked = 'auto', id = '', label = '') {
  label = label || ctx[key + 'Label'] || 'Language';
  const v = (asked === 'auto' && ctx[key]) || ctx.detail?.language?.[isDocument(key) ? 'documents' : 'choices']?.[asked];
  if (!v) return '';
  const [name, ...why] = v.text.split(' — ');
  return `<p class="note langline" ${id ? `id="${id}"` : ''} title="${esc(TITLE)}">${esc(label)}: <b>${esc(name)}</b>${why.length ? ` — ${esc(why.join(' — '))}` : ''}</p>`;
}

// After typing a comment: ask what Auto means now, and change only the line (a re-render would take the
// button away from under a click).
const timers = {};
export function commentChanged(ctx, key, comment, asked, id) {
  clearTimeout(timers[key]);
  timers[key] = setTimeout(async () => {
    const leadId = ctx.leadId;
    let v = null;
    if (comment.trim()) {
      try { v = await api('GET', `/leads/${leadId}/language?asked=auto&comment=${encodeURIComponent(comment.slice(0, 2000))}${isDocument(key) ? '&document=true' : ''}`); } catch { v = null; }
    }
    if (ctx.leadId !== leadId) return;
    ctx[key] = v;
    const line = $('#' + id);
    if (line) line.outerHTML = languageNote(ctx, key, asked(), id);
  }, 350);
}

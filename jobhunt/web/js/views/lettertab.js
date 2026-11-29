// Cover letter tab — the AI writes it from the bullet bank and the posting, the fact check removes
// what the bank does not state, the user edits. Plain text; every string is escaped.
import { $, esc, factsNote, toast } from '../util.js';
import { act, api } from '../api.js';
import { state } from '../state.js';

const lang = ctx => ctx.letterLanguage || 'auto';
const words = text => (text.trim().match(/\S+/g) || []).length;

function findingsBox(letter) {
  const f = letter.findings || [];
  if (!f.length) return '<div class="okbox">✓ Every number and tool in this letter is in your bullet bank.</div>';
  const removed = f.filter(x => x.action === 'removed').length;
  const toRead = f.filter(x => x.rule === 'experience').length;
  if (toRead && !letter.edited) return `<div class="okbox warn">${[removed ? `The fact check removed ${removed} unsupported claim${removed > 1 ? 's' : ''} — a sentence may be missing.` : '',
      `${toRead} sentence${toRead > 1 ? 's present' : ' presents'} a course or skill word as experience — read ${toRead > 1 ? 'them' : 'it'} before you send the letter.`].filter(Boolean).join(' ')}</div>
    <ul class="findings" style="margin-top:10px">${f.map(x => `<li class="${esc(x.severity)}"><span class="st ${esc(x.action)}">${esc(x.action)}</span> <b>${esc(x.rule)}</b> · ${esc(x.where)}
      <div>${esc(x.message)}</div></li>`).join('')}</ul>`;
  return `<div class="okbox warn">${removed
      ? `The fact check removed ${removed === f.length ? '' : `${removed} of `}${f.length} unsupported claim${f.length > 1 ? 's' : ''} — read the letter once, a sentence may be missing.`
      : `${f.length} thing${f.length > 1 ? 's' : ''} in your text ${f.length > 1 ? 'are' : 'is'} not in your bullet bank. Your edit is kept — check it before you send it.`}</div>
    <ul class="findings" style="margin-top:10px">${f.map(x => `<li class="${esc(x.severity)}"><span class="st ${esc(x.action)}">${esc(x.action)}</span> <b>${esc(x.rule)}</b> · ${esc(x.where)}
      <div>${esc(x.message)}</div></li>`).join('')}</ul>`;
}

export function renderLetterTab(body, ctx) {
  const letter = ctx.detail.docs?.cover_letter, lead = ctx.detail.lead, app = ctx.detail.application;
  const connected = !!state.meta?.provider?.connected;
  const text = ctx.letterDraft ?? (letter ? letter.text : '');
  const dirty = !!letter && ctx.letterDraft != null && ctx.letterDraft.trim() !== letter.text;
  const canWrite = connected && !ctx.lettering;
  const hint = !connected ? '<p class="note amber">Connect an AI in <a href="#/settings">Settings</a> to have the letter written — or type your own on the left.</p>'
    : !ctx.detail.posting ? `<p class="note amber">No posting yet — the letter is written from the job title only. <a href="#/lead/${lead.id}/posting">Paste the posting</a> for a better one.</p>` : '';
  const saved = letter?.saved_path && !dirty;
  body.innerHTML = `<div class="studio letter">
    <div class="panel">
      <div class="tag">Cover letter${letter ? ` · ${esc(letter.language === 'de' ? 'German' : 'English')} · ${words(text)} words` : ''}</div>
      <textarea id="letter-text" class="ta tall" placeholder="No letter yet. Press “Write letter” — or type your own here.">${esc(text)}</textarea>
      <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
        <button class="btn ${dirty || (!letter && text.trim()) ? 'pri' : ''}" id="letter-keep" ${dirty || (!letter && text.trim()) ? '' : 'disabled'}>Save edits</button>
        <button class="btn" id="letter-copy" ${text.trim() ? '' : 'disabled'}>Copy</button>
        <button class="btn ${letter && app?.folder && !saved ? 'pri' : ''}" id="letter-save" ${text.trim() && app?.folder ? '' : 'disabled'}>Save next to the CV</button>
        <span class="note">${saved ? `Saved: <code>application_cvs/${esc(letter.saved_path)}</code>`
          : app?.folder ? 'Not in the application folder yet.' : `<a href="#/lead/${lead.id}/cv">Save a CV to applications</a> first — the letter goes into the same folder.`}</span>
      </div>
    </div>
    <div class="side2">
      <div class="panel">
        <div class="tag">Write letter</div>
        ${hint}
        <textarea id="letter-comment" class="ta" placeholder='Optional — e.g. "mention I can start in January", "address it to Ms Weber"'>${esc(ctx.letterComment || '')}</textarea>
        <div class="ctlrow">
          <div class="fgroup" title="Language of the letter. Auto: the language of the posting.">${[['auto', 'Auto'], ['en', 'EN'], ['de', 'DE']].map(([k, label]) => `<button class="f ${k === lang(ctx) ? 'on' : ''}" data-letter-lang="${k}">${label}</button>`).join('')}</div>
          <button class="btn pri big" id="letter-write" ${canWrite ? '' : 'disabled'}>${ctx.lettering ? 'Writing…' : letter ? 'Write again' : 'Write letter'}</button>
        </div>
        ${letter && !ctx.lettering ? '<p class="note">“Write again” replaces the text on the left.</p>' : ''}
        ${ctx.letterError ? `<div class="errbox">${esc(ctx.letterError)}</div>` : ''}
        ${letter?.model ? `<p class="note">${esc(letter.model)} · ${esc((letter.created_at || '').slice(0, 10))}${letter.edited ? ' · edited by you' : ''}</p>` : ''}
      </div>
      ${letter ? `<div class="panel"><div class="tag">Fact check</div>${findingsBox(letter)}${letter.edited ? '' : factsNote(letter)}</div>` : ''}
      <div class="panel"><p class="note" style="margin:0">Facts come only from your bullet bank: a sentence with a number or a tool that is not in <code>master_cv.tex</code> is removed. The letter is plain text for an e-mail or an application form.</p></div>
    </div></div>`;
}

async function keep(ctx) {
  const text = (ctx.letterDraft ?? '').trim();
  if (!text) { toast('The letter is empty'); return null; }
  const r = await act(api('PUT', `/leads/${ctx.leadId}/cover-letter`, { text }));
  if (!r) return null;
  ctx.detail.docs.cover_letter = r.cover_letter;
  ctx.letterDraft = null;
  return r.cover_letter;
}

export async function letterClick(e, ctx, rerender) {
  const t = e.target.closest('[data-letter-lang],#letter-write,#letter-keep,#letter-copy,#letter-save');
  if (!t) return false;
  if (t.dataset.letterLang) { ctx.letterLanguage = t.dataset.letterLang; rerender(); return true; }
  const current = ctx.detail.docs.cover_letter;
  const dirty = ctx.letterDraft != null && ctx.letterDraft.trim() !== (current?.text ?? '');
  if (t.id === 'letter-copy') {
    try { await navigator.clipboard.writeText($('#letter-text').value); toast('Letter copied'); }
    catch { $('#letter-text').select(); toast('Press ⌘C to copy'); }
    return true;
  }
  if (t.id === 'letter-keep') {
    if (await keep(ctx)) toast('Edits saved');
    rerender();
    return true;
  }
  if (t.id === 'letter-save') {
    if (dirty && !await keep(ctx)) return true;
    const r = await act(api('POST', `/leads/${ctx.leadId}/cover-letter/save`, {}));
    if (r) { ctx.detail.docs.cover_letter = r.cover_letter; toast(`Saved to application_cvs/${r.cover_letter.saved_path}`); }
    rerender();
    return true;
  }
  if (t.id === 'letter-write') {
    if (dirty && !window.confirm('Replace the letter? Your unsaved edits are lost.')) return true;
    const leadId = ctx.leadId;
    Object.assign(ctx, { lettering: true, letterError: '' });
    rerender();
    let r = null, error = '';
    try { r = await api('POST', `/leads/${leadId}/cover-letter`, { comment: ctx.letterComment || '', language: lang(ctx) }); }
    catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return true;
    Object.assign(ctx, { lettering: false, letterError: error });
    if (r) { ctx.detail.docs.cover_letter = r.cover_letter; ctx.letterDraft = null; toast('Cover letter ready'); }
    rerender();
    return true;
  }
  return false;
}

export function letterInput(e, ctx) {
  if (e.target.id === 'letter-text') {
    const was = $('#letter-keep')?.disabled;
    ctx.letterDraft = e.target.value;
    const letter = ctx.detail.docs?.cover_letter;
    const dirty = letter ? e.target.value.trim() !== letter.text : !!e.target.value.trim();
    const keepBtn = $('#letter-keep');
    if (keepBtn && was === dirty) { keepBtn.disabled = !dirty; keepBtn.classList.toggle('pri', dirty); }
    const copy = $('#letter-copy');
    if (copy) copy.disabled = !e.target.value.trim();
  }
  if (e.target.id === 'letter-comment') ctx.letterComment = e.target.value;
}

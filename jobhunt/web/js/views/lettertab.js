// Cover letter tab — the AI writes it from the bullet bank and the posting, the fact check removes
// what the bank does not state, the user edits. Plain text; every string is escaped.
import { commentChanged, languageNote } from '../language.js';
import { newTicks, refreshTicks, sendable, tickBox, tickEvent } from '../ticks.js';
import { $, esc, factCheckBox, factsNote, revealButton, toast } from '../util.js';
import { act, api } from '../api.js';
import { confirmDialog } from '../dialog.js';
import { state } from '../state.js';

const lang = ctx => ctx.letterLanguage || 'auto';

// T63: a letter in another language than the newest CV of the job is almost never meant. Since T70 Auto follows
// the CV, so this shows only when the button or the comment asks for the other language.
function cvLanguageWarning(ctx) {
  const cv = ctx.detail.versions?.[ctx.detail.versions.length - 1];
  const v = (lang(ctx) === 'auto' && ctx.letterLanguageView) || ctx.detail.language?.documents?.[lang(ctx)];
  if (!cv || !v || cv.language === v.language) return '';
  return `<p class="note amber">⚠ Your CV v${esc(cv.n)} for this job is ${cv.language === 'de' ? 'German' : 'English'} — choose Auto or ${cv.language === 'de' ? 'DE' : 'EN'} here for a letter in the same language.</p>`;
}
const words = text => (text.trim().match(/\S+/g) || []).length;

// T69 — the letter as the PDF a portal wants: in the CV's design, one page, under the name a recruiter files it by.
function pdfPanel(ctx, letter, dirty) {
  const up = ctx.detail.upload || {}, pdf = letter.pdf, lead = ctx.detail.lead;
  const recipient = ctx.recipientDraft ?? (letter.recipient ?? (up.recipient || []).join('\n'));
  const marks = !pdf ? '' : `<span class="ok1 ${pdf.one_page ? '' : 'bad'}" title="${esc(pdf.layout)}">${pdf.one_page ? '1 page ✓' : `${esc(pdf.pages)} pages — shorten the letter`}</span>
      <span class="ok1 ${pdf.ats?.ok ? '' : 'bad'}" title="The PDF's text was read back like a CV's: every line, umlauts and ß, your name at the top, your e-mail address.">${pdf.ats?.ok ? 'text readable ✓' : 'text not readable — see below'}</span>`;
  const wide = pdf?.margin || [];
  const marginMark = !wide.length ? '' : `<span class="ok1 bad" title="TeX could not break a word of the letter: it is printed past the right margin.">${wide.length === 1 ? 'a line runs' : `${wide.length} lines run`} out of the margin — see below</span>`;
  const marginList = !wide.length ? '' : `<ul class="findings" id="letter-margin">${wide.map(f => `<li class="warning"><b>margin</b><div>${esc(f.message)}${f.excerpt ? ` — “${esc(f.excerpt)}”` : ''}</div></li>`).join('')}</ul>`;
  const problems = pdf && !pdf.ats?.ok ? `<ul class="findings">${(pdf.ats.findings || []).filter(f => f.severity === 'error').map(f => `<li class="error"><b>${esc(f.rule)}</b><div>${esc(f.message)}${f.excerpt ? ` — “${esc(f.excerpt)}”` : ''}</div></li>`).join('')}</ul>` : '';
  const both = up.cv_version_id ? '' : 'disabled title="Make a CV for this job first"';
  return `<div class="panel" id="letter-pdf-panel">
      <div class="tag">PDF for the upload${pdf ? ` · ${esc(pdf.layout)}` : ''}</div>
      <label class="note" for="letter-recipient">Recipient — printed above the date${letter.recipient ? '' : (up.recipient || []).length > 1 ? ' (address found in the posting)' : ''}</label>
      <textarea id="letter-recipient" class="ta recipient" rows="4" placeholder="Company&#10;Street and number&#10;Postcode Town">${esc(recipient)}</textarea>
      <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
        <button class="btn ${pdf && !dirty ? '' : 'pri'}" id="letter-pdf" ${ctx.pdfing ? 'disabled' : ''}>${ctx.pdfing ? 'Making…' : pdf ? 'Make PDF again' : 'Make PDF'}</button>
        ${marks}${marginMark}
        <span class="vacts"><button class="btn ${pdf && !dirty && up.cv_version_id ? 'pri' : ''}" id="letter-both" ${both} title="Makes the PDF if the letter has changed, then downloads the CV and the letter under these names.">Download both</button></span>
      </div>
      <p class="note upfiles">Your files: <a href="/api/leads/${lead.id}/cover-letter/pdf?download=1" download><code>${esc(pdf?.filename || up.letter)}</code></a>${up.cv_version_id ? ` · <a href="/api/leads/${lead.id}/upload/cv.pdf" download><code>${esc(up.cv)}</code></a>` : ` · <span class="dim">${esc(up.cv)} — no CV yet</span>`}</p>
      ${ctx.pdfError ? `<div class="errbox">${esc(ctx.pdfError)}</div>` : ''}${problems}${marginList}
      ${pdf ? `<iframe class="pdf letterpdf" title="Cover letter preview" src="/api/leads/${lead.id}/cover-letter/pdf?v=${esc(pdf.digest)}#toolbar=0&amp;navpanes=0&amp;view=FitH"></iframe>`
        : '<p class="note">Same header and fonts as your CV, the date and a subject line in the letter’s language, one page. Nothing is sent to an AI for it.</p>'}
    </div>`;
}

const findingsBox = letter => factCheckBox(letter.findings, 'Every number, tool and title in this letter is in your bullet bank.', 'you send it', true);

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
    <div class="side2"><div class="panel">
      <div class="tag">Cover letter${letter ? ` · ${esc(letter.language === 'de' ? 'German' : 'English')} · ${words(text)} words` : ''}</div>
      <textarea id="letter-text" class="ta tall" placeholder="No letter yet. Press “Write letter” — or type your own here.">${esc(text)}</textarea>
      <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
        <button class="btn ${dirty || (!letter && text.trim()) ? 'pri' : ''}" id="letter-keep" ${dirty || (!letter && text.trim()) ? '' : 'disabled'}>Save edits</button>
        <button class="btn" id="letter-copy" ${text.trim() ? '' : 'disabled'}>Copy</button>
        <button class="btn ${letter && app?.folder && !saved ? 'pri' : ''}" id="letter-save" ${text.trim() && app?.folder ? '' : 'disabled'} title="Writes cover_letter.md, cover_letter.tex and the PDF under its upload name into the application folder. Nothing is committed.">Save next to the CV</button>
        <span class="note">${saved ? `Saved: <code>application_cvs/${esc(letter.saved_pdf || letter.saved_path)}</code> ${revealButton(letter.saved_pdf || letter.saved_path)}`
          : app?.folder ? 'Not in the application folder yet.' : `<a href="#/lead/${lead.id}/cv">Save a CV to applications</a> first — the letter goes into the same folder.`}</span>
      </div>
    </div>${letter ? pdfPanel(ctx, letter, dirty) : `<div class="panel" id="letter-pdf-later"><div class="tag">PDF for the upload</div>
      <p class="note">Comes after the text: once a letter is written (“Write letter” on the right) or typed and saved, this box sets it as a one-page PDF in your CV’s design — Recipient, <b>Make PDF</b>, <b>Download both</b>.</p></div>`}</div>
    <div class="side2">
      <div class="panel">
        <div class="tag">Write letter</div>
        ${hint}
        <textarea id="letter-comment" class="ta" placeholder='Optional — e.g. "mention I can start in January", "address it to Ms Weber"'>${esc(ctx.letterComment || '')}</textarea>
        ${tickBox('letter-comment-ticks', ctx.letterTicks = ctx.letterTicks || newTicks(), 'letter')}
        <div class="ctlrow">
          <div class="fgroup" title="Language of the letter. Auto: the language of the CV this job has, else the same rule as for the CV — the line below says which.">${[['auto', 'Auto'], ['en', 'EN'], ['de', 'DE']].map(([k, label]) => `<button class="f ${k === lang(ctx) ? 'on' : ''}" data-letter-lang="${k}">${label}</button>`).join('')}</div>
          <button class="btn pri big" id="letter-write" ${canWrite ? '' : 'disabled'}>${ctx.lettering ? 'Writing…' : letter ? 'Write again' : 'Write letter'}</button>
        </div>
        ${languageNote(ctx, 'letterLanguageView', lang(ctx), 'letter-lang-line')}${cvLanguageWarning(ctx)}
        ${letter && !ctx.lettering ? '<p class="note">“Write again” replaces the text on the left.</p>' : ''}
        ${ctx.letterError ? `<div class="errbox">${esc(ctx.letterError)}</div>` : ''}
        ${letter?.model ? `<p class="note">${esc(letter.model)} · ${esc((letter.created_at || '').slice(0, 10))}${letter.edited ? ' · edited by you' : ''}</p>` : ''}
      </div>
      ${letter ? `<div class="panel"><div class="tag">Fact check</div>${findingsBox(letter)}${letter.edited ? '' : factsNote(letter)}</div>` : ''}
      <div class="panel"><p class="note" style="margin:0">Facts come only from your bullet bank: a sentence with a number (also “ten years”), a tool, a title or a degree that is not in <code>master_cv.tex</code> is removed. What your dates give is fine without being written there: “in the last two years”, “two working-student roles”. The letter is plain text for an e-mail or a form; “Make PDF” sets the same text as a page in your CV’s design for the upload.</p></div>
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

// The recipient box is kept when it differs from what the letter has (typed, or the default from the posting).
async function keepRecipient(ctx) {
  const letter = ctx.detail.docs.cover_letter;
  if (ctx.recipientDraft == null || !letter) return true;
  const shown = letter.recipient ?? (ctx.detail.upload?.recipient || []).join('\n');
  if (ctx.recipientDraft.trim() === shown.trim()) { ctx.recipientDraft = null; return true; }
  const r = await act(api('PUT', `/leads/${ctx.leadId}/cover-letter/recipient`, { text: ctx.recipientDraft }));
  if (!r) return false;
  ctx.detail.docs.cover_letter = r.cover_letter;
  ctx.recipientDraft = null;
  return true;
}

function download(href) {
  const a = document.createElement('a');
  a.href = href; a.download = ''; a.hidden = true;
  document.body.appendChild(a); a.click(); a.remove();
}

export async function letterClick(e, ctx, rerender) {
  if (tickEvent(e, 'letter-comment-ticks', ctx.letterTicks, () => ctx.letterComment || '',
                text => { ctx.letterComment = text; const box = $('#letter-comment'); if (box) box.value = text; })) return true;
  const t = e.target.closest('[data-letter-lang],[data-put-back],#letter-write,#letter-keep,#letter-copy,#letter-save,#letter-pdf,#letter-both');
  if (!t) return false;
  if (t.dataset.letterLang) { ctx.letterLanguage = t.dataset.letterLang; rerender(); return true; }
  const current = ctx.detail.docs.cover_letter;
  const dirty = ctx.letterDraft != null && ctx.letterDraft.trim() !== (current?.text ?? '');
  if (t.dataset.putBack !== undefined) {                 // T73: the removed sentence returns to its place
    if (dirty) { toast('Save your edits first — then put the sentence back'); return true; }
    const r = await act(api('POST', `/leads/${ctx.leadId}/cover-letter/put-back`, { finding: Number(t.dataset.putBack) }));
    if (r) { ctx.detail.docs.cover_letter = r.cover_letter; ctx.letterDraft = null; toast('The sentence is back in the letter — read it before you send it'); }
    rerender();
    return true;
  }
  if (t.id === 'letter-pdf' || t.id === 'letter-both') {
    // what is on the screen is what the PDF shows: unsaved edits and the recipient are kept first
    if (dirty && !await keep(ctx)) return true;
    if (!await keepRecipient(ctx)) return true;
    const leadId = ctx.leadId;
    Object.assign(ctx, { pdfing: true, pdfError: '' });
    rerender();
    let r = null, error = '';
    try { r = await api('POST', `/leads/${leadId}/cover-letter/pdf`, {}); } catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return true;
    Object.assign(ctx, { pdfing: false, pdfError: error });
    if (r) ctx.detail.docs.cover_letter = r.cover_letter;
    rerender();
    if (r && t.id === 'letter-both') {
      download(`/api/leads/${leadId}/upload/cv.pdf`);
      setTimeout(() => download(`/api/leads/${leadId}/cover-letter/pdf?download=1`), 400);     // one after the other: a browser asks once
      toast(`Downloading ${ctx.detail.upload.cv} and ${r.cover_letter.pdf.filename}`);
    } else if (r) toast(r.cover_letter.pdf.one_page ? 'PDF ready — one page' : `The letter is ${r.cover_letter.pdf.pages} pages — shorten it`);
    return true;
  }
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
    if (!await keepRecipient(ctx)) return true;
    const r = await act(api('POST', `/leads/${ctx.leadId}/cover-letter/save`, {}));
    if (r) {
      ctx.detail.docs.cover_letter = r.cover_letter;
      ctx.pdfError = r.pdf_error || '';
      toast(r.pdf_error ? 'The text was saved — the PDF could not be made' : `Saved to application_cvs/${r.cover_letter.saved_pdf || r.cover_letter.saved_path}`);
    }
    rerender();
    return true;
  }
  if (t.id === 'letter-write') {
    // a letter the user edited and kept is theirs too (review 3): the pack keeps it for that reason, so must this button
    const mine = !dirty && ctx.detail.docs?.cover_letter?.edited, asked = ctx.leadId;
    if (dirty && !(await confirmDialog({ title: 'Replace the letter?', text: 'Your unsaved edits are lost.', ok: 'Replace it', cancel: 'Keep my text' }))) return true;
    if (mine && !(await confirmDialog({ title: 'Replace the letter?', text: 'It has your own edits — a new one is written from scratch.', ok: 'Replace it', cancel: 'Keep my letter' }))) return true;
    if (ctx.leadId !== asked) return true;                  // another job was opened while the question stood (review 18)
    const leadId = ctx.leadId;
    const ticked = await sendable('letter-comment-ticks', ctx.letterTicks, ctx.letterComment || '');      // T151
    if (ticked === null || ctx.leadId !== leadId) return true;
    Object.assign(ctx, { lettering: true, letterError: '' });
    rerender();
    let r = null, error = '';
    try { r = await api('POST', `/leads/${leadId}/cover-letter`, { comment: ctx.letterComment || '', stated: ticked, language: lang(ctx) }); }
    catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return true;
    Object.assign(ctx, { lettering: false, letterError: error });
    if (r) { ctx.detail.docs.cover_letter = r.cover_letter; ctx.letterDraft = null; ctx.recipientDraft = null; ctx.pdfError = ''; toast('Cover letter ready'); }
    rerender();
    return true;
  }
  return false;
}

export function letterInput(e, ctx) {
  if (e.target.id === 'letter-comment') commentChanged(ctx, 'letterLanguageView', e.target.value, () => lang(ctx), 'letter-lang-line');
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
  if (e.target.id === 'letter-comment') { ctx.letterComment = e.target.value; refreshTicks('letter-comment-ticks', ctx.letterTicks = ctx.letterTicks || newTicks(), ctx.letterComment); }
  if (e.target.id === 'letter-recipient') ctx.recipientDraft = e.target.value;
}

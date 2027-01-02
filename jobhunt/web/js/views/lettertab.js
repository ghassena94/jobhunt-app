// Cover letter tab — the AI writes it from the bullet bank and the posting, the user edits. Plain text; every string is escaped.
import { commentChanged, languageNote } from '../language.js';
import { $, esc, notesBox, factsNote, toast } from '../util.js';
import { act, api } from '../api.js';
import { confirmDialog } from '../dialog.js';
import { state } from '../state.js';

// The version on the screen: the one opened in the bar, else the one in use (the chosen one, else the newest)
const shownLetter = ctx => ctx.letter || ctx.detail.docs?.cover_letter || null;
const inUse = letters => letters.find(l => l.chosen) || letters[letters.length - 1];
const at = ctx => (shownLetter(ctx) ? `version_id=${shownLetter(ctx).id}` : '');

// Every letter route answers with the version it is about and the list of all.
function setLetter(ctx, r) {
  ctx.letter = r.cover_letter;
  ctx.detail.letters = r.letters;
  if (inUse(r.letters)?.id === r.cover_letter.id) ctx.detail.docs.cover_letter = r.cover_letter;
}

function versionBar(ctx, letter) {
  const letters = ctx.detail.letters || [];
  if (!letter || !letters.length) return '';
  const used = inUse(letters), busy = ctx.lettering || ctx.pdfing ? 'disabled' : '';
  const about = l => [l.from_n ? `your edit of v${l.from_n}` : l.model ? 'written by the AI' : 'typed by you', (l.created_at || '').slice(0, 10), l.from_n ? '' : l.comment].filter(Boolean).join(' · ');
  return `<div class="vbar" id="letter-versions">${letters.map(l => `<button class="f ${l.id === letter.id ? 'on acc' : ''}" data-letter-version="${l.id}" ${busy} title="${esc(about(l))}">v${l.n}</button>`).join('')}
      <span class="vacts">${letter.chosen ? '<span class="chip app" title="This version is the cover letter of your application">chosen ✓</span>'
        : `<button class="btn" id="letter-choose" ${busy} title="Marks this version as the letter you send. The others stay.">Use for the application</button>`}</span></div>
    ${used.id !== letter.id ? `<p class="note amber" id="letter-not-used">${used.chosen ? `v${used.n} is chosen for the application — not the version you see.` : `You see an older version. The newest, v${used.n}, is used unless you choose one.`}</p>` : ''}`;
}

const lang = ctx => ctx.letterLanguage || 'auto';

// A letter in another language than the newest CV of the job is almost never meant. Auto follows
// the CV, so this shows only when the button or the comment asks for the other language.
function cvLanguageWarning(ctx) {
  const cv = ctx.detail.versions?.[ctx.detail.versions.length - 1];
  const v = (lang(ctx) === 'auto' && ctx.letterLanguageView) || ctx.detail.language?.documents?.[lang(ctx)];
  if (!cv || !v || cv.language === v.language) return '';
  return `<p class="note amber">⚠ Your CV v${esc(cv.n)} for this job is ${cv.language === 'de' ? 'German' : 'English'} — choose Auto or ${cv.language === 'de' ? 'DE' : 'EN'} here for a letter in the same language.</p>`;
}
const words = text => (text.trim().match(/\S+/g) || []).length;

// The letter as the PDF a portal wants: in the CV's design, one page, under the name a recruiter files it by.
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
      <p class="note upfiles">Your files: <a href="/api/leads/${lead.id}/cover-letter/pdf?download=1&amp;version_id=${letter.id}" download><code>${esc(pdf?.filename || up.letter)}</code></a>${up.cv_version_id ? ` · <a href="/api/leads/${lead.id}/upload/cv.pdf" download><code>${esc(up.cv)}</code></a>` : ` · <span class="dim">${esc(up.cv)} — no CV yet</span>`}</p>
      ${ctx.pdfError ? `<div class="errbox">${esc(ctx.pdfError)}</div>` : ''}${problems}${marginList}
      ${pdf ? `<iframe class="pdf letterpdf" title="Cover letter preview" src="/api/leads/${lead.id}/cover-letter/pdf?version_id=${letter.id}&amp;v=${esc(pdf.digest)}#toolbar=0&amp;navpanes=0&amp;view=FitH"></iframe>`
        : '<p class="note">Same header and fonts as your CV, the date and a subject line in the letter’s language, one page. Nothing is sent to an AI for it.</p>'}
    </div>`;
}

// What the AI was given (#67). A letter written before it has neither field: no line.
function basedOn(letter) {
  if (!letter || !('cv_version' in letter)) return '';
  const cv = letter.cv_version ? `Based on CV v${letter.cv_version}` : 'Based on your bullet bank — this job has no CV yet';
  const kw = letter.keywords?.length ? ` · keywords: ${letter.keywords.map(esc).join(', ')}` : ' · keywords: picked from the posting';
  return `<p class="note" id="letter-based-on">${esc(cv)}${kw}</p>`;
}

const findingsBox = letter => notesBox(letter.findings, 'Nothing to note.', 'you send it', true);

export function renderLetterTab(body, ctx) {
  const letter = shownLetter(ctx), lead = ctx.detail.lead;
  const connected = !!state.meta?.provider?.connected;
  const text = ctx.letterDraft ?? (letter ? letter.text : '');
  const dirty = !!letter && ctx.letterDraft != null && ctx.letterDraft.trim() !== letter.text;
  const canWrite = connected && !ctx.lettering;
  const hint = !connected ? '<p class="note amber">Connect an AI in <a href="#/settings">Settings</a> to have the letter written — or type your own on the left.</p>'
    : !ctx.detail.posting ? `<p class="note amber">No posting yet — the letter is written from the job title only. <a href="#/lead/${lead.id}/posting">Paste the posting</a> for a better one.</p>` : '';
  body.innerHTML = `<div class="studio letter">
    <div class="side2"><div class="panel">
      ${versionBar(ctx, letter)}
      <div class="tag">Cover letter${letter ? ` v${letter.n} · ${esc(letter.language === 'de' ? 'German' : 'English')} · ${words(text)} words` : ''}</div>
      <textarea id="letter-text" class="ta tall" placeholder="No letter yet. Press “Write letter” — or type your own here.">${esc(text)}</textarea>
      <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
        <button class="btn ${dirty || (!letter && text.trim()) ? 'pri' : ''}" id="letter-keep" ${dirty || (!letter && text.trim()) ? '' : 'disabled'}title="Your text becomes a new version; the one before stays">${letter ? 'Save edits — new version' : 'Save edits'}</button>
        <button class="btn" id="letter-copy" ${text.trim() ? '' : 'disabled'}>Copy</button>
      </div>
    </div>${letter ? pdfPanel(ctx, letter, dirty) : `<div class="panel" id="letter-pdf-later"><div class="tag">PDF for the upload</div>
      <p class="note">Comes after the text: once a letter is written (“Write letter” on the right) or typed and saved, this box sets it as a one-page PDF in your CV’s design — Recipient, <b>Make PDF</b>, <b>Download both</b>.</p></div>`}</div>
    <div class="side2">
      <div class="panel">
        <div class="tag">Write letter</div>
        ${hint}
        <textarea id="letter-comment" class="ta" placeholder='Optional — e.g. "mention I can start in January", "address it to Ms Weber"'>${esc(ctx.letterComment || '')}</textarea>
        <div class="ctlrow">
          <div class="fgroup" title="Language of the letter. Auto: the language of the CV this job has, else the same rule as for the CV — the line below says which.">${[['auto', 'Auto'], ['en', 'EN'], ['de', 'DE']].map(([k, label]) => `<button class="f ${k === lang(ctx) ? 'on' : ''}" data-letter-lang="${k}">${label}</button>`).join('')}</div>
          <button class="btn pri big" id="letter-write" ${canWrite ? '' : 'disabled'}>${ctx.lettering ? 'Writing…' : letter ? 'Write again' : 'Write letter'}</button>
        </div>
        ${languageNote(ctx, 'letterLanguageView', lang(ctx), 'letter-lang-line')}${cvLanguageWarning(ctx)}
        ${letter && !ctx.lettering ? '<p class="note">“Write again” makes a new version from scratch; the ones you have stay.</p>' : ''}
        ${ctx.letterError ? `<div class="errbox">${esc(ctx.letterError)}</div>` : ''}
        ${letter?.model ? `<p class="note">${esc(letter.model)} · ${esc((letter.created_at || '').slice(0, 10))}${letter.edited ? ' · edited by you' : ''}</p>` : ''}
        ${basedOn(letter)}
      </div>
      ${letter ? `<div class="panel"><div class="tag">Notes</div>${findingsBox(letter)}${letter.edited ? '' : factsNote(letter)}</div>` : ''}
      <div class="panel"><p class="note" style="margin:0">The AI builds on this job’s CV (the chosen one, else the newest), the posting’s keywords, your bullet bank and your comment; nothing is checked against the bank, so read the letter before you send it. The letter is plain text for an e-mail or a form; “Make PDF” sets the same text as a page in your CV’s design for the upload.</p></div>
    </div></div>`;
}

async function keep(ctx) {
  const text = (ctx.letterDraft ?? '').trim();
  if (!text) { toast('The letter is empty'); return null; }
  const r = await act(api('PUT', `/leads/${ctx.leadId}/cover-letter?${at(ctx)}`, { text }));
  if (!r) return null;
  setLetter(ctx, r);
  ctx.letterDraft = null;
  return r.cover_letter;
}

// The recipient box is kept when it differs from what the letter has (typed, or the default from the posting).
async function keepRecipient(ctx) {
  const letter = shownLetter(ctx);
  if (ctx.recipientDraft == null || !letter) return true;
  const shown = letter.recipient ?? (ctx.detail.upload?.recipient || []).join('\n');
  if (ctx.recipientDraft.trim() === shown.trim()) { ctx.recipientDraft = null; return true; }
  const r = await act(api('PUT', `/leads/${ctx.leadId}/cover-letter/recipient?${at(ctx)}`, { text: ctx.recipientDraft }));
  if (!r) return false;
  setLetter(ctx, r);
  ctx.recipientDraft = null;
  return true;
}

function download(href) {
  const a = document.createElement('a');
  a.href = href; a.download = ''; a.hidden = true;
  document.body.appendChild(a); a.click(); a.remove();
}

export async function letterClick(e, ctx, rerender) {
  const t = e.target.closest('[data-letter-version],#letter-choose,[data-letter-lang],[data-put-back],#letter-write,#letter-keep,#letter-copy,#letter-pdf,#letter-both');
  if (!t) return false;
  if (t.dataset.letterLang) { ctx.letterLanguage = t.dataset.letterLang; rerender(); return true; }
  const current = shownLetter(ctx);
  const dirty = ctx.letterDraft != null && ctx.letterDraft.trim() !== (current?.text ?? '');
  if (t.dataset.letterVersion || t.id === 'letter-choose') {
    const leadId = ctx.leadId, choose = t.id === 'letter-choose', id = choose ? current.id : Number(t.dataset.letterVersion);
    if (!choose && id === current.id) return true;
    if (choose && dirty) { toast('Save your edits first — they become a version you can choose'); return true; }
    if (dirty && !(await confirmDialog({ title: 'Open the other version?', text: 'Your unsaved edits are lost.', ok: 'Open it', cancel: 'Keep my text' }))) return true;
    const r = await act(choose ? api('POST', `/leads/${leadId}/cover-letter/choose?version_id=${id}`, {}) : api('GET', `/leads/${leadId}/cover-letter?version_id=${id}`));
    if (ctx.leadId !== leadId) return true;
    if (r) {
      setLetter(ctx, r);
      if (choose) toast(`Letter v${r.cover_letter.n} is the one for your application`);
      else Object.assign(ctx, { letterDraft: null, recipientDraft: null, pdfError: '' });
    }
    rerender();
    return true;
  }
  if (t.dataset.putBack !== undefined) {                 // the removed sentence returns to its place
    if (dirty) { toast('Save your edits first — then put the sentence back'); return true; }
    const r = await act(api('POST', `/leads/${ctx.leadId}/cover-letter/put-back?${at(ctx)}`, { finding: Number(t.dataset.putBack) }));
    if (r) { setLetter(ctx, r); ctx.letterDraft = null; toast('The sentence is back in the letter — read it before you send it'); }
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
    try { r = await api('POST', `/leads/${leadId}/cover-letter/pdf?${at(ctx)}`, {}); } catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return true;
    Object.assign(ctx, { pdfing: false, pdfError: error });
    if (r) setLetter(ctx, r);
    rerender();
    if (r && t.id === 'letter-both') {
      download(`/api/leads/${leadId}/upload/cv.pdf`);
      setTimeout(() => download(`/api/leads/${leadId}/cover-letter/pdf?download=1&version_id=${r.cover_letter.id}`), 400);     // one after the other: a browser asks once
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
    if (await keep(ctx)) toast(`Saved as letter v${shownLetter(ctx).n}`);
    rerender();
    return true;
  }
  if (t.id === 'letter-write') {
    const asked = ctx.leadId;                               // a saved letter stays as a version; only unsaved words would be lost
    if (dirty && !(await confirmDialog({ title: 'Write a new letter?', text: 'Your unsaved edits are lost. Save them first to keep them as a version.', ok: 'Write it', cancel: 'Keep my text' }))) return true;
    if (ctx.leadId !== asked) return true;                  // another job was opened while the question stood
    const leadId = ctx.leadId;
    Object.assign(ctx, { lettering: true, letterError: '' });
    rerender();
    let r = null, error = '';
    try { r = await api('POST', `/leads/${leadId}/cover-letter`, { comment: ctx.letterComment || '', language: lang(ctx) }); }
    catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return true;
    Object.assign(ctx, { lettering: false, letterError: error });
    if (r) { setLetter(ctx, r); ctx.letterDraft = null; ctx.recipientDraft = null; ctx.pdfError = ''; toast(`Letter v${r.cover_letter.n} is ready`); }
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
    const letter = shownLetter(ctx);
    const dirty = letter ? e.target.value.trim() !== letter.text : !!e.target.value.trim();
    const keepBtn = $('#letter-keep');
    if (keepBtn && was === dirty) { keepBtn.disabled = !dirty; keepBtn.classList.toggle('pri', dirty); }
    const copy = $('#letter-copy');
    if (copy) copy.disabled = !e.target.value.trim();
  }
  if (e.target.id === 'letter-comment') ctx.letterComment = e.target.value;
  if (e.target.id === 'letter-recipient') ctx.recipientDraft = e.target.value;
}

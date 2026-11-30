// Answers tab (T33) — answers to the questions of an application form: three standard ones and up to
// five the user pastes. Written from the bullet bank and fact-checked like the letter; plain text to
// copy into the form. Every string is escaped.
import { commentChanged, languageNote } from '../language.js';
import { newTicks, refreshTicks, sendable, tickBox, tickEvent } from '../ticks.js';
import { $, esc, factCheckBox, factsNote, revealButton, toast } from '../util.js';
import { act, api } from '../api.js';
import { state } from '../state.js';

const lang = ctx => ctx.answersLanguage || 'auto';
export const formQuestions = ctx => (ctx.answersQuestions || '').split('\n').map(q => q.trim()).filter(Boolean);
const words = text => (text.trim().match(/\S+/g) || []).length;

const findingsBox = doc => factCheckBox(doc.findings, 'Every number, tool and title in these answers is in your bullet bank, your comment or your application facts.', 'you paste');

function answersPane(doc, ctx) {
  const lead = ctx.detail.lead, app = ctx.detail.application;
  if (!doc) {
    return `<div class="panel"><div class="tag">Form answers</div>
      <p class="note">Most application portals ask the same things. Press “Write answers” and you get short, true answers to copy into the form: why this company, why you, a relevant project — plus the questions you paste from the form on the right.</p></div>`;
  }
  const qa = (a, i) => `<li class="qa">
      <div class="q"><span class="n">${i + 1}</span><b>${esc(a.question)}</b>${a.custom ? ' <span class="chip">from the form</span>' : ''}</div>
      ${a.answer ? `<p class="a" id="answer-${i}">${esc(a.answer)}</p>
        <div class="acts"><button class="btn" data-answer-copy="${i}">Copy</button><span class="note">${words(a.answer)} words</span></div>`
        : '<p class="note amber">No answer — your bullet bank and your comment do not say this. Write it yourself, or put the fact into the comment and write again.</p>'}
    </li>`;
  const saved = !!doc.saved_path;
  return `<div class="panel"><div class="tag">Form answers · ${esc(doc.language === 'de' ? 'German' : 'English')}</div>
      <ol class="qas">${doc.answers.map(qa).join('')}</ol>
      <div class="acts" style="margin-top:10px;align-items:center;flex-wrap:wrap">
        <button class="btn" id="answers-copy-all">Copy all</button>
        <button class="btn ${app?.folder && !saved ? 'pri' : ''}" id="answers-save" ${app?.folder ? '' : 'disabled'}>Save next to the CV</button>
        <span class="note">${saved ? `Saved: <code>application_cvs/${esc(doc.saved_path)}</code> ${revealButton(doc.saved_path)}`
          : app?.folder ? 'Not in the application folder yet.' : `<a href="#/lead/${lead.id}/cv">Save a CV to applications</a> first — the answers go into the same folder.`}</span>
      </div></div>`;
}

export function renderAnswersTab(body, ctx) {
  const doc = ctx.detail.docs?.form_answers, lead = ctx.detail.lead;
  const connected = !!state.meta?.provider?.connected;
  const hint = !connected ? '<p class="note amber">Connect an AI in <a href="#/settings">Settings</a> to have the answers written.</p>'
    : !ctx.detail.posting ? `<p class="note amber">No posting yet — the answers are written from the job title only. <a href="#/lead/${lead.id}/posting">Paste the posting</a> for better ones.</p>` : '';
  body.innerHTML = `<div class="studio letter">
    ${answersPane(doc, ctx)}
    <div class="side2">
      <div class="panel">
        <div class="tag">Write answers</div>
        ${hint}
        <textarea id="answers-questions" class="ta" placeholder="Questions from the form — one per line, up to 5. e.g. When can you start?">${esc(ctx.answersQuestions || '')}</textarea>
        <textarea id="answers-comment" class="ta" placeholder='Only for this job — e.g. "I know the team from a meetup". Start, hours and pay come from Settings.'>${esc(ctx.answersComment || '')}</textarea>
        ${tickBox('answers-comment-ticks', ctx.answersTicks = ctx.answersTicks || newTicks(), 'letter')}
        <div class="ctlrow">
          <div class="fgroup" title="Language of the answers. Auto: the language of the CV this job has, else the same rule as for the CV — the line below says which.">${[['auto', 'Auto'], ['en', 'EN'], ['de', 'DE']].map(([k, label]) => `<button class="f ${k === lang(ctx) ? 'on' : ''}" data-answers-lang="${k}">${label}</button>`).join('')}</div>
          <button class="btn pri big" id="answers-write" ${connected && !ctx.answering ? '' : 'disabled'}>${ctx.answering ? 'Writing…' : doc ? 'Write again' : 'Write answers'}</button>
        </div>
        ${languageNote(ctx, 'answersLanguageView', lang(ctx), 'answers-lang-line')}
        ${ctx.answersError ? `<div class="errbox">${esc(ctx.answersError)}</div>` : ''}
        ${doc?.model ? `<p class="note">${esc(doc.model)} · ${esc((doc.created_at || '').slice(0, 10))}</p>` : ''}
      </div>
      ${doc ? `<div class="panel"><div class="tag">Fact check</div>${findingsBox(doc)}${factsNote(doc)}</div>` : ''}
      <div class="panel"><p class="note" style="margin:0">Facts come only from your bullet bank. Your start date, hours and pay are yours to state: the AI uses them only from <a href="#/settings">Settings → Application facts</a> or from the box above.</p></div>
    </div></div>`;
}

const asText = doc => doc.answers.map(a => `${a.question}\n${a.answer || '—'}`).join('\n\n');

export async function answersClick(e, ctx, rerender) {
  if (tickEvent(e, 'answers-comment-ticks', ctx.answersTicks, () => ctx.answersComment || '',
                text => { ctx.answersComment = text; const box = $('#answers-comment'); if (box) box.value = text; })) return true;
  const t = e.target.closest('[data-answers-lang],[data-answer-copy],#answers-write,#answers-copy-all,#answers-save');
  if (!t) return false;
  const doc = ctx.detail.docs.form_answers;
  if (t.dataset.answersLang) { ctx.answersLanguage = t.dataset.answersLang; rerender(); return true; }
  if (t.dataset.answerCopy != null || t.id === 'answers-copy-all') {
    const text = t.id === 'answers-copy-all' ? asText(doc) : doc.answers[Number(t.dataset.answerCopy)].answer;
    try { await navigator.clipboard.writeText(text); toast(t.id === 'answers-copy-all' ? 'All answers copied' : 'Answer copied'); }
    catch { toast('The browser did not allow copying — select the text and press ⌘C'); }
    return true;
  }
  if (t.id === 'answers-save') {
    const r = await act(api('POST', `/leads/${ctx.leadId}/form-answers/save`, {}));
    if (r) { ctx.detail.docs.form_answers = r.form_answers; toast(`Saved to application_cvs/${r.form_answers.saved_path}`); }
    rerender();
    return true;
  }
  if (t.id === 'answers-write') {
    const leadId = ctx.leadId;
    const ticked = await sendable('answers-comment-ticks', ctx.answersTicks, ctx.answersComment || '');   // T151
    if (ticked === null || ctx.leadId !== leadId) return true;
    Object.assign(ctx, { answering: true, answersError: '' });
    rerender();
    let r = null, error = '';
    try { r = await api('POST', `/leads/${leadId}/form-answers`, { questions: formQuestions(ctx).slice(0, 20), comment: ctx.answersComment || '', stated: ticked, language: lang(ctx) }); }
    catch (err) { error = err.message; }
    if (ctx.leadId !== leadId) return true;
    Object.assign(ctx, { answering: false, answersError: error });
    if (r) { ctx.detail.docs.form_answers = r.form_answers; toast('Answers ready'); }
    rerender();
    return true;
  }
  return false;
}

export function answersInput(e, ctx) {
  if (e.target.id === 'answers-questions') ctx.answersQuestions = e.target.value;
  if (e.target.id === 'answers-comment') { ctx.answersComment = e.target.value; commentChanged(ctx, 'answersLanguageView', ctx.answersComment, () => lang(ctx), 'answers-lang-line'); refreshTicks('answers-comment-ticks', ctx.answersTicks = ctx.answersTicks || newTicks(), ctx.answersComment); }
}

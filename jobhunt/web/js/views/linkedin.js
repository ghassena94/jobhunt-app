// LinkedIn profile kit (T79) — headline, About and a text per role, written from the bullet bank and
// fact-checked like a letter; each block has its character count against LinkedIn's limit and a Copy
// button. Text to paste into LinkedIn by hand: nothing is sent there. Every string is escaped.
import { $, esc, factCheckBox, toast } from '../util.js';
import { act, api } from '../api.js';
import { state } from '../state.js';
import { newTicks, refreshTicks, sendable, tickBox, tickEvent } from '../ticks.js';

const CATEGORIES = [['business', 'Business'], ['hybrid', 'Hybrid'], ['technical', 'Technical']];
let data = null, error = '', busy = false, language = 'en', category = null, focus = null;
// T149: the focus line is an instruction. A sentence of it is a fact only with its tick — like any other text of the user's.
const ticks = newTicks();
const noteNow = () => focus ?? data?.kits[language]?.focus ?? '';

const count = (text, limit) => `<span class="count ${text.length > limit ? 'over' : ''}">${text.length} / ${limit}</span>`;
const copyButton = (key, label = 'Copy') => `<button class="btn" data-li-copy="${esc(key)}">${esc(label)}</button>`;

function block(title, key, text, limit, hint) {
  return `<div class="panel li-block"><div class="li-head"><div class="tag">${esc(title)} ${count(text, limit)}</div>${copyButton(key)}</div>
      <div class="li-text" id="li-${esc(key)}">${esc(text)}</div><p class="note">${esc(hint)}</p></div>`;
}

function kitHtml(kit, limits) {
  const roles = kit.roles.map((r, i) => `<div class="panel li-block"><div class="li-head">
        <div><div class="tag">${esc(r.section === 'education' ? 'Education' : r.section === 'projects' ? 'Project' : 'Experience')} ${count(r.text, limits.role)}</div>
          <b>${esc(r.title)}</b>${r.organisation ? ` · ${esc(r.organisation)}` : ''}${r.dates ? ` <span class="note">${esc(r.dates)}</span>` : ''}</div>${copyButton(`role-${i}`)}</div>
      <div class="li-text" id="li-role-${i}">${esc(r.text)}</div></div>`).join('');
  return `${block('Headline', 'headline', kit.headline, limits.headline, 'LinkedIn: Profile → pencil → Headline.')}
    ${block('About', 'about', kit.about, limits.about, 'LinkedIn: Profile → About → pencil. The first three lines are what a recruiter sees before “…see more”.')}
    <h3 class="li-h">Experience — title, company and dates are your bullet bank’s; paste the text into “Description”</h3>
    ${roles || '<p class="note">No role text was kept.</p>'}
    <div class="panel li-block"><div class="li-head"><div class="tag">Skills — from your bank’s skills list, most relevant first</div>${copyButton('skills')}</div>
      <div class="li-text chips" id="li-skills">${kit.skills.map(s => `<span class="chip">${esc(s)}</span>`).join(' ')}</div>
      <p class="note">LinkedIn shows the first three as “Top skills”. Add them one by one under Skills.</p></div>
    <div class="panel"><div class="tag">Fact check</div>
      ${factCheckBox(kit.findings, 'Every number, tool, title and language in these texts is in your bullet bank.', 'you paste it')}</div>`;
}

function paint(main) {
  const top = '<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div><h2 style="margin-top:6px">LinkedIn profile</h2>';
  if (error && !data) { main.innerHTML = `${top}<div class="empty">${esc(error)}</div>`; return; }
  if (!data) { main.innerHTML = `${top}<div class="empty">Loading…</div>`; return; }
  const kit = data.kits[language];
  const connected = !!state.meta?.provider?.connected;
  const cat = category ?? kit?.category ?? 'hybrid';
  const note = focus ?? kit?.focus ?? '';
  main.innerHTML = `${top}
    <p class="note">Headline, About and a description per role, written from your bullet bank and checked like a cover letter: a sentence with a number, tool, title or language the bank does not state is removed. You paste the texts into LinkedIn yourself — the app sends nothing there.</p>
    <div class="studio letter linkedin">
      <div class="side2">${kit ? kitHtml(kit, data.limits) : `<div class="panel"><div class="empty" style="padding:40px 0">No ${language === 'de' ? 'German' : 'English'} kit yet — press “Write kit”.</div></div>`}</div>
      <div class="side2"><div class="panel">
        <div class="tag">Write kit</div>
        <label class="note" for="li-focus">What should the profile be found for? (optional)</label>
        <input class="inp" id="li-focus" maxlength="200" placeholder='e.g. "business / consulting roles", "AI automation, working student from March"' value="${esc(note)}">
        ${tickBox('li-focus-ticks', ticks, 'focus')}
        <div class="ctlrow" style="margin-top:10px">
          <div class="fgroup" title="Language of the texts. LinkedIn lets you keep a second profile language: write both.">${[['en', 'EN'], ['de', 'DE']].map(([k, label]) => `<button class="f ${k === language ? 'on' : ''}" data-li-lang="${k}">${label}</button>`).join('')}</div>
          <div class="fgroup" title="Whose summary the texts start from: the Base CV of this category.">${CATEGORIES.map(([k, label]) => `<button class="f ${k === cat ? 'on' : ''}" data-li-cat="${k}">${label}</button>`).join('')}</div>
          <button class="btn pri big" id="li-write" ${connected && !busy ? '' : 'disabled'}>${busy ? 'Writing…' : kit ? 'Write again' : 'Write kit'}</button>
        </div>
        ${connected ? '<p class="note">One AI request. “Write again” replaces the texts of this language.</p>' : '<p class="note amber">No AI connected — open <a href="#/settings">Settings</a>.</p>'}
        ${error ? `<div class="errbox">${esc(error)}</div>` : ''}
        ${kit ? `<p class="note">${esc(kit.model || '')} · ${esc(String(kit.made_at || '').slice(0, 10))} · ${esc(kit.category)}${kit.focus ? ` · “${esc(kit.focus)}”` : ''}${kit.stated?.length ? ` · ${kit.stated.length} sentence${kit.stated.length === 1 ? '' : 's'} of it ticked as a fact` : ''}</p>` : ''}
      </div></div>
    </div>`;
  if (note.trim() && ticks.splitOf !== note) refreshTicks('li-focus-ticks', ticks, note, 0);      // a stored line: its sentences, none ticked
}

const on = () => location.hash.startsWith('#/linkedin');

export function renderLinkedin(main) {
  paint(main);
  api('GET', '/linkedin').then(r => { data = r; error = ''; }, e => { error = e.message; }).then(() => { if (on()) paint(main); });
}

document.addEventListener('click', async e => {
  if (!on()) return;
  if (tickEvent(e, 'li-focus-ticks', ticks, noteNow, text => { focus = text; const box = $('#li-focus'); if (box) box.value = text; })) return;
  const t = e.target.closest('[data-li-lang],[data-li-cat],[data-li-copy],#li-write');
  if (!t) return;
  const main = $('#main');
  if (t.dataset.liLang) { language = t.dataset.liLang; error = ''; return paint(main); }
  if (t.dataset.liCat) { category = t.dataset.liCat; return paint(main); }
  if (t.dataset.liCopy) {
    const kit = data?.kits[language];
    if (!kit) return;
    const key = t.dataset.liCopy;
    const text = key === 'headline' ? kit.headline : key === 'about' ? kit.about : key === 'skills' ? kit.skills.join(', ')
      : kit.roles[Number(key.replace('role-', ''))]?.text || '';
    try { await navigator.clipboard.writeText(text); toast('Copied'); }
    catch { const el = $(`#li-${CSS.escape(key)}`); if (el) { const r = document.createRange(); r.selectNodeContents(el); const s = getSelection(); s.removeAllRanges(); s.addRange(r); } toast('Press ⌘C to copy'); }
    t.dataset.copied = '1';
    return;
  }
  if (t.id === 'li-write') {
    const kit = data?.kits[language];
    const note = noteNow().trim();
    const ticked = await sendable('li-focus-ticks', ticks, noteNow());       // only a ticked sentence of the line is a fact
    if (ticked === null) return;
    busy = true; error = ''; paint(main);
    try {
      const r = await api('POST', '/linkedin', { language, category: category ?? kit?.category ?? 'hybrid', focus: note, stated: ticked });
      data.kits[language] = r.kit; focus = null; category = null;
    } catch (err) { error = err.message; }
    busy = false;
    if (on()) paint(main);
  }
});

document.addEventListener('input', e => { if (e.target.id === 'li-focus') { focus = e.target.value; refreshTicks('li-focus-ticks', ticks, focus); } });

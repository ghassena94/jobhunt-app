// The candidate's Targets: one editor for the setup (step 3) and Settings. What is typed is a draft in this module until
// Save; the server says how many jobs a change would move, and it is saved after a yes.
import { esc, toast } from './util.js';
import { api } from './api.js';
import { confirmDialog } from './dialog.js';
import { loadAll, state, targets } from './state.js';

const MOST = 5;
let D = null, saved0 = '';           // the draft: [{ key, name, words, search, themes: [{ key, name, words }] }], and what it was when it was made
let busy = '', error = '', note = '', seen = true;       // `seen`: the message was on the page
const openThemes = new Set();       // the targets (by their place in the draft) whose themes are shown

const draftOf = list => list.map(t => ({ key: t.key || null, name: t.name, words: t.keywords.join(', '), search: t.search ?? '',
                                         themes: t.themes.map(x => ({ key: x.key || null, name: x.name, words: x.keywords.join(', ') })) }));
const typed = () => !!D && JSON.stringify(D) !== saved0;
function draft() {                  // as saved, until something is typed
  if (!typed()) { D = draftOf(targets()); saved0 = JSON.stringify(D); }
  return D;
}
const words = text => text.split(/[,;\n]/).map(w => w.trim()).filter(Boolean);
const empty = () => ({ key: null, name: '', words: '', search: '', themes: [] });
const tone = t => { const saved = targets().find(x => x.key === t.key); return saved ? `tc${saved.color}` : 'tcx'; };

function themeRow(t, i, x, k) {
  return `<div class="themerow"><input class="inp tname" data-t="${i}" data-theme="${k}" data-is="name" maxlength="40" placeholder="Theme" aria-label="Name of the theme" value="${esc(x.name)}">
    <input class="inp" data-t="${i}" data-theme="${k}" data-is="words" placeholder="Words in the job title, separated by commas" aria-label="Keywords of the theme" value="${esc(x.words)}">
    <button class="btn small" data-target-do="drop-theme" data-t="${i}" data-theme="${k}" title="Delete this theme" aria-label="Delete the theme ${esc(x.name)}">✕</button></div>`;
}

function targetHtml(t, i, list) {
  const own = targets().find(x => x.key === t.key)?.own_cv;
  return `<div class="target ${tone(t)}" data-target-card="${i}">
    <div class="thead"><span class="tdot"></span>
      <input class="inp tname" data-t="${i}" data-is="name" maxlength="40" placeholder="e.g. Tax &amp; audit" aria-label="Name of target ${i + 1}" value="${esc(t.name)}">
      <span class="tacts"><button class="btn small" data-target-do="up" data-t="${i}" ${i ? '' : 'disabled'} title="More important" aria-label="Move up">↑</button>
        <button class="btn small" data-target-do="down" data-t="${i}" ${i < list.length - 1 ? '' : 'disabled'} title="Less important" aria-label="Move down">↓</button>
        <button class="btn small" data-target-do="drop" data-t="${i}">Delete</button></span></div>
    <label class="wide">Words in the titles of such jobs, separated by commas
      <textarea class="inp" rows="2" data-t="${i}" data-is="words" placeholder="e.g. steuer, tax, audit, wirtschaftsprüf">${esc(t.words)}</textarea></label>
    <label class="wide">Search words for job alerts (JobHunt puts “Werkstudent” or “working student” before them)
      <input class="inp" data-t="${i}" data-is="search" maxlength="60" placeholder="${t.key ? 'none: no alert link of its own' : 'the name, if you leave this empty'}" value="${esc(t.search)}"></label>
    ${own ? '<p class="note">It has a starting CV of its own.</p>' : ''}
    <details data-themes-of="${i}" ${openThemes.has(i) ? 'open' : ''}><summary>Themes <span class="count">${t.themes.length || 'only “Other roles”'}</span></summary>
      <p class="note">The planets around this target in the Universe. A job is on the first theme with a word in its title; the rest is on “Other roles”.</p>
      ${t.themes.map((x, k) => themeRow(t, i, x, k)).join('')}
      <button class="btn small" data-target-do="add-theme" data-t="${i}">+ Theme</button></details></div>`;
}

// `settings`: with "Sort again", which only makes sense for the saved list.
export function targetsEditor({ settings = false } = {}) {
  const list = draft(), ai = state.meta?.provider?.connected, cv = state.meta?.workspace?.state === 'ready';
  const full = list.length >= MOST, why = !ai ? 'Connect an AI first' : !cv ? 'Upload your CV first' : full ? `${MOST} targets are the most` : 'One AI request; you see the result before it is saved';
  seen = true;
  return `<div data-targets-editor="${settings ? 'settings' : 'setup'}">
    <p class="note">A target is a kind of work you look for, in your own words. A new job goes to the first target with one of its words in the title, so put the most important one first. A job that matches none is under “Other jobs”.</p>
    ${error ? `<div class="errbox">${esc(error)}</div>` : ''}${note ? `<div class="okbox">${esc(note)}</div>` : ''}
    <div class="targets" ${busy === 'save' ? 'inert' : ''}>${list.map(targetHtml).join('')}</div>
    <div class="acts"><button class="btn ${list.length ? '' : 'pri'}" data-target-do="suggest" title="${esc(why)}" ${busy || !ai || !cv || full ? 'disabled' : ''}>${busy === 'suggest' ? 'Reading your CV…' : '✨ Suggest from my CV'}</button>
      <button class="btn" data-target-do="add" ${busy || full ? 'disabled' : ''}>+ Add a target</button>
      ${list.length || targets().length ? `<button class="btn pri" data-target-do="save" ${busy || !typed() ? 'disabled' : ''}>${busy === 'save' ? 'Saving…' : 'Save targets'}</button>` : ''}
      <button class="btn" data-target-do="undo" ${typed() ? '' : 'hidden'} ${busy ? 'disabled' : ''}>Discard changes</button>
      ${settings && targets().length ? `<button class="btn" data-target-do="sort" title="Sort all jobs by the saved targets again" ${busy ? 'disabled' : ''}>Sort again</button>` : ''}</div>
    ${!list.length && (!ai || !cv) ? `<p class="note">${!ai ? 'Without an AI you can still add a target by hand: a name and a few words.' : 'Upload your CV to get suggestions, or add a target by hand.'}</p>` : ''}
    <p class="note">A short word such as “SAP” must stand alone in the title; a word of five or more letters is also found inside another (“steuer” in “Steuerberatung”). Jobs you moved by hand stay where they are.</p></div>`;
}

function redraw() {
  document.querySelectorAll('[data-targets-editor]').forEach(el => { el.outerHTML = targetsEditor({ settings: el.dataset.targetsEditor === 'settings' }); });
}

const plural = n => `${n} job${n === 1 ? '' : 's'}`;
const question = r => `${plural(r.moves)} of ${r.jobs} would move:\n\n${r.by_group.slice(0, 8).map(g => `${g.count} from “${g.from}” to “${g.to}”`).join('\n\n')}${r.by_group.length > 8 ? '\n\nand a few more' : ''}\n\nJobs you moved by hand stay, unless their target is gone. Nothing is deleted.`;

// Ask the server, show what would move, ask again with the yes. The number can have changed meanwhile: then once more.
async function confirmed(call, ok) {
  let r = await call(null);
  while (!r.saved) {
    if (!(await confirmDialog({ title: 'Sort your jobs?', text: question(r), ok }))) return null;
    r = await call(r.moves);
  }
  return r;
}

async function run(what, work) {
  if (busy) return;
  busy = what; error = ''; note = ''; redraw();
  try { await work(); } catch (e) { error = e.message; }
  busy = ''; seen = false; redraw();
}

async function saved(text, keep = false) {          // `keep`: what is typed and not saved stays
  await loadAll();
  if (!keep) { D = null; openThemes.clear(); }
  note = text;
  document.dispatchEvent(new Event('jobhunt:targets'));
  toast(text);
}

const DO = {
  undo: () => { D = null; openThemes.clear(); },
  add: () => { draft().push(empty()); },
  drop: i => { draft().splice(i, 1); openThemes.clear(); },
  up: i => { const l = draft(); [l[i - 1], l[i]] = [l[i], l[i - 1]]; openThemes.clear(); },
  down: i => { const l = draft(); [l[i + 1], l[i]] = [l[i], l[i + 1]]; openThemes.clear(); },
  'add-theme': i => { draft()[i].themes.push({ key: null, name: '', words: '' }); openThemes.add(i); },
  'drop-theme': (i, k) => { draft()[i].themes.splice(k, 1); openThemes.add(i); },
};

async function suggest() {
  await run('suggest', async () => {
    const have = draft().map(t => t.name.trim()).filter(Boolean);
    const r = await api('POST', '/targets/suggest', { have });
    if (!r.targets.length) { note = 'The AI found no further target in your CV.'; return; }
    D = [...draft().filter(t => t.name.trim() || t.words.trim()), ...draftOf(r.targets)].slice(0, MOST);
    openThemes.clear();
    note = `${r.targets.length === 1 ? 'One suggestion' : `${r.targets.length} suggestions`} from your CV. Change what you like, then press Save targets.`;
  });
}

async function save() {
  await run('save', async () => {
    const list = draft().map(t => ({ key: t.key, name: t.name, keywords: words(t.words), search: t.key || t.search.trim() ? t.search : null, themes: t.themes.map(x => ({ key: x.key, name: x.name, keywords: words(x.words) })) }));
    const r = await confirmed(n => api('PUT', '/targets', { targets: list, confirmed: n }), 'Save and move them');
    if (r) await saved(r.moves ? `Targets saved, ${plural(r.moves)} moved` : 'Targets saved');
  });
}

async function sortAgain() {
  await run('sort', async () => {
    const r = await confirmed(n => api('POST', '/targets/sort', { confirmed: n }), 'Move them');
    if (r) await saved(r.moves ? `${plural(r.moves)} moved` : 'Every job is where it belongs', true);
  });
}

document.addEventListener('input', e => {
  const el = e.target;
  if (!el.dataset?.is || !el.closest('[data-targets-editor]')) return;
  const t = draft()[el.dataset.t], at = el.dataset.theme === undefined ? t : t.themes[el.dataset.theme];
  at[el.dataset.is] = el.value;
  const save = el.closest('[data-targets-editor]').querySelector('[data-target-do="save"]');
  if (save) save.disabled = !!busy || !typed();
  el.closest('[data-targets-editor]').querySelector('[data-target-do="undo"]').hidden = !typed();
});
document.addEventListener('toggle', e => {
  const i = e.target.dataset?.themesOf;
  if (i !== undefined) openThemes[e.target.open ? 'add' : 'delete'](Number(i));
}, true);
document.addEventListener('click', e => {
  const b = e.target.closest('[data-target-do]');
  if (!b || b.disabled) return;
  const what = b.dataset.targetDo;
  if (what === 'suggest') return suggest();
  if (what === 'save') return save();
  if (what === 'sort') return sortAgain();
  error = ''; note = '';
  DO[what](Number(b.dataset.t), Number(b.dataset.theme));
  redraw();
  if (what === 'add') [...document.querySelectorAll('[data-target-card] .thead input')].at(-1)?.focus();
});
// another page and back: the draft is still there, a message that was read is not
window.addEventListener('hashchange', () => { if (seen) { error = ''; note = ''; } });

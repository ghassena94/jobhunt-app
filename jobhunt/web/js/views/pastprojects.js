// "Past projects", on top of "Projects for this job": every project that is written up already — in the bullet bank, on
// an earlier CV, in a draft of any job — the best match with this posting first. Tick a project (and its bullets):
//   with a CV: "Add to this CV" makes a new version with them, word for word;
//   before the first CV: Generate prints them as ticked and the AI writes the rest.
// No AI request here. Only this list is drawn again on a tick, never the page (the PDF would reload).
import { $, esc, toast } from '../util.js';
import { act, api } from '../api.js';
import { dialog } from '../dialog.js';

const SHOWN = 5;                                  // rows before "Show all"
const NAME = { de: 'German', en: 'English' };
let ctx = null;
let hooks = { render() {}, async showVersion() {} };

const postingMark = () => ctx.detail?.posting?.fetched_at || '';
const keyOf = p => p.wordings[0].id;
const row = key => ctx.past.projects.find(p => keyOf(p) === key);
const cvLanguage = () => ctx.version?.language || (['en', 'de'].includes(ctx.language) ? ctx.language : ctx.past.language);

// Read once per job, and again when its posting has changed (the order depends on it). Ticks stay.
export async function bindPast(drawerCtx, callbacks) {
  ctx = drawerCtx;
  if (callbacks) hooks = callbacks;
  if (ctx.past && ctx.past.posting === postingMark()) return;
  const leadId = ctx.leadId, old = ctx.past, posting = postingMark();
  const data = await api('GET', `/leads/${leadId}/past-projects`).catch(e => ({ error: e.message, projects: [], ideas: [] }));
  if (ctx.leadId !== leadId) return;
  const keys = new Set(data.projects.map(keyOf));
  ctx.past = { ...data, posting, query: old?.query || '', all: old?.all || false, replaces: '', busy: false,
               picks: Object.fromEntries(Object.entries(old?.picks || {}).filter(([k]) => keys.has(k))), open: old?.open || {} };
}

// The wording a row starts with: the newest one in the language of the CV, else the newest.
export function firstWording(project, language) {
  return project.wordings.find(w => w.language === language) || project.wordings[0];
}

// What is chosen in a row, ticked or not: { on, wording, bullets: positions }
function choice(project) {
  const kept = ctx.past.picks[keyOf(project)];
  const wording = project.wordings.find(w => w.id === kept?.wording) || firstWording(project, cvLanguage());
  return { on: !!kept?.on, wording, bullets: kept?.bullets && kept.wording === wording.id ? kept.bullets : wording.bullets.map((_, i) => i) };
}

const chosen = () => (ctx?.past ? ctx.past.projects.map(p => ({ project: p, ...choice(p) })).filter(c => c.on) : []);
const asked = () => chosen().map(c => ({ wording: c.wording.id, bullets: c.bullets }));

// For the body of a run: only a job without a CV prints the ticks on Generate; with a CV they are added to it.
export const ticked = () => (ctx?.past && !ctx.detail.versions.length && chosen().length ? { projects: asked() } : {});

export function pastNote() {
  const picks = ctx?.past && !ctx.detail.versions.length ? chosen() : [];
  return `<p class="note" id="past-note" ${picks.length ? '' : 'hidden'}>${picks.length ? `Printed as you ticked ${picks.length === 1 ? 'it' : 'them'}: ${picks.map(c => `<b>${esc(c.project.title)}</b>`).join(', ')} — the AI writes the rest.` : ''}</p>`;
}

const source = w => (w.source === 'bank' ? 'your bullet bank' : `${w.source === 'cv' ? 'CV' : 'draft'} ${w.date} · ${w.job}`);
const words = p => [p.title, ...p.wordings.flatMap(w => [w.title, w.right, w.link, ...w.bullets])].join(' ').toLowerCase();
export const found = (text, query) => query.toLowerCase().split(/\s+/).filter(Boolean).every(q => text.includes(q));

function visible() {
  const { projects, query, all } = ctx.past;
  const hits = projects.filter(p => !query.trim() || found(words(p), query));
  return { hits, shown: all || query.trim() ? hits : hits.filter((p, i) => i < SHOWN || choice(p).on) };
}

function details(p, c) {
  const language = cvLanguage(), w = c.wording;
  return `<div class="pastbody">
      ${p.wordings.length > 1 ? `<label class="note">Wording <select class="sel" data-past-wording>${p.wordings.map(x => `<option value="${esc(x.id)}" ${x.id === w.id ? 'selected' : ''}>${esc(x.language.toUpperCase())} · ${esc(source(x))}${x.title !== p.title ? ` · “${esc(x.title)}”` : ''}</option>`).join('')}</select></label>`
        : `<span class="note">From ${esc(source(w))}</span>`}
      ${w.right ? `<div class="note">${esc(w.right)}</div>` : ''}
      ${w.bullets.map((b, i) => `<label class="pastbullet"><input type="checkbox" data-past-bullet="${i}" ${c.bullets.includes(i) ? 'checked' : ''}><span>${esc(b.replaceAll('**', ''))}</span></label>`).join('')}
      ${p.planned ? `<div><button class="btn sm" data-past="built" title="Opens the text for you to correct. It is then saved in your bullet bank as a built project.">Mark as built…</button></div>` : ''}
      ${w.language !== language ? `<p class="note amber" data-past-language>⚠ This wording is in ${NAME[w.language] || esc(w.language)}, the CV is in ${NAME[language] || esc(language)}. It is printed as it is.</p>` : ''}
    </div>`;
}

function pastRow(p) {
  const key = keyOf(p), c = choice(p), open = !!ctx.past.open[key];
  const inCv = (ctx.version?.project_entries || []).some(e => p.entry_ids.includes(e.entry_id));
  return `<li class="past ${c.on ? 'on' : ''}" data-past-row="${esc(key)}">
      <div class="pasthead"><label><input type="checkbox" data-past-tick ${c.on ? 'checked' : ''}><b>${esc(p.title)}</b></label>
        ${p.planned ? '<span class="chip plan-tag" title="Not built yet: the CV says “(Planned)” beside it until you mark it as built">Planned</span>' : ''}
        ${inCv ? `<span class="chip good">in this CV</span>` : ''}
        <button class="btn sm" data-past="open" aria-expanded="${open}">${open ? 'Close' : `${c.bullets.length} of ${c.wording.bullets.length} bullet${c.wording.bullets.length === 1 ? '' : 's'}`}</button></div>
      ${p.matches.length ? `<div class="chips" title="Words this project shares with the ${ctx.past.basis === 'posting' ? 'posting' : 'job title'}">${p.matches.slice(0, 6).map(m => `<span class="chip kw in_cv">${esc(m)}</span>`).join('')}</div>` : ''}
      ${open ? details(p, c) : ''}
    </li>`;
}

function actions() {
  const picks = chosen(), s = ctx.past, v = ctx.version;
  if (!picks.length) return '';
  if (!v) return `<p class="note">${picks.length} ticked — press <b>Generate</b> above: the CV prints ${picks.length === 1 ? 'it' : 'them'} as ticked, the AI writes the rest.</p>`;
  const others = (v.project_entries || []).filter(e => !picks.some(c => c.project.entry_ids.includes(e.entry_id)));
  return `<div class="acts">
      ${others.length ? `<select class="sel" data-past-replaces aria-label="Where it goes"><option value="">Next to the projects of this CV</option>${others.map(e => `<option value="${esc(e.entry_id)}" ${s.replaces === e.entry_id ? 'selected' : ''}>In place of “${esc(e.title)}”</option>`).join('')}</select>` : ''}
      <button class="btn pri" data-past="add" ${s.busy ? 'disabled' : ''} title="A new version of this CV. Nothing is cut to fit, and your bullet bank is not changed.">${s.busy ? 'Adding…' : `Add ${picks.length} to this CV (v${v.n}) — no AI request`}</button></div>`;
}

function rows() {
  const { hits, shown } = visible(), s = ctx.past;
  return `${shown.length ? `<ul class="pastlist">${shown.map(pastRow).join('')}</ul>` : `<p class="note">${s.query.trim() ? 'No past project has these words.' : 'Nothing yet — a project you write below, or that a CV prints, is listed here for every job.'}</p>`}
    ${hits.length > shown.length || (s.all && !s.query.trim() && hits.length > SHOWN) ? `<button class="btn sm" data-past="all">${s.all ? 'Show fewer' : `Show all ${hits.length}`}</button>` : ''}
    ${actions()}`;
}

export function pastPanel() {
  const s = ctx?.past;
  if (!s) return '';
  if (s.error) return `<div class="pastbox" id="past-projects"><p class="note amber">Past projects could not be read: ${esc(s.error)}</p></div>`;
  return `<div class="pastbox" id="past-projects"><div class="tag">Past projects</div>
      <p class="note">Written up already, best match with this ${s.basis === 'posting' ? 'posting' : 'job title (no posting yet)'} first. No AI request.</p>
      ${s.projects.length > SHOWN ? `<input class="inp" type="search" id="past-search" placeholder="Search: Docker, SQL, chatbot…" aria-label="Search past projects" value="${esc(s.query)}">` : ''}
      <div id="past-rows">${rows()}</div>
      ${s.ideas.length ? `<details class="fold" ${s.ideasOpen ? 'open' : ''} id="past-ideas"><summary><b>To build</b><span class="fmeta">${s.ideas.length} ideas from other jobs, not written up</span></summary>
        <ul class="plain">${s.ideas.map(i => `<li><a href="#/lead/${i.lead_id}/projects" title="Opens the job it was suggested for">${esc(i.title)}</a> <span class="note">~${esc(i.effort_hours)} h · ${esc(i.job)}</span></li>`).join('')}</ul></details>` : ''}
    </div>`;
}

// ---- behaviour ----------------------------------------------------------------------------------------

function redraw() {
  const box = $('#past-rows'), note = $('#past-note');
  if (box) box.innerHTML = rows();
  if (note) note.outerHTML = pastNote();
}

function keep(key, change) {
  const c = choice(row(key));
  ctx.past.picks[key] = { on: c.on, wording: c.wording.id, bullets: c.bullets, ...change };
}

$('#drawer').addEventListener('input', e => {
  if (e.target.id !== 'past-search' || !ctx?.past) return;
  ctx.past.query = e.target.value;
  redraw();
});

$('#drawer').addEventListener('change', e => {
  const key = e.target.closest('[data-past-row]')?.dataset.pastRow, d = e.target.dataset;
  if (!ctx?.past) return;
  if (d.pastReplaces !== undefined) { ctx.past.replaces = e.target.value; return; }
  if (!key) return;
  if (d.pastTick !== undefined) {
    const c = choice(row(key));
    keep(key, { on: e.target.checked, bullets: c.bullets.length ? c.bullets : c.wording.bullets.map((_, i) => i) });
  } else if (d.pastWording !== undefined) {
    keep(key, { wording: e.target.value, bullets: row(key).wordings.find(w => w.id === e.target.value).bullets.map((_, i) => i) });
  } else if (d.pastBullet !== undefined) {
    const n = Number(d.pastBullet), now = choice(row(key)).bullets;
    const bullets = e.target.checked ? [...now, n].sort((a, b) => a - b) : now.filter(i => i !== n);
    keep(key, { bullets, on: bullets.length > 0 });          // a bullet ticked is the project ticked; the last one off takes it out
  } else return;
  const again = Object.entries(d)[0];
  redraw();
  const attr = again[0].replace(/[A-Z]/g, m => `-${m.toLowerCase()}`);
  document.querySelector(`[data-past-row="${key}"] [data-${attr}="${again[1]}"]`)?.focus({ preventScroll: true });
});

$('#drawer').addEventListener('toggle', e => {
  if (e.target.id === 'past-ideas' && ctx?.past && e.target.isConnected) ctx.past.ideasOpen = e.target.open;
}, true);

async function built(project) {
  const b = project.built;
  let done = null;
  await dialog({
    title: `“${project.title}” is built`, ok: 'Save in my bullet bank',
    body: `<p class="note">Say what you built, as something done. ${project.in_bank ? 'This text replaces the planned one in your bullet bank' : 'The project is added to your bullet bank with this text'}; CVs made before stay as they are.</p>
      <label class="note">Type line<input class="inp" data-built="right" maxlength="80" value="${esc(b.right)}"></label>
      ${b.bullets.map((t, i) => `<label class="note">Bullet ${i + 1}<textarea class="ta sm" data-built="bullet" maxlength="300">${esc(t)}</textarea></label>`).join('')}`,
    onOk: async back => {
      const bullets = [...back.querySelectorAll('[data-built="bullet"]')].map(el => el.value.trim()).filter(Boolean);
      if (!bullets.length) { toast('Write at least one bullet'); return false; }
      done = await act(api('POST', '/past-projects/built', { wording: keyOf(project), right: back.querySelector('[data-built="right"]').value, bullets }));
      return !!done;
    },
  });
  return done;
}

$('#drawer').addEventListener('click', async e => {
  const t = e.target.closest('[data-past]');
  if (!t || !ctx?.past) return;
  const key = t.closest('[data-past-row]')?.dataset.pastRow, leadId = ctx.leadId, s = ctx.past;
  ctx.tool = 'projects';
  if (t.dataset.past === 'open') { s.open[key] = !s.open[key]; redraw(); return document.querySelector(`[data-past-row="${key}"] [data-past="open"]`)?.focus({ preventScroll: true }); }
  if (t.dataset.past === 'all') { s.all = !s.all; return redraw(); }
  if (t.dataset.past === 'built') {
    if (!await built(row(key)) || ctx.leadId !== leadId) return;
    ctx.past = null;
    ctx.projects = await api('GET', `/leads/${leadId}/projects`).catch(() => ctx.projects);
    await bindPast(ctx);
    if (ctx.leadId !== leadId) return;
    toast('Saved in your bullet bank as built — CVs from now on print it without “(Planned)”');
    return hooks.render();
  }
  if (t.dataset.past === 'add') {
    if (s.busy) return;
    s.busy = true;
    const replaces = document.querySelector('[data-past-replaces]')?.value;
    const body = { projects: asked(), replaces: replaces ? [replaces] : [] };
    redraw();
    const r = await act(api('POST', `/cv-versions/${ctx.versionId}/past-projects`, body));
    if (ctx.leadId !== leadId) return;
    s.busy = false;
    if (!r) return redraw();
    ctx.past = null;                              // the new version is a source of its own; nothing stays ticked
    await hooks.showVersion(r.version_id, true);
    await bindPast(ctx);
    if (ctx.leadId !== leadId) return;
    toast(`CV v${ctx.version.n} is ready — no AI request`);
    return hooks.render();
  }
});

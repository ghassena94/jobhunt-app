// "Projects for this job", a panel of the CV studio. On top the Past projects (pastprojects.js): what is written up
// already, for this CV without an AI request. Then two things, kept apart:
//   1 · Ideas: projects you could BUILD for the gaps of this posting. Advice — never on a CV, never in the bank.
//   2 · Your own project: you write what you built, one AI request writes it as an entry, the app marks every
//       word that is not from your text for you to read, you edit, and only "Add to bank" (after the diff) writes
//       master_cv.tex.
// Then "Use in this CV": a new version with the entry, put in by the app — no AI request.
import { $, esc, toast } from '../util.js';
import { act, api } from '../api.js';
import { dialog } from '../dialog.js';
import { diffHtml } from '../bank.js';
import { refreshMeta, state } from '../state.js';
import { bindPast, pastPanel } from './pastprojects.js';
import { showTool, tool } from './tools.js';

let ctx = null;
let hooks = { render() {}, async showVersion() {} };

const connected = () => !!state.meta?.provider?.connected;
const SECTION = { education: 'Education', work: 'Work', projects: 'Projects' };

// Called by the CV tab every time it opens for a job: the panel's data is read once (no AI request).
export async function bindProjects(drawerCtx, callbacks) {
  ctx = drawerCtx;
  hooks = callbacks;
  const past = bindPast(drawerCtx, callbacks);           // both lists are read at the same time
  if (!ctx.projects) {
    const leadId = ctx.leadId;
    const loaded = await api('GET', `/leads/${leadId}/projects`).catch(() => null);
    if (ctx.leadId !== leadId) return;                 // another job was opened meanwhile: not its panel
    ctx.projects = loaded;
    ctx.proj = ctx.proj || { said: '', idea: null, busy: '', target: {}, edits: {}, view: '', shown: null };
  }
  await past;
}

export function openProjects(flash = true) {
  ctx.tool = 'projects';
  hooks.render();
  if (flash) showTool('projects');
}

// "Done? Write what you built" — the idea is the starting point, "You said" is empty: the user writes it.
export function startBuilt(ideaId) {
  if (!ctx?.proj || !ctx.projects?.ideas.some(i => i.id === ideaId)) return openProjects();
  Object.assign(ctx.proj, { idea: ideaId, said: '', view: 'own' });
  openProjects();
  const box = $('#proj-said');
  if (box) { box.placeholder = 'What did you build? In your own words, as something done: "I built …"'; box.scrollIntoView({ block: 'center' }); box.focus(); }
}

// "Move into a new project": a bullet you stated in a comment becomes a project draft (one AI request).
export async function moveBullet(versionId, bulletId) {
  if (!ctx.proj || ctx.proj.busy) return;              // one request at a time (a double click is one)
  const leadId = ctx.leadId;
  Object.assign(ctx.proj, { busy: 'draft', view: 'own' });
  openProjects();
  const r = await act(api('POST', `/leads/${leadId}/projects/drafts`, { version_id: versionId, bullet_id: bulletId }));
  if (ctx.leadId !== leadId) return;
  ctx.proj.busy = '';
  if (r) ctx.projects.drafts.push(r.draft);
  refreshMeta().catch(() => {});
  openProjects(false);
}

// ---- pieces -----------------------------------------------------------------------------------------

// The added words in <mark>: one pass over the raw text, every piece escaped (a word is never looked for inside
// markup or an entity that an earlier word put there).
export function marked(text, words) {
  const alt = [...words].sort((a, b) => b.length - a.length).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|');
  if (!alt) return esc(text);
  const re = new RegExp(`(?<![\\p{L}\\p{N}_])(?:${alt})(?![\\p{L}\\p{N}_])`, 'gu');
  let html = '', at = 0;
  for (const m of text.matchAll(re)) { html += `${esc(text.slice(at, m.index))}<mark>${esc(m[0])}</mark>`; at = m.index + m[0].length; }
  return html + esc(text.slice(at));
}

const isoDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const inDays = n => { const d = new Date(); d.setDate(d.getDate() + n); return isoDay(d); };

// "Build by <date>" — the plan to build an idea. A date for Today to remind of; never a fact.
function planLine(idea) {
  const todo = idea.todo;
  if (todo?.done_on) return `<div class="plan note"><span class="chip good">built ✓</span> You wrote what you built on ${esc(todo.done_on)} — it is the draft below, checked like any text of yours.</div>`;
  if (todo) return `<div class="plan"><span class="chip plan-tag" title="A plan, not a fact: it is in no CV and not in your bank">🛠 you plan to build this by ${esc(todo.build_by)}</span>
      <button class="btn sm pri" data-proj="built" data-id="${idea.id}" title="Opens “Your own project” with this idea as the starting point and an empty text: you write what you built.">Done? Write what you built</button>
      <button class="btn sm" data-proj="unplan" data-id="${idea.id}">Drop the plan</button></div>`;
  return `<div class="plan"><label class="note" for="plan-${idea.id}">Build by</label>
      <input type="date" id="plan-${idea.id}" data-plan-date="${idea.id}" min="${inDays(0)}" max="${inDays(365)}" value="${inDays(14)}">
      <button class="btn sm" data-proj="plan" data-id="${idea.id}" title="Nothing is sent. Today reminds you in the last week before the day and asks on the day whether it is done. A plan is never put on a CV or into your bank.">I will build this</button></div>`;
}

function ideaCard(idea) {
  const picked = ctx.proj.idea === idea.id;
  const shown = ctx.proj.shown ? ctx.proj.shown.has(idea.id) : idea === ctx.projects.ideas[0];
  return `<li><details class="fold idea ${picked ? 'on' : ''}" data-idea="${idea.id}" ${shown ? 'open' : ''}>
      <summary><b>${esc(idea.title)}</b><span class="fmeta">${picked ? '<span class="chip good">✓ starting point</span>' : ''}${idea.todo ? `<span class="chip plan-tag">${idea.todo.done_on ? 'built ✓' : '🛠 planned'}</span>` : ''}<span title="A rough estimate">~${esc(idea.effort_hours)} h</span></span></summary>
      <div class="fbody">
      <div>${esc(idea.what_to_build)}</div>
      <div class="chips">${idea.tools.map(t => `<span class="chip kw">${esc(t)}</span>`).join('')}</div>
      ${idea.shows.length ? `<div class="note"><b>Shows:</b> ${idea.shows.map(esc).join(' · ')}</div>` : ''}
      <div class="note"><b>Why it fits:</b> ${esc(idea.why_it_fits)}</div>
      <button class="btn sm" data-proj="pick" data-id="${idea.id}" title="Nothing is sent. The idea stays an idea — it is never a fact about you. You then write what YOU built.">${picked ? '✓ Starting point' : 'Start from this idea'}</button>
      ${planLine(idea)}
    </div></details></li>`;
}

function targetOptions(draft) {
  const t = ctx.projects.targets, chosen = ctx.proj.target[draft.id] || `entry:${t.sections[0]?.title}`;
  const sections = t.sections.map(s => `<option value="entry:${esc(s.title)}" ${chosen === `entry:${s.title}` ? 'selected' : ''}>New entry in “${esc(s.printed)}”${s.new ? ' (a new section of your bank)' : s.printed !== s.title ? ` (“${esc(s.title)}” in your bank)` : ''}</option>`).join('');
  const entries = t.entries.filter(e => e.section !== 'projects').map(e => `<option value="bullets:${esc(e.id)}" ${chosen === `bullets:${e.id}` ? 'selected' : ''}>As bullets under ${esc(SECTION[e.section] || e.section)} — ${esc(e.title)}${e.subtitle ? ` · ${esc(e.subtitle)}` : ''}</option>`).join('');
  return `<select class="sel" data-proj-target="${draft.id}" aria-label="Where it goes" style="max-width:100%">${sections}${entries}</select>`;
}

// "Use in this CV" of a project that is in the bank. It can take the place of a project this CV prints — the one
// the chat turned down (`draft.rejects`) is offered first; every other project of the CV is a choice too.
function useButtons(draft, version) {
  const own = draft.written?.entry_id, printed = version.project_entries || [];
  if (printed.some(p => p.entry_id === own)) return `<p class="note">✓ In this CV (v${version.n}). Take it out again with ✕ under “Projects in this CV”.</p>`;
  const others = printed.filter(p => p.entry_id !== own), turned = others.filter(p => (draft.rejects || []).includes(p.entry_id));
  const tip = 'The app puts the entry into this CV, word for word, and checks the one page. No AI request.';
  const swapTip = t => `A new version of this CV with this project in the place of “${t}”. “${t}” stays in your bullet bank. No AI request.`;
  const swap = (p, cls) => `<button class="btn ${cls}" data-proj="use" data-id="${draft.id}" data-replaces="${esc(p.entry_id)}" data-replaces-title="${esc(p.title)}" title="${esc(swapTip(p.title))}">${cls ? `Use in this CV (v${version.n}), replacing “${esc(p.title)}”` : `“${esc(p.title)}”${p.planned ? ' (planned)' : ''}`}</button>`;
  const rest = others.filter(p => !turned.includes(p));
  return `<div class="acts" data-use-choices>
      ${turned.map(p => swap(p, 'pri')).join('')}
      <button class="btn ${turned.length ? '' : 'pri'}" data-proj="use" data-id="${draft.id}" data-replaces="" title="${tip}">${turned.length ? 'Add next to it instead' : `Use in this CV (v${version.n}) — new version, no AI request`}</button>
    </div>
    ${turned.length ? `<p class="note">You wrote that ${turned.map(p => `“${esc(p.title)}”`).join(' and ')} should make way — so this project takes its place. It stays in your bullet bank.</p>` : ''}
    ${rest.length ? `<div class="acts swapline"><span class="note">…or in the place of:</span>${rest.map(p => swap(p, '')).join('')}</div>` : ''}`;
}

function draftCard(draft) {
  const added = draft.added || [], w = draft.written, typed = ctx.proj.edits[draft.id];
  const p = typed && !w ? typed : draft.project, said = typed && !w ? typed.said : draft.said;       // what was typed since the last check stays
  const by = Object.fromEntries(added.map(f => [f.field, f.words]));
  const words = [...new Set(added.flatMap(f => f.words))];
  if (w) {
    const version = ctx.version;
    return `<li class="pdraft done" data-draft-card="${draft.id}">
        <div class="okbox">✓ <b>${esc(p.title)}</b> is in your bullet bank${w.target === 'bullets' ? ` — as bullets under ${esc(w.entry)}` : ` — a new entry in “${esc(w.section)}”`}.
          <span class="note"><code>master_cv.tex</code> is changed in <code>data/cv_repo</code> only.</span></div>
        <ul class="plain">${p.bullets.map(b => `<li>${esc(b)}</li>`).join('')}</ul>
        ${draft.used_in ? `<p class="note">In this job’s CV since the version made from it.</p>` : ''}
        ${version ? useButtons(draft, version) : '<p class="note">Every CV you generate from now on can use it.</p>'}
      </li>`;
  }
  const status = !added.length
    ? '<div class="okbox" data-proj-status>✓ Every word of the professional version is from your text.</div>'
    : `<div class="notdone" data-proj-status><b>⚠ ${draft.source === 'idea' ? 'This entry comes from a suggestion — you have not written that you built it' : `${words.length} word${words.length === 1 ? ' is' : 's are'} not from your text`}</b>
        <div>${draft.source === 'idea' ? 'Read it before you add it: it says you built the idea. Write on the left what you built, in your own words, then “Check again”.' : `Marked in the professional version: ${words.slice(0, 12).map(x => `“${esc(x)}”`).join(', ')}${words.length > 12 ? ' …' : ''}. Read them before you add the entry to your bank — remove what is not true, or write it into your text on the left — then “Check again”.`}</div></div>`;
  const field = (name, label, value, max) => `<label><span class="note">${label}</span><input class="inp" data-pf="${name}" maxlength="${max}" value="${esc(value)}"></label>
      ${by[name] ? `<div class="wcheck note">${marked(draft.project[name] || '', by[name])}</div>` : ''}`;
  return `<li class="pdraft" data-draft-card="${draft.id}">
      ${draft.idea ? `<p class="note">Started from the idea “${esc(draft.idea.title)}” — the idea is background, only your text counts.</p>` : ''}
      ${draft.from_bullet ? '<p class="note">Moved from a bullet you stated in a comment. “Use in this CV” then takes that bullet out of its old place.</p>' : ''}
      <div class="projgrid">
        <div><div class="tag">You said</div>
          <textarea class="ta" data-pf="said" maxlength="2000" placeholder="What you built, with what, and what for — in your own words">${esc(said)}</textarea>
          <p class="note">What stands here is your statement — the words of the professional version that are not in it are marked.</p></div>
        <div><div class="tag">Professional version</div>
          ${field('title', 'Title', p.title, 80)}
          ${field('subtitle', 'Type line (beside the title)', p.subtitle, 80)}
          ${[0, 1, 2].map(i => `<label><span class="note">Bullet ${i + 1}${i ? ' (optional)' : ''}</span><textarea class="ta sm" data-pf="bullet" maxlength="300">${esc(p.bullets[i] || '')}</textarea></label>
            ${by[`bullets.${i}`] ? `<div class="wcheck note">${marked(draft.project.bullets[i] || '', by[`bullets.${i}`])}</div>` : ''}`).join('')}
          ${field('link', 'Link (optional, printed as text)', p.link, 200)}
        </div>
      </div>
      ${status}
      <div class="acts ptarget">${targetOptions(draft)}
        <button class="btn" data-proj="check" data-id="${draft.id}" title="Stores your edits and compares the two sides again. No AI request.">Check again</button>
        <button class="btn pri" data-proj="preview" data-id="${draft.id}" title="Shows the exact change to master_cv.tex. Nothing is written before you confirm it.">Preview the change…</button>
        <button class="btn" data-proj="discard" data-id="${draft.id}">Discard</button></div>
    </li>`;
}

// `inCv`: the projects the shown version prints, each with its ✕ (HTML of the CV tab)
export function projectsPanel(inCv = '') {
  if (!ctx || !ctx.projects) return '';
  const { ideas, drafts } = ctx.projects, s = ctx.proj;
  const open = drafts.filter(d => !d.written).length, inBank = drafts.length - open;
  const picked = ideas.find(i => i.id === s.idea);
  const off = !connected() || !!s.busy;
  const count = [ideas.length ? `${ideas.length} idea${ideas.length === 1 ? '' : 's'}` : '', open ? `${open} draft${open === 1 ? '' : 's'}` : '', inBank ? `${inBank} in your bank` : ''].filter(Boolean).join(' · ');
  const view = s.view || (drafts.length || s.said || s.idea ? 'own' : 'ideas');
  const tab = (key, label, n) => `<button class="f ${view === key ? 'on' : ''}" data-proj="view" data-view="${key}" aria-pressed="${view === key}">${label}${n ? ` (${n})` : ''}</button>`;
  const own = `<p class="note">Write what you actually built. One AI request turns it into an entry; the app marks every word that is not from your text, for you to read.</p>
      ${picked ? `<p class="note pickline">Starting from the idea <b>“${esc(picked.title)}”</b> — background for the AI only. <button class="btn small" data-proj="unpick">✕ without the idea</button></p>` : ''}
      <textarea id="proj-said" class="ta" maxlength="2000" placeholder='e.g. "built an end-to-end pipeline that tests the impact of image sorting on ML models downstream, extending ORBIT, with Python and scikit-learn"'>${esc(s.said)}</textarea>
      <div class="acts" style="margin-top:8px"><button class="btn pri" data-proj="draft" ${off ? 'disabled' : ''}>${s.busy === 'draft' ? 'Writing…' : 'Write it professionally — 1 AI request'}</button>
        ${picked ? `<button class="btn" data-proj="from-idea" ${off ? 'disabled' : ''} title="One AI request. The entry is then a draft from a suggestion: it can be saved only after you have written, in your own words, what you built.">Write the entry from the idea — 1 AI request</button>` : ''}</div>
      ${drafts.length ? `<ul class="pdrafts" id="proj-drafts">${[...drafts].reverse().map(draftCard).join('')}</ul>` : ''}`;
  const build = `<p class="note">Small projects to <b>build</b>, for what this posting asks and your bullet bank does not show yet. An idea is never put on a CV and never into your bank — only something you built is.</p>
      ${ideas.length ? `<ul class="ideas" id="proj-ideas">${ideas.map(ideaCard).join('')}</ul>` : ''}
      <div class="acts"><button class="btn ${ideas.length ? '' : 'pri'}" data-proj="ideas" ${off ? 'disabled' : ''}>${s.busy === 'ideas' ? 'Asking…' : ideas.length ? 'More ideas — 1 AI request' : 'Suggest projects — 1 AI request'}</button>
        ${ctx.detail.posting ? '' : '<span class="note amber">No posting yet — the ideas would come from the job title only.</span>'}</div>`;
  return tool({ name: 'projects', title: 'Projects for this job', cls: 'projects', meta: count || 'reuse a past project, add one, or get ideas to build',
    body: `${inCv}${pastPanel()}<div class="subtabs">${tab('own', 'Your own project', drafts.length)}${tab('ideas', 'Ideas to build', ideas.length)}</div>
      ${view === 'own' ? own : build}
      ${connected() ? '' : '<p class="note amber">Connect AI in <a href="#/settings">Settings</a> for ideas and for the professional version.</p>'}` });
}

// ---- behaviour ----------------------------------------------------------------------------------------

function fieldsOf(card) {
  const value = name => card.querySelector(`[data-pf="${name}"]`)?.value ?? '';
  return { said: value('said'), title: value('title'), subtitle: value('subtitle'), link: value('link'),
           bullets: [...card.querySelectorAll('[data-pf="bullet"]')].map(el => el.value.trim()).filter(Boolean) };
}

function replaceDraft(draft) {
  const at = ctx.projects.drafts.findIndex(d => d.id === draft.id);
  if (at >= 0) ctx.projects.drafts[at] = draft; else ctx.projects.drafts.push(draft);
}

async function saveEdits(id) {
  const card = document.querySelector(`[data-draft-card="${id}"]`);
  if (!card) return null;
  const leadId = ctx.leadId;
  if (ctx.leadId !== leadId || !card.isConnected) return null;
  const r = await act(api('PUT', `/projects/drafts/${id}`, fieldsOf(card)));
  if (ctx.leadId !== leadId) return null;
  if (r) { replaceDraft(r.draft); delete ctx.proj.edits[id]; }
  return r?.draft || null;
}

async function makeDraft(body) {
  if (ctx.proj.busy) return;
  const leadId = ctx.leadId;
  ctx.proj.busy = 'draft';
  hooks.render();
  const r = await act(api('POST', `/leads/${leadId}/projects/drafts`, body));
  if (ctx.leadId !== leadId) return;
  ctx.proj.busy = '';
  if (r) {
    ctx.projects.drafts.push(r.draft); ctx.proj.said = ''; ctx.proj.idea = null;
    if (body.idea_id) ctx.projects.ideas = (await api('GET', `/leads/${leadId}/projects`).catch(() => null))?.ideas || ctx.projects.ideas;   // its to-do may be done now
  }
  refreshMeta().catch(() => {});
  hooks.render();
  if (r) $('#proj-drafts')?.scrollIntoView({ block: 'nearest' });
}

$('#drawer').addEventListener('input', e => {
  if (!ctx?.proj) return;
  if (e.target.id === 'proj-said') ctx.proj.said = e.target.value;
  const card = e.target.dataset.pf ? e.target.closest('[data-draft-card]') : null;
  if (card) ctx.proj.edits[card.dataset.draftCard] = fieldsOf(card);
});

$('#drawer').addEventListener('change', e => {
  if (!ctx?.proj) return;
  if (e.target.dataset.projTarget) ctx.proj.target[e.target.dataset.projTarget] = e.target.value;
});

$('#drawer').addEventListener('toggle', e => {
  if (!ctx?.proj || !e.target.matches('.idea[data-idea]') || !e.target.isConnected) return;
  ctx.proj.shown = new Set([...document.querySelectorAll('.idea[data-idea][open]')].map(el => Number(el.dataset.idea)));
}, true);

$('#drawer').addEventListener('click', async e => {
  const t = e.target.closest('[data-proj]');
  if (!t || !ctx?.projects) return;
  const s = ctx.proj, id = Number(t.dataset.id), action = t.dataset.proj, leadId = ctx.leadId;
  const same = () => ctx.leadId === leadId;            // after an await: is this still the job the click was for?
  ctx.tool = 'projects';
  if (action === 'view') { s.view = t.dataset.view; hooks.render(); return document.querySelector(`[data-proj="view"][data-view="${s.view}"]`)?.focus({ preventScroll: true }); }
  if (action === 'ideas') {
    if (s.busy) return;
    s.busy = 'ideas';
    hooks.render();
    const r = await act(api('POST', `/leads/${leadId}/projects/ideas`, {}));
    if (!same()) return;
    s.busy = '';
    if (r) { ctx.projects.ideas = r.ideas; toast(r.added ? `${r.added} idea${r.added === 1 ? '' : 's'} — things to build, not CV lines` : 'No new idea this time'); }
    refreshMeta().catch(() => {});
    return hooks.render();
  }
  if (action === 'pick') { s.idea = s.idea === id ? null : id; if (s.idea) s.view = 'own'; hooks.render(); return $('#proj-said')?.focus(); }
  if (action === 'unpick') { s.idea = null; return hooks.render(); }
  if (action === 'plan' || action === 'unplan') {      // a date on the idea — nothing is sent to the AI
    const build_by = action === 'plan' ? (document.querySelector(`[data-plan-date="${id}"]`)?.value || '') : '';
    if (action === 'plan' && !build_by) return toast('Choose the day first');
    const r = await act(api('PUT', `/projects/ideas/${id}/todo`, { build_by }));
    if (!r || !same()) return;
    ctx.projects.ideas = ctx.projects.ideas.map(i => (i.id === id ? r.idea : i));
    toast(action === 'plan' ? `Planned — Today reminds you before ${r.idea.todo.build_by}. A plan is not on your CV.` : 'Plan dropped');
    return hooks.render();
  }
  if (action === 'built') return startBuilt(id);
  if (action === 'draft') {
    if (!s.said.trim()) { toast('Write what you built first'); return $('#proj-said')?.focus(); }
    return makeDraft({ said: s.said, ...(s.idea ? { idea_id: s.idea } : {}) });
  }
  if (action === 'from-idea') return makeDraft({ said: '', idea_id: s.idea });
  if (action === 'check') { if (await saveEdits(id)) { hooks.render(); toast('Checked again — no AI request'); } return; }
  if (action === 'discard') {
    if (!await act(api('DELETE', `/projects/drafts/${id}`)) || !same()) return;
    ctx.projects.drafts = ctx.projects.drafts.filter(d => d.id !== id);
    return hooks.render();
  }
  if (action === 'preview') {
    const choice = document.querySelector(`[data-proj-target="${id}"]`)?.value || '';
    const draft = await saveEdits(id);               // what is previewed is what stands in the fields
    if (!draft) return;
    hooks.render();
    const [kind, ...rest] = choice.split(':');
    const body = { target: kind === 'bullets' ? 'bullets' : 'entry',
                   ...(kind === 'bullets' ? { entry_id: rest.join(':') } : { section: rest.join(':') }) };
    const preview = await act(api('POST', `/projects/drafts/${id}/preview`, body));
    if (!same()) return;
    if (!preview) return document.querySelector(`[data-draft-card="${id}"] [data-proj-status]`)?.scrollIntoView({ block: 'center' });
    const ok = await dialog({
      title: 'This is added to master_cv.tex', ok: 'Add to bank', cancel: 'Cancel',
      body: `<p class="note">${preview.created ? `A new entry <b>${esc(preview.entry)}</b> in “${esc(preview.section)}”${preview.new_section ? ' (a new section)' : ''}` : `${preview.bullets.length} bullet${preview.bullets.length === 1 ? '' : 's'} into <b>${esc(preview.entry)}</b>`} — nothing else changes:</p>
        <pre class="diff" id="proj-diff">${diffHtml(preview.diff)}</pre>
        <p class="note">The file is changed in <code>data/cv_repo</code> only: JobHunt never sends it anywhere.</p>`,
    });
    if (!ok || !same()) return;
    const done = await act(api('POST', `/projects/drafts/${id}/write`, body));
    if (!done || !same()) return;
    replaceDraft(done.draft);
    const fresh = await api('GET', `/leads/${leadId}/projects`).catch(() => null);
    if (!same()) return;
    if (fresh) ctx.projects = fresh;
    toast('Added to your bullet bank — every CV from now on can use it');
    if (ctx.versionId) await hooks.showVersion(ctx.versionId).catch(() => {});
    return hooks.render();
  }
  if (action === 'use') {
    t.disabled = true;
    const replaced = t.dataset.replaces ? [t.dataset.replaces] : [];          // the project it takes the place of — the click says it
    const r = await act(api('POST', `/projects/drafts/${id}/use`, { version_id: ctx.versionId, replaces: replaced }));
    if (!same()) return;
    if (!r) { t.disabled = false; return; }
    const fresh = await api('GET', `/leads/${leadId}/projects`).catch(() => null);
    if (!same()) return;
    if (fresh) ctx.projects = fresh;
    await hooks.showVersion(r.version_id, true);
    toast(replaced.length ? `CV v${ctx.version.n} is ready — your project replaced “${t.dataset.replacesTitle}”, no AI request`
      : `CV v${ctx.version.n} is ready — your project is in, no AI request`);
    return hooks.render();
  }
});

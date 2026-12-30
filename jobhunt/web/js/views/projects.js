// "Projects for this job", a panel of the CV studio. On top the Past projects (pastprojects.js): what is written up
// already, and which of them the AI chose for this CV and why. (A new project for the job the AI adds itself when it
// writes the CV.) Then your own project: you write what you built, one AI request writes it as an entry, the app
// marks every word that is not from your text for you to read, you edit, and only "Add to bank" (after the diff)
// writes master_cv.tex.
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
    ctx.proj = ctx.proj || { said: '', busy: '', target: {}, edits: {} };
  }
  await past;
}

export function openProjects(flash = true) {
  ctx.tool = 'projects';
  hooks.render();
  if (flash) showTool('projects');
}

// "Move into a new project": a bullet you stated in a comment becomes a project draft (one AI request).
export async function moveBullet(versionId, bulletId) {
  if (!ctx.proj || ctx.proj.busy) return;              // one request at a time (a double click is one)
  const leadId = ctx.leadId;
  ctx.proj.busy = 'draft';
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
  const swap = (p, cls) => `<button class="btn ${cls}" data-proj="use" data-id="${draft.id}" data-replaces="${esc(p.entry_id)}" data-replaces-title="${esc(p.title)}" title="${esc(swapTip(p.title))}">${cls ? `Use in this CV (v${version.n}), replacing “${esc(p.title)}”` : `“${esc(p.title)}”`}</button>`;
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
    : `<div class="notdone" data-proj-status><b>⚠ ${words.length} word${words.length === 1 ? ' is' : 's are'} not from your text</b>
        <div>Marked in the professional version: ${words.slice(0, 12).map(x => `“${esc(x)}”`).join(', ')}${words.length > 12 ? ' …' : ''}. Read them before you add the entry to your bank — remove what is not true, or write it into your text on the left — then “Check again”.</div></div>`;
  const field = (name, label, value, max) => `<label><span class="note">${label}</span><input class="inp" data-pf="${name}" maxlength="${max}" value="${esc(value)}"></label>
      ${by[name] ? `<div class="wcheck note">${marked(draft.project[name] || '', by[name])}</div>` : ''}`;
  return `<li class="pdraft" data-draft-card="${draft.id}">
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
  const { drafts } = ctx.projects, s = ctx.proj;
  const open = drafts.filter(d => !d.written).length, inBank = drafts.length - open;
  const off = !connected() || !!s.busy;
  const count = [open ? `${open} draft${open === 1 ? '' : 's'}` : '', inBank ? `${inBank} in your bank` : ''].filter(Boolean).join(' · ');
  const own = `<div class="tag">Your own project</div>
      <p class="note">Write what you actually built. One AI request turns it into an entry; the app marks every word that is not from your text, for you to read.</p>
      <textarea id="proj-said" class="ta" maxlength="2000" placeholder='e.g. "built an end-to-end pipeline that tests the impact of image sorting on ML models downstream, extending ORBIT, with Python and scikit-learn"'>${esc(s.said)}</textarea>
      <div class="acts" style="margin-top:8px"><button class="btn pri" data-proj="draft" ${off ? 'disabled' : ''}>${s.busy === 'draft' ? 'Writing…' : 'Write it professionally — 1 AI request'}</button></div>
      ${drafts.length ? `<ul class="pdrafts" id="proj-drafts">${[...drafts].reverse().map(draftCard).join('')}</ul>` : ''}`;
  return tool({ name: 'projects', title: 'Projects for this job', cls: 'projects', meta: count || 'what the AI chose, a past project, or one of your own',
    body: `${inCv}${pastPanel()}
      ${own}
      ${connected() ? '' : '<p class="note amber">Connect AI in <a href="#/settings">Settings</a> for the professional version.</p>'}` });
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
    ctx.projects.drafts.push(r.draft); ctx.proj.said = '';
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

$('#drawer').addEventListener('click', async e => {
  const t = e.target.closest('[data-proj]');
  if (!t || !ctx?.projects) return;
  const s = ctx.proj, id = Number(t.dataset.id), action = t.dataset.proj, leadId = ctx.leadId;
  const same = () => ctx.leadId === leadId;            // after an await: is this still the job the click was for?
  ctx.tool = 'projects';
  if (action === 'draft') {
    if (!s.said.trim()) { toast('Write what you built first'); return $('#proj-said')?.focus(); }
    return makeDraft({ said: s.said });
  }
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

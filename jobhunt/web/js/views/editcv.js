// "Edit this CV", a panel of the CV studio: the CV as it is printed, piece by piece. Every click that changes
// something makes a new version at once (POST /cv-versions/<id>/edit) — the app does it, no AI request, and the bullet
// bank is not written: what is typed here belongs to this CV only, until "Save to bank".
import { $, esc, toast } from '../util.js';
import { act, api } from '../api.js';
import { confirmDialog } from '../dialog.js';
import { bankDialog } from '../bank.js';
import { rich } from '../diff.js';
import { tool } from './tools.js';

let ctx = null, hooks = null;            // hooks: { busy(), show(versionId), render() }

export function bindEdit(drawerCtx, callbacks) {
  ctx = drawerCtx;
  hooks = callbacks;
  ctx.edit = ctx.edit || { at: null, shown: new Set() };     // at: { kind, id } — the one small form that is open; shown: the opened entries
}

const at = (kind, id) => ctx.edit.at && ctx.edit.at.kind === kind && ctx.edit.at.id === id;
const off = () => (hooks.busy() ? 'disabled' : '');
const btn = (action, label, title, data = '', cls = '') => `<button class="btn sm ${cls}" data-ed="${action}" ${data} ${off()} title="${esc(title)}">${label}</button>`;

function bulletRow(entry, b, i, n) {
  const id = `data-id="${esc(b.id)}"`;
  if (at('bullet', b.id)) {
    return `<li class="edrow editing"><textarea class="ta sm" id="ed-text" maxlength="600">${esc(b.text)}</textarea>
      <div class="acts">${btn('save-bullet', 'Save — new version', 'The bullet reads like this in this CV. No AI request.', id, 'pri')}${btn('cancel', 'Cancel', 'Nothing changes')}</div>
      <p class="note">**two asterisks** make bold. The change is in this CV only.</p></li>`;
  }
  const bank = b.in_bank ? '' : `<span class="edfrom">${entry.local
    ? '<span class="note" title="Save the project to your bank first — its bullets go with it.">this CV only</span>'
    : `<span class="note">this CV only</span> ${btn('bank-bullet', 'Save to bank…', 'Opens the bullet for you to read. It is written into master_cv.tex only when you confirm.', `${id} data-entry="${esc(entry.entry_id)}"`)}`}</span>`;
  const icon = (action, label, title, data) => `<button class="edicon" data-ed="${action}" ${data} ${off()} title="${esc(title)}" aria-label="${esc(title)}">${label}</button>`;
  return `<li class="edrow"><div class="edmain"><button class="edtext" data-ed="open" data-kind="bullet" ${id} ${off()} title="Click to rewrite">${rich(b.text)}</button>${bank}</div>
    <span class="edacts">${icon('move-bullet', '↑', 'Move this bullet up', `${id} data-dir="up" ${i ? '' : 'disabled'}`)}${icon('move-bullet', '↓', 'Move this bullet down', `${id} data-dir="down" ${i < n - 1 ? '' : 'disabled'}`)}${icon('delete-bullet', '✕', 'Take this bullet out — a new version, no AI request', id)}</span></li>`;
}

function headingForm(action, entry, label) {
  const field = (name, text, value) => `<label><span class="note">${text}</span><input class="inp" data-edf="${name}" maxlength="200" value="${esc(value || '')}"></label>`;
  return `<div class="edform">
      ${field('title', 'Title', entry.title)}
      ${field('right', 'Beside the title (dates, or the type of a project)', entry.right)}
      ${field('line2_left', 'Second line, left (employer, degree, link)', entry.line2_left)}
      ${field('line2_right', 'Second line, right (place)', entry.line2_right)}
      ${action === 'save-entry' ? '<label><span class="note">First bullet (a project needs one)</span><textarea class="ta sm" data-edf="bullet" maxlength="600"></textarea></label>' : ''}
      <div class="acts">${btn(action, label, 'A new version of this CV. No AI request; your bullet bank is not changed.', `data-id="${esc(entry.entry_id || '')}" data-section="${esc(entry.section || '')}" data-section-title="${esc(entry.section_title || '')}"`, 'pri')}${btn('cancel', 'Cancel', 'Nothing changes')}</div>
    </div>`;
}

function entryBlock(section, entry, i, n) {
  const id = `data-id="${esc(entry.entry_id)}"`;
  const sub = [entry.right, entry.line2_left, entry.line2_right].filter(Boolean).map(esc).join(' · ');
  const bank = entry.local && !entry.in_bank && section.kind === 'projects'
    ? btn('bank-entry', 'Save to bank…', 'Writes this project — its heading and its bullets as they stand here — into master_cv.tex. Not committed.', `${id} data-title="${esc(entry.title)}"`) : '';
  const count = entry.bullets.length;
  return `<details class="fold edentry" data-entry="${esc(entry.entry_id)}" ${ctx.edit.shown.has(String(entry.entry_id)) ? 'open' : ''}>
      <summary><span class="fwords"><b>${esc(entry.title)}</b>${sub ? `<span class="note">${sub}</span>` : ''}</span><span class="fmeta">${entry.local ? '<span class="chip" title="This entry is in this CV only — not in your bullet bank.">this CV only</span>' : ''}${count} bullet${count === 1 ? '' : 's'}</span></summary>
      <div class="fbody">
      ${at('rename', entry.entry_id) ? headingForm('save-rename', entry, 'Save heading — new version') : ''}
      <ul class="edlist">${entry.bullets.map((b, k) => bulletRow(entry, b, k, count)).join('')}</ul>
      ${at('add-bullet', entry.entry_id)
        ? `<div class="edform"><textarea class="ta sm" id="ed-text" maxlength="600" placeholder="The new bullet, in your words"></textarea>
            <div class="acts">${btn('save-add-bullet', 'Add — new version', 'The bullet is added to this entry, in this CV only. No AI request.', id, 'pri')}${btn('cancel', 'Cancel', 'Nothing changes')}</div></div>` : ''}
      <div class="edfoot">${btn('open', '+ Bullet', 'Add a bullet to this entry — in this CV only', `data-kind="add-bullet" ${id}`)}
        ${btn('open', 'Change heading', 'Change the heading this CV prints — your bank keeps its own', `data-kind="rename" ${id}`)}
        ${i ? btn('move-entry', '↑ Move up', 'Move this entry up in its section', `${id} data-dir="up"`) : ''}${i < n - 1 ? btn('move-entry', '↓ Move down', 'Move this entry down in its section', `${id} data-dir="down"`) : ''}${bank}
        ${btn('delete-entry', 'Delete entry', 'A new version of this CV without this entry. No AI request.', `${id} data-title="${esc(entry.title)}"`, 'danger')}</div>
      </div></details>`;
}

const allLabel = () => (ctx.version.editor.sections.flatMap(s => s.entries).every(e => ctx.edit.shown.has(String(e.entry_id))) ? 'Close all' : 'Open all');

function sectionBlock(s) {
  const key = `data-key="${esc(s.key)}"`;
  return `<div class="edsection">
      <div class="edsechead"><span class="tag">${esc(s.title)}</span>
        <span class="edacts">${btn('open', '+ Entry', 'Add an entry to this section — in this CV only', `data-kind="add-entry" data-id="${esc(s.key)}"`)}
          ${btn('delete-section', 'Delete section', 'A new version of this CV without this whole section. No AI request.', `${key} data-title="${esc(s.title)}"`, 'danger')}</span></div>
      ${at('add-entry', s.key) ? headingForm('save-entry', { section: s.kind, section_title: s.kind === 'projects' ? s.section_title : '' }, 'Add entry — new version') : ''}
      ${s.entries.map((e, i) => entryBlock(s, e, i, s.entries.length)).join('')}
    </div>`;
}

export function editPanel(v) {
  const ed = v.editor;
  if (!ed || !ctx) return '';
  const missing = [['education', 'Education'], ['work', 'Work Experience']].filter(([k]) => !ed.sections.some(s => s.key === k));
  const entries = ed.sections.flatMap(s => s.entries), bullets = entries.reduce((n, e) => n + e.bullets.length, 0);
  return tool({ name: 'edit', title: 'Edit this CV', cls: 'editpanel',
    meta: `${entries.length} entr${entries.length === 1 ? 'y' : 'ies'} · ${bullets} bullet${bullets === 1 ? '' : 's'} · by hand, no AI`, body: `
      <div class="edintro"><p class="note">Open an entry, click a bullet to rewrite it. Each change is a new version at once; the one before stays, and your bullet bank changes only with “Save to bank”.</p>
        ${entries.length ? `<button class="btn sm" data-ed="all">${allLabel()}</button>` : ''}</div>
      <div class="edsection">
        <div class="edsechead"><span class="tag">Summary</span><span class="edacts">${at('summary', '') || ed.summary ? '' : btn('open', '+ Summary', 'Rewrite the summary by hand', 'data-kind="summary" data-id=""')}
          ${ed.summary ? btn('delete-section', 'Delete section', 'A new version of this CV without the summary. No AI request.', 'data-key="summary" data-title="Summary"', 'danger') : ''}</span></div>
        ${at('summary', '')
          ? `<div class="edform"><textarea class="ta" id="ed-text" maxlength="1500">${esc(ed.summary)}</textarea>
              <div class="acts">${btn('save-summary', 'Save — new version', 'The summary reads like this in this CV. No AI request.', '', 'pri')}${btn('cancel', 'Cancel', 'Nothing changes')}</div></div>`
          : ed.summary ? `<button class="edtext" data-ed="open" data-kind="summary" data-id="" ${off()} title="Click to rewrite">${rich(ed.summary)}</button>` : '<p class="note">This CV has no summary.</p>'}
      </div>
      ${ed.sections.map(sectionBlock).join('')}
      <div class="edsection">
        <div class="edsechead"><span class="tag">Add</span><span class="edacts">
          ${missing.map(([k, label]) => btn('open', `+ ${label} entry`, 'This CV has no such section now — an entry brings it back', `data-kind="add-entry" data-id="${k}"`)).join('')}
          ${btn('open', '+ Entry in a new section', 'A new section of projects with a title of your own — in this CV only', 'data-kind="add-entry" data-id="projects:"')}</span></div>
        ${missing.filter(([k]) => at('add-entry', k)).map(([k]) => headingForm('save-entry', { section: k, section_title: '' }, 'Add entry — new version')).join('')}
        ${at('add-entry', 'projects:') ? `<label class="edform"><span class="note">Title of the new section</span><input class="inp" id="ed-new-section" maxlength="80" placeholder="e.g. Open Source"></label>
          ${headingForm('save-entry', { section: 'projects', section_title: '' }, 'Add entry — new version')}` : ''}
      </div>
      ${ed.has_skills ? `<div class="edsection"><div class="edsechead"><span class="tag">Skills</span><span class="edacts">${btn('delete-section', 'Delete section', 'A new version of this CV without the skills section. No AI request.', 'data-key="skills" data-title="Skills"', 'danger')}</span></div>
        <p class="note">The items of the skills section are chosen by the AI — ask for a change in the feedback box.</p></div>` : ''}` });
}

const entryIds = () => (ctx.version?.editor?.sections || []).flatMap(s => s.entries).map(e => String(e.entry_id));

async function send(op, done) {
  const leadId = ctx.leadId;
  const r = await act(api('POST', `/cv-versions/${ctx.versionId}/edit`, op));
  if (!ctx || ctx.leadId !== leadId) return;
  if (!r) return hooks.render();
  ctx.edit.at = null;
  const before = entryIds();
  await hooks.show(r.version_id);
  if (op.op === 'add_entry') entryIds().filter(id => !before.includes(id)).forEach(id => ctx.edit.shown.add(id));      // the new one is open
  toast(`CV v${ctx.version.n} — ${done}, no AI request`);
  hooks.render();
}

$('#drawer').addEventListener('toggle', e => {
  if (!ctx?.edit || !e.target.matches('.edentry') || !e.target.isConnected) return;
  ctx.edit.shown[e.target.open ? 'add' : 'delete'](e.target.dataset.entry);
  const all = $('[data-ed="all"]');
  if (all) all.textContent = allLabel();
}, true);

$('#drawer').addEventListener('click', async e => {
  const t = e.target.closest('[data-ed]');
  if (!t || !ctx?.edit || !ctx.version) return;
  const d = t.dataset, action = d.ed;
  const text = () => ($('#ed-text')?.value || '').trim();
  if (action === 'all') { const all = [...document.querySelectorAll('.edentry')], on = all.some(el => !el.open); all.forEach(el => { el.open = on; }); return; }
  if (action === 'open') { ctx.tool = 'edit'; ctx.edit.at = { kind: d.kind, id: d.id }; hooks.render(); $('#ed-text, .edform .inp')?.focus(); return; }
  if (action === 'cancel') { ctx.edit.at = null; return hooks.render(); }
  if (action === 'bank-bullet') {
    const b = ctx.version.editor.sections.flatMap(s => s.entries).flatMap(en => en.bullets).find(x => x.id === d.id);
    if (b && await bankDialog({ entry_id: d.entry, text: b.text })) { await hooks.show(ctx.versionId); hooks.render(); }
    return;
  }
  if (action === 'bank-entry') {
    const ok = await confirmDialog({ title: 'Save this project to your bullet bank?', ok: 'Save to bank',
      text: `“${d.title}” — its heading and its bullets as this CV prints them — is written into master_cv.tex as a new entry.\n\nThe file is changed in data/cv_repo only: JobHunt never sends it anywhere.` });
    if (!ok) return;
    const r = await act(api('POST', `/cv-versions/${ctx.versionId}/entries/bank`, { entry_id: d.id }));
    if (r) { toast(`“${d.title}” is in your bullet bank — every CV from now on can use it`); await hooks.show(ctx.versionId); hooks.render(); }
    return;
  }
  if (hooks.busy()) return;
  t.disabled = true;
  if (action === 'delete-bullet') return send({ op: 'delete_bullet', bullet_id: d.id }, 'the bullet is out');
  if (action === 'delete-entry') return send({ op: 'delete_entry', entry_id: d.id }, `without “${d.title}”`);
  if (action === 'delete-section') {
    if (!await confirmDialog({ title: `Delete the section “${d.title}”?`, ok: 'Delete section', text: 'A new version of this CV without the whole section. The version before stays, and your bullet bank is not changed.' })) { t.disabled = false; return; }
    return send({ op: 'delete_section', section: d.key }, `without “${d.title}”`);
  }
  if (action === 'move-bullet') return send({ op: 'move_bullet', bullet_id: d.id, direction: d.dir }, 'the bullet moved');
  if (action === 'move-entry') return send({ op: 'move_entry', entry_id: d.id, direction: d.dir }, 'the entry moved');
  if (action === 'save-bullet') return send({ op: 'edit_bullet', bullet_id: d.id, text: text() }, 'your wording is in');
  if (action === 'save-summary') return send({ op: 'edit_summary', text: text() }, 'your summary is in');
  if (action === 'save-add-bullet') return send({ op: 'add_bullet', entry_id: d.id, text: text() }, 'your bullet is in');
  const form = t.closest('.edform');
  const field = name => (form?.querySelector(`[data-edf="${name}"]`)?.value || '').trim();
  const header = { title: field('title'), right: field('right'), line2_left: field('line2_left'), line2_right: field('line2_right') };
  if (action === 'save-rename') return send({ op: 'rename_entry', entry_id: d.id, ...header }, 'the heading is changed');
  if (action === 'save-entry') {
    const bullet = field('bullet');
    return send({ op: 'add_entry', section: d.section, section_title: d.sectionTitle || ($('#ed-new-section')?.value || '').trim(),
                  ...header, bullets: bullet ? [bullet] : [] }, `“${header.title}” is in`);
  }
});

// CV studio — the drawer's CV tab: Generate, progress, PDF, what changed, fact check, regenerate.
import { commentChanged, languageNote } from '../language.js';
import { newTicks, refreshTicks, sendable, tickBox, tickEvent } from '../ticks.js';
import { $, esc, revealButton, toast } from '../util.js';
import { act, api } from '../api.js';
import { CATEGORY, awaitAnalysis, refreshMeta, state } from '../state.js';
import { rich, wordDiff } from '../diff.js';
import { reloadDetail } from '../drawer.js';
import { publishDialog } from '../publish.js';
import { dialog } from '../dialog.js';
import { bankDialog } from '../bank.js';
import { bindProjects, moveBullet, openProjects, projectsPanel, startBuilt } from './projects.js';
import { bindEdit, editPanel } from './editcv.js';
import { keywordChips } from './fittab.js';
import { formQuestions } from './answerstab.js';

const STAGES = [['preparing', 'Preparing'], ['drafting', 'Drafting'], ['checking', 'Checking facts'],
                ['compiling', 'Compiling'], ['fitting', 'Finishing']];
const PACK_STAGES = [['letter', 'Cover letter'], ['answers', 'Form answers']];
const PACK_WORD = { made: 'written', kept: 'kept as it is', failed: 'not written' };
const ERROR_ACTION = { no_provider: 'settings', provider_auth: 'settings', budget_reached: 'settings' };
const STATUS_LABEL = { kept: 'kept', reworded: 'reworded', added: 'swapped in', removed: 'removed',
                       dropped_for_fit: 'dropped to fit', reverted: 'reverted by fact check' };
let timer = null;
let ctx = null;

export function stopPolling() { clearInterval(timer); timer = null; }

const connected = () => !!state.meta?.provider?.connected;
const lang = () => ctx.language || 'auto';

// ---- pieces ---------------------------------------------------------------------------------

// T199: nothing is cut to fit — a CV that is longer than a page says so, and shortening it is the user's click
function pagesMark(v) {
  const pages = v?.pages || 1;
  if (pages === 1) return '<span class="ok1">1 page ✓</span>';
  return `<span class="ok1 bad" id="cv-pages" title="Nothing was cut to make it fit. Shorten it with the button, or take out what you do not need under “Edit this CV”.">${pages} pages</span>
    <button class="btn sm" id="cv-fit" ${busy() || !connected() ? 'disabled' : ''} title="One AI request: bullets are shortened and the least important ones taken out until the CV is one page. The new version names every bullet it took out or shortened.">Make it fit on one page</button>`;
}

function pdfPane() {
  const versions = ctx.detail.versions;
  if (!versions.length) {
    return `<div class="pdfpane"><div class="nopdf"><div><b>No CV yet</b><br><span class="note">Press Generate — the tailored PDF appears here.</span></div></div></div>`;
  }
  return `<div class="pdfpane">
    <div class="vbar">${versions.map(v => `<button class="f ${v.id === ctx.versionId ? 'on acc' : ''}" data-version="${v.id}" title="${esc(v.comment || '')}">v${v.n}</button>`).join('')}
      ${pagesMark(ctx.version)}${marginMark(ctx.version)}${atsMark(ctx.version)}${ctx.version?.language === 'de' ? '<span class="chip" title="German CV">DE</span>' : ''}
      <span class="vacts">${ctx.version ? (ctx.version.saved_folder
        ? `<span class="chip app" title="This version is in application_cvs/${esc(ctx.version.saved_folder)}">saved ✓</span>${revealButton(ctx.version.saved_folder)}`
        : '<button class="btn pri" data-save title="Writes cv.tex, cv.pdf (also under its upload name), job.md — and the cover letter if the job has one — into your CV repo and adds the job to tracker.md. Nothing is committed.">Save to applications</button>') : ''}
      <a class="btn" href="/api/cv-versions/${ctx.versionId}/pdf" target="_blank" rel="noopener" title="Open the PDF in a new tab">PDF ↗</a></span></div>
    <iframe class="pdf" title="CV preview" src="/api/cv-versions/${ctx.versionId}/pdf#toolbar=0&amp;navpanes=0&amp;view=FitH"></iframe>
  </div>`;
}

function runBox() {
  const run = ctx.run;
  if (!run) return '';
  if (run.status === 'failed') {
    const toSettings = ERROR_ACTION[run.error?.code] === 'settings';
    return `<div class="errbox"><b>The CV could not be made</b>
      <pre>${esc(run.error?.message || 'Unknown error')}</pre>
      <div class="acts">${toSettings ? '<a class="btn pri" href="#/settings">Open Settings</a>' : ''}<button class="btn ${toSettings ? '' : 'pri'}" id="cv-retry">Retry</button></div></div>`;
  }
  if (run.status === 'done') return '';
  const stages = run.pack ? [...STAGES, ...PACK_STAGES] : STAGES;
  const at = stages.findIndex(([s]) => s === run.stage);
  return `<ol class="stages">${stages.map(([s, label], i) =>
    `<li class="${i < at ? 'past' : i === at ? 'now' : ''}">${label}</li>`).join('')}</ol>`;
}

// What the last apply-pack run made (T33): one line per document, with the way to it.
function packBox() {
  const p = ctx.packResult;
  if (!p) return '';
  const line = (label, status, tab, error) => `<li class="${status === 'failed' ? 'bad' : 'ok'}"><b>${label}</b> ${esc(PACK_WORD[status] || status)}${error ? ` — ${esc(error)}` : ''} <a href="#/lead/${ctx.leadId}/${tab}">${status === 'failed' ? 'Try there' : 'Open'} →</a></li>`;
  const failed = Object.keys(p.errors || {}).length;
  return `<div class="okbox ${failed ? 'warn' : ''}" id="pack-result"><b>Apply pack ${failed ? 'is partly ready' : 'is ready'}</b>
    <ul class="plain pack">
      <li class="ok"><b>CV</b> ${p.cv === 'kept' ? 'kept — the job already had one' : 'made'} — read it on the left, then “Save to applications”.</li>
      ${line('Cover letter', p.letter, 'letter', p.errors?.letter)}
      ${line('Form answers', p.answers, 'answers', p.errors?.answers)}
    </ul></div>`;
}

// The user, 15 Dec 2026: every change is visible — what this version changed against the one it was made from …
const SINCE_LABEL = { added: 'added', removed: 'taken out', reworded: 'reworded', moved: 'moved here', moved_out: 'moved away',
                      reordered: 'order changed' };
const LANGUAGE_NAME = { en: 'English', de: 'German' };

function sinceView(v) {
  const d = v.since_previous;
  if (!d) return '';
  if (!d.count) return `<div class="ent since" id="cv-since"><h4>Since v${esc(String(d.n))}</h4><p class="note">Nothing in the text changed.</p></div>`;
  const bullet = b => {
    const text = b.status === 'reworded' ? wordDiff(b.before, b.after)
      : b.status === 'removed' || b.status === 'moved_out' ? `<span class="gone">${rich(b.before)}</span>${b.to ? ` <small>→ ${esc(b.to)}</small>` : ''}`
      : b.status === 'reordered' ? '<span class="note">The bullets of this entry are in another order.</span>'
      : `${rich(b.after)}${b.from ? ` <small>(from ${esc(b.from)})</small>` : ''}`;
    const cls = b.status === 'moved_out' ? 'removed' : b.status === 'moved' ? 'added' : b.status;
    return `<li class="chg ${esc(cls)}"><span class="st">${esc(SINCE_LABEL[b.status] || b.status)}</span><div>${text}</div></li>`;
  };
  const entry = e => {
    const tag = e.status === 'added' ? ' <span class="st added">new in this version</span>'
      : e.status === 'removed' ? ' <span class="st removed">taken out of the CV</span>'
      : e.status === 'reordered' ? ' <span class="st reworded">changed</span>' : '';
    const renamed = e.renamed_from ? `<li class="chg reworded"><span class="st">heading</span><div>${wordDiff(e.renamed_from, e.title)}</div></li>` : '';
    return `<div class="ent"><h4>${esc(e.title)}${tag}</h4><ul>${renamed}${e.bullets.map(bullet).join('')}</ul></div>`;
  };
  const skills = d.skills.map(s => `<li class="chg reworded"><span class="st">${esc(s.label)}</span><div>${
      s.added.length ? `<span class="plus">+ ${esc(s.added.join(', '))}</span> ` : ''}${
      s.removed.length ? `<span class="gone">− ${esc(s.removed.join(', '))}</span>` : ''}${
      s.reordered ? '<span class="note">order changed</span>' : ''}</div></li>`).join('');
  return `<div class="since" id="cv-since"><h3>Since v${esc(String(d.n))} — ${d.count} change${d.count === 1 ? '' : 's'}</h3>
    ${d.language ? `<p class="note">The CV is now in ${esc(LANGUAGE_NAME[d.language.after] || d.language.after)} (was ${esc(LANGUAGE_NAME[d.language.before] || d.language.before)}) — every text was translated.</p>` : ''}
    ${d.summary ? `<div class="ent"><h4>Summary</h4><ul><li class="chg reworded"><span class="st">${d.summary.after ? 'reworded' : 'taken out'}</span><div>${wordDiff(d.summary.before, d.summary.after)}</div></li></ul></div>` : ''}
    ${d.entries.map(entry).join('')}
    ${skills ? `<div class="ent"><h4>Skills</h4><ul>${skills}</ul></div>` : ''}</div><h3 class="vsbase">Against your Base CV</h3>`;
}

// … and what the app itself did to the AI's draft (a bullet it could not place, a skill moved to another group)
function appDoneView(v) {
  const done = (v.guard?.findings || []).filter(f => f.action && f.action !== 'flagged');
  if (!done.length) return '';
  return `<div class="ent" id="cv-app-done"><h4>Done by the app</h4><ul>${done.map(f =>
    `<li class="chg ${f.action === 'repaired' ? 'reworded' : 'removed'}"><span class="st">${esc(f.action)}</span><div>${esc(f.message)}${
      f.excerpt ? `<div class="note">“${esc(f.excerpt)}”</div>` : ''}</div></li>`).join('')}</ul></div>`;
}

function changesView(v) {
  const c = v.changes;
  const bullet = b => {
    let text;
    if (b.status === 'reworded') text = wordDiff(b.before, b.after);
    else if (b.status === 'reverted') text = `<del>${esc(b.before)}</del><br>${rich(b.after)}`;
    else if (b.status === 'removed' || b.status === 'dropped_for_fit') text = `<span class="gone">${rich(b.before)}</span>`;
    else text = rich(b.after ?? b.before);
    return `<li class="chg ${esc(b.status)}"><span class="st">${esc(STATUS_LABEL[b.status] || b.status)}${b.from_comment ? '<br><span class="fromc" title="This is something you stated in a comment — your bullet bank does not have it (yet). It is kept in this CV; “Add to bank” keeps it for the next one.">from your comment</span>' : ''}</span><div>${text}</div></li>`;
  };
  const summary = c.summary.status === 'kept' ? `<div>${rich(c.summary.after)}</div>`
    : c.summary.status === 'reworded' ? `<div>${wordDiff(c.summary.before, c.summary.after)}</div>`
    : `<div><del>${esc(c.summary.before)}</del><br>${rich(c.summary.after)}</div>`;
  const skills = c.skills.filter(s => s.status !== 'kept').map(s => {
    const added = s.after.filter(i => !s.before.includes(i)), removed = s.before.filter(i => !s.after.includes(i));
    const detail = added.length || removed.length
      ? `${added.length ? `<span class="plus">+ ${esc(added.join(', '))}</span> ` : ''}${removed.length ? `<span class="gone">− ${esc(removed.join(', '))}</span>` : ''}`
      : '<span class="note">order changed</span>';
    return `<li class="chg reworded"><span class="st">${esc(s.status)}</span><div><b>${esc(s.label)}</b> ${detail}<div class="note">${esc(s.after.join(', '))}</div></div></li>`;
  }).join('');
  const counts = {};
  c.entries.forEach(e => e.bullets.forEach(b => { counts[b.status] = (counts[b.status] || 0) + 1; }));
  const line = Object.entries(counts).map(([k, n]) => `${n} ${STATUS_LABEL[k] || k}`).join(' · ');
  return `${sinceView(v)}${appDoneView(v)}<p class="note">${esc(line)}</p>
    <div class="ent"><h4>Summary <span class="st ${esc(c.summary.status)}">${esc(STATUS_LABEL[c.summary.status])}</span></h4><ul><li class="chg ${esc(c.summary.status)}">${summary}</li></ul></div>
    ${c.entries.filter(e => e.bullets.length).map(e => `<div class="ent"><h4>${esc(e.title)} <small>${esc(e.subtitle)}</small>${e.in_cv ? '' : ' <span class="st removed">not in this CV</span>'}</h4><ul>${e.bullets.map(bullet).join('')}</ul></div>`).join('')}
    ${skills ? `<div class="ent"><h4>Skills</h4><ul>${skills}</ul></div>` : ''}`;
}

// T52: a line of the PDF that sticks out of the right margin and could not be repaired without rewording.
function marginMark(v) {
  const wide = (v?.guard?.findings || []).filter(f => f.rule === 'margin' && f.action === 'flagged').length;
  return wide ? `<button class="ok1 atsmark bad" data-sub="guard" title="A line sticks out of the right margin of the PDF — see the Fact check tab for the bullet">⚠ ${wide} line${wide === 1 ? '' : 's'} too wide</button>` : '';
}

function guardView(v) {
  const findings = v.guard.findings;
  if (!findings.length) return '<div class="okbox">✓ All facts trace to your bullet bank.</div>';
  const where = {};
  v.changes.entries.forEach(e => { where[e.entry_id] = e.title; e.bullets.forEach(b => { where[b.source_id] = e.title; }); });
  const errors = findings.filter(f => f.severity === 'error').length;
  return `<div class="okbox ${errors ? 'warn' : ''}">${errors
      ? `The fact check stopped ${errors} unsupported claim${errors > 1 ? 's' : ''} — none of them is in the CV.`
      : '✓ All facts trace to your bullet bank. A few things are worth a look:'}</div>
    <ul class="findings">${findings.map(f => `<li class="${esc(f.severity)}">
      <span class="st ${esc(f.action)}">${esc(f.action)}</span> <b>${esc(f.rule)}</b> · ${esc(f.where === 'summary' ? 'Summary' : where[f.where] || where[String(f.where).split('#')[0]] || f.where)}
      <div>${esc(f.message)}</div>${f.excerpt ? `<div class="note">“${esc(f.excerpt)}”</div>` : ''}</li>`).join('')}</ul>`;
}

// T67: "work in: Docker, Datenanalyse" — one line of the feedback, a keyword once
export function withKeyword(feedback, keyword, as = '') {
  const item = as ? `${keyword} (your bank says “${as}”)` : keyword;
  const lines = (feedback || '').split('\n');
  const at = lines.findIndex(l => /^work in:/i.test(l.trim()));
  if (at < 0) return [...lines.filter((l, i) => l.trim() || i < lines.length - 1), `work in: ${item}`].join('\n').replace(/^\n+/, '');
  const have = lines[at].replace(/^\s*work in:/i, '').split(',').map(s => s.trim().toLowerCase());
  if (!have.includes(item.toLowerCase())) lines[at] = `${lines[at].trimEnd()}, ${item}`;
  return lines.join('\n');
}

function keywordsView(v) {
  const c = v.coverage;
  if (!c) return `<p class="note">Keyword coverage appears here after a <a href="#/lead/${ctx.leadId}/fit">fit analysis</a> of the posting.</p>`;
  const labels = { in_cv: 'In this CV', in_bank_not_in_cv: 'In your bank, not in this CV', not_in_bank: 'Not in your bank — never claimed' };
  return `<p class="note">${c.in_cv} of ${c.items.length} posting keywords are in this CV.</p>
    ${keywordChips(c, labels, true)}
    <p class="note legend">Colours: <span class="kw in_cv">■ in this CV</span> <span class="kw in_bank_not_in_cv">■ in your bank, not used</span> <span class="kw not_in_bank">■ not in your bank</span></p>
    ${c.items.some(i => i.form) ? '<p class="note legend"><b>≈</b> there in another word form (“automatisiert” for “Automatisierung”): a strict keyword search would not find it — use the posting’s own word if it is true for you.</p>' : ''}
    ${c.items.some(i => i.translation) ? '<p class="note legend"><b>≈ word</b> there in the other language (“Automatisierung ≈ automation”): fine for a reader, not for a keyword search — for a German posting, a German CV (language DE) carries the posting’s own words.</p>' : ''}
    ${c.in_bank_not_in_cv ? '<p class="note"><b>+ keyword</b>: your bank has it, this CV does not use it. Click it — “work in: …” is written into the feedback box below; then press Regenerate. Nothing is sent by the click.</p>' : ''}`;
}

// ATS readability (T40): the PDF read back the way an applicant-tracking system reads it.
const ATS_RULE = { text: 'No text', characters: 'Characters', content: 'Missing line', order: 'Reading order', contact: 'Contact', ligature: 'Ligatures', keywords: 'Keyword' };
const ATS_KW = { found: 'in_cv', word_form: 'in_cv wform', translation: 'in_cv wform', ligature: 'in_bank_not_in_cv', unreadable: 'not_in_bank' };

function atsMark(v) {
  const a = v?.ats;
  if (!a) return '';
  const errors = a.findings.filter(f => f.severity === 'error').length;
  return a.ok ? '<button class="ok1 atsmark" data-sub="ats" title="A machine reads this PDF as the page shows it — see the ATS tab">ATS-readable ✓</button>'
    : `<button class="ok1 atsmark bad" data-sub="ats" title="An applicant-tracking system may misread this PDF — see the ATS tab">⚠ ATS: ${errors} problem${errors === 1 ? '' : 's'}</button>`;
}

export function atsView(a, leadId) {
  if (!a) return '<p class="note">This PDF could not be read back — generate the CV again.</p>';
  const errors = a.findings.filter(f => f.severity === 'error');
  const head = a.ok
    ? `<div class="okbox">✓ A machine reads this PDF as the page shows it: ${a.lines_found} of ${a.lines_total} lines found in the PDF’s text, umlauts and quotes intact, sections in order.</div>`
    : `<div class="errbox ats"><b>An applicant-tracking system may misread this PDF</b><div>${errors.length} problem${errors.length === 1 ? '' : 's'} · ${a.lines_found} of ${a.lines_total} lines readable. Many companies parse a CV before a person sees it — fix this before you send the PDF.</div></div>`;
  const findings = a.findings.length ? `<ul class="findings">${a.findings.map(f => `<li class="${esc(f.severity)}">
      <b>${esc(ATS_RULE[f.rule] || f.rule)}</b><div>${esc(f.message)}</div>${f.excerpt ? `<div class="note">“${esc(f.excerpt)}”</div>` : ''}</li>`).join('')}</ul>` : '';
  const shown = a.keywords.filter(k => k.status !== 'not_in_cv');
  const keywords = a.keywords.length
    ? `<p class="note">${shown.filter(k => k.status === 'found').length} of ${shown.length} posting keywords of this CV are findable as plain text${shown.some(k => k.status === 'word_form') ? ` · ${shown.filter(k => k.status === 'word_form').length} only in another word form (≈)` : ''}${shown.some(k => k.status === 'translation') ? ` · ${shown.filter(k => k.status === 'translation').length} only in the other language (≈)` : ''}${a.keywords.length > shown.length ? ` (${a.keywords.length - shown.length} more are not in the CV — see Keywords)` : ''}.</p>
       <div class="chips">${shown.map(k => `<span class="chip kw ${ATS_KW[k.status]}" title="${esc(k.status === 'found' ? 'found in the PDF text' : k.status === 'ligature' ? 'found only behind a ligature sign' : k.status === 'word_form' ? 'in the CV in another word form — a system that stems finds it, a strict keyword search does not' : k.status === 'translation' ? `in the CV in the other language (“${k.via}”) — a keyword search for the posting’s word does not find it` : 'in the CV, but not findable in the PDF text')}">${esc(k.keyword)}${k.status === 'translation' ? ` ≈ ${esc(k.via)}` : k.status === 'word_form' ? ' ≈' : ''}</span>`).join('')}</div>`
    : (leadId ? `<p class="note">After a <a href="#/lead/${leadId}/fit">fit analysis</a> this also checks that the posting’s keywords are findable in the PDF.</p>` : '');
  return `${head}${findings}${keywords}
    <details class="atstext"><summary>What an ATS reads (${a.chars} characters)</summary><pre>${esc(a.text)}</pre></details>`;
}

// ---- what became of the comment (T99–T102) ---------------------------------------------------------
// The yellow box on top of a result: what was asked and not done, with the way to get it done; then what the app
// changed itself, the facts of the comment (in this CV, and offered for the bank), and why this language.
const OTHER = { en: ['de', 'German'], de: ['en', 'English'] };

function undoneAction(n, i, v) {
  if (n.projects) return '<button class="btn sm pri" data-projects-open title="Ideas for projects to build, and your own project as a new entry of your bullet bank.">Projects for this job…</button>';
  if (n.kind === 'bank') return `<button class="btn sm" data-bank-add="${i}" title="Opens the bullet for you to read and edit. It is written into master_cv.tex only when you confirm.">Add to bank…</button>`;
  if (n.kind === 'layout') return '<button class="btn sm" data-layout-open title="Link texts and section titles are changed by the app itself — no AI request.">Rename section / link text…</button>';
  if (n.kind === 'language') return `<button class="btn sm" data-switch-lang="${OTHER[v.language][0]}" title="One AI request: the same CV, written in ${OTHER[v.language][1]}.">Switch to ${OTHER[v.language][1]}</button>`;
  return '';
}

// T195: the projects this version prints — each one can be taken out again, by the app, no AI request
function projectsInCv(v) {
  const list = v.project_entries || [];
  if (!list.length) return '';
  return `<div class="projline" id="cv-projects-in"><span class="note">Projects in this CV:</span>
    ${list.map(p => `<span class="chip projchip">${esc(p.title)}${p.planned ? ' <span class="note" title="Its type line or a bullet says it is planned, not built yet.">· planned</span>' : ''}<button class="x" data-remove-entry="${esc(p.entry_id)}" data-title="${esc(p.title)}" ${busy() ? 'disabled' : ''} title="A new version of this CV without “${esc(p.title)}”. It stays in your bullet bank. No AI request." aria-label="Remove ${esc(p.title)} from this CV">✕</button></span>`).join('')}</div>`;
}

function outcomeBox(v) {
  const o = v.outcome || {};
  const undone = o.not_done || [], proposed = o.proposed || [], applied = o.applied || [];
  const notDone = undone.length ? `<div class="notdone" id="cv-not-done" role="status">
      <b>⚠ ${undone.length} thing${undone.length === 1 ? '' : 's'} you asked for ${undone.length === 1 ? 'was' : 'were'} not done</b>
      <ul>${undone.map((n, i) => `<li><div class="req">${esc(n.request)}</div>
        <div><b>Why:</b> ${esc(n.reason)}</div>${n.how_to_fix ? `<div><b>What you can do:</b> ${esc(n.how_to_fix)}</div>` : ''}${undoneAction(n, i, v)}</li>`).join('')}</ul></div>` : '';
  const done = applied.length ? `<div class="okbox" id="cv-applied-layout"><b>✓ Changed by the app</b> <span class="note">(no AI — exact)</span>
      <ul class="plain">${applied.map(a => `<li>${esc(a)}</li>`).join('')}</ul></div>` : '';
  const facts = proposed.length ? `<div class="factbox" id="cv-proposed"><b>New from your comment</b> <span class="note">— not in your bullet bank yet</span>
      <ul>${proposed.map((p, i) => `<li><div>${rich(p.text)}</div>
        <div class="note">${esc(p.entry || '')} · ${p.used ? 'used in this CV' : 'not in this CV (left out to fit)'}</div>
        ${p.in_bank ? '<span class="chip fit-high">in your bank ✓</span>' : `<button class="btn sm pri" data-bank-proposed="${i}" title="Opens the bullet for you to read and edit. It is written into master_cv.tex only when you confirm.">Add to bank…</button> <button class="btn sm" data-project-move="${i}" ${busy() || !connected() ? 'disabled' : ''} title="One AI request: this bullet becomes a project entry of its own (title, type line, bullets) for you to read, edit and add to your bank.">Move into a new project…</button>`}</li>`).join('')}</ul>
      <p class="note">You stated this in a comment, so this CV may say it. Without “Add to bank” the next CV does not know it.</p></div>` : '';
  // T121 / T129: a fact of a comment that this CV prints twice (a project of the bank, a bank bullet of its entry, another comment's fact) — said, with one click to keep one
  const twice = (v.duplicates || []).length ? `<div class="notdone" id="cv-duplicates" role="status">
      <b>⚠ This CV says ${v.duplicates.length === 1 ? 'one thing' : `${v.duplicates.length} things`} twice</b>
      <ul>${v.duplicates.map((d, i) => d.kind === 'comment'
        ? `<li><div><b>From a comment</b> <span class="note">(${esc(d.project)})</span>: ${rich(d.project_text)}</div>
        <button class="btn sm pri" data-drop-duplicate="${i}" ${busy() ? 'disabled' : ''} title="A new version of this CV with this bullet and without the other one. No AI request.">Keep only this one — no AI request</button>
        <div><b>From another comment</b> <span class="note">(${esc(d.entry)})</span>: ${rich(d.text)}</div>
        <button class="btn sm pri" data-drop-duplicate="${i}" data-keep-second="1" ${busy() ? 'disabled' : ''} title="A new version of this CV with this bullet and without the other one. No AI request.">Keep only this one — no AI request</button></li>`
        : `<li><div><b>From your comment</b> <span class="note">(${esc(d.entry)})</span>: ${rich(d.text)}</div>
        <div><b>${d.kind === 'entry' ? 'In your bank, same entry' : `Project “${esc(d.project)}”`}</b>: ${rich(d.project_text)}</div>
        <button class="btn sm pri" data-drop-duplicate="${i}" ${busy() ? 'disabled' : ''} title="A new version of this CV without the bullet from your comment. The ${d.kind === 'entry' ? "bank's bullet" : 'project'} stays, word for word. No AI request.">${d.kind === 'entry' ? "Keep only the bank's bullet" : 'Keep only the project'} — no AI request</button></li>`).join('')}</ul>
      <p class="note">Found by comparing the words of the two bullets — no AI. If they are two different things, leave both.</p></div>` : '';
  const l = o.language;
  const [name, ...why] = l ? l.text.split(' — ') : [];
  const language = l ? `<p class="note langline" id="cv-why-language">Language of this CV: <b>${esc(name)}</b>${why.length ? ` — ${esc(why.join(' — '))}` : ''}
      <button class="btn small" data-switch-lang="${OTHER[v.language][0]}" ${busy() || !connected() ? 'disabled' : ''} title="One AI request: this CV again, in ${OTHER[v.language][1]}.">Switch to ${OTHER[v.language][1]}</button></p>` : '';
  return notDone + twice + done + facts + language;
}

function layoutPanel(v) {
  const view = v.layout_view;
  if (!view) return '';
  const changed = view.links.filter(l => l.source === 'this_cv').length + view.sections.filter(s => s.source === 'this_cv').length;
  const from = { this_cv: 'this CV', default: 'Settings', cv_file: '' };
  // a default of Settings saved after this CV was made is not in it until Apply — say what it prints now
  const stale = view.links.filter(l => l.printed !== undefined && l.printed !== l.label);
  const row = (kind, key, label, value, inherited, source, printed) => `<label><span class="note">${esc(label)}${from[source] ? ` <span class="chip ${source === 'this_cv' ? 'app' : ''}">${from[source]}</span>` : ''}</span>
      <input class="inp" data-layout="${kind}" data-key="${esc(key)}" data-inherited="${esc(inherited)}" maxlength="40" value="${esc(value)}" placeholder="${esc(inherited)}">${printed !== undefined && printed !== value ? `<span class="note warn">This CV still prints “${esc(printed)}” — Apply prints “${esc(value)}”.</span>` : ''}</label>`;
  return `<details class="panel layoutpanel" id="cv-layout" ${ctx.layoutOpen ? 'open' : ''}>
      <summary><span class="tag">Header &amp; section titles</span> <span class="note">${stale.length ? `${stale.length} link text${stale.length > 1 ? 's' : ''} of Settings not in this CV yet — Apply` : changed ? `${changed} changed for this job` : 'change the text of a link or a section title — no AI'}</span></summary>
      <p class="note">These are applied by the app itself, exactly as typed: the address a link opens never changes, and a renamed section keeps its entries. In a German CV a title is translated (“Projects” → “Projekte”). Empty a field to go back to what your CV files or Settings say.</p>
      <div class="tag">Links in the header</div>
      <div class="facts">${view.links.map(l => row('link', l.target, `${l.name} — opens ${l.url.replace(/^https?:\/\/(www\.)?/, '')}`, l.label, l.inherited, l.source, l.printed)).join('') || '<p class="note">Your CV header has no links.</p>'}</div>
      <div class="tag" style="margin-top:12px">Section titles</div>
      <div class="facts">${view.sections.map(s => row('section', s.title, s.title, s.printed, s.inherited, s.source)).join('')}</div>
      <div class="acts" style="margin-top:10px"><button class="btn pri" id="cv-layout-apply" ${busy() ? 'disabled' : ''}>Apply — new version, no AI request</button>
        <a class="btn" href="#/settings" title="Settings → CV layout: the same fields, for every new CV">Set as default in Settings…</a></div>
    </details>`;
}

function reviewPane() {
  const v = ctx.version;
  if (!v) return '';
  const tabs = [['changes', 'What changed'], ['guard', `Checks${v.guard.findings.length ? ` (${v.guard.findings.length})` : ' ✓'}`], ['keywords', v.coverage ? `Keywords (${v.coverage.in_cv}/${v.coverage.items.length})` : 'Keywords'],
                ['ats', !v.ats ? 'ATS' : v.ats.ok ? 'ATS ✓' : `ATS (${v.ats.findings.filter(f => f.severity === 'error').length})`]];
  const body = ctx.sub === 'guard' ? guardView(v)
    : ctx.sub === 'keywords' ? keywordsView(v)
    : ctx.sub === 'ats' ? atsView(v.ats, ctx.leadId)
    : changesView(v);
  return `<div class="panel" id="cv-result">
      <div class="tag">v${v.n} · ${v.language === 'de' ? 'German' : 'English'} · ${esc(CATEGORY[v.category] || v.category)} · ${esc(v.model || '')}${v.fallback_used ? ' · answered by fallback model' : ''}</div>
      ${v.comment ? `<p class="note">${v.parent_version_id ? 'Feedback' : 'Comment'}: “${esc(v.comment)}”</p>` : v.parent_version_id ? `<p class="note">${(v.outcome?.applied || []).some(a => a.startsWith('Added “')) ? 'A project from your bullet bank was put in by the app — the rest is the version before, no AI request.' : (v.outcome?.applied || []).some(a => a.includes('no AI request')) ? 'Your own edit — the rest is the version before, no AI request.' : 'Layout changed by you — same content as the version before, no AI request.'}</p>` : ''}
      ${outcomeBox(v)}
      ${projectsInCv(v)}
      <p class="rationale">${esc(v.draft.rationale)}</p>
    </div>
    ${editPanel(v)}
    ${projectsPanel()}
    <div class="panel">
      <div class="tag">Not quite right?</div>
      <textarea id="cv-feedback" class="ta" placeholder='Feedback — e.g. "shorter summary", "lead with the agent work"'>${esc(ctx.feedback)}</textarea>
      ${tickBox('cv-feedback-ticks', ticksOf('feedback'))}
      ${earlierBox(v)}
      <div class="acts" style="margin-top:8px"><button class="btn" id="cv-regenerate" ${busy() || !connected() ? 'disabled' : ''}>Regenerate from v${v.n}</button>
        <span class="note" id="cv-regen-lang">stays ${v.language === 'de' ? 'German' : 'English'} like v${v.n}, unless you ask for the other language or press ${v.language === 'de' ? 'EN' : 'DE'}</span></div>
      <p class="note">Everything you asked before still counts. The AI starts from the version you see — with what you edited by hand — and can change anything you ask for: delete or add entries and sections, split a project in two, change headings, reorder. What it adds is in this CV only; nothing is cut to fit a page unless you ask.</p>
    </div>
    ${layoutPanel(v)}
    <details class="panel layoutpanel" id="cv-review" ${ctx.reviewOpen ? 'open' : ''}>
      <summary><span class="tag">What changed</span>${v.since_previous ? ` <b class="sincecount">${v.since_previous.count} change${v.since_previous.count === 1 ? '' : 's'} since v${esc(String(v.since_previous.n))}</b>` : ''} <span class="note">${tabs.slice(1).map(([, label]) => esc(label)).join(' · ')}</span></summary>
      <div class="subtabs">${tabs.map(([k, label]) => `<button class="f ${ctx.sub === k ? 'on' : ''}" data-sub="${k}">${label}</button>`).join('')}</div>
      <div class="review">${body}</div>
    </details>`;
}

// T83: the shown version is saved — say what comes next where the eye is, not at the end of the column
function nextStrip() {
  const v = ctx.version, d = ctx.detail;
  if (!v?.saved_folder) return '';
  const steps = Object.fromEntries((d.checklist?.steps || []).map(s => [s.key, s.done]));
  const open = (d.checklist?.steps || []).filter(s => !s.done).length;
  const letter = `<a class="btn ${steps.cover_letter ? '' : 'pri'}" href="#/lead/${ctx.leadId}/letter">${steps.cover_letter ? 'Cover letter' : 'Next: cover letter →'}</a>`;
  const list = `<a class="btn ${steps.cover_letter && open ? 'pri' : ''}" href="#/lead/${ctx.leadId}/activity">${steps.applied ? 'Checklist' : steps.cover_letter ? 'Next: apply — checklist →' : 'Apply checklist'}</a>`;
  const push = steps.pushed ? '' : '<button class="btn" data-publish title="Commits the saved files and pushes them to GitHub — after you confirm">Commit &amp; push…</button>';
  return `<div class="okbox nextstrip" id="cv-next"><span>✓ v${v.n} is saved${open ? ` · ${open} step${open === 1 ? '' : 's'} left on the checklist` : ' · checklist complete'}</span><span class="acts">${letter}${list}${push}</span></div>`;
}

// T59: where the requests are spent, how many of today's are used
function budgetLine() {
  const b = state.meta?.ai_budget;
  if (!b || !b.limit) return '';
  return b.left === 0 ? ` · <span class="amber">today’s ${esc(b.limit)} AI requests are used up — <a href="#/settings">Settings → AI budget</a></span>`
    : ` · ${esc(b.used)} of ${esc(b.limit)} AI requests used today`;
}

// T82: what is true for this job when it has no posting — can a run read it itself, or is the title all there is?
const outlook = () => ctx.detail.posting_outlook || { fetchable: true, never: [], hosts: [] };
function noPostingNote() {
  const o = outlook(), paste = `<a href="#/lead/${ctx.leadId}/posting">Paste the posting</a>`;
  if (o.fetchable) return `No posting yet — Generate first reads it from ${esc(o.hosts[0] || 'the job link')}. If the site does not allow that, you are asked before anything is made from the title alone. ${paste} for a better CV.`;
  const why = o.never.length ? `${esc(o.never.join(' and '))} is never read by the app` : 'this job has no link the app can read';
  return `No posting yet, and ${why} — a CV made now is tailored from the job title only. ${paste} first: it takes a minute and decides what the CV says.`;
}

// Generate / Apply pack on a job without a posting: first the app reads it from the job's own link when one may be
// read (no AI request). When that fails, or there is nothing to read, it asks before a request is spent on the title.
async function postingFirst(pack) {
  if (ctx.detail.posting) return true;
  const o = outlook(), leadId = ctx.leadId;
  let failed = '';
  if (o.fetchable) {
    ctx.reading = true;
    render();
    let r = null;
    try { r = await api('POST', `/leads/${leadId}/posting/fetch`, {}); } catch (e) { failed = e.message; }
    if (ctx.leadId !== leadId) return false;
    ctx.reading = false;
    if (r) {
      await reloadDetail().catch(() => { ctx.detail.posting = r.posting; });
      document.dispatchEvent(new Event('jobhunt:leads'));
      if (r.auto_analysis) awaitAnalysis(leadId);
      toast(`Posting read from the job page — ${r.posting.text.length} characters`);
      return true;
    }
    render();
  }
  const why = failed ? esc(failed.replace(/ Open the job page and paste the text here\.$/, ''))
    : o.never.length ? `${esc(o.never.join(' and '))} is never read by the app.` : 'This job has no link the app can read.';
  const answer = await dialog({
    title: 'No posting for this job yet', ok: 'Paste the posting', cancel: 'Cancel', extra: 'Use the title only',
    body: `<p>${why} The AI would see only the title: <b>“${esc(ctx.detail.lead.title)}”</b>.</p>
      <p class="note">${pack ? 'An apply pack is up to three AI requests — a CV, a letter and answers that can not speak about what the posting asks for.' : 'That is one AI request for a CV that can not speak about what the posting asks for.'} Copy the text on the job page and paste it on the Posting tab first.</p>`,
  });
  if (answer === true) location.hash = `#/lead/${leadId}/posting`;
  return answer === 'extra';
}

const aiLine = () => { const p = state.meta?.provider || {}; return connected() ? `AI: ${esc(p.name)} · ${esc(p.model || '')}${budgetLine()}` : ''; };
document.addEventListener('jobhunt:meta', () => { const line = $('#cv-ai-line'); if (line) line.innerHTML = aiLine(); });   // T81: the counter is today's, not the last render's

// T135: the tick lists of this job's CV — under the comment, under the feedback, and the sentences of earlier comments
function ticksOf(key) {
  ctx.ticks = ctx.ticks || {};
  return (ctx.ticks[key] = ctx.ticks[key] || newTicks());
}

// "Tick afterwards": what the comments of this CV said and was not ticked — a tick and one more run make it a fact.
const canTickLater = s => !s.ticked && s.tickable !== false;      // not what is ticked already, not a piece cut off at “not” / “and”
function earlierBox(v) {
  const open = (v.said || []).filter(canTickLater);
  if (!open.length || state.meta?.fact_check === false) return '';   // T190: nothing to tick
  const on = ctx.earlier || [];
  return `<details class="ticks earlier" id="cv-earlier-ticks" ${on.length ? 'open' : ''}>
      <summary>Did you do something you wrote before? ${open.length} sentence${open.length === 1 ? ' is' : 's are'} not ticked “I did this”</summary>
      <p class="note">Without a tick a sentence of your comment is an instruction, not a fact. Tick what you did and regenerate — one AI request.</p>
      <ul class="plain">${open.map((s, i) => `<li class="tick"><label><input type="checkbox" data-earlier="${i}" ${on.includes(s.text) ? 'checked' : ''}>
        <span class="ttext">${esc(s.text)}</span> <span class="tlabel">I did this</span></label>${s.hint ? ` <span class="chip warn" title="A hint only — it decides nothing.">${esc(s.hint_text)}</span>` : ''}</li>`).join('')}</ul>
    </details>`;
}

const busy = () => !!ctx.run && ['queued', 'running'].includes(ctx.run.status);

function controls() {
  const p = state.meta?.provider || {};
  const noPosting = !ctx.detail.posting;
  const cta = `<div class="errbox soft"><b>Connect AI to make CVs</b>
      <p class="note">Add an Anthropic API key or use your Claude subscription.</p>
      <a class="btn pri" href="#/settings">Connect AI</a></div>`;
  return `<div class="panel">
    <div class="tag">Make CV</div>
    ${noPosting ? `<p class="note amber" id="cv-no-posting">${noPostingNote()}</p>` : ''}
    ${ctx.detail.posting?.ws_check && !ctx.detail.posting.ws_check.ok ? `<p class="note amber">⚠ ${esc(ctx.detail.posting.ws_check.reasons[0])} <a href="#/lead/${ctx.leadId}/posting">Details</a></p>` : ''}
    <textarea id="cv-comment" class="ta" placeholder='Optional — e.g. "emphasize my Odoo work", "German CV"'>${esc(ctx.comment)}</textarea>
    ${tickBox('cv-comment-ticks', ticksOf('comment'))}
    <div class="ctlrow">
      <div class="fgroup" title="Language of the CV. Auto: the language of the posting (or your default in Settings) — the line below says which. German: section titles, dates and bullets in German — job titles stay as in your bank.">${[['auto', 'Auto'], ['en', 'EN'], ['de', 'DE']].map(([k, label]) => `<button class="f ${k === lang() ? 'on' : ''}" data-lang="${k}">${label}</button>`).join('')}</div>
      <select class="sel" id="cv-category" aria-label="Base CV">${Object.entries(CATEGORY).map(([k, label]) => `<option value="${k}" ${k === ctx.category ? 'selected' : ''}>${esc(label)}</option>`).join('')}</select>
      <button class="btn pri big" id="cv-generate" ${busy() || ctx.reading || !connected() ? 'disabled' : ''}>${ctx.reading ? 'Reading the posting…' : busy() ? 'Working…' : ctx.detail.versions.length ? 'Generate new' : 'Generate'}</button>
      <button class="btn big" id="cv-pack" ${busy() || ctx.reading || !connected() ? 'disabled' : ''} title="One run: the CV (if this job has none yet), a cover letter (if there is none yet) and answers to the usual form questions">Apply pack</button>
    </div>
    ${languageNote(ctx, 'cvLanguageView', lang(), 'cv-lang-line', (ctx.cvLanguageViewLabel = ctx.detail.versions.length ? 'A new CV (“Generate new”) would be in' : 'Language'))}
    <p class="note">Apply pack = CV + cover letter + answers for the application form, in one go. Questions from the form go into the <a href="#/lead/${ctx.leadId}/answers">Answers</a> tab first.</p>
    <p class="note" id="cv-ai-line">${aiLine()}</p>
    ${connected() ? '' : cta}
    <div id="run-box">${runBox()}</div>
    ${packBox()}
  </div>`;
}

function render() {
  const body = $('#dbody');
  if (!body || !ctx) return;
  const y = $('#drawer').scrollTop;
  body.innerHTML = `<div class="studio">${pdfPane()}<div class="side2">${nextStrip()}${controls()}${ctx.version ? reviewPane() : projectsPanel()}</div></div>`;
  $('#drawer').scrollTop = y;
}

// ---- behaviour ------------------------------------------------------------------------------

async function selectVersion(id) {
  ctx.versionId = id;
  ctx.earlier = [];                                              // ticks on another version's sentences
  ctx.version = id ? await api('GET', `/cv-versions/${id}`) : null;
}

async function poll() {
  const run = await api('GET', `/cv-runs/${ctx.run.id}`).catch(() => null);
  if (!run || !ctx || run.lead_id !== ctx.leadId) return;
  const changed = run.status !== ctx.run.status;
  ctx.run = run;
  if (run.status === 'done') {
    stopPolling();
    await reloadDetail();
    if (run.version_id) await selectVersion(run.version_id);     // a pack run may have kept the CV there was
    ctx.feedback = '';
    ctx.ticks = { comment: ctx.ticks?.comment };                // the feedback box is empty again; the comment stays as typed
    ctx.packResult = run.pack ? run.pack_result : null;
    refreshMeta().catch(() => {});                               // the first CV ends the first-run card of Home (T49); the AI counter (T59)
    toast(run.pack ? 'Apply pack is ready' : `CV v${ctx.version.n} is ready`);
    return render();
  }
  if (run.status === 'failed') { stopPolling(); return render(); }
  if (changed) return render();
  const box = $('#run-box');
  if (box) box.innerHTML = runBox();
}

function watch(runId, pack = false) {
  ctx.run = { id: runId, status: 'queued', stage: 'queued', lead_id: ctx.leadId, pack };
  stopPolling();
  timer = setInterval(poll, 1000);
  render();
  poll();
}

async function startRun(body, path = 'cv-runs') {
  ctx.lastBody = body;
  ctx.lastPath = path;
  ctx.packResult = null;
  const r = await act(api('POST', `/leads/${ctx.leadId}/${path}`, body));
  if (r) watch(r.run_id, path === 'apply-pack');
}

export async function renderCvTab(body, drawerCtx) {
  ctx = drawerCtx;
  const versions = ctx.detail.versions;
  if (!ctx.versionId && versions.length) await selectVersion(versions[versions.length - 1].id).catch(() => {});
  bindEdit(ctx, { busy, render, show: async id => { await reloadDetail(); await selectVersion(id); } });
  await bindProjects(ctx, { render, showVersion: async (id, reload = false) => { if (reload) await reloadDetail(); await selectVersion(id); } });
  render();
  if (ctx.openPanel) {                    // T132: #/lead/<id>/projects and …/built-<idea> open the panel — the second with an empty "You said"
    const { built } = ctx.openPanel;
    ctx.openPanel = null;
    if (built) startBuilt(built); else openProjects();
  }
  if (ctx.detail.active_run && !timer) watch(ctx.detail.active_run);      // a run in progress: resume polling
}

$('#drawer').addEventListener('input', e => {
  if (!ctx) return;
  if (e.target.id === 'cv-comment') { ctx.comment = e.target.value; commentChanged(ctx, 'cvLanguageView', ctx.comment, lang, 'cv-lang-line'); refreshTicks('cv-comment-ticks', ticksOf('comment'), ctx.comment); }
  if (e.target.id === 'cv-feedback') { ctx.feedback = e.target.value; refreshTicks('cv-feedback-ticks', ticksOf('feedback'), ctx.feedback); }
});

// a reworded sentence changes the text box it came from
const setComment = text => { ctx.comment = text; const box = $('#cv-comment'); if (box) box.value = text; };
const setFeedback = text => { ctx.feedback = text; const box = $('#cv-feedback'); if (box) box.value = text; };
const tickEvents = e => !!ctx && (tickEvent(e, 'cv-comment-ticks', ctx.ticks?.comment, () => ctx.comment, setComment)
  || tickEvent(e, 'cv-feedback-ticks', ctx.ticks?.feedback, () => ctx.feedback, setFeedback));

$('#drawer').addEventListener('change', e => {
  if (ctx && e.target.id === 'cv-category') ctx.category = e.target.value;
  if (ctx && e.target.dataset.earlier !== undefined) {
    const piece = (ctx.version.said || []).filter(canTickLater)[Number(e.target.dataset.earlier)].text;
    ctx.earlier = e.target.checked ? [...new Set([...(ctx.earlier || []), piece])] : (ctx.earlier || []).filter(p => p !== piece);
  }
});

$('#drawer').addEventListener('click', async e => {
  if (!ctx || !ctx.detail) return;
  if (tickEvents(e)) return;
  const t = e.target.closest('[data-use-keyword],[data-version],[data-sub],[data-lang],#cv-generate,#cv-pack,#cv-regenerate,#cv-retry,#cv-fit,[data-save],[data-publish],[data-bank-add],[data-bank-proposed],[data-layout-open],[data-switch-lang],#cv-layout-apply,[data-projects-open],[data-project-move],[data-drop-duplicate],[data-remove-entry]');
  if (!t) return;
  if (t.dataset.bankAdd !== undefined || t.dataset.bankProposed !== undefined) {      // T104: nothing is written before the second click
    const o = ctx.version.outcome;
    const proposed = t.dataset.bankProposed !== undefined ? o.proposed[Number(t.dataset.bankProposed)] : null;
    // a bullet the app refused says more than you wrote: the dialog starts with the entry only, the words are yours
    const added = await bankDialog(proposed ? { entry_id: proposed.entry_id, text: proposed.text, version_id: ctx.versionId, proposed_id: proposed.bullet_id }
      : { entry_id: o.not_done[Number(t.dataset.bankAdd)]?.entry_id, text: '' });
    if (!added) return;
    await act(selectVersion(ctx.versionId));
    return render();
  }
  if (t.dataset.projectsOpen !== undefined) return openProjects();
  if (t.dataset.removeEntry !== undefined) {            // T195: the app takes the project out — no AI request
    const leadId = ctx.leadId, title = t.dataset.title;
    t.disabled = true;
    const r = await act(api('POST', `/cv-versions/${ctx.versionId}/edit`, { op: 'delete_entry', entry_id: t.dataset.removeEntry }));
    if (ctx.leadId !== leadId) return;
    if (!r) { t.disabled = false; return; }
    await reloadDetail();
    await selectVersion(r.version_id);
    toast(`CV v${ctx.version.n} without “${title}” — still in your bullet bank`);
    return render();
  }
  if (t.dataset.dropDuplicate !== undefined) {            // T121: the app takes the comment's bullet out — no AI request
    const twice = ctx.version.duplicates[Number(t.dataset.dropDuplicate)], leadId = ctx.leadId;
    t.disabled = true;
    // T129: of two bullets from comments the user chooses; "keep the second" takes the first one out
    const drop = twice.kind === 'comment' && !t.dataset.keepSecond ? twice.bullet_id : twice.kind === 'comment' ? twice.project_bullet_id : twice.bullet_id;
    const r = await act(api('POST', `/cv-versions/${ctx.versionId}/duplicates/drop`, { bullet_id: drop }));
    if (ctx.leadId !== leadId) return;
    if (!r) { t.disabled = false; return; }
    await reloadDetail();
    await selectVersion(r.version_id);
    toast(twice.kind === 'project' ? `CV v${ctx.version.n} keeps only the project “${twice.project}”` : `CV v${ctx.version.n} says it once`);
    return render();
  }
  if (t.dataset.projectMove !== undefined) return moveBullet(ctx.versionId, ctx.version.outcome.proposed[Number(t.dataset.projectMove)].bullet_id);
  if (t.dataset.layoutOpen !== undefined) {
    ctx.layoutOpen = true;
    render();
    const panel = $('#cv-layout');
    if (panel) { panel.scrollIntoView({ block: 'center' }); panel.classList.add('flash'); setTimeout(() => panel.classList.remove('flash'), 900); }
    return;
  }
  if (t.id === 'cv-layout-apply') {             // T99: the app renders the same CV again — no AI request
    const body = { link_labels: {}, section_titles: {} };
    document.querySelectorAll('#cv-layout [data-layout]').forEach(el => {
      const value = el.value.trim();
      if (value && value !== el.dataset.inherited) body[el.dataset.layout === 'link' ? 'link_labels' : 'section_titles'][el.dataset.key] = value;
    });
    const r = await act(api('POST', `/cv-versions/${ctx.versionId}/layout`, body));
    if (!r) return;
    ctx.layoutOpen = true;
    await reloadDetail();
    await selectVersion(r.version_id);
    toast(`CV v${ctx.version.n} is ready — layout changed, no AI request`);
    return render();
  }
  if (t.dataset.switchLang) {                   // one AI request: the version shown, in the other language
    const code = t.dataset.switchLang, name = code === 'de' ? 'German' : 'English';
    return startRun({ comment: `Write this CV in ${name}.`, language: code, category: ctx.version.category, parent_version_id: ctx.versionId });
  }
  if (t.dataset.save !== undefined) {      // the button above the PDF (T61); the box at the end of the column is gone (T196)
    const r = await act(api('POST', `/cv-versions/${ctx.versionId}/save`, {}));
    if (!r) return;
    await reloadDetail();
    await selectVersion(ctx.versionId);
    toast(r.letter?.pdf_error ? 'CV saved — the letter’s PDF could not be made (see the Cover letter tab)'
      : r.letter?.saved_pdf ? `CV and cover letter saved to application_cvs/${r.folder}` : `Saved to application_cvs/${r.folder}`);
    return render();
  }
  if (t.dataset.publish !== undefined) {
    const done = await publishDialog(ctx.leadId);
    if (!done) return;
    ctx.published = done;
    await reloadDetail();
    toast(`✓ Pushed “${done.message || 'earlier commit'}”. ${done.reminder || ''}`);
    return render();
  }
  if (t.dataset.useKeyword) {                   // T67: no request — the feedback box gets the line, the user regenerates
    ctx.feedback = withKeyword(ctx.feedback, t.dataset.useKeyword, t.dataset.useAs);
    render();
    const box = $('#cv-feedback');
    if (box) { box.scrollIntoView({ block: 'center' }); box.classList.add('flash'); setTimeout(() => box.classList.remove('flash'), 900); }
    return toast(`“${t.dataset.useKeyword}” is in the feedback box — press Regenerate when you are ready`);
  }
  if (t.dataset.version) { await act(selectVersion(Number(t.dataset.version))); return render(); }
  if (t.dataset.sub) {
    ctx.sub = t.dataset.sub; ctx.reviewOpen = true; render();
    if (!t.closest('#cv-review')) document.querySelector('#cv-review')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    return;
  }
  if (t.dataset.lang) { ctx.language = t.dataset.lang; return render(); }
  if (['cv-generate', 'cv-pack', 'cv-retry'].includes(t.id) && !await postingFirst(t.id === 'cv-pack' || (t.id === 'cv-retry' && ctx.lastPath === 'apply-pack'))) return;
  if (t.id === 'cv-fit') {                               // T199: one AI request, asked for by this click
    t.disabled = true;
    const r = await act(api('POST', `/cv-versions/${ctx.versionId}/fit`));
    if (r) watch(r.run_id, false); else t.disabled = false;
    return;
  }
  if (!['cv-generate', 'cv-pack', 'cv-retry', 'cv-regenerate'].includes(t.id)) return;
  // T135: only what is ticked "I did this" is sent as a fact — T151: of the text as it stands at this click
  const leadId = ctx.leadId;
  if (t.id === 'cv-retry' && ctx.lastBody) return startRun(ctx.lastBody, ctx.lastPath || 'cv-runs');      // the same request again: its ticks were checked
  const ticked = t.id === 'cv-regenerate' ? await sendable('cv-feedback-ticks', ctx.ticks?.feedback, ctx.feedback) : await sendable('cv-comment-ticks', ctx.ticks?.comment, ctx.comment);
  if (ticked === null || !ctx || ctx.leadId !== leadId) return;                // another job was opened meanwhile: nothing is sent
  if (t.id === 'cv-generate') return startRun({ comment: ctx.comment, stated: ticked, language: lang(), category: ctx.category });
  if (t.id === 'cv-pack') return startRun({ comment: ctx.comment, stated: ticked, language: lang(), category: ctx.category, questions: formQuestions(ctx).slice(0, 20) }, 'apply-pack');
  if (t.id === 'cv-retry') return startRun(ctx.lastBody || { comment: ctx.comment, stated: ticked, language: lang(), category: ctx.category }, ctx.lastPath || 'cv-runs');
  if (t.id === 'cv-regenerate') {
    const earlier = ctx.earlier || [];                             // sentences of earlier comments, ticked now
    if (!ctx.feedback.trim() && !earlier.length) return toast('Write what should change first — or tick something you did');
    // Auto: the server keeps the language of the version unless the feedback asks for another (T63)
    return startRun({ comment: ctx.feedback, stated: [...ticked, ...earlier], language: lang(),
                      category: ctx.version.category, parent_version_id: ctx.versionId });
  }
});

// the review (What changed / Checks / Keywords / ATS) stays open or closed across re-renders
$('#drawer').addEventListener('toggle', e => { if (ctx && e.target.id === 'cv-review') ctx.reviewOpen = e.target.open; }, true);

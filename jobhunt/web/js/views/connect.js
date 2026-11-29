// Connect your CV (iteration 11): choose a source → connect → check → import. First run and Settings → CV workspace.
// The token lives in its input only: it is sent once and never kept in this module, the address bar or the page.
import { $, $$, esc, toast } from '../util.js';
import { act, api, upload } from '../api.js';
import { loadAll, state } from '../state.js';

const STEPS = [['choose', 'Choose'], ['connect', 'Connect'], ['check', 'Check'], ['import', 'Import']];
const SOURCES = {
  overleaf: { name: 'Overleaf', badge: 'recommended', line: 'Your CV is an Overleaf project. JobHunt works on a copy and pushes straight back to Overleaf.' },
  github: { name: 'GitHub repository', badge: '', line: 'Your CV is in a GitHub repository (Overleaf can sync with it). Uses the access your Mac’s git already has.' },
  local: { name: 'A folder on this Mac', badge: '', line: 'Your CV is in a folder — a git clone or plain files. Nothing is copied.' },
};
const KIND_LABEL = { education: 'Education', work: 'Work experience', projects: 'Projects & other' };

let root = null;
let W = null;                      // GET /workspace
let step = 'choose';
let kind = 'overleaf';
let address = '';
let busy = '';
let checked = null;                // POST /workspace/check
let failure = '';                  // why connect failed (server's words)
let I = null;                      // the import: {source, proposal, review, how, written, pushed, allow, useAi}

const fresh = () => ({ source: null, proposal: null, review: null, how: '', written: null, pushed: null, allow: false, useAi: false, file: '' });

// ---- pieces ------------------------------------------------------------------------------------------------
function stepsBar() {
  const at = STEPS.findIndex(([k]) => k === step);
  return `<ol class="wsteps">${STEPS.map(([k, label], i) => `<li class="${i < at ? 'done' : i === at ? 'on' : ''}"><span>${i < at ? '✓' : i + 1}</span>${label}</li>`).join('')}</ol>`;
}

function chooseHtml() {
  return `<p class="note">JobHunt needs your CV: it reads your experience from it, and never writes a fact into a CV that is not in there. Where is it?</p>
    <div class="wsources">${Object.entries(SOURCES).map(([k, s]) => `<button class="wsource ${k === kind ? 'on' : ''}" data-kind="${k}">
      <b>${esc(s.name)}</b>${s.badge ? ` <span class="chip fit-high">${s.badge}</span>` : ''}<span>${esc(s.line)}</span></button>`).join('')}</div>
    <div class="ctlrow"><button class="btn pri big" id="w-next">Continue with ${esc(SOURCES[kind].name)}</button></div>
    ${W && W.state === 'ready' ? `<p class="note">Connected now: <b>${esc(W.remote || W.folder)}</b> — a bullet bank is there. <a href="#/home">Back to JobHunt</a></p>` : ''}`;
}

function tokenLine() {
  const t = W?.token;
  if (!t?.stored) return '';
  return `<p class="note" id="w-token-kept">A token is kept: <span class="chip fit-high">${esc(t.hint)}</span> ${t.where === 'keychain' ? 'in the macOS Keychain' : 'in ~/.jobhunt/config.json (readable only by you)'} — leave the field empty to go on using it.</p>`;
}

function connectHtml() {
  const form = {
    overleaf: `<label class="wfield"><span>Git address of the project</span>
        <input class="inp" id="w-address" placeholder="https://git.overleaf.com/…" value="${esc(address)}" autocomplete="off" spellcheck="false"></label>
      <p class="note">In Overleaf: open your CV project → <b>Menu</b> → <b>Git</b> (under Sync). Copy the address it shows — pasting the whole “git clone …” line is fine.</p>
      <label class="wfield"><span>Git authentication token</span>
        <input class="inp" id="w-token" type="password" placeholder="olp_…" autocomplete="off" spellcheck="false"></label>
      <p class="note">In Overleaf: <b>Account → Account settings → Git integration → Create token</b>. It is shown once — copy it then. JobHunt keeps it in the macOS Keychain (or in ~/.jobhunt/config.json, readable only by you), never in the project’s files, and shows only its first and last signs.</p>
      ${tokenLine()}
      <p class="note">Git access is part of Overleaf’s paid plans and of the plans universities give their members; the free plan has none. Without it, use “A folder on this Mac” with a downloaded copy.</p>`,
    github: `<label class="wfield"><span>Repository</span>
        <input class="inp" id="w-address" placeholder="owner/repository — or https://github.com/owner/repository.git" value="${esc(address)}" autocomplete="off" spellcheck="false"></label>
      <p class="note">JobHunt uses the access your Mac’s git already has (an SSH key, or the GitHub sign-in of git). If <code>git ls-remote</code> works for this address in a terminal, this works.</p>
      <label class="wfield"><span>Access token <i>(optional)</i></span>
        <input class="inp" id="w-token" type="password" placeholder="only if your git has no access of its own" autocomplete="off" spellcheck="false"></label>${tokenLine()}`,
    local: `<label class="wfield"><span>Folder</span>
        <input class="inp" id="w-address" placeholder="/Users/you/Documents/my-cv" value="${esc(address)}" autocomplete="off" spellcheck="false"></label>
      <p class="note">The full path of the folder that holds your CV. JobHunt writes only its own files there (a bullet bank when you import one, application folders, the tracker).</p>`,
  }[kind];
  const result = checked ? `<p class="${checked.ok ? 'note' : 'note amber'}" id="w-checked">${checked.ok
    ? `✓ Reachable: <b>${esc(checked.remote)}</b>${checked.branches.length ? ` · branch ${esc(checked.branches.join(', '))}` : ' · the project is empty'}. Nothing was saved yet.`
    : esc(checked.message)}</p>` : '';
  return `<div class="tag">${esc(SOURCES[kind].name)}</div>${form}${result}
    ${failure ? `<p class="note amber" id="w-failure">${esc(failure)}</p>` : ''}
    <div class="ctlrow"><button class="btn" id="w-back">← Back</button>
      ${kind === 'local' ? '' : `<button class="btn" id="w-check" ${busy ? 'disabled' : ''}>${busy === 'check' ? 'Checking…' : 'Test the connection'}</button>`}
      <button class="btn pri big" id="w-connect" ${busy ? 'disabled' : ''}>${busy === 'connect' ? 'Connecting…' : 'Connect'}</button></div>`;
}

function checkHtml() {
  const ready = W.state === 'ready';
  const where = W.kind === 'local' ? `the folder <b>${esc(W.folder)}</b>` : `<b>${esc(W.remote)}</b>`;
  const files = W.tex_files.length ? `<ul class="note wfiles">${W.tex_files.slice(0, 8).map(f => `<li><code>${esc(f)}</code></li>`).join('')}${W.tex_files.length > 8 ? `<li>… and ${W.tex_files.length - 8} more</li>` : ''}</ul>` : '<p class="note">No .tex file was found — you can upload your CV as a PDF or a Word document in the next step.</p>';
  return `<p><span class="chip fit-high">connected</span> ${SOURCES[W.kind].name}: ${where}</p>
    ${W.kind === 'local' ? '' : `<p class="note">JobHunt’s copy is in <code>${esc(W.folder)}</code>. It is pulled when the app starts; <b>Commit &amp; push</b> sends your applications ${W.kind === 'overleaf' ? 'straight to Overleaf' : 'to GitHub'} — only when you click it.</p>`}
    ${W.token?.stored ? `<p class="note">Token <span class="chip fit-high">${esc(W.token.hint)}</span> kept ${W.token.where === 'keychain' ? 'in the macOS Keychain' : 'in ~/.jobhunt/config.json (readable only by you)'}.</p>` : ''}
    <div class="tag" style="margin-top:12px">What was found</div>${files}
    ${ready ? `<p><span class="chip fit-high">bullet bank found</span> <span class="note"><code>master_cv.tex</code> and the three base CVs are there — nothing to import.</span></p>
        <div class="ctlrow"><button class="btn" id="w-change">Change source</button><a class="btn pri big" href="#/home" id="w-done">Open JobHunt</a></div>`
      : `<p><span class="chip listed">no bullet bank yet</span> <span class="note">JobHunt works from a <i>bullet bank</i>: your CV as a list of entries, bullets and skills it can pick from. The next step reads your CV and proposes one — you review it before anything is written, and your own file is not changed.</span></p>
        <div class="ctlrow"><button class="btn" id="w-change">Change source</button><button class="btn pri big" id="w-import">Import your CV</button></div>`}`;
}

function pick() {
  const files = W.tex_files;
  return `<p class="note">Which file is your CV? Its text becomes the source of truth: the bullet bank may only say what stands in it.</p>
    ${files.length ? `<label class="wfield"><span>A file of your project</span><select class="sel" id="w-file">${files.map(f => `<option ${f === I.file ? 'selected' : ''}>${esc(f)}</option>`).join('')}</select></label>
      <div class="ctlrow"><button class="btn pri" id="w-read" ${busy ? 'disabled' : ''}>${busy === 'read' ? 'Reading…' : 'Read this file'}</button></div>
      <p class="note" style="margin-top:14px">— or —</p>` : ''}
    <label class="wfield"><span>Upload your CV (.pdf, .docx, .tex, .txt)</span><input type="file" id="w-upload" accept=".pdf,.docx,.tex,.txt,.md"></label>
    <p class="note">The file stays on this Mac: it is read by the app itself. Only its text is sent to the AI you connected — once, when the file has no structure the app can read alone.</p>
    <div class="ctlrow"><button class="btn" id="w-to-check">← Back</button></div>`;
}

function readHtml() {
  const s = I.source, ai = state.meta?.provider?.connected;
  const how = s.has_outline
    ? `JobHunt can read the structure of this file itself — <b>no AI request is needed</b>.`
    : ai ? `This file has no structure the app can read alone: the AI sorts your text into entries, bullets and skills — <b>one request</b>. It is told to copy, not to write, and every word is checked against your file afterwards.`
      : `<span class="amber">This file has no structure the app can read alone, and no AI is connected. <a href="#/settings">Connect one in Settings</a>, then come back — your connection is kept.</span>`;
  return `<p><span class="chip fit-high">read</span> <b>${esc(s.name)}</b> <span class="note">${esc(s.described)} · ${s.chars.toLocaleString('en')} characters</span></p>
    <details class="wsource-text"><summary>What was read from your CV <span class="note">— the source of truth for the import</span></summary><pre>${esc(s.text)}</pre></details>
    <p class="note">${how}</p>
    ${s.has_outline && ai ? `<label class="ctlrow" style="cursor:pointer"><input type="checkbox" id="w-use-ai" ${I.useAi ? 'checked' : ''}> <span>Ask the AI to sort it instead (one request)</span></label>` : ''}
    <div class="ctlrow"><button class="btn" id="w-other-file">← Another file</button>
      <button class="btn pri big" id="w-propose" ${busy || (!s.has_outline && !ai) ? 'disabled' : ''}>${busy === 'propose' ? 'Working…' : 'Propose a bullet bank'}</button></div>`;
}

const where = path => {                                   // "sections.0.entries.1.bullets.2" → words for the user
  const p = path.split('.'), P = I.proposal;
  if (p[0] === 'sections') {
    const sec = P.sections[+p[1]], entry = p[2] === 'entries' ? sec?.entries[+p[3]] : null;
    const field = { title: 'title', dates: 'dates', subtitle: 'second line', place: 'place' }[p[4]] || (p[4] === 'bullets' ? `bullet ${+p[5] + 1}` : 'section title');
    return [sec?.title, entry?.title, field].filter(Boolean).join(' › ');
  }
  if (p[0] === 'skills') return ['Skills', P.skills[+p[1]]?.label, p[2] === 'items' ? P.skills[+p[1]]?.items[+p[3]] : 'label'].filter(Boolean).join(' › ');
  return { name: 'Name', summary: 'Summary', contact: 'Contact', skills_title: 'Skills title' }[p[0]] || path;
};

function marked(text, words) {
  let out = esc(text);
  for (const w of [...words].sort((a, b) => b.length - a.length)) {
    out = out.replace(new RegExp(`(^|[^\\p{L}\\p{N}])(${esc(w).replace(/[.*+?^${}()|[\]\\]/g, '\\$&')})(?![\\p{L}\\p{N}])`, 'gu'), '$1<mark>$2</mark>');
  }
  return out;
}

function findingsHtml() {
  const R = I.review, added = R.findings.filter(f => f.kind === 'added'), reworded = R.findings.filter(f => f.kind === 'reworded');
  return `<div class="panel wcheck ${added.length ? 'bad' : 'ok'}" id="w-findings"><div class="tag">Fact check of the import</div>
    ${added.length ? `<p><b>${added.length} item${added.length === 1 ? ' says' : 's say'} something your CV does not.</b> <span class="note">The marked words stand nowhere in the file that was read. Change or remove them below — or keep them if they are true: only you may add to your CV.</span></p>
        <ul class="plain">${added.map(f => `<li><span class="note">${esc(where(f.path))}</span><br>${marked(f.text, f.words)}</li>`).join('')}</ul>
        <label class="ctlrow" style="cursor:pointer"><input type="checkbox" id="w-allow" ${I.allow ? 'checked' : ''}> <span>These words are true and mine — keep them</span></label>`
      : `<p><span class="chip fit-high">nothing added</span> <span class="note">Every word and number of the proposal stands in the file that was read.</span></p>`}
    ${reworded.length ? `<details ${added.length ? '' : 'open'}><summary>${reworded.length} item${reworded.length === 1 ? ' is' : 's are'} not word for word <span class="note">— your words, put together differently. Read them.</span></summary>
        <ul class="plain">${reworded.map(f => `<li><span class="note">${esc(where(f.path))}</span><br>${esc(f.text)}</li>`).join('')}</ul></details>` : ''}
    ${R.left_out.length ? `<details><summary>${R.left_out.length} line${R.left_out.length === 1 ? '' : 's'} of your CV ${R.left_out.length === 1 ? 'is' : 'are'} not in the proposal <span class="note">— add what you miss</span></summary>
        <ul class="plain note">${R.left_out.map(l => `<li>${esc(l)}</li>`).join('')}</ul></details>` : ''}
    ${R.problems.length ? `<ul class="plain amber" id="w-problems">${R.problems.map(p => `<li>${esc(p)}</li>`).join('')}</ul>` : ''}</div>`;
}

function reviewHtml() {
  const P = I.proposal, flagged = new Set(I.review.findings.filter(f => f.kind === 'added').map(f => f.path.replace(/\.(bullets|items)\.\d+$/, '.$1').replace(/^contact\.\d+$/, 'contact')));
  const cls = path => (flagged.has(path) ? ' flag' : '');
  const input = (path, value, label, extra = '') => `<label class="wfield${extra}"><span>${label}</span><input class="inp${cls(path)}" data-p="${path}" value="${esc(value)}"></label>`;
  const HOW = { exact: 'Read exactly from your file (it is already in the app’s format).', outline: 'Read from the structure of your LaTeX file — no AI was asked.', ai: 'Sorted by the AI from the text of your file — one request.' };
  return `<p class="note">${HOW[I.how] || ''} Nothing is written yet. Change what is wrong; entries without a bullet are printed as a heading only.</p>
    ${findingsHtml()}
    <div class="wedit" id="w-edit">
      <div class="panel"><div class="tag">You</div>
        ${input('name', P.name, 'Name')}
        <label class="wfield"><span>Contact — one per line (address, phone, e-mail, links)</span><textarea class="inp${cls('contact')}" data-p="contact" rows="${Math.max(3, P.contact.length)}">${esc(P.contact.join('\n'))}</textarea></label>
        <label class="wfield"><span>Summary — the paragraph a tailored CV starts from</span><textarea class="inp${cls('summary')}" data-p="summary" rows="4">${esc(P.summary)}</textarea></label></div>
      ${P.sections.map((s, si) => `<div class="panel wsec"><div class="wrow">${input(`sections.${si}.title`, s.title, 'Section')}
          <label class="wfield narrow"><span>Kind</span><select class="sel" data-p="sections.${si}.kind">${Object.entries(KIND_LABEL).map(([k, l]) => `<option value="${k}" ${k === s.kind ? 'selected' : ''}>${l}</option>`).join('')}</select></label></div>
        ${s.entries.map((e, ei) => { const at = `sections.${si}.entries.${ei}`; return `<div class="wentry">
          <div class="wrow">${input(`${at}.title`, e.title, 'Title')}${input(`${at}.dates`, e.dates, 'Dates', ' narrow')}</div>
          <div class="wrow">${input(`${at}.subtitle`, e.subtitle, 'Second line (employer / degree)')}${input(`${at}.place`, e.place, 'Place', ' narrow')}</div>
          <label class="wfield"><span>Bullets — one per line <button class="btn small" data-drop="${at}" title="Remove this entry from the proposal">Remove entry</button></span>
            <textarea class="inp${cls(`${at}.bullets`)}" data-p="${at}.bullets" rows="${Math.max(2, e.bullets.length + 1)}">${esc(e.bullets.join('\n'))}</textarea></label></div>`; }).join('')}</div>`).join('')}
      <div class="panel"><div class="wrow">${input('skills_title', P.skills_title, 'Skills section')}</div>
        ${P.skills.map((g, gi) => `<div class="wrow">${input(`skills.${gi}.label`, g.label, 'Group', ' narrow')}
          <label class="wfield"><span>Items — separated by commas</span><input class="inp${cls(`skills.${gi}.items`)}" data-p="skills.${gi}.items" value="${esc(g.items.join(', '))}"></label></div>`).join('')}
        <div class="ctlrow"><button class="btn" id="w-add-skill">+ Skill group</button></div></div>
    </div>
    <div class="ctlrow wbar"><button class="btn" id="w-other-file">← Another file</button>
      <button class="btn" id="w-recheck" ${busy ? 'disabled' : ''}>${busy === 'recheck' ? 'Checking…' : 'Check again'}</button>
      <button class="btn pri big" id="w-write" ${busy ? 'disabled' : ''}>${busy === 'write' ? 'Writing…' : 'Write the bullet bank'}</button></div>`;
}

function writtenHtml() {
  const git = W.kind !== 'local' || W.remote;
  const target = W.kind === 'overleaf' ? 'Overleaf' : W.kind === 'github' ? 'GitHub' : 'the remote';
  return `<p><span class="chip fit-high">written</span> Your bullet bank is in <code>${esc(W.folder)}</code>. Your own CV file was not changed.</p>
    <ul class="note wfiles">${I.written.map(f => `<li><code>${esc(f)}</code></li>`).join('')}</ul>
    <p class="note"><code>master_cv.tex</code> holds every bullet; the three <code>base_cv.tex</code> files are the starting CV of each job category (the same content for now — trim them later, in Overleaf or any editor).</p>
    ${I.pushed ? `<p id="w-pushed"><span class="chip fit-high">pushed</span> <span class="note">${esc(I.pushed.message)}</span></p>`
      : git ? `<div class="ctlrow"><button class="btn" id="w-publish" ${busy ? 'disabled' : ''}>${busy === 'publish' ? 'Pushing…' : `Commit & push these files to ${target}`}</button>
          <span class="note">So ${target} has the bullet bank too. Nothing is pushed without this click.</span></div>` : ''}
    <div class="ctlrow"><a class="btn pri big" href="#/home" id="w-done">${state.meta?.provider?.connected ? 'Open JobHunt' : 'Next: connect an AI'}</a></div>`;
}

function importHtml() {
  if (I.written) return writtenHtml();
  if (W.state === 'ready') return `<p><span class="chip fit-high">bullet bank found</span> <span class="note">Nothing to import — <code>master_cv.tex</code> is there. The import never overwrites a bullet bank.</span></p>
    <div class="ctlrow"><a class="btn pri big" href="#/home">Open JobHunt</a></div>`;
  if (I.proposal) return reviewHtml();
  if (I.source) return readHtml();
  return pick();
}

function render() {
  if (!root) return;
  const y = window.scrollY;
  const body = !W ? '<div class="empty">Loading…</div>' : { choose: chooseHtml, connect: connectHtml, check: checkHtml, import: importHtml }[step]();
  const pinned = W?.pinned ? '<p class="note amber">The CV repo is fixed by JOBHUNT_CV_REPO for this run — start the app without it to connect another.</p>' : '';
  root.innerHTML = `<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div>
    <div class="wizard" id="wizard"><h2>Connect your CV</h2>${stepsBar()}${pinned}<div class="panel wbody" data-step="${step}">${body}</div></div>`;
  window.scrollTo(0, y);
}

// ---- reading the form back ---------------------------------------------------------------------------------
function splitItems(text) {                               // commas inside parentheses do not split
  const out = []; let depth = 0, cur = '';
  for (const ch of text) {
    if (ch === '(') depth++; else if (ch === ')') depth = Math.max(0, depth - 1);
    if (ch === ',' && !depth) { out.push(cur.trim()); cur = ''; } else cur += ch;
  }
  out.push(cur.trim());
  return out.filter(Boolean);
}

function collect() {
  if (!I?.proposal || !$('#w-edit')) return;
  const P = I.proposal, lines = v => v.split('\n').map(s => s.trim()).filter(Boolean);
  for (const el of $$('#w-edit [data-p]')) {
    const p = el.dataset.p.split('.'), v = el.value;
    if (p[0] === 'name' || p[0] === 'summary' || p[0] === 'skills_title') P[p[0]] = v.trim();
    else if (p[0] === 'contact') P.contact = lines(v);
    else if (p[0] === 'sections' && p[2] !== 'entries') P.sections[+p[1]][p[2]] = v.trim();
    else if (p[0] === 'sections') { const e = P.sections[+p[1]].entries[+p[3]]; e[p[4]] = p[4] === 'bullets' ? lines(v) : v.trim(); }
    else if (p[0] === 'skills') P.skills[+p[1]][p[2]] = p[2] === 'items' ? splitItems(v) : v.trim();
  }
}

const sent = () => ({ ...I.proposal, sections: I.proposal.sections.filter(s => s.entries.length), skills: I.proposal.skills.filter(g => g.label || g.items.length) });

async function run(what, promise) {
  busy = what; render();
  const r = await act(promise);
  busy = '';
  return r;
}

async function recheck() {
  collect();
  const r = await run('recheck', api('POST', '/workspace/import/check', { source_id: I.source.source_id, proposal: sent() }));
  if (r) I.review = r;
  render();
  return r;
}

async function read(promise) {
  const r = await run('read', promise);
  if (r) { I = { ...fresh(), source: r, file: I.file }; }
  render();
}

// ---- entry ------------------------------------------------------------------------------------------------
export async function renderConnect(main, sub) {
  root = main;
  if (!I) I = fresh();
  main.innerHTML = '<div class="empty">Loading…</div>';
  try { W = await api('GET', '/workspace'); } catch (e) { main.innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }
  kind = W.configured || W.state !== 'not_found' ? W.kind : 'overleaf';
  if (sub === 'import' && W.state !== 'not_found' && W.state !== 'not_cloned') step = 'import';
  else if (sub === 'source') step = 'choose';
  else if (step === 'choose' && (W.configured || W.state === 'needs_import' || W.state === 'ready') && !W.pinned && sub !== 'source') step = 'check';
  if (W.pinned && step !== 'import') step = 'check';
  render();
}

document.addEventListener('click', async e => {
  if (!root || !e.target.closest('#wizard')) return;
  const t = e.target.closest('button,[data-kind]');
  if (!t) return;
  if (t.dataset.kind) { kind = t.dataset.kind; return render(); }
  if (t.dataset.drop) {
    e.preventDefault(); collect();
    const p = t.dataset.drop.split('.');
    I.proposal.sections[+p[1]].entries.splice(+p[3], 1);
    return recheck();
  }
  const id = t.id;
  if (id === 'w-next') { step = 'connect'; checked = null; failure = ''; address = ''; render(); $('#w-address')?.focus(); }
  else if (id === 'w-back' || id === 'w-change') { step = 'choose'; checked = null; failure = ''; render(); }
  else if (id === 'w-check' || id === 'w-connect') {
    address = $('#w-address').value.trim();
    const body = { kind, address, token: $('#w-token')?.value.trim() || '' };
    failure = '';
    if (id === 'w-check') { checked = null; checked = await run('check', api('POST', '/workspace/check', body)); return render(); }
    busy = 'connect'; render();
    try {
      W = await api('POST', '/workspace/connect', body);
      checked = null; I = fresh(); step = 'check';
      await loadAll().catch(() => {});
      document.dispatchEvent(new Event('jobhunt:meta'));
    } catch (err) { failure = err.message; }
    busy = ''; render();
  }
  else if (id === 'w-import') { step = 'import'; render(); }
  else if (id === 'w-to-check') { step = 'check'; render(); }
  else if (id === 'w-read') { I.file = $('#w-file').value; await read(api('POST', '/workspace/import/read', { file: I.file })); }
  else if (id === 'w-other-file') { I = { ...fresh(), file: I.file }; render(); }
  else if (id === 'w-propose') {
    const r = await run('propose', api('POST', '/workspace/import/propose', { source_id: I.source.source_id, use_ai: I.useAi }));
    if (r) { I.proposal = r.proposal; I.how = r.how; I.review = r; }
    render();
  }
  else if (id === 'w-add-skill') { collect(); I.proposal.skills.push({ label: '', items: [] }); render(); }
  else if (id === 'w-recheck') { if (await recheck()) toast(I.review.blocking ? `${I.review.blocking} item(s) say something your CV does not` : 'Nothing added — every word stands in your CV'); }
  else if (id === 'w-write') {
    collect();
    busy = 'write'; render();
    try {
      const r = await api('POST', '/workspace/import/write', { source_id: I.source.source_id, proposal: sent(), allow_added: I.allow });
      I.written = r.written; W = r.workspace;
      await loadAll().catch(() => {});
      document.dispatchEvent(new Event('jobhunt:meta'));
    } catch (err) {
      toast(err.message);
      busy = '';
      await recheck();
      $('#w-findings')?.scrollIntoView({ block: 'start' });
      return;
    }
    busy = ''; render(); window.scrollTo(0, 0);
  }
  else if (id === 'w-publish') { const r = await run('publish', api('POST', '/workspace/import/publish', {})); if (r) I.pushed = r; render(); }
});

document.addEventListener('change', async e => {
  if (!root || !e.target.closest('#wizard')) return;
  if (e.target.id === 'w-upload' && e.target.files[0]) await read(upload('/workspace/import/read', e.target.files[0]));
  else if (e.target.id === 'w-allow') I.allow = e.target.checked;
  else if (e.target.id === 'w-use-ai') I.useAi = e.target.checked;
});

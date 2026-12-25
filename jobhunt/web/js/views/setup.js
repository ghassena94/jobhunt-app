// First-run setup (#/setup, #/setup/<step>): connect an AI → upload your CV → your targets → your profile → job alerts → fetch new jobs.
// The AI comes first: a PDF or Word CV is read with it.
// The steps and what is done come from the server (GET /setup); every step can be skipped and taken up again here.
import { esc, safeUrl, toast } from '../util.js';
import { act, api } from '../api.js';
import { refreshMeta } from '../state.js';
import { profileForm } from '../profile.js';
import { targetsEditor } from '../targets.js';
import { connectDialog, fetchJobsButton } from '../alerts.js';
import { finishLogin, loginBox } from '../login.js';
import { modelOptions } from '../models.js';

let root = null;
let V = null;              // GET /setup
let S = null;              // GET /settings (the Profile)
let G = null;              // GET /setup/alert-guide
let open = null;           // the step shown open
let aiTest = null, mailTest = null;

const CLAUDE = 'docker compose exec jobhunt claude auth login';
const CODEX = 'docker compose exec jobhunt codex login --device-auth';
// The login to name when a test of that provider fails. `codex_cli` is the provider of #48 ("Use my ChatGPT subscription").
const LOGIN = { claude_cli: CLAUDE, codex_cli: CODEX };
const code = text => `<code class="cmd">${esc(text)}</code> <button class="btn small" data-copy="${esc(text)}">Copy</button>`;

function resultBox(r) {
  if (r === 'running') return '<p class="note">Testing…</p>';
  if (!r) return '';
  const by = r.model ? ` Answered by ${esc(r.model)}${r.fallback_used ? ' — a fallback: the chosen model was busy or unavailable' : ''}.` : '';
  return r.ok ? `<div class="okbox">✓ ${esc(r.message)}${by}</div>` : `<div class="errbox">${esc(r.message)}</div>`;
}

function cvBody(s) {
  return `<p class="note">${esc(s.detail)}</p>
    ${s.done ? '' : `<div class="acts"><a class="btn pri" href="${esc(s.action?.href || '#/connect/import')}">${esc(s.action?.label || 'Upload your CV')}</a></div>`}`;
}

function aiBody(s) {
  const terminal = cmd => `<details class="note"><summary>Or log in in a terminal</summary>In the JobHunt folder (where you ran <code>docker compose up</code>): ${code(cmd)}</details>`;
  return `<p class="note">${s.done ? esc(s.detail) : 'JobHunt writes your CVs and letters with an AI. Choose one — a subscription you already have needs no API key. Log in once; the login is kept in <code>data/</code>.'}</p>
    <div class="radios">
      <div class="rcard"><div><b>Claude subscription</b> (Pro or Max)
        ${loginBox('claude_cli')}${terminal(CLAUDE)}
        <button class="btn" data-setup-ai="claude_cli">Already logged in? Use it</button></div></div>
      <div class="rcard"><div><b>ChatGPT subscription</b> (Plus or Pro, through the Codex command line)
        ${loginBox('codex_cli')}${terminal(CODEX)}
        <button class="btn" data-setup-ai="codex_cli">Already logged in? Use it</button></div></div>
      <div class="rcard"><div><b>API key</b> (pay per use)
        <p class="note">Paste an Anthropic API key in <a href="#/settings">Settings → AI connection</a>, then press Test connection here.</p></div></div>
    </div>
    ${S?.provider ? `<p class="note"><label for="setup-model">Model</label>
      <select class="sel" id="setup-model">${modelOptions(S)}</select>
      With a Claude subscription, when it is busy or unavailable the nearest other model answers (and says so); you can change it any time in Settings.</p>` : ''}
    <p class="note">The step is done when a Test connection went through — choosing a subscription alone does not log you in.</p>
    <div class="acts"><button class="btn" data-setup-test-ai>Test connection</button></div>${resultBox(aiTest)}`;
}

function alertsBody(s) {
  if (!G) return '<p class="note">Loading…</p>';
  const platforms = G.platforms.map(p => `<div class="panel"><div class="tag">${esc(p.name)}${p.optional ? ' <span class="note">(optional)</span>' : ''}</div>
      ${p.searches.some(s => s.links.length) ? p.searches.map(s => `<div class="asearch"><span>${s.name ? `<b>${esc(s.name)}</b> “${esc(s.keyword)}”` : p.searches.length > 1 ? `<b>All working-student jobs</b> “${esc(s.keyword)}”` : ''}</span>
        <span>${s.links.map(l => `<a class="btn small" href="${esc(safeUrl(l.url))}" target="_blank" rel="noopener noreferrer">${esc(l.label)} ↗</a>`).join(' ')}</span></div>`).join('')
    : '<p class="note"><a href="#/setup/profile">Save your cities in “Your profile”</a> first: then a link for each stands here.</p>'}
      <p class="note">${esc(p.how)}</p></div>`).join('');
  return `<p class="note">JobHunt finds jobs only in the alert e-mails the job sites send you — it cannot create alerts itself. The links open each site's search in your profile's places; turn each search into an alert there. Start with “${esc(G.keyword)}”: it finds every field. ${G.platforms[0].searches.length > 1 ? 'The searches of your targets add jobs the general one leaves out.' : G.without_search.length ? '' : '<a href="#/setup/targets">With targets</a> you also get a search for each of them.'}</p>
    ${G.without_search.length ? `<p class="note">No search of its own yet: ${esc(G.without_search.join(', '))}. <a href="#/setup/targets">Add search words</a></p>` : ''}
    ${platforms}
    <div class="panel"><div class="tag">Gmail: the label “${esc(G.label)}” and an app password</div>
      <ol class="note">${G.gmail.map(step => `<li>${esc(step)}</li>`).join('')}</ol>
      <div class="acts"><button class="btn pri" data-setup-mailbox>${s.done ? 'Change mailbox…' : 'Connect mailbox…'}</button>
        <button class="btn" data-setup-test-mail>Test mailbox</button></div>${resultBox(mailTest)}</div>`;
}

function fetchBody(s) {
  return `<p class="note">${esc(s.detail)} No AI request; only the Gmail label “Job Alerts” is read, read-only. New alerts can take a day to arrive after you create them.</p>
    <div class="acts">${fetchJobsButton}</div>`;
}

function body(s) {
  if (s.key === 'cv') return cvBody(s);
  if (s.key === 'targets') return targetsEditor();
  if (s.key === 'profile') return S ? profileForm(S.profile) : '';
  if (s.key === 'ai') return aiBody(s);
  if (s.key === 'alerts') return alertsBody(s);
  return fetchBody(s);
}

function render() {
  if (!root || !V) return;
  const next = V.steps.find(s => !s.done && !s.skipped);
  root.innerHTML = `<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div>
    <div class="wizard" id="setup-page"><h2>Set up JobHunt <span class="count">${V.done} of ${V.steps.length} done</span></h2>
    <p class="note">From an empty app to your first jobs, for working-student jobs. Every step can be skipped and done later — Settings links back here.${V.needed ? '' : ' <b>All set.</b> <a href="#/home">Open Home →</a>'}</p>
    <ol class="setup-steps">${V.steps.map((s, i) => `<li class="${s.done ? 'done' : s === next ? 'next' : 'todo'}" data-step="${esc(s.key)}">
      <span class="num">${s.done ? '✓' : i + 1}</span>
      <span class="what"><b>${esc(s.title)}</b><span>${s.skipped ? 'Skipped for now. ' : ''}${esc(s.key === 'ai' && !s.done ? 'A Claude or ChatGPT subscription, or an API key.' : s.detail)}</span></span>
      <span class="acts">${open === s.key ? '' : `<button class="btn ${s === next ? 'pri' : ''}" data-setup-open="${esc(s.key)}">${s.done ? 'Show' : 'Do it'}</button>`}
        ${s.done ? '' : s.skipped ? `<button class="btn" data-setup-unskip="${esc(s.key)}">Take it up again</button>` : `<button class="btn" data-setup-skip="${esc(s.key)}">Skip for now</button>`}</span></li>
      ${open === s.key ? `<li class="setup-open"><div class="panel wbody" style="grid-column:1/-1">${body(s)}</div></li>` : ''}`).join('')}</ol></div>`;
}

async function reload() {
  [V, S] = await Promise.all([api('GET', '/setup'), api('GET', '/settings')]);
  if (!open || !V.steps.some(s => s.key === open)) open = (V.steps.find(s => !s.done && !s.skipped) || V.steps[0]).key;
  if (open === 'alerts' && !G) G = await api('GET', '/setup/alert-guide').catch(() => null);
  render();
}

export function renderSetup(main, sub) {
  root = main;
  open = sub || null;
  main.innerHTML = '<div class="empty">Loading…</div>';
  reload().catch(e => { main.innerHTML = `<div class="empty">${esc(e.message)}</div>`; });
}

// Choose a subscription and test it: with its button, and by itself once its login went through.
async function useAi(provider) {
  if (!(await act(api('PUT', '/settings', { provider })))) return;
  aiTest = 'running'; render();
  aiTest = await act(api('POST', '/settings/test', {})) || { ok: false, message: 'The test could not run.' };
  if (!aiTest.ok && LOGIN[provider]) aiTest.message += ' — log in first with the Log in button above.';
  await after();
}

async function after() {
  await refreshMeta().catch(() => {});
  await reload();
}

document.addEventListener('change', async e => {
  if (!root || e.target.id !== 'setup-model') return;
  if (await act(api('PUT', '/settings', { model: e.target.value }))) toast('Model saved');
  aiTest = null;
  await after();                       // also when the save failed: the list shows the saved model again
});

document.addEventListener('click', async e => {
  if (!root || !e.target.closest('#setup-page')) return;
  const t = e.target.closest('button');
  if (!t) return;
  if (t.dataset.setupOpen) { open = t.dataset.setupOpen; if (open === 'alerts') G = null; await reload(); }
  else if (t.dataset.setupSkip) { if (await act(api('POST', `/setup/steps/${t.dataset.setupSkip}/skip`))) { open = null; await after(); } }
  else if (t.dataset.setupUnskip) { open = t.dataset.setupUnskip; await act(api('DELETE', `/setup/steps/${t.dataset.setupUnskip}/skip`)); await after(); }
  else if (t.dataset.copy) {
    try { await navigator.clipboard.writeText(t.dataset.copy); toast('Copied — paste it into a terminal in the JobHunt folder'); }
    catch { toast('Could not copy — select the command and copy it'); }
  } else if (t.dataset.setupAi) {
    if (!finishLogin(t.dataset.setupAi)) await useAi(t.dataset.setupAi);
  } else if (t.hasAttribute('data-setup-test-ai')) {
    aiTest = 'running'; render();
    aiTest = await act(api('POST', '/settings/test', {})) || { ok: false, message: 'The test could not run.' };
    await after();
  } else if (t.hasAttribute('data-setup-mailbox')) {
    const current = await api('GET', '/alerts').catch(() => ({}));
    if (await connectDialog(current)) { mailTest = null; await after(); }
  } else if (t.hasAttribute('data-setup-test-mail')) {
    mailTest = 'running'; render();
    mailTest = await act(api('POST', '/alerts/test', {})) || { ok: false, message: 'The test could not run.' };
    render();
  }
});

document.addEventListener('jobhunt:login', e => { if (root && document.getElementById('setup-page') && open === 'ai') useAi(e.detail); });
document.addEventListener('jobhunt:targets', () => { G = null; if (root && document.getElementById('setup-page')) after(); });
document.addEventListener('jobhunt:profile', () => { G = null; if (root && document.getElementById('setup-page')) after(); });
document.addEventListener('jobhunt:leads', () => { if (root && document.getElementById('setup-page')) after(); });

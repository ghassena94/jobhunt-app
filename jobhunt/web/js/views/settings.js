// Settings: AI connection (API key or Claude subscription), CV repo + profile health, sync.
import { $, esc, toast } from '../util.js';
import { act, api } from '../api.js';
import { CATEGORY, loadAll, refreshMeta, state } from '../state.js';
import { alertsCard } from '../alerts.js';

let S = null;          // GET /settings
let H = null;          // GET /settings/health
let B = null;          // GET /postings/inbox/bookmarklet
let WS = null;         // GET /workspace — where the CV repo comes from (T97)
let L = null;          // GET /settings/layout — the header links and section titles the default layout can change (T99)
const SOURCE_NAME = { overleaf: 'Overleaf', github: 'GitHub repository', local: 'A folder on this Mac' };
let testResult = null;
let root = null;

const MODEL_NOTE = { 'claude-fable-5-2': 'most capable (default)', 'claude-opus-5-5': 'strong, lower cost', 'claude-sonnet-5-5': 'fast, lowest cost' };

function aiCard() {
  const p = state.meta?.provider || {};
  const cli = H?.tools?.claude || {};
  // T86: "connected" means a request went through. A provider that is only chosen (CLI found, key saved) says so.
  // A provider fixed from outside (JOBHUNT_PROVIDER) is not one of the two cards: nothing to test here.
  const proven = S.ai_tested || testResult?.ok === true || (p.connected && p.name !== S.provider);
  const keyState = S.has_key
    ? `<span class="chip fit-high">${esc(S.key_hint)}</span> <span class="note">${S.key_source === 'env' ? 'from environment (ANTHROPIC_API_KEY)' : 'saved on this Mac'}</span>`
    : '<span class="note">No key saved.</span>';
  return `<div class="panel">
    <div class="tag">AI connection <span class="chip ${p.connected && proven ? 'fit-high' : 'listed'}" id="ai-badge" style="margin-left:6px">${!p.connected ? 'not connected' : proven ? 'connected' : 'chosen — not tested yet'}</span></div>
    <p class="note" id="ai-detail">${!S.provider && !p.connected ? 'No AI connected yet — choose one of the two below, then press Test connection.'
      : `${esc(p.detail || '')}${p.connected && !proven ? ' — press <b>Test connection</b> once: it sends one small request and shows whether your login works.' : ''}`}</p>
    <div class="radios">
      <label class="rcard ${S.provider === 'anthropic' ? 'on' : ''}">
        <input type="radio" name="provider" value="anthropic" ${S.provider === 'anthropic' ? 'checked' : ''}>
        <div><b>Anthropic API key</b>
          <p class="note">Pay per use with your own key from the <a href="https://console.anthropic.com/settings/keys" target="_blank" rel="noopener noreferrer">Anthropic console ↗</a>. The key stays in <code>~/.jobhunt/config.json</code> on this Mac.</p>
          <p>${keyState}</p>
          <div class="ctlrow"><input class="inp" id="set-key" type="password" autocomplete="off" spellcheck="false" placeholder="${S.has_key ? 'Paste a new key to replace it' : 'sk-ant-…'}" style="flex:1;min-width:180px">
            <button class="btn pri" id="set-key-save">Save key</button>
            ${S.key_source === 'config' ? '<button class="btn" id="set-key-remove">Remove</button>' : ''}</div>
        </div></label>
      <label class="rcard ${S.provider === 'claude_cli' ? 'on' : ''}">
        <input type="radio" name="provider" value="claude_cli" ${S.provider === 'claude_cli' ? 'checked' : ''}>
        <div><b>Use my Claude subscription</b> <span class="note">(Claude Code on this Mac)</span>
          <p class="note">No API key: CVs are generated through your local Claude Code login and count against your plan. JobHunt never sees your credentials.</p>
          <p><span class="chip ${cli.ok ? 'fit-high' : 'listed'}">${cli.ok ? 'CLI found' : 'CLI not found'}</span> <span class="note">${cli.version ? `version ${esc(cli.version)}` : esc(cli.detail || '')}</span></p>
          ${cli.ok ? '<p class="note">If a test says you are not logged in: open a terminal, run <code>claude</code>, then <code>/login</code>.</p>' : ''}
        </div></label>
    </div>
    <div class="ctlrow">
      <label class="note" for="set-model">Model</label>
      <select class="sel" id="set-model">${S.models.map(m => `<option value="${esc(m)}" ${m === S.model ? 'selected' : ''}>${esc(m)} — ${esc(MODEL_NOTE[m] || '')}</option>`).join('')}</select>
      <button class="btn ${p.connected && !proven ? 'pri' : ''}" id="set-test" style="margin-left:auto">Test connection</button>
    </div>
    <div id="test-result">${testBox()}</div>
  </div>`;
}

function testBox() {
  if (testResult === 'running') return '<p class="note">Testing… (one small request)</p>';
  if (!testResult) return '';
  return testResult.ok
    ? `<div class="okbox" style="margin-top:10px">✓ ${esc(testResult.message)} Answered by ${esc(testResult.model)}${testResult.fallback_used ? ' (fallback model)' : ''}.</div>`
    : `<div class="errbox"><b>Connection failed</b><pre>${esc(testResult.message)}</pre></div>`;
}

// Which bullets the app treats as wordings of one point (only one of a group goes into a CV).
function variantsHtml(p) {
  const groups = p.variant_groups || [];
  return `<details class="variants"><summary>${groups.length} variant group${groups.length === 1 ? '' : 's'} <span class="note">— bullets treated as the same point</span></summary>
    ${groups.map(g => `<div class="vg"><span class="note">${esc(g.entry)}</span> <span class="chip ${g.source === 'marked' ? 'fit-high' : ''}">${g.source === 'marked' ? 'marked by you' : 'detected'}</span>
      <ul class="plain">${g.texts.map(t => `<li>${esc(t.replaceAll('**', ''))}</li>`).join('')}</ul></div>`).join('') || '<p class="note">None found.</p>'}
    <p class="note">A CV shows one bullet of a group. To overrule the detection, add a comment line under a bullet in <code>master_cv.tex</code>:
      <code>% variant-of: first words of the other bullet</code> or <code>% not-a-variant</code>.</p></details>`;
}

function repoCard() {
  const repo = H.cv_repo, tec = H.tools.tectonic;
  return `<div class="panel">
    <div class="tag">CV workspace</div>
    <p class="note">Where your CV comes from: the folder with <code>master_cv.tex</code>, the base CVs and <code>tracker.md</code>. JobHunt writes only application folders and <code>tracker.md</code> there — a bullet bank when you import one, and one bullet into <code>master_cv.tex</code> each time you click <b>Add to bank</b>.</p>
    <p id="set-source"><span class="chip ${repo.ok ? 'fit-high' : 'listed'}">${esc(SOURCE_NAME[WS?.kind] || 'A folder on this Mac')}</span>
      ${WS && WS.kind !== 'local' ? `<b>${esc(WS.remote || '')}</b> <span class="note">· copy in <code>${esc(WS.folder)}</code></span>` : ''}
      ${WS?.token?.stored ? `<span class="note">· token <span class="chip fit-high">${esc(WS.token.hint)}</span> ${WS.token.where === 'keychain' ? 'in the macOS Keychain' : 'in ~/.jobhunt/config.json'}</span> <button class="btn small" id="set-token-forget">Forget token</button>` : ''}
      <a class="btn small" href="#/connect/source" id="set-source-change">${repo.pinned ? 'Show' : 'Change source'}</a>
      ${WS?.state === 'needs_import' ? '<a class="btn small pri" href="#/connect/import">Import your CV</a>' : ''}</p>
    ${!WS || WS.kind === 'local' ? `<div class="ctlrow"><input class="inp" id="set-repo" value="${esc(S.cv_repo || repo.path)}" ${repo.pinned ? 'disabled' : ''} style="flex:1;min-width:220px">
      <button class="btn" id="set-repo-save" ${repo.pinned ? 'disabled' : ''}>Save path</button></div>` : ''}
    <p><span class="chip ${repo.ok ? 'fit-high' : 'listed'}">${repo.ok ? 'found' : WS?.state === 'needs_import' ? 'connected — no bullet bank yet' : 'not found'}</span>
       ${repo.pinned ? '<span class="note">fixed by JOBHUNT_CV_REPO for this run</span>' : ''}</p>
    <p class="note" id="set-remote">${repo.remote ? `Pulls from and pushes to <b>${esc(repo.remote)}</b> (the repo’s <code>origin</code>). ${WS?.kind === 'overleaf' ? 'That is Overleaf itself: a push is in the project at once.' : 'Renamed or moved it on GitHub? In the CV repo: <code>git remote set-url origin &lt;new address&gt;</code> — and in Overleaf link the project to the GitHub repository again if “Pull GitHub changes” stops working.'}`
      : repo.ok ? 'This folder has no git remote — “Commit &amp; push” and “Pull from GitHub” have nowhere to go.' : ''}</p>
    <div class="tag" style="margin-top:14px">Bullet bank health</div>
    <div class="health">${H.profiles.map(p => `<div class="hp">
        <b>${esc(CATEGORY[p.category] || p.category)}</b> <span class="chip ${p.ok ? 'fit-high' : 'listed'}">${p.ok ? 'parses cleanly' : 'error'}</span>
        ${p.ok ? `<p class="note">${p.bullets} bullets in the bank (${p.alternatives} alternatives) · ${p.base_bullets} in this base CV</p>
          <ul class="note">${p.entries.map(e => `<li>${esc(e.title)}${e.subtitle ? ` · ${esc(e.subtitle)}` : ''} — ${e.bullets}</li>`).join('')}</ul>
          ${variantsHtml(p)}`
          : `<pre class="amber">${esc(p.error)}</pre>`}
      </div>`).join('')}</div>
    <div class="tag" style="margin-top:14px">PDF compiler</div>
    <p><span class="chip ${tec.ok ? 'fit-high' : 'listed'}">${tec.ok ? 'tectonic found' : 'tectonic missing'}</span> <span class="note">${esc(tec.detail)}</span></p>
  </div>`;
}

function syncCard() {
  return `<div class="panel"><div class="tag">Automatic steps</div>
    <label class="ctlrow" style="cursor:pointer"><input type="checkbox" id="set-pull" ${S.pull_on_start ? 'checked' : ''}> <span>Pull the CV repo from GitHub when JobHunt starts</span></label>
    <div class="acts"><button class="btn" id="set-pull-now">Pull now</button></div>
    <p class="note">Gets the newest bullet bank and base CV. Nothing is ever committed or pushed without a click.</p>
    <label class="ctlrow" style="cursor:pointer"><input type="checkbox" id="set-auto" ${S.auto_analyse ? 'checked' : ''}> <span>Analyse the fit of saved jobs automatically</span></label>
    <p class="note">When a saved job gets a posting (or a job with a posting is saved), its fit analysis runs in the background — one AI call per posting. Saved jobs are then sorted by that score.</p></div>`;
}

// Which jobs of the alert e-mails JobHunt keeps: the places, and remote jobs in Germany.
function alertRuleCard() {
  return `<div class="panel" id="alert-rule"><div class="tag">Which alert jobs to keep</div>
    <label class="wide">Places (comma-separated)<input class="inp" id="set-places" maxlength="600" value="${esc((S.alert_places || []).join(', '))}"></label>
    <label class="ctlrow" style="cursor:pointer"><input type="checkbox" id="set-remote" ${S.alert_remote ? 'checked' : ''}> <span>Also keep remote jobs in Germany</span></label>
    <div class="acts"><button class="btn" id="set-places-save">Save</button></div>
    <p class="note">“📬 Fetch new jobs” keeps a job from an alert when its location names one of these places (or it is remote, if ticked). Senior, full-time and internship roles that are no working-student job are always skipped. After a change, the next fetch reads the last 30 days of alerts again, so jobs skipped before can come in; jobs you already have stay.</p></div>`;
}

// T63: what "Auto" means for the language of a CV, a letter, the answers, the prep sheet and the follow-up
function languageCard() {
  const options = [['auto', 'Same as the posting (default)'], ['en', 'Always English'], ['de', 'Always German']];
  return `<div class="panel" id="language"><div class="tag">Language</div>
    <label class="ctlrow">When a language button is on “Auto”, write in
      <select class="sel" id="set-language">${options.map(([k, label]) => `<option value="${k}" ${k === (S.default_language || 'auto') ? 'selected' : ''}>${label}</option>`).join('')}</select></label>
    <p class="note">One rule for the CV, the cover letter, the form answers, the prep sheet and the follow-up e-mail of a job, so they are never in two languages: the EN / DE button wins, then a comment that asks for a language (“German CV”), then — for the letter, the answers, the prep sheet and the follow-up — the language of the CV the job already has, then this setting, then the language of the posting — read when the posting is stored. Without a posting: German if the job title is German, else English. The line under the buttons says which language you will get, and why, before anything is generated.</p></div>`;
}

// T59: the daily limit of AI requests, and how many of them today has used.
function budgetCard() {
  const u = S.ai_usage || { used: 0, limit: S.ai_daily_budget, left: null };
  const full = u.left === 0;
  return `<div class="panel" id="budget"><div class="tag">AI budget</div>
    <label class="ctlrow">At most <input class="inp num" type="number" id="set-budget" min="0" max="500" step="1" value="${esc(S.ai_daily_budget)}" aria-label="AI requests per day"> AI requests per day <button class="btn" id="save-budget">Save</button></label>
    <p class="note ${full ? 'amber' : ''}"><b>${esc(u.used)}${u.limit ? ` of ${esc(u.limit)}` : ''}</b> used today${full ? ' — the limit is reached: nothing more is sent to the AI today, and a shortlist that is being prepared pauses. Raise the number to go on.' : '.'}</p>
    <p class="note">Every request counts: a CV is 1–3, an apply pack up to 5, a fit analysis, a letter, the answers, a prep sheet and “Test connection” 1 each. At the limit the app stops before anything is sent and says so. 0 = no limit.</p></div>
    <div class="panel" id="goal"><div class="tag">Weekly goal</div>
    <label class="ctlrow">I want to send <input class="inp num" type="number" id="set-goal" min="0" max="50" step="1" value="${esc(S.weekly_goal)}" aria-label="Applications per week"> applications per week <button class="btn" id="save-goal">Save</button></label>
    <p class="note">Today shows how many you have sent this week (Monday to Sunday, by the day you marked them applied) beside this number. Nothing else depends on it. 0 = no goal.</p></div>`;
}

const FACT_FIELDS = [['earliest_start', 'Earliest start', 'e.g. 1 February 2027'], ['hours_per_week', 'Hours per week', 'e.g. 16–20'],
                     ['remote', 'Remote / on-site', 'e.g. hybrid in Berlin, or fully remote'],
                     ['pay', 'Pay expectation', 'e.g. 15 €/h'], ['notice', 'Notice period', 'e.g. none / 4 weeks']];
const NEEDED_FACTS = ['earliest_start', 'hours_per_week', 'remote'];      // T159: what Today asks for until it is set

// What every application form asks and only the user knows: typed once, used by letters and answers.
function factsCard() {
  const f = S.application_facts || {};
  return `<div class="panel" id="facts-card"><div class="tag">Application facts</div>
    <p class="note">Portals ask for these on every application. Cover letters and form answers may state them exactly as written here — nothing else about your availability or pay is ever written by the AI. Leave a field empty to keep it out.</p>
    ${NEEDED_FACTS.some(k => !f[k]) ? `<div class="okbox warn" id="facts-missing">Still missing: ${FACT_FIELDS.filter(([k]) => NEEDED_FACTS.includes(k) && !f[k]).map(([, label]) => label).join(', ')} — forms ask for these on nearly every application. Only you know them; the app never fills them in for you.</div>` : ''}
    <div class="facts">${FACT_FIELDS.map(([k, label, hint]) => `<label><span class="note">${label}${NEEDED_FACTS.includes(k) && !f[k] ? ' · needed' : ''}</span>
      <input class="inp" data-fact="${k}" maxlength="120" placeholder="${esc(hint)}" value="${esc(f[k] || '')}"></label>`).join('')}</div>
    <div class="ctlrow"><button class="btn pri" id="set-facts-save">Save facts</button>
      <span class="note">${Object.values(f).filter(Boolean).length} of ${FACT_FIELDS.length} stated</span></div></div>`;
}

// T99: the text of the header links and the section titles of every new CV — applied by the app, never by the AI
function layoutCard() {
  if (!L) return '';
  const row = (kind, key, label, value, original) => `<label><span class="note">${esc(label)}</span>
      <input class="inp" data-default-layout="${kind}" data-key="${esc(key)}" maxlength="40" value="${esc(value)}" placeholder="${esc(original)}"></label>`;
  const set = L.links.filter(l => l.source === 'default').length + L.sections.filter(s => s.source === 'default').length;
  return `<div class="panel" id="cv-layout-card"><div class="tag">CV layout</div>
    <p class="note">The text of the links in your CV header and the titles of its sections, for every new CV and cover letter. The app applies them itself — exactly as typed, without an AI request: the address a link opens never changes, and a renamed section keeps its entries. Leave a field empty to print what your CV files say. One job can differ: CV studio → “Header &amp; section titles”.</p>
    <div class="tag">Links in the header</div>
    <div class="facts">${L.links.map(l => row('link', l.target, `${l.name} — opens ${l.url.replace(/^https?:\/\/(www\.)?/, '')}`, l.source === 'default' ? l.label : '', l.original)).join('') || '<p class="note">Your CV header has no links.</p>'}</div>
    <div class="tag" style="margin-top:12px">Section titles</div>
    <div class="facts">${L.sections.map(s => row('section', s.title, s.title, s.source === 'default' ? s.printed : '', s.title)).join('')}</div>
    <div class="ctlrow"><button class="btn pri" id="set-layout-save">Save layout</button>
      <span class="note">${set ? `${set} changed` : 'nothing changed — CVs print what the files say'} · in a German CV a title is translated (“Projects” → “Projekte”)</span></div></div>`;
}

function browserCard() {
  if (!B) return '';
  return `<div class="panel"><div class="tag">Posting from the browser</div>
    <p class="note">For LinkedIn and other pages JobHunt must not read itself. Drag this button into your bookmarks bar. On a job page, select the posting text and click the bookmark: JobHunt opens with the text stored on that job — or offers to add the job when it is not in your lists.</p>
    <div class="ctlrow"><a class="btn pri" id="bookmarklet" href="${esc(B.bookmarklet)}" title="Drag me to the bookmarks bar">→ JobHunt</a>
      <button class="btn" id="set-bm-copy">Copy the bookmark's address</button></div>
    <p class="note">The page you are reading is not contacted by JobHunt, and JobHunt requests nothing: the text travels inside your browser. The bookmark carries a secret of this installation, so only it can hand text over.</p></div>`;
}

function render() {
  if (!root || !S || !H) return;
  root.innerHTML = `<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div>
    <h2>Settings</h2><div class="settings">${aiCard()}${budgetCard()}${languageCard()}${layoutCard()}${factsCard()}${repoCard()}${browserCard()}<div class="panel" id="alerts-card"><div class="tag">Job alerts</div><p class="note">Loading…</p></div>${alertRuleCard()}${syncCard()}</div>`;
  alertsCard().then(html => { const host = root.querySelector('#alerts-card'); if (host) host.outerHTML = html; });
  if (location.hash.endsWith('/facts') && !scrolled) { scrolled = true; document.getElementById('facts-card')?.scrollIntoView({ block: 'start' }); }
}
let scrolled = false;
window.addEventListener('hashchange', () => { scrolled = false; });

async function reload() {
  [S, H, B, WS, L] = await Promise.all([api('GET', '/settings'), api('GET', '/settings/health'), api('GET', '/postings/inbox/bookmarklet').catch(() => null),
                                      api('GET', '/workspace').catch(() => null), api('GET', '/settings/layout').catch(() => null)]);
  await refreshMeta();
  document.dispatchEvent(new Event('jobhunt:meta'));
  render();
}

async function save(changes, message) {
  const r = await act(api('PUT', '/settings', changes));
  if (!r) return false;
  testResult = null;
  await reload();
  if (message) toast(message);
  return true;
}

export function renderSettings(main) {
  root = main;
  main.innerHTML = '<div class="empty">Loading…</div>';
  reload().catch(e => { main.innerHTML = `<div class="empty">${esc(e.message)}</div>`; });
}

document.addEventListener('click', async e => {
  if (!root || !e.target.closest('.settings')) return;
  const id = e.target.id;
  if (id === 'set-key-save') {
    const key = $('#set-key').value.trim();
    if (!key) return toast('Paste your API key first');
    await save({ anthropic_api_key: key, provider: 'anthropic' }, 'Key saved');
  } else if (id === 'set-places-save') {
    const places = $('#set-places').value.split(',').map(p => p.trim()).filter(Boolean);
    await save({ alert_places: places }, places.length ? `Alert jobs in ${places.join(', ')} are kept` : 'Only remote alert jobs are kept');
  } else if (id === 'set-pull-now') {
    e.target.disabled = true; e.target.textContent = 'Pulling…';
    const r = await act(api('POST', '/cv-repo/pull'));
    if (r) toast(r.last_pull?.ok ? 'Pulled from GitHub' : `The pull failed: ${r.last_pull?.output || ''}`);
    await reload();
  } else if (id === 'set-key-remove') {
    await save({ anthropic_api_key: '' }, 'Key removed');
  } else if (id === 'set-repo-save') {
    if (await save({ cv_repo: $('#set-repo').value.trim() }, 'CV repo saved')) await loadAll();
  } else if (id === 'set-token-forget') {
    if (await act(api('DELETE', '/workspace/token'))) { await reload(); toast('Token forgotten — pull and push will ask for a new one in “Change source”'); }
  } else if (id === 'set-facts-save') {
    const facts = Object.fromEntries([...root.querySelectorAll('[data-fact]')].map(el => [el.dataset.fact, el.value.trim()]));
    await save({ application_facts: facts }, 'Application facts saved — used by letters and form answers from now on');
  } else if (id === 'set-layout-save') {
    const layout = { link_labels: {}, section_titles: {} };
    root.querySelectorAll('[data-default-layout]').forEach(el => {
      if (el.value.trim()) layout[el.dataset.defaultLayout === 'link' ? 'link_labels' : 'section_titles'][el.dataset.key] = el.value.trim();
    });
    await save({ cv_layout: layout }, 'Layout saved — used by every new CV and cover letter');
  } else if (id === 'save-budget') {
    const n = Number($('#set-budget').value);
    if (!Number.isInteger(n) || n < 0 || n > 500) return toast('A whole number from 0 (no limit) to 500');
    await save({ ai_daily_budget: n }, n ? `At most ${n} AI requests per day` : 'No daily limit for AI requests');
  } else if (id === 'save-goal') {
    const n = Number($('#set-goal').value);
    if (!Number.isInteger(n) || n < 0 || n > 50) return toast('A whole number from 0 (no goal) to 50');
    await save({ weekly_goal: n }, n ? `Goal: ${n} applications per week` : 'No weekly goal');
  } else if (id === 'bookmarklet') {
    e.preventDefault();
    toast('Drag this button to your bookmarks bar — clicking it here does nothing');
  } else if (id === 'set-bm-copy') {
    try { await navigator.clipboard.writeText(B.bookmarklet); toast('Copied — create a bookmark and paste this as its address'); }
    catch { toast('Could not copy — drag the button instead'); }
  } else if (id === 'set-test') {
    testResult = 'running';
    $('#test-result').innerHTML = testBox();
    testResult = await act(api('POST', '/settings/test', {})) || { ok: false, message: 'The test could not run.' };
    if (testResult.ok) { await reload().catch(() => {}); return; }      // T86: the badge says "connected" from now on
    const box = $('#test-result');
    if (box) box.innerHTML = testBox();
  }
});

document.addEventListener('change', async e => {
  if (!root || !e.target.closest('.settings')) return;
  if (e.target.name === 'provider') await save({ provider: e.target.value }, 'AI connection changed');
  else if (e.target.id === 'set-model') await save({ model: e.target.value }, 'Model saved');
  else if (e.target.id === 'set-language') await save({ default_language: e.target.value }, e.target.value === 'auto' ? 'Auto follows the posting' : `Auto is ${e.target.value === 'de' ? 'German' : 'English'} from the next document on`);
  else if (e.target.id === 'set-pull') await save({ pull_on_start: e.target.checked });
  else if (e.target.id === 'set-remote') await save({ alert_remote: e.target.checked }, e.target.checked ? 'Remote alert jobs are kept' : 'Remote alert jobs are skipped');
  else if (e.target.id === 'set-auto') await save({ auto_analyse: e.target.checked }, e.target.checked ? 'Saved jobs are analysed automatically' : 'Automatic analysis is off');
});

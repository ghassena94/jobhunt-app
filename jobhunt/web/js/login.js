// "Log in" to Claude Code or Codex from the page (#51), in Settings and in setup step 1: no terminal needed.
// The server runs the CLI's login; this box shows its link (and Codex's code), takes Claude's code and polls until the end.
import { esc, safeUrl, toast } from './util.js';
import { act, api } from './api.js';

const runs = {};                    // provider → the last GET/POST /settings/login/<provider> view
const typed = {};                   // provider → the code pasted so far: the page around the box may be drawn again
const NAME = { claude_cli: 'Claude', codex_cli: 'ChatGPT (Codex)' };
const OPEN = new Set(['starting', 'waiting', 'checking']);
let polling = null;

function inner(provider) {
  const r = runs[provider];
  const start = label => `<button class="btn pri" data-login-start="${provider}">${label}</button>`;
  if (!r || r.state === 'none') return `${start(`Log in to ${NAME[provider]}`)} <span class="note">Opens the sign-in page; no terminal needed.</span>`;
  if (r.state === 'starting') return '<p class="note">Starting the login…</p>';
  if (r.state === 'done') return `<div class="okbox">✓ ${esc(r.message)}</div>`;
  if (r.state === 'failed' || r.state === 'cancelled') return `<p class="note amber">${esc(r.message)}</p>${start('Log in again')}`;
  const link = `<a class="btn" href="${esc(safeUrl(r.url))}" target="_blank" rel="noopener noreferrer">Open the sign-in page ↗</a>`;
  const cancel = `<button class="btn" data-login-cancel="${provider}">Cancel</button>`;
  if (r.state === 'checking') return '<p class="note">Checking the code…</p>';
  if (r.needs_code) return `<ol class="note">
      <li>${link} and sign in with your Claude account.</li>
      <li>Copy the code the page shows and paste it here:</li></ol>
    <div class="ctlrow"><input class="inp" id="login-code-${provider}" autocomplete="off" spellcheck="false" placeholder="Paste the code" data-login-code="${provider}" value="${esc(typed[provider] || '')}" style="flex:1;min-width:180px">
      <button class="btn pri" data-login-send="${provider}">Finish login</button>${cancel}</div>`;
  return `<ol class="note">
      <li>${link} and sign in with your ChatGPT account.</li>
      <li>Enter this one-time code there: <code class="cmd">${esc(r.device_code || '')}</code> <button class="btn small" data-login-copy="${esc(r.device_code || '')}">Copy</button></li></ol>
    <p class="note">Waiting for the sign-in… this box changes by itself. ${cancel}</p>`;
}

// The box for one provider; it updates itself in place.
export const loginBox = provider => `<div class="loginbox" data-login-box="${provider}" style="margin-top:8px">${inner(provider)}</div>`;

function paint(provider) {
  document.querySelectorAll(`[data-login-box="${provider}"]`).forEach(el => { el.innerHTML = inner(provider); });
}

function poll() {
  if (polling) return;
  polling = setInterval(async () => {
    const open = Object.keys(runs).filter(p => OPEN.has(runs[p].state));
    if (!open.length || !document.querySelector('[data-login-box]')) { clearInterval(polling); polling = null; return; }
    for (const p of open) {
      const r = await api('GET', `/settings/login/${p}`).catch(() => null);
      if (r && r.state !== runs[p].state) { show(p, r); }
    }
  }, 3000);
}

function show(provider, r) {
  if (!r) return;
  runs[provider] = r;
  if (r.state !== 'waiting') delete typed[provider];
  paint(provider);
  if (OPEN.has(r.state)) poll();
  if (r.state === 'done') document.dispatchEvent(new CustomEvent('jobhunt:login', { detail: provider }));
}

async function send(p) {
  const code = (typed[p] || '').trim();
  if (!code) { document.getElementById(`login-code-${p}`)?.focus(); return toast('Paste the code from the sign-in page first'); }
  show(p, { ...runs[p], state: 'checking' });
  show(p, await act(api('POST', `/settings/login/${p}/code`, { code })) || await api('GET', `/settings/login/${p}`).catch(() => null));
}

// "Use my subscription" while a login waits for its code: finish that login instead. True when there was one.
export function finishLogin(provider) {
  const r = runs[provider];
  if (!r || !r.needs_code || r.state !== 'waiting') return false;
  send(provider);
  return true;
}

document.addEventListener('input', e => { const p = e.target.dataset?.loginCode; if (p) typed[p] = e.target.value; });
document.addEventListener('keydown', e => { const p = e.target.dataset?.loginCode; if (p && e.key === 'Enter') { e.preventDefault(); send(p); } });

document.addEventListener('click', async e => {
  const t = e.target.closest('[data-login-start],[data-login-send],[data-login-cancel],[data-login-copy]');
  if (!t) return;
  e.preventDefault();                                 // the box can sit inside a <label> of a radio card
  if (t.dataset.loginStart) {
    const p = t.dataset.loginStart;
    show(p, { state: 'starting' });
    show(p, await act(api('POST', `/settings/login/${p}`, {})) || { state: 'failed', message: 'The login could not start.' });
  } else if (t.dataset.loginSend) {
    await send(t.dataset.loginSend);
  } else if (t.dataset.loginCancel) {
    const p = t.dataset.loginCancel;
    show(p, await act(api('DELETE', `/settings/login/${p}`)) && { state: 'cancelled', message: 'Login cancelled.' });
  } else if (t.dataset.loginCopy) {
    try { await navigator.clipboard.writeText(t.dataset.loginCopy); toast('Code copied'); } catch { toast('Could not copy — type the code'); }
  }
});

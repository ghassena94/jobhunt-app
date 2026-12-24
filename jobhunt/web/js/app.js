// Entry point: hash router, sidebar, delegated events.
import { showArchiveState, toggleArchive } from './archive.js';
import { $, $$, ago, toast } from './util.js';
import { putApplication } from './applications.js';
import { act, api } from './api.js';
import { alertOnly, awaitAnalysis, loadAll, patchLead, refreshApplications, refreshLead, refreshMeta, state, watchRuns } from './state.js';
import { renderHome } from './views/home.js';
import { renderJobs } from './views/jobs.js';
import { renderSettings } from './views/settings.js';
import { renderPipeline } from './views/pipeline.js';
import { renderCvs } from './views/cvs.js';
import { renderConnect } from './views/connect.js';
import { renderSetup } from './views/setup.js';
import { addJobDialog } from './addjob.js';
import { closeDrawer, openDrawer } from './drawer.js';
import { renderUniverse } from './views/universe.js';
import { enter } from './motion.js';
import './palette.js';

const main = $('#main');
let pageHash = '#/home';          // the page under the job page (kept as it was, for “← Back”)

function parse(hash) {
  const [view = 'home', a, b] = hash.replace(/^#\/?/, '').split('/');
  return { view: view || 'home', a, b };
}

function renderPage(hash) {
  const { view, a, b } = parse(hash);
  $$('.nav').forEach(n => n.classList.toggle('on',
    n.dataset.v === (view === 'connect' || view === 'setup' ? 'settings' : view) && (view !== 'jobs' || n.dataset.scope === state.F.scope)));
  if (view === 'home') renderHome(main);
  else if (view === 'universe') renderUniverse(main, a, b);
  else if (view === 'jobs') renderJobs(main);
  else if (view === 'saved') renderJobs(main, { savedOnly: true });
  else if (view === 'progress') renderJobs(main, { progressOnly: true });
  else if (view === 'archived') renderJobs(main, { archivedOnly: true });
  else if (view === 'settings') renderSettings(main);
  else if (view === 'pipeline') renderPipeline(main);
  else if (view === 'cvs') renderCvs(main);
  else if (view === 'connect') renderConnect(main, a);
  else if (view === 'setup') renderSetup(main, a);
  else main.innerHTML = '<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button></div><h2>Not found</h2><div class="empty">Unknown page.</div>';
}

// Hand-over from the bookmarklet (Settings): #/inbox/<JSON with token, url, text>. The payload is
// taken out of the address bar at once; the server checks the token and finds the lead.
async function inbox(payload) {
  history.replaceState(null, '', pageHash);
  if (!main.innerHTML) renderPage(pageHash);
  let data = null;
  try { data = JSON.parse(decodeURIComponent(payload || '')); } catch { /* not ours */ }
  if (!data || typeof data.text !== 'string' || !data.text.trim()) return toast('Nothing arrived from the bookmarklet — select the posting text first');
  const r = await act(api('POST', '/postings/inbox', { token: String(data.token || ''), url: String(data.url || ''), text: data.text }));
  if (!r) return;
  if (r.matched) {
    await refreshLead(r.lead.id);
    document.dispatchEvent(new Event('jobhunt:leads'));
    toast(`Posting stored for ${r.lead.company}`);
    if (r.auto_analysis) awaitAnalysis(r.lead.id);
    location.hash = `#/lead/${r.lead.id}/posting`;
  } else {
    toast('This page is not in your lists yet — add it as a job');
    addJobDialog({ url: r.url, posting: data.text });
  }
}

function route() {
  const hash = location.hash || '#/home';
  const { view, a, b } = parse(hash);
  if (view === 'inbox') return inbox(a);
  if (view === 'lead') {
    if (!main.innerHTML) renderPage(pageHash);
    if (!openDrawer(a, b, pageHash)) { toast('That job is not in the list any more'); location.hash = pageHash; }
    return;
  }
  closeDrawer();
  if (view === 'jobs') {
    state.F.scope = a === 'alerts' ? 'alerts' : 'all';
  }
  const opened = pageHash !== hash || !main.innerHTML;      // not the way back from a job page to the same list
  pageHash = hash;
  document.body.classList.remove('bar-away');
  $('#side').classList.remove('open');
  renderPage(hash);
  if (opened && view !== 'universe') enter(main);
}

function rerender() {            // keep the scroll position when a card or filter changes
  const y = window.scrollY;
  renderPage(pageHash);
  renderSidebar();
  window.scrollTo(0, y);
}

function renderSidebar() {
  const c = state.meta?.counts || {};
  const set = (id, v) => { const el = $(id); if (el) el.textContent = v || ''; };
  const working = state.leads.filter(l => !l.hidden);   // the tab's whole list: its filters (date window, search …) act inside it
  set('#n-all', working.length); set('#n-alerts', working.filter(alertOnly).length);
  set('#n-saved', state.leads.filter(l => l.saved && !l.hidden).length);
  set('#n-progress', state.leads.filter(l => l.in_progress).length);
  set('#n-archived', state.leads.filter(l => l.hidden).length);
  set('#n-applied', c.applied);
  $('#ai-dot').classList.toggle('on', !!state.meta?.provider?.connected);
  $('#ai-dot').title = state.meta?.provider?.connected ? 'AI connected' : 'AI not connected';
  const b = state.meta?.ai_budget, ai = $('#n-ai');
  if (ai) {
    ai.textContent = !b || (!b.used && !b.limit) ? '' : b.limit ? `${b.used} / ${b.limit} today` : `${b.used} today`;
    ai.title = b?.limit ? `AI requests used today: ${b.used} of ${b.limit} — the limit is in Settings` : 'AI requests used today (no daily limit)';
    ai.classList.toggle('full', b?.left === 0);
  }
  const tec = state.meta?.tools?.tectonic;
  $('#banner').hidden = !tec || tec.ok;
  $('#banner').textContent = tec && !tec.ok ? 'tectonic is not installed — CVs cannot be compiled. Start JobHunt with Docker (docker compose up), which has it.' : '';
}

function go(target) {
  const F = state.F;
  F.max20 = false; F.hasPay = false;
  if (target === 'fresh') { F.since = '7d'; target = 'jobs/all'; }
  else if (target === 'alerts') target = 'jobs/alerts';
  const hash = '#/' + target;
  if (location.hash === hash) route(); else location.hash = hash;
  window.scrollTo(0, 0);
}

document.addEventListener('click', async e => {
  const t = e.target.closest('[data-save],[data-hide],[data-applied],[data-make-cv],[data-f],[data-go],#burger,#drawer-back');
  if (!t) {
    // a click on the empty part of a job card opens the job — not on its buttons and links, nor after selecting text
    const c = e.target.closest('.card[data-lead]');
    if (c && !e.target.closest('a,button,input,select,textarea,label') && !String(getSelection()).trim())
      location.hash = `#/lead/${c.dataset.lead}/posting`;
    return;
  }
  if (t.dataset.applied) {
    const r = await putApplication(t.dataset.applied, { status: 'applied' });
    if (!r) return;
    await refreshLead(Number(t.dataset.applied));
    await Promise.all([refreshMeta(), refreshApplications()]);
    toast(`Marked applied — follow up on ${r.application.follow_up_on}. Edit it under “✓ applied”.`);
    return rerender();
  }
  if (t.dataset.makeCv) {                                         // a CV run in the background; the job stays closed
    t.disabled = true;
    const bare = !state.leads.find(l => l.id === Number(t.dataset.makeCv))?.has_posting;
    const r = await act(api('POST', `/leads/${t.dataset.makeCv}/cv-runs`, {}));
    await refreshLead(Number(t.dataset.makeCv)).catch(() => null);
    if (r) toast(bare ? 'CV queued — no posting, so from the job title only. Paste the posting and make it again for a tailored CV.'
                      : 'CV queued — it shows on the row when it is ready');
    watchRuns();
    return rerender();
  }
  if (t.id === 'burger') return $('#side').classList.toggle('open');
  if (t.id === 'drawer-back') { location.hash = t.dataset.back || '#/home'; return; }
  if (t.dataset.go) { e.preventDefault(); return go(t.dataset.go); }
  if (t.dataset.f) {
    const F = state.F, k = t.dataset.f, v = t.dataset.val;
    if (k === 'hideDone') F.hideDone = !F.hideDone;
    else if (k === 'max20' || k === 'hasPay') F[k] = !F[k];
    else if (k === 'scope' && pageHash.startsWith('#/jobs')) { location.hash = '#/jobs/' + v; return; }
    else F[k] = v;
    return rerender();
  }
  const id = t.dataset.save || t.dataset.hide;
  const lead = state.leads.find(l => l.id === Number(id));
  if (!lead) return;
  if (t.dataset.hide) {                                           // Archive with a reason, or restore
    const changed = await toggleArchive(lead);
    if (changed) showArchiveState(changed);                       // In place — the card stays until the list is opened again
    return;
  }
  if (await act(patchLead(lead.id, { saved: !lead.saved }))) rerender();
});

document.addEventListener('submit', e => {
  if (e.target.id !== 'sf') return;
  e.preventDefault();
  state.F.q = $('#sq').value.trim();
  if (state.F.q) state.F.since = 'all';                   // a search looks at every date
  state.F.cat = $('#scat').value;
  if (['#/jobs', '#/saved', '#/progress', '#/archived'].some(p => pageHash.startsWith(p))) rerender();
  else location.hash = '#/jobs/all';
});

document.addEventListener('change', e => {
  if (e.target.id === 'plat') { state.F.plat = e.target.value; rerender(); }
  if (e.target.id === 'sort') { state.F[pageHash.startsWith('#/saved') ? 'savedSort' : 'sort'] = e.target.value; rerender(); }
});

document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && !$('#drawer').hidden) location.hash = pageHash;
});

window.addEventListener('hashchange', route);
document.addEventListener('jobhunt:meta', renderSidebar);
let aiTimer = null;
document.addEventListener('jobhunt:ai', () => {                    // shortly after: a run in the background has started by then
  clearTimeout(aiTimer);
  aiTimer = setTimeout(() => refreshMeta().catch(() => {}), 1500);
});
// A CV run of a row changed: only the lists are drawn again, keeping both scroll positions — never Settings, the
// Connect wizard or a page where something is being typed (it is drawn when the field is left).
const LISTS = new Set(['home', 'jobs', 'saved', 'progress', 'archived', 'pipeline']);
let runsLate = false;
function redrawForRuns() {
  renderSidebar();
  if (!LISTS.has(parse(pageHash).view)) return;
  if (document.activeElement?.matches('input,textarea,select,[contenteditable]')) { runsLate = true; return; }
  runsLate = false;
  const d = $('#drawer'), dy = d.scrollTop, y = window.scrollY;
  renderPage(pageHash);
  window.scrollTo(0, y);
  d.scrollTop = dy;
}
document.addEventListener('jobhunt:runs', redrawForRuns);
document.addEventListener('focusout', () => { if (runsLate) setTimeout(() => { if (runsLate) redrawForRuns(); }); });
document.addEventListener('jobhunt:leads', () => { const d = $('#drawer'), y = d.scrollTop; renderPage(pageHash); renderSidebar(); d.scrollTop = y; });

(async function start() {
  main.innerHTML = '<div class="empty">Loading…</div>';
  try {
    await loadAll();
  } catch (e) {
    main.innerHTML = '<div class="empty">Could not load your leads. Is JobHunt still running?</div>';
    return;
  }
  main.innerHTML = '';
  renderSidebar();
  // a new install: nothing set up yet — the first-run setup is the first page
  const setup = state.meta?.setup;
  if (setup?.needed && !setup.steps.some(s => s.done || s.skipped) && ['', '#/home'].includes(location.hash)) location.hash = '#/setup';
  route();
})();

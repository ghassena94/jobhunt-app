import { esc } from '../util.js';
import { card, progressCard } from '../card.js';
import { topBar } from './home.js';
import { ALL_REASONS } from '../archive.js';
import { SINCE, alertOnly, inWindow, groups, isApplied, state, targets } from '../state.js';

const score = j => j.fit_score ?? -1;

// `mode`: "jobs" — the working jobs inside the date window (All jobs / From alerts); "saved" — saved jobs, any date;
// "progress" — the jobs in progress (a CV or a letter, not applied to), the newest work first;
// "archived" — the archived jobs, by reason. `over`: filters that differ from the page's (a count for another link).
export function filtered(list, { mode = 'jobs', sort = state.F.sort, over = {} } = {}) {
  const F = { ...state.F, ...over }, q = F.q.toLowerCase();
  const r = list.filter(j =>
    (mode !== 'jobs' || F.scope === 'all' || alertOnly(j)) &&
    (F.cat === 'all' || j.category === F.cat) &&
    (mode !== 'jobs' || inWindow(j, F.since)) &&
    (F.remote === 'all' || j.remote === F.remote) &&
    (F.plat === 'all' || j.platforms.some(p => p.name === F.plat)) &&
    (!F.max20 || (j.posting_facts?.max_hours != null && j.posting_facts.max_hours <= 20)) &&
    (!F.hasPay || !!j.posting_facts?.pay) &&
    (mode === 'archived' ? j.hidden && (F.reason === 'all' || j.archive_reason === F.reason)
                         : !j.hidden && (mode === 'saved' || !F.hideDone || !isApplied(j))) &&
    (!q || `${j.title} ${j.company} ${j.label} ${j.location}`.toLowerCase().includes(q)));
  const newest = (a, b) => a.alert_age - b.alert_age || b.id - a.id;        // the newest Last alert first
  if (sort === 'score') r.sort((a, b) => score(b) - score(a) || newest(a, b));      // unscored jobs after, newest first
  if (sort === 'new') r.sort(newest);
  if (sort === 'co') r.sort((a, b) => a.company.localeCompare(b.company));
  if (sort === 'work') r.sort((a, b) => (b.last_work_at || '').localeCompare(a.last_work_at || '') || b.id - a.id);
  return r;
}

// How many jobs a link to All jobs / From alerts opens, with the filters it opens with.
export const countFor = over => filtered(state.leads, { over }).length;

// The Archived view's ways back at once: Undo of the last fetch's archiving, and the jobs of the retired lists.
function undoLines() {
  const last = state.meta?.last_fetch;
  const out = [];
  const still = last?.archive_batch ? state.leads.filter(j => j.hidden && j.archive_batch === last.archive_batch).length : 0;
  if (last?.archived && last.undone != null) out.push(`<p class="note">The last archiving (${last.archived} job${last.archived === 1 ? '' : 's'}, ${esc((last.at || '').slice(0, 10))}) was undone — ${last.undone} came back.</p>`);
  else if (still) out.push(`<button class="btn" data-undo-batch="${esc(last.archive_batch)}">↩ Undo last archive (${still} job${still === 1 ? '' : 's'}, ${esc((last.at || '').slice(0, 10))})</button>`);
  const retired = state.leads.filter(j => j.hidden && j.archive_batch === 'migration').length;
  if (retired) out.push(`<button class="btn" data-undo-batch="migration" title="Archived as stale when the old Berlin and Remote (DE) lists were retired">↩ Restore these ${retired} (old Berlin / Remote lists)</button>`);
  return out.length ? `<div class="acts" style="margin:6px 0">${out.join('')}</div>` : '';
}

function chipGroup(key, opts, accent) {
  const F = state.F;
  return `<div class="fgroup">${opts.map(([v, label]) =>
    `<button class="f ${accent ? 'acc' : ''} ${F[key] === v ? 'on' : ''}" data-f="${key}" data-val="${esc(v)}">${esc(label)}</button>`).join('')}</div>`;
}

const TITLES = { all: 'All jobs', alerts: '📬 From email alerts' };

export function renderJobs(main, { savedOnly = false, archivedOnly = false, progressOnly = false } = {}) {
  const F = state.F;
  const mode = archivedOnly ? 'archived' : savedOnly ? 'saved' : progressOnly ? 'progress' : 'jobs';
  const list = archivedOnly ? state.leads.filter(j => j.hidden) : savedOnly ? state.leads.filter(j => j.saved && !j.hidden)
    : progressOnly ? state.leads.filter(j => j.in_progress) : state.leads.filter(j => !j.hidden);
  const plats = [...new Set(state.leads.flatMap(j => j.platforms.map(p => p.name)))].sort();
  const sort = progressOnly ? 'work' : savedOnly ? F.savedSort : F.sort;     // Saved has its own order: the analysis score first; In progress: the newest work
  const r = filtered(list, { mode, sort });             // a saved job is always shown under Saved
  const head = archivedOnly ? '🗄 Archived jobs' : savedOnly ? '🔖 Saved jobs' : progressOnly ? '⏳ In progress' : TITLES[F.scope] || 'All jobs';
  main.innerHTML = topBar() + `<h2 style="margin-top:6px">${head}</h2>
  ${progressOnly ? '<p class="note">Jobs you made a CV or a cover letter for and have not applied to yet, the last worked on first. A job leaves this list when you mark it applied or archive it.</p>' : ''}
  ${archivedOnly ? '<p class="note">Out of every other list, never deleted. “Stale”: no alert for more than 60 days and never saved, given a CV, applied to or noted — a new alert brings it back. Restore brings any of them back.</p>' + undoLines() : ''}
  <div class="filters">
    ${archivedOnly ? chipGroup('reason', [['all', 'Any reason'], ...Object.entries(ALL_REASONS)], true)
      : chipGroup('scope', [['all', 'All'], ['alerts', '📬 Alerts']], true)}
    ${targets().length ? chipGroup('cat', [['all', 'All'], ...groups()]) : '<a class="btn small" href="#/setup/targets">Sort your jobs into targets →</a>'}
    ${mode === 'jobs' ? `<div class="fgroup" title="When an alert last announced the job">${SINCE.map(([v, label]) => `<button class="f ${F.since === v ? 'on' : ''}" data-f="since" data-val="${v}">${label}</button>`).join('')}</div>` : ''}
  </div>
  <div class="filters">
    ${chipGroup('remote', [['all', 'Any remote'], ['fully', '🏠 Fully'], ['remote-first', '🔀 Remote-first']])}
    <select class="sel" id="plat" aria-label="Platform"><option value="all">All platforms</option>${plats.map(p => `<option ${F.plat === p ? 'selected' : ''}>${esc(p)}</option>`).join('')}</select>
    ${progressOnly ? '' : `<select class="sel" id="sort" aria-label="Sort"><option value="new" ${sort === 'new' ? 'selected' : ''}>Newest first</option><option value="score" ${sort === 'score' ? 'selected' : ''}>Analysis score</option><option value="co" ${sort === 'co' ? 'selected' : ''}>Company A–Z</option></select>`}
    ${mode === 'jobs' ? `<div class="fgroup"><button class="f ${F.hideDone ? 'on' : ''}" data-f="hideDone" data-val="toggle" title="Hide jobs you already applied to (archived jobs are only under “Archived”)">Hide applied</button></div>` : ''}
    <div class="fgroup" title="From the stored posting of a job — jobs without a posting are not shown"><button class="f ${F.max20 ? 'on' : ''}" data-f="max20" data-val="toggle">⏱ ≤ 20 h</button><button class="f ${F.hasPay ? 'on' : ''}" data-f="hasPay" data-val="toggle">💶 has pay</button></div>
    <span class="count">${r.length} of ${list.length} jobs</span>
  </div>
  ${r.length ? `<div class="grid">${r.map(progressOnly ? progressCard : card).join('')}</div>` : `<div class="empty">${list.length ? (mode === 'jobs' && F.since !== 'all' ? 'No jobs match these filters — try a longer date window.' : 'No jobs match these filters.') : archivedOnly ? 'Nothing archived.' : progressOnly ? 'Nothing in progress — a job shows here once you make a CV or a cover letter for it.' : savedOnly ? 'Nothing saved yet — use the bookmark on a job card.' : 'No jobs yet — “Fetch new jobs” reads your alert e-mails.'}</div>`}`;
  document.getElementById('scat').value = F.cat;
}

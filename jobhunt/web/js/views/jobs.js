import { esc } from '../util.js';
import { card } from '../card.js';
import { topBar } from './home.js';
import { AGE, AGE_ICON, fitRank, isApplied, state } from '../state.js';
import { mountShortlist } from '../shortlist.js';

const dateNum = j => ((j.newest_posted || j.posted_date) ? Date.parse(j.newest_posted || j.posted_date) : 0);   // a repost sorts as new (T42)
const ageIdx = j => AGE.indexOf(j.freshness);

const score = j => j.fit_score ?? -1;

export function filtered(list, { showDone = false, sort = state.F.sort } = {}) {
  const F = state.F, q = F.q.toLowerCase();
  const r = list.filter(j =>
    (F.scope === 'all' || j.scopes.includes(F.scope)) &&
    (F.cat === 'all' || j.category === F.cat) &&
    (!F.age.size || F.age.has(j.freshness)) &&
    (F.fit === 'all' || (F.fit === 'high+' ? fitRank(j) <= 1 : j.fit === F.fit)) &&
    (F.status === 'all' || j.listing_status === F.status) &&
    (F.remote === 'all' || j.remote === F.remote) &&
    (F.plat === 'all' || j.platforms.some(p => p.name === F.plat)) &&
    (!F.max20 || (j.posting_facts?.max_hours != null && j.posting_facts.max_hours <= 20)) &&
    (!F.hasPay || !!j.posting_facts?.pay) &&
    (F.archived ? j.hidden : !j.hidden && (showDone || !F.hideDone || !isApplied(j))) &&
    (!q || `${j.title} ${j.company} ${j.label} ${j.location}`.toLowerCase().includes(q)));
  if (sort === 'score') r.sort((a, b) => score(b) - score(a) || fitRank(a) - fitRank(b) || ageIdx(a) - ageIdx(b));
  if (sort === 'new') r.sort((a, b) => ageIdx(a) - ageIdx(b) || dateNum(b) - dateNum(a) || fitRank(a) - fitRank(b));
  if (sort === 'fit') r.sort((a, b) => fitRank(a) - fitRank(b) || ageIdx(a) - ageIdx(b));
  if (sort === 'co') r.sort((a, b) => a.company.localeCompare(b.company));
  return r;
}

function chipGroup(key, opts, accent) {
  const F = state.F;
  return `<div class="fgroup">${opts.map(([v, label]) =>
    `<button class="f ${accent ? 'acc' : ''} ${(key === 'age' ? F.age.has(v) : F[key] === v) ? 'on' : ''}" data-f="${key}" data-val="${esc(v)}">${label}</button>`).join('')}</div>`;
}

const TITLES = { all: 'All jobs', berlin: '📍 Berlin jobs', remote: '🏠 Remote jobs across Germany',
                 alerts: '📬 From email alerts (fit is keyword-based unless the job is also in a list)' };

export function renderJobs(main, { savedOnly = false } = {}) {
  const F = state.F;
  const list = savedOnly ? state.leads.filter(j => j.saved) : state.leads;
  const plats = [...new Set(state.leads.flatMap(j => j.platforms.map(p => p.name)))].sort();
  const sort = savedOnly ? F.savedSort : F.sort;       // Saved has its own order: best analysed fit first
  const r = filtered(list, { showDone: savedOnly, sort });   // a saved job is always shown under Saved
  main.innerHTML = topBar() + `<h2 style="margin-top:6px">${savedOnly ? '🔖 Saved jobs' : TITLES[F.scope] || 'All jobs'}</h2>
  ${savedOnly ? '<div id="shortlist"></div>' : ''}
  <div class="filters">
    ${chipGroup('scope', [['all', 'All'], ['berlin', '📍 Berlin'], ['remote', '🏠 Remote'], ['alerts', '📬 Alerts']], true)}
    ${chipGroup('cat', [['all', 'All'], ['technical', 'Technical'], ['hybrid', 'Hybrid'], ['business', 'Business / IS']])}
    ${chipGroup('age', AGE.map(a => [a, AGE_ICON[a] + ' ' + a]))}
  </div>
  <div class="filters">
    ${chipGroup('fit', [['all', 'Any fit'], ['high', 'High'], ['high+', 'High + med-high']])}
    ${chipGroup('status', [['all', 'Any status'], ['open', 'Open'], ['listed', 'Listed']])}
    ${F.scope !== 'berlin' ? chipGroup('remote', [['all', 'Any remote'], ['fully', '🏠 Fully'], ['remote-first', '🔀 Remote-first']]) : ''}
    <select class="sel" id="plat" aria-label="Platform"><option value="all">All platforms</option>${plats.map(p => `<option ${F.plat === p ? 'selected' : ''}>${esc(p)}</option>`).join('')}</select>
    <select class="sel" id="sort" aria-label="Sort"><option value="new" ${sort === 'new' ? 'selected' : ''}>Newest first</option><option value="fit" ${sort === 'fit' ? 'selected' : ''}>Best fit first</option><option value="score" ${sort === 'score' ? 'selected' : ''}>Best fit score (analysis)</option><option value="co" ${sort === 'co' ? 'selected' : ''}>Company A–Z</option></select>
    <div class="fgroup"><button class="f ${F.hideDone ? 'on' : ''}" data-f="hideDone" data-val="toggle" title="Hide jobs you already applied to (archived jobs are only under “Archived”)">Hide applied</button><button class="f ${F.archived ? 'on' : ''}" data-f="archived" data-val="toggle" title="Only the jobs you archived — Restore brings one back">🗄 Archived (${list.filter(x => x.hidden).length})</button></div>
    <div class="fgroup" title="From the stored posting of a job — jobs without a posting are not shown"><button class="f ${F.max20 ? 'on' : ''}" data-f="max20" data-val="toggle">⏱ ≤ 20 h</button><button class="f ${F.hasPay ? 'on' : ''}" data-f="hasPay" data-val="toggle">💶 has pay</button></div>
    <span class="count">${r.length} of ${list.length} jobs</span>
  </div>
  ${r.length ? `<div class="grid">${r.map(card).join('')}</div>` : `<div class="empty">${list.length ? 'No jobs match these filters.' : savedOnly ? 'Nothing saved yet — use the bookmark on a job card.' : 'No leads imported yet.'}</div>`}`;
  document.getElementById('scat').value = F.cat;
  if (savedOnly) mountShortlist();
}

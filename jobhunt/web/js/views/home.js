import { esc, toast } from '../util.js';
import { fetchJobsButton } from '../alerts.js';
import { act, api } from '../api.js';
import { card } from '../card.js';
import { confirmDialog, dialog } from '../dialog.js';
import { candidateRows, chooseCompanyPosting } from './companyposting.js';
import { AGE, CATEGORY, alertOnly, fitRank, isApplied, loadAll, refreshToday, setToday, state } from '../state.js';

export const searchBar = big => `<form class="search" id="sf">
  <select id="scat" aria-label="Category"><option value="all">All categories</option><option value="technical">Technical</option><option value="hybrid">Hybrid</option><option value="business">Business / IS</option></select>
  <input id="sq" placeholder="${big ? 'Search role, company, skill… e.g. agent, SAP, data quality' : 'Search jobs'}" value="${esc(state.F.q)}">
  <button class="go" aria-label="Search"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg></button></form>`;

export const addJobButton = '<button class="btn add" data-add-job title="Add a job you found yourself" aria-label="Add job">＋<span> Add job</span></button>';
export const topBar = () => `<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button>${searchBar(false)}${fetchJobsButton}${addJobButton}</div>`;

const row = list => `<div class="row">${list.map(card).join('') || '<p class="note">Nothing yet.</p>'}</div>`;

// ---- First run (T49): connect an AI → check the CV repo → make your first CV ---------------------------
function setupHtml() {
  const S = state.meta?.setup;
  if (!S || !S.needed) return '';
  const next = S.steps.findIndex(s => !s.done);
  return `<section class="setup" id="setup"><div class="today-head"><h2>Set up JobHunt <span class="count">${S.done} of ${S.steps.length} done</span></h2></div>
    <ol class="setup-steps">${S.steps.map((s, i) => `<li class="${s.done ? 'done' : i === next ? 'next' : 'todo'}" data-step="${esc(s.key)}">
      <span class="num">${s.done ? '✓' : i + 1}</span>
      <span class="what"><b>${esc(s.title)}</b><span>${esc(s.detail)}</span></span>
      ${s.action ? `<a class="btn ${i === next ? 'pri' : ''}" href="${esc(s.action.href)}">${esc(s.action.label)}</a>` : '<span></span>'}</li>`).join('')}</ol>
    <p class="note">Without an AI the app still shows your leads, the pipeline and your CVs. This card disappears after your first CV.</p>
    <p class="note">What the app does by itself: it reads your CV repo, and when it starts it pulls the repo from ${state.meta?.workspace?.kind === 'overleaf' ? 'Overleaf' : 'GitHub'} (fast-forward only — off in <a href="#/settings">Settings → Sync</a>). It talks to the AI only when you press a button${state.meta?.ai_budget?.limit ? `, at most ${esc(state.meta.ai_budget.limit)} requests a day (Settings → AI budget)` : ''}, and never commits or pushes without a click.</p></section>`;
}

// ---- Today (T36): what to do today, each line with its one next action -----------------------------
const TODAY_ICON = { interviews: '🎤', next5: '➕', follow_ups: '⏰', deadlines: '⏳', ready: '📨', builds: '🛠', new: '🆕', start: '👋', best5: '⭐', closed: '🚪' };
const longDate = iso => new Date(iso + 'T12:00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });

// A line has one next action (the row is its link). Two kinds of line have a click that acts at once (T130, T132,
// T133): `second` — "Done · +7" after a follow-up, "Not yet · +7" for a planned project; `start` — "Make CV" of
// this week's best five, which sends the one AI request and then opens the CV.
function todayRow(i, key) {
  const who = `<span class="tdot ${esc(i.category)}"></span>
    <span class="twho"><b>${esc(i.company)}</b><span>${esc(i.title)}</span></span>
    <span class="tdetail">${esc(i.detail)}</span>`;
  // T164: one of the week's five that is ready to send, or sent — it keeps its place and says so
  const state = i.state === 'ready' ? '<span class="chip fit-high tstate">ready</span>' : i.state === 'sent' ? '<span class="chip tstate">sent ✓</span>' : '';
  const quiet = key === 'closed' || key === 'next5' || i.state === 'sent';
  if (!i.second && !i.start) return `<a class="trow ${quiet ? 'quiet' : ''}" data-state="${esc(i.state || '')}" href="${esc(i.action.href)}">${who}${state}<span class="btn ${quiet ? '' : 'pri'}">${esc(i.action.label)}</span></a>`;
  const main = i.start
    ? `<button class="btn pri" data-today-start data-path="${esc(i.start.path)}" data-href="${esc(i.action.href)}" title="Sends one request to the AI now and opens the CV. Nothing was sent for this list.">${esc(i.action.label)}</button>`
    : `<a class="btn pri" href="${esc(i.action.href)}">${esc(i.action.label)}</a>`;
  return `<div class="trow two"><a class="tlink" href="${esc(i.action.href)}">${who}</a>
    <span class="tacts">${main}${i.second ? `<button class="btn" data-today-second data-path="${esc(i.second.path)}" title="${key === 'builds' ? 'Not built yet: ask again in a week' : i.second.label === 'Sent' ? 'You sent the thank-you: this line is done' : 'You sent the follow-up: remind again in a week'}">${esc(i.second.label)}</button>` : ''}</span></div>`;
}

// T141: the applications sent this week beside the goal of Settings — a count, nothing else.
function weekChip(week) {
  if (!week || (!week.goal && !week.sent)) return '';
  const reached = week.goal && week.sent >= week.goal;
  return `<a class="chip week ${reached ? 'fit-high' : ''}" id="today-week" href="#/settings" title="Applications you marked as sent from ${esc(week.from)} to ${esc(week.to)}. The goal is yours — change it in Settings.">${esc(week.sent)} sent this week${week.goal ? ` / goal ${esc(week.goal)}${reached ? ' ✓' : ''}` : ''}</a>`;
}

// T140: "Prepare all five" — said before the click: how many jobs, about how many AI requests, how many are left today.
// T152: and how many of them have no posting — those are read from the job page first and never prepared from the
// title alone unless the user says so.
const leftToday = left => (left === null || left === undefined ? 'no daily limit' : `${left} left today`);
function prepareButton(p) {
  if (!p) return '';
  const left = leftToday(p.left), none = p.no_posting || 0;
  const cost = none ? `${none} of ${p.jobs} ${none === 1 ? 'has' : 'have'} no posting · ${p.requests ? `about ${p.requests}–${p.requests_max}` : `up to ${p.requests_max}`} AI requests`
    : `about ${p.requests} AI requests`;
  return `<button class="btn" id="today-best-prepare" data-today-prepare data-path="${esc(p.path)}" data-jobs="${esc(p.jobs)}" data-requests="${esc(p.requests)}" data-max="${esc(p.requests_max)}" data-none="${esc(none)}" data-left="${esc(left)}" data-same="${esc((p.same_company || []).map(c => `${c.jobs} of them are at ${c.company}`).join('; '))}"
    title="Saves these jobs and makes for each the CV, the cover letter and the form answers, one after another in the background. A job without a posting is read from its page first; if that fails you are asked. Nothing is sent to the AI before you confirm.">${esc(p.label)} — ${esc(cost)} (${esc(left)})</button>`;
}

// T152: some of the five have no posting and it could not be read. The user chooses: only the ones with a posting
// (the others are named, each with a link to paste its posting), or — explicitly — all, the rest from the title only.
// Resolves with 'skip', 'title_only' or null (nothing is prepared).
async function askAboutPostings(ask) {
  const n = ask.missing.length, k = ask.with_posting;
  const list = ask.missing.map(m => `<li><b>${esc(m.company)}</b> — ${esc(m.title)}<br><span class="note">${esc(m.why)}</span>
      <a class="btn sm" data-m="cancel" href="${esc(m.href)}">Paste its posting →</a></li>`).join('');
  const body = `<p>${k ? `${k} of ${ask.jobs} ${k === 1 ? 'has its' : 'have their'} posting.` : `None of the ${ask.jobs} has a posting.`}
      For ${n === 1 ? 'this one' : `these ${n}`} the app found none and could not read it from the job page (LinkedIn is never read):</p>
    <ul class="pmissing">${list}</ul>
    ${ask.ruled_out?.length ? `<p class="note amber">Left out: ${ask.ruled_out.map(r => `<b>${esc(r.company)}</b>`).join(', ')} — the posting the app read just now says ${ask.ruled_out.length === 1 ? 'it is' : 'they are'} no job for a working student (full-time, an internship or more than 20 h a week).</p>` : ''}
    <p class="note">Without the posting, the CV, the letter and the answers would be tailored to the job title alone — ${ask.requests_title_only} AI requests for little.
      Nothing was sent to the AI so far (${esc(leftToday(ask.left))}).</p>`;
  const title = `${n} of ${ask.jobs} ${n === 1 ? 'has' : 'have'} no posting`;
  if (!k) {
    // the green button is the one that spends nothing
    const all = await dialog({ title, body, ok: 'I paste the postings first', cancel: '', extra: `Prepare from the title only — about ${ask.requests_title_only} AI requests` });
    return all === 'extra' ? 'title_only' : null;
  }
  const choice = await dialog({ title, body, ok: `Prepare the ${k} with a posting — about ${ask.requests} AI requests`, cancel: 'Cancel',
                                extra: `Prepare all ${ask.jobs} — ${n} from the title only (+${ask.requests_title_only} requests)` });
  return choice === true ? 'skip' : choice === 'extra' ? 'title_only' : null;
}

// T159: the application facts every form asks for — until start, hours and remote are set, the first thing Today says.
function factsCard(f) {
  if (!f) return '';
  return `<a class="tfacts" id="today-facts" href="${esc(f.href)}"><span class="twho"><b>✍️ ${esc(f.text)}</b><span>${esc(f.detail)}</span></span>
    <span class="btn pri">Set them in Settings →</span></a>`;
}

// T169: Friday's review — the week in one card: sent beside the goal, answers, what is open, next week's five.
function reviewCard(r) {
  if (!r) return '';
  const cat = r.by_category.filter(c => c.sent && c.category !== 'all').map(c => `<span class="chip ${esc(c.category)}">${esc(c.category === 'no_cv' ? 'no CV from the app' : CATEGORY[c.category] || c.category)} ${c.replied}/${c.sent}${c.interviews ? ` · ${c.interviews} interview${c.interviews === 1 ? '' : 's'}` : ''}</span>`).join(' ');
  return `<div class="tsec treview" id="today-review"><h3>🗓 ${esc(r.title)} <span>${esc(r.text)}</span></h3>
    <div class="rgrid">
      <div><b>${r.sent}${r.goal ? ` / ${r.goal}` : ''}</b><span>sent this week</span></div>
      <div><b>${r.replies.replied}</b><span>answer${r.replies.replied === 1 ? '' : 's'} this week · ${r.replies.interviews} interview${r.replies.interviews === 1 ? '' : 's'} · ${r.replies.rejections} rejection${r.replies.rejections === 1 ? '' : 's'}</span></div>
      <div><b>${r.open_follow_ups}</b><span>follow-up${r.open_follow_ups === 1 ? '' : 's'} open</span></div>
      <div><b>${r.interviews_ahead}</b><span>interview${r.interviews_ahead === 1 ? '' : 's'} ahead</span></div>
    </div>
    ${r.applications.length ? `<p class="note">Sent: ${r.applications.map(a => `<a href="#/lead/${a.lead_id}/activity">${esc(a.company)}</a> (${esc(a.status)})`).join(' · ')}</p>` : '<p class="note">Nothing was marked as sent this week.</p>'}
    ${cat ? `<p class="note">Answers by CV category, all time: ${cat}</p>` : ''}
    ${r.next_five.length ? `<p class="note">Next week's five, as it looks today: ${r.next_five.map(n => `<a href="#/lead/${n.lead_id}/posting">${esc(n.company)}</a>`).join(' · ')}</p>` : ''}
  </div>`;
}

function todayHtml() {
  const T = state.today;
  if (!T) return '';
  const sections = T.sections.filter(s => s.items.length);
  const head = `<div class="today-head"><h2>Today <span class="count">${esc(longDate(T.date))} · ${T.count ? `${T.count} thing${T.count === 1 ? '' : 's'} to do` : sections.some(s => s.key === 'start') ? 'your first day — start with these' : 'nothing waiting'}</span></h2>
    ${weekChip(T.week)}
    <a class="btn" href="/api/calendar.ics" download="jobhunt.ics" title="Deadlines and follow-up dates for your calendar app">📅 Calendar file</a></div>`;
  // A note with actions is a question (T51: a shortlist found unfinished at start) — nothing happens without a click.
  const notes = (T.notes || []).map(n => (n.actions?.length
    ? `<div class="tnote ask" data-note="${esc(n.key)}"><span class="twho"><b>⚡ ${esc(n.text)}</b><span>${esc(n.detail || '')}</span></span>
        <span class="tacts">${n.actions.map((a, i) => `<button class="btn ${i ? '' : 'pri'}" data-note-act data-method="${esc(a.method)}" data-path="${esc(a.path)}">${esc(a.label)}</button>`).join('')}
        <a class="btn" href="${esc(n.href)}">Show</a></span></div>`
    : `<a class="tnote" href="${esc(n.href)}">⚡ ${esc(n.text)} <span>Open →</span></a>`)).join('');
  if (!sections.length) {
    return `<section class="today">${head}${factsCard(T.setup_facts)}${notes}${reviewCard(T.review)}<p class="note">No follow-up is due, no saved job closes this week, no application is waiting to be sent and no lead is new since ${T.since ? esc(longDate(T.since.slice(0, 10))) : 'the first import'}. Pick a job below, or save a few and press “Prepare my top 5” under <a href="#/saved">Saved</a>.</p></section>`;
  }
  return `<section class="today">${head}${factsCard(T.setup_facts)}${notes}${reviewCard(T.review)}${sections.map(s => `<div class="tsec" data-today="${esc(s.key)}">
      <h3>${TODAY_ICON[s.key] || ''} ${esc(s.title)} <span>${s.total}</span>
        ${s.key === 'new' || s.key === 'start' ? `<button class="btn" id="today-seen" title="${s.key === 'start' ? 'You have looked at these: from now on this place lists the leads that arrive' : 'You have looked at these: only leads that arrive later are new'}">Seen — clear the list</button>` : ''}
        ${s.key === 'best5' ? prepareButton(s.prepare) : ''}
        ${s.key === 'best5' && s.company_postings ? `<button class="btn" id="today-best-company" data-today-company data-path="${esc(s.company_postings.path)}" data-jobs="${esc(s.company_postings.jobs)}" title="LinkedIn is never read. This looks for each of these jobs on the company's own job board — a few requests to public pages, no AI request. Nothing is stored until you say which job it is.">🔎 ${esc(s.company_postings.label)}</button>` : ''}
        ${s.bulk ? `<button class="btn" id="${s.key === 'best5' ? 'today-best-seen' : 'today-bulk'}" data-today-bulk data-path="${esc(s.bulk.path)}" title="${s.key === 'best5' ? 'Puts this list away until next Monday. Nothing else changes.' : 'These jobs can no longer be applied to. Nothing is deleted: postings, CVs and applications stay.'}">${esc(s.bulk.label)}</button>` : ''}</h3>
      ${s.key === 'best5' ? '<p class="note tstart">Picked by the app from the leads you have not applied to: fit, how fresh the posting is, where the job is (Berlin, remote), what it is about (AI / ML, data, business / product engineering) and the skills of your bullet bank it names, in German or English — no internships, no full-time jobs, nothing above 20 h a week; one job per company (none where you already have a pack or an application), a second only when it is clearly ahead; a posting whose start date has passed comes last and says so. The five stay the same all week: one you prepared shows as “ready”, one you sent as “sent”. Nothing was sent to the AI; “Make CV” — or “Prepare” — is the first request. A new pick every Monday.</p>' : ''}
      ${s.key === 'next5' ? '<p class="note tstart">What ranks next, by the same rules — for when the five are done, or one of them is not for you. Nothing was sent to the AI.</p>' : ''}
      ${s.key === 'interviews' ? '<p class="note tstart">The date is on the job’s Activity tab; the calendar file has it too. After the interview Today asks for the thank-you.</p>' : ''}
      ${s.key === 'builds' ? '<p class="note tstart">Projects you said you would build. A plan is not on your CV and not in your bullet bank — only what you then write that you built is.</p>' : ''}
      ${s.key === 'start' ? '<p class="note tstart">All your leads were imported at once, so none of them counts as new. These are the best to begin with — jobs a working student can take (no internship, no full-time job, nothing above 20 h), in Berlin or remote; a job that is in two of your lists is shown once. Open one, read its posting, then save it (the bookmark on its card) or hide it. “Seen” ends this list — from then on new leads appear here.</p>' : ''}
      ${s.items.map(i => todayRow(i, s.key)).join('')}
      ${s.short ? `<p class="note tshort" id="today-best-short">ℹ️ ${esc(s.short)}</p>` : ''}
      ${s.total > s.items.length ? `<a class="note tmore" href="#/jobs/all">+ ${s.total - s.items.length} more — all jobs, newest first →</a>` : ''}
    </div>`).join('')}</section>`;
}

function paintToday() {
  const el = document.getElementById('today');
  if (el) el.innerHTML = todayHtml();
}

document.addEventListener('click', async e => {
  if (e.target.matches?.('[data-note-act]')) {     // T51: Resume / Don't for a paused shortlist
    const { method, path } = e.target.dataset;
    const r = await act(api(method, path, method === 'POST' ? {} : undefined));
    if (!r) return;
    toast(r.queue?.status === 'running' ? 'Going on — the packs are made in the background' : 'Dropped — nothing was sent to the AI');
    await refreshToday();
    paintToday();
    document.dispatchEvent(new Event('jobhunt:queue'));
    return;
  }
  if (e.target.matches?.('[data-today-second]')) {  // T130 / T132: "Done · +7", "Not yet · +7" — a date moves, nothing else
    e.target.disabled = true;
    const r = await act(api('POST', e.target.dataset.path, {}));
    if (!r) { e.target.disabled = false; return; }
    toast(r.idea ? `Planned for ${r.idea.todo.build_by} now` : e.target.dataset.path.endsWith('/thanked') ? 'Noted — the thank-you is sent'
      : r.application.status === 'interview' ? 'Noted — Today asks again in a week' : `Next follow-up on ${r.application.follow_up_on}`);
    await refreshToday();
    paintToday();
    return;
  }
  if (e.target.matches?.('[data-today-start]')) {   // T133: the click that makes the CV — the one AI request of this list
    e.target.disabled = true;
    const r = await act(api('POST', e.target.dataset.path, {}));
    if (!r) { e.target.disabled = false; return; }
    location.hash = e.target.dataset.href;
    return;
  }
  if (e.target.matches?.('[data-today-prepare]')) {   // T140: the five into the pack queue — the click that spends the requests
    const d = e.target.dataset, none = Number(d.none) || 0;
    const posting = none ? `\n\n${none} of ${d.jobs} ${none === 1 ? 'has' : 'have'} no posting yet. The app first tries to read ${none === 1 ? 'it' : 'them'} from the job page (LinkedIn is never read). A job whose posting cannot be read is NOT prepared from its title alone — you are asked first.` : '';
    const cost = none ? `at most ${d.max}` : `about ${d.requests}`;
    if (!(await confirmDialog({ title: `Prepare ${d.jobs === '1' ? 'this job' : `these ${d.jobs} jobs`}?`, ok: `Prepare — ${cost} AI requests`, cancel: 'Not now',
                                text: `The jobs are saved, and for each the app makes the CV, the cover letter and the form answers — ${cost} AI requests (${d.left}), one job after another in the background. If today's budget runs out, the queue pauses and asks.${d.same ? `\n\n${d.same} — each gets its own CV, letter and answers. Prepare one from its own page instead if you only want one.` : ''}${posting}` }))) return;
    e.target.disabled = true;
    if (none) toast('Reading the missing postings from the job pages…');
    let r = await act(api('POST', d.path, {}));
    if (r?.ask) {                                    // nothing was saved, queued or sent: the user decides about the rest
      setToday(r);
      paintToday();
      const without_posting = await askAboutPostings(r.ask);
      if (!without_posting) { toast('Nothing was prepared — no AI request was sent'); return; }
      r = await act(api('POST', d.path, { without_posting }));
    }
    if (!r) { const b = document.getElementById('today-best-prepare'); if (b) b.disabled = false; return; }
    setToday(r);
    paintToday();
    await loadAll();
    document.dispatchEvent(new Event('jobhunt:leads'));
    document.dispatchEvent(new Event('jobhunt:queue'));
    const made = r.queue?.items?.length ?? d.jobs, skipped = r.skipped?.length || 0;
    toast(`Preparing ${made} job${made === 1 ? '' : 's'} in the background — see Saved${skipped ? ` · ${skipped} without a posting left out` : ''}`);
    return;
  }
  if (e.target.matches?.('[data-today-company]')) {   // T183: the LinkedIn-only jobs of the five — look at the companies' own boards
    const n = Number(e.target.dataset.jobs) || 0;
    if (!(await confirmDialog({ title: `Look for ${n === 1 ? 'this job' : `these ${n} jobs`} at the compan${n === 1 ? 'y' : 'ies'}?`, ok: 'Search — no AI request', cancel: 'Not now',
                                text: `LinkedIn is never read, so ${n === 1 ? 'this job has' : 'these jobs have'} no posting yet. The app asks the public job boards (Personio, join.com, Ashby, Greenhouse, SmartRecruiters, Lever, Recruitee) for each company by its name: at most one request per site and company (plus its robots.txt), up to about 20 for a company nobody knows, remembered for a day.\n\nNo AI request is sent and nothing is stored about a job until you press “This is the job”.` }))) return;
    e.target.disabled = true;
    toast('Asking the companies’ job boards…');
    const r = await act(api('POST', e.target.dataset.path, {}));
    e.target.disabled = false;
    if (!r) return;
    const found = r.results.filter(x => x.candidates.length).length;
    const body = `<p class="note">${found} of ${r.results.length} found · ${r.requests} request${r.requests === 1 ? '' : 's'} to public job boards · no AI request. Nothing is stored until you press “This is the job”.</p>
      ${r.results.map(x => `<div class="cp-lead" data-cp-lead="${esc(x.lead_id)}"><b>${esc(x.company)}</b> — ${esc(x.title)}
        ${x.candidates.length ? `<ul class="cp-list">${candidateRows(x, x.lead_id)}</ul>` : `<p class="note amber">${esc(x.message)} <a data-m="cancel" href="#/lead/${esc(x.lead_id)}/posting">Open the job →</a></p>`}</div>`).join('')}`;
    await dialog({ title: 'The companies’ own postings', body, ok: 'Done', cancel: '' });
    await refreshToday();
    paintToday();
    return;
  }
  if (e.target.matches?.('[data-cp-choose]') && e.target.closest('.modal')) {   // "This is the job" inside that dialog
    e.target.disabled = true;
    const r = await chooseCompanyPosting(e.target.dataset.lead, e.target.dataset.url);
    if (!r) { e.target.disabled = false; return; }
    const row = e.target.closest('.cp-lead');
    if (row) row.innerHTML = `<b>${esc(r.lead.company)}</b> — ${esc(r.lead.title)} <span class="cp-done">${r.posting ? `✓ posting stored (${r.posting.text.length} characters)` : '· link stored — paste the posting on its page'}</span>`;
    return;
  }
  if (e.target.matches?.('[data-today-bulk]')) {    // T45: saved jobs that have closed or left the lists; T133: this week's five
    const view = await act(api('POST', e.target.dataset.path, {}));
    if (!view) return;
    setToday(view);
    if (view.removed === undefined) { paintToday(); toast('Put away — a new pick comes on Monday'); return; }
    await loadAll();
    document.dispatchEvent(new Event('jobhunt:leads'));
    toast(`${view.removed} job${view.removed === 1 ? '' : 's'} removed from Saved — nothing was deleted`);
    return;
  }
  if (e.target.id !== 'today-seen') return;
  const view = await act(api('POST', '/today/seen', {}));
  if (!view) return;
  setToday(view);
  paintToday();
  toast('Cleared — leads that arrive from now on are new');
});

export function renderHome(main) {
  const jobs = state.leads.filter(j => !j.hidden);
  const ageIdx = j => AGE.indexOf(j.freshness);
  const open = jobs.filter(j => !isApplied(j));
  const fresh = open.filter(j => !alertOnly(j) && j.freshness === 'this week' && fitRank(j) <= 1)
    .sort((a, b) => fitRank(a) - fitRank(b));
  const alerts = open.filter(j => alertOnly(j) && j.fit === 'high').sort((a, b) => ageIdx(a) - ageIdx(b));
  const remote = open.filter(j => j.scopes.includes('remote') && j.listing_status === 'open' && fitRank(j) <= 1)
    .sort((a, b) => ageIdx(a) - ageIdx(b));
  const n = f => jobs.filter(f).length;
  main.innerHTML = `<div class="top" style="padding-bottom:0"><button class="burger" id="burger" aria-label="Menu">☰</button><span style="flex:1"></span>${fetchJobsButton}${addJobButton}</div>
  <section class="hero"><h1>Find the <em>right</em> working-student role</h1>
  <p>${jobs.length} leads · Berlin &amp; remote across Germany · max 20 h/week</p>${searchBar(true)}</section>
  ${setupHtml()}
  <div id="today">${todayHtml()}</div>
  <div class="stats">
    <div class="stat" data-go="berlin"><b>${n(j => j.scopes.includes('berlin'))}</b><span>Berlin jobs</span></div>
    <div class="stat" data-go="remote"><b>${n(j => j.scopes.includes('remote'))}</b><span>Remote jobs (DE)</span></div>
    <div class="stat" data-go="fresh"><b>${n(j => j.freshness === 'this week')}</b><span>🟢 Posted this week</span></div>
    <div class="stat" data-go="high"><b>${n(j => j.fit === 'high')}</b><span>High fit</span></div>
    <div class="stat" data-go="saved"><b>${state.leads.filter(j => j.saved).length}</b><span>Saved</span></div>
    <div class="stat" data-go="pipeline"><b>${state.leads.filter(isApplied).length}</b><span>Applied</span></div>
  </div>
  <h2>🟢 Fresh this week · strong fit <a class="more" href="#/jobs/all" data-go="fresh">See all →</a></h2>
  ${row(fresh.slice(0, 14))}
  ${alerts.length ? `<h2>📬 New from your alerts <a class="more" href="#/jobs/alerts">See all →</a></h2>${row(alerts.slice(0, 14))}` : ''}
  <h2>🏠 Remote picks · confirmed open <a class="more" href="#/jobs/remote">See all →</a></h2>
  ${row(remote.slice(0, 14))}`;
  document.getElementById('scat').value = state.F.cat;
  refreshToday().then(paintToday);        // the list is the server's: re-read it whenever Home is shown
}

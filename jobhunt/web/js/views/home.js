import { esc, toast } from '../util.js';
import { fetchJobsButton } from '../alerts.js';
import { act, api } from '../api.js';
import { card } from '../card.js';
import { countFor } from './jobs.js';
import { alertOnly, isApplied, loadAll, refreshApplications, refreshLead, refreshMeta, refreshToday, setToday, state, targets, tone, groups } from '../state.js';

export const searchBar = big => `<form class="search" id="sf">
  <select id="scat" aria-label="Target" ${targets().length ? '' : 'hidden'}><option value="all">All targets</option>${groups().map(([k, name]) => `<option value="${esc(k)}">${esc(name)}</option>`).join('')}</select>
  <input id="sq" placeholder="${big ? 'Search role, company, skill… e.g. agent, SAP, data quality' : 'Search jobs'}" value="${esc(state.F.q)}">
  <button class="go" aria-label="Search"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg></button></form>`;

export const addJobButton = '<button class="btn add" data-add-job title="Add a job you found yourself" aria-label="Add job">＋<span> Add job</span></button>';
export const topBar = () => `<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button>${searchBar(false)}${fetchJobsButton}${addJobButton}</div>`;

const row = list => `<div class="row">${list.map(card).join('') || '<p class="note">Nothing yet.</p>'}</div>`;

// ---- First run: upload your CV → your profile → connect an AI → job alerts → fetch new jobs -------------
function setupHtml() {
  const S = state.meta?.setup;
  if (!S || !S.needed) return '';
  const next = S.steps.findIndex(s => !s.done && !s.skipped);
  return `<section class="setup" id="setup"><div class="today-head"><h2>Set up JobHunt <span class="count">${S.done} of ${S.steps.length} done</span></h2>
    <a class="btn" href="#/setup">Open the setup</a></div>
    <ol class="setup-steps">${S.steps.map((s, i) => `<li class="${s.done ? 'done' : i === next ? 'next' : 'todo'}" data-step="${esc(s.key)}">
      <span class="num">${s.done ? '✓' : i + 1}</span>
      <span class="what"><b>${esc(s.title)}</b><span>${s.skipped ? 'Skipped for now.' : esc(s.detail)}</span></span>
      ${s.action && !s.skipped ? `<a class="btn ${i === next ? 'pri' : ''}" href="${esc(s.action.href)}">${esc(s.action.label)}</a>` : '<span></span>'}</li>`).join('')}</ol>
    <p class="note">Every step can be skipped and done later (Settings → Setup steps). This card disappears when every step is done or skipped.</p>
    <p class="note">What the app does by itself: it reads your CV from its <code>data/</code> folder. It talks to the AI only when you press a button${state.meta?.ai_budget?.limit ? `, at most ${esc(state.meta.ai_budget.limit)} requests a day (Settings → AI budget)` : ''}, and writes into your CV only when you import it or click “Add to bank”.</p></section>`;
}

// ---- Today: what to do today, each line with its one next action -----------------------------
const TODAY_ICON = { interviews: '🎤', follow_ups: '⏰', ghosted: '👻', deadlines: '⏳', ready: '📨', builds: '🛠', new: '🆕', start: '👋', closed: '🚪' };
const longDate = iso => new Date(iso + 'T' + '12:00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });

// A line has one next action (the row is its link). One kind of line has a second click that acts at once:
// `second` — "Done · +7" after a follow-up, "Not yet · +7" for a planned project. A "Probably ghosted" line acts with
// both: its action has a `path` too (Confirm ghosted), the second is Dismiss.
function todayRow(i, key) {
  const who = `<span class="tdot ${tone(i.category)}"></span>
    <span class="twho"><b>${esc(i.company)}</b><span>${esc(i.title)}</span></span>
    <span class="tdetail">${esc(i.detail)}</span>`;
  const quiet = key === 'closed';
  if (!i.second) return `<a class="trow ${quiet ? 'quiet' : ''}" href="${esc(i.action.href)}">${who}<span class="btn ${quiet ? '' : 'pri'}">${esc(i.action.label)}</span></a>`;
  const first = i.action.path ? `<button class="btn pri" data-today-second data-path="${esc(i.action.path)}" title="No reply: set the status to ghosted">${esc(i.action.label)}</button>`
    : `<a class="btn pri" href="${esc(i.action.href)}">${esc(i.action.label)}</a>`;
  const why = key === 'builds' ? 'Not built yet: ask again in a week' : key === 'ghosted' ? 'Still waiting: keep it as applied and do not suggest ghosted again'
    : i.second.label === 'Sent' ? 'You sent the thank-you: this line is done' : 'You sent the follow-up: remind again in a week';
  return `<div class="trow two"><a class="tlink" href="${esc(i.action.href)}">${who}</a>
    <span class="tacts">${first}<button class="btn" data-today-second data-path="${esc(i.second.path)}" title="${why}">${esc(i.second.label)}</button></span></div>`;
}

// the applications sent this week beside the goal of Settings — a count, nothing else.
function weekChip(week) {
  if (!week || (!week.goal && !week.sent)) return '';
  const reached = week.goal && week.sent >= week.goal;
  return `<a class="chip week ${reached ? 'good' : ''}" id="today-week" href="#/settings" title="Applications you marked as sent from ${esc(week.from)} to ${esc(week.to)}. The goal is yours — change it in Settings.">${esc(week.sent)} sent this week${week.goal ? ` / goal ${esc(week.goal)}${reached ? ' ✓' : ''}` : ''}</a>`;
}

// the application facts only the user knows — until start, hours and remote are set, the first thing Today says.
function factsCard(f) {
  if (!f) return '';
  return `<a class="tfacts" id="today-facts" href="${esc(f.href)}"><span class="twho"><b>✍️ ${esc(f.text)}</b><span>${esc(f.detail)}</span></span>
    <span class="btn pri">Set them in Settings →</span></a>`;
}

// Friday's review — the week in one card: sent beside the goal, the answers, what is open.
function reviewCard(r) {
  if (!r) return '';
  const cat = r.by_category.filter(c => c.sent && c.category !== 'all').map(c => `<span class="chip ${c.category === 'no_cv' ? '' : tone(c.category)}">${esc(c.category === 'no_cv' ? 'no CV from the app' : c.name)} ${c.replied}/${c.sent}${c.interviews ? ` · ${c.interviews} interview${c.interviews === 1 ? '' : 's'}` : ''}</span>`).join(' ');
  return `<div class="tsec treview" id="today-review"><h3>🗓 ${esc(r.title)} <span>${esc(r.text)}</span></h3>
    <div class="rgrid">
      <div><b>${r.sent}${r.goal ? ` / ${r.goal}` : ''}</b><span>sent this week</span></div>
      <div><b>${r.replies.replied}</b><span>answer${r.replies.replied === 1 ? '' : 's'} this week · ${r.replies.interviews} interview${r.replies.interviews === 1 ? '' : 's'} · ${r.replies.rejections} rejection${r.replies.rejections === 1 ? '' : 's'}</span></div>
      <div><b>${r.open_follow_ups}</b><span>follow-up${r.open_follow_ups === 1 ? '' : 's'} open</span></div>
      <div><b>${r.interviews_ahead}</b><span>interview${r.interviews_ahead === 1 ? '' : 's'} ahead</span></div>
    </div>
    ${r.applications.length ? `<p class="note">Sent: ${r.applications.map(a => `<a href="#/lead/${a.lead_id}/activity">${esc(a.company)}</a> (${esc(a.status)})`).join(' · ')}</p>` : '<p class="note">Nothing was marked as sent this week.</p>'}
    ${cat ? `<p class="note">Answers by target, all time: ${cat}</p>` : ''}
  </div>`;
}

function todayHtml() {
  const T = state.today;
  if (!T) return '';
  const sections = T.sections.filter(s => s.items.length);
  const head = `<div class="today-head"><h2>Today <span class="count">${esc(longDate(T.date))} · ${T.count ? `${T.count} thing${T.count === 1 ? '' : 's'} to do` : sections.some(s => s.key === 'start') ? 'your first day — start with these' : 'nothing waiting'}</span></h2>
    ${weekChip(T.week)}</div>`;
  const notes = (T.notes || []).map(n => `<a class="tnote" href="${esc(n.href)}">⚡ ${esc(n.text)} <span>Open →</span></a>`).join('');
  if (!sections.length) {
    return `<section class="today">${head}${factsCard(T.setup_facts)}${notes}${reviewCard(T.review)}<p class="note">No follow-up is due, no saved job closes this week, no application is waiting to be sent and no lead is new since ${T.since ? esc(longDate(T.since.slice(0, 10))) : 'the first import'}. Pick a job below.</p></section>`;
  }
  return `<section class="today">${head}${factsCard(T.setup_facts)}${notes}${reviewCard(T.review)}${sections.map(s => `<div class="tsec" data-today="${esc(s.key)}">
      <h3>${TODAY_ICON[s.key] || ''} ${esc(s.title)} <span>${s.total}</span>
        ${s.key === 'new' || s.key === 'start' ? `<button class="btn" id="today-seen" title="${s.key === 'start' ? 'You have looked at these: from now on this place lists the leads that arrive' : 'You have looked at these: only leads that arrive later are new'}">Seen — clear the list</button>` : ''}
        ${s.bulk ? `<button class="btn" id="today-bulk" data-today-bulk data-path="${esc(s.bulk.path)}" title="These jobs can no longer be applied to. Nothing is deleted: postings, CVs and applications stay.">${esc(s.bulk.label)}</button>` : ''}</h3>
      ${s.key === 'interviews' ? '<p class="note tstart">The date is on the job’s Activity tab. After the interview Today asks for the thank-you.</p>' : ''}
      ${s.key === 'ghosted' ? `<p class="note tstart">No reply ${esc(T.ghosted_after_days)} days after you applied or last followed up. Only you set ghosted: confirm it, or dismiss the suggestion — it comes back only after another follow-up without a reply.</p>` : ''}
      ${s.key === 'builds' ? '<p class="note tstart">Projects you said you would build. A plan is not on your CV and not in your bullet bank — only what you then write that you built is.</p>' : ''}
      ${s.key === 'start' ? `<p class="note tstart">All your leads were imported at once, so none of them counts as new. These are the newest to begin with — jobs a working student can take (no internship, no full-time job, nothing above ${esc(state.meta?.profile?.max_hours ?? 20)} h), ${esc(state.meta?.profile?.where || '')}; a job that is in two of your lists is shown once. Open one, read its posting, then save it (the bookmark on its card) or hide it. “Seen” ends this list — from then on new leads appear here.</p>` : ''}
      ${s.items.map(i => todayRow(i, s.key)).join('')}
      ${s.total > s.items.length ? `<a class="note tmore" href="#/jobs/all">+ ${s.total - s.items.length} more — all jobs, newest first →</a>` : ''}
    </div>`).join('')}</section>`;
}

// Under Today: the jobs in progress (a CV or a letter, not applied to), the newest work first. A job Today lists
// as Ready to send is only there; the link opens the whole list.
function progressHtml() {
  const P = state.today?.in_progress;
  if (!P || !P.total) return '';
  return `<section class="today" id="home-progress"><div class="tsec" data-today="in_progress">
    <h3>⏳ In progress <span>${P.total}</span></h3>
    <p class="note tstart">Jobs you made a CV or a cover letter for and have not applied to yet, the last worked on first.${state.today.sections.some(s => s.key === 'ready' && s.items.length) ? ' Those ready to send are under “Ready to send” above.' : ''}</p>
    ${P.items.map(i => todayRow(i, 'in_progress')).join('')}
    ${P.total > P.items.length ? `<a class="note tmore" href="#/progress">All ${P.total} in progress →</a>` : ''}
  </div></section>`;
}

function paintToday() {
  const el = document.getElementById('today');
  if (el) el.innerHTML = todayHtml() + progressHtml();
}

document.addEventListener('click', async e => {
  if (e.target.matches?.('[data-today-second]')) {  // "Done · +7", "Not yet · +7" — a date moves, nothing else
    e.target.disabled = true;
    const path = e.target.dataset.path;
    const r = await act(api('POST', path, {}));
    if (!r) { e.target.disabled = false; await refreshToday(); paintToday(); return; }     // e.g. changed elsewhere meanwhile
    toast(r.idea ? `Planned for ${r.idea.todo.build_by} now` : path.endsWith('/thanked') ? 'Noted — the thank-you is sent'
      : path.endsWith('/ghosted') ? 'Marked ghosted' : path.endsWith('/ghosted/dismiss') ? 'Dismissed — it stays applied'
      : r.application.status === 'interview' ? 'Noted — Today asks again in a week' : `Next follow-up on ${r.application.follow_up_on}`);
    const lead = r.application?.lead_id;
    // a status or a date changed: the Pipeline, the job and the sidebar counts read it again too
    await Promise.all([refreshToday(), ...(lead ? [refreshApplications(), refreshLead(lead), refreshMeta()] : [])]);
    if (lead) document.dispatchEvent(new Event('jobhunt:leads'));
    paintToday();
    return;
  }
  if (e.target.matches?.('[data-today-bulk]')) {    // saved jobs that have closed
    const view = await act(api('POST', e.target.dataset.path, {}));
    if (!view) return;
    setToday(view);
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

// The sky behind the headline: the sun and clouds by day, the moon and stars by night (app.css moves them)
const cloud = n => `<svg class="cloud c${n}" viewBox="0 0 120 50"><path d="M24 48a17 17 0 0 1-1-34 26 26 0 0 1 48-3 19 19 0 0 1 27 14 12 12 0 0 1-2 23z"/></svg>`;
const flames = (n, count, high) => `<g class="fire f${n}">${Array.from({ length: count }, (_, i) => `<path d="M51 31Q50 20 ${60 + (i % 3 - 1) * 4} ${33 - high * (i % 2 ? .7 : 1)}Q62 22 69 31z" transform="rotate(${(i * 360 / count).toFixed(1)} 60 60)"/>`).join('')}</g>`;
const SKY = `<div class="sky" aria-hidden="true"><i class="stars"></i>
    <svg class="orb sun" viewBox="0 0 120 120"><defs><radialGradient id="sun-face"><stop offset=".3" stop-color="#ffe27a"/><stop offset=".8" stop-color="#ffb52e"/><stop offset="1" stop-color="#ff8a1f"/></radialGradient></defs>
      <circle class="heat" cx="60" cy="60" r="36"/><circle class="heat h2" cx="60" cy="60" r="36"/>${flames(1, 14, 24)}${flames(2, 17, 17)}<circle cx="60" cy="60" r="33" fill="url(#sun-face)"/></svg>
    <svg class="orb moon" viewBox="0 0 120 120"><circle cx="60" cy="60" r="34"/><path class="seas" d="M44 46a8 8 0 1 0 .1 0zM68 66a11 11 0 1 0 .1 0zM70 38a5 5 0 1 0 .1 0zM46 72a4 4 0 1 0 .1 0z"/><path class="limb" d="M75 29.5A34 34 0 1 1 29.5 75 38 38 0 0 0 75 29.5z"/></svg>
    ${cloud(1)}${cloud(2)}${cloud(3)}</div>`;

export function renderHome(main) {
  const jobs = state.leads.filter(j => !j.hidden);
  const open = jobs.filter(j => !isApplied(j));
  const newest = (a, b) => a.alert_age - b.alert_age || b.id - a.id;
  const fresh = open.filter(j => j.alert_age <= 7).sort(newest);
  const alerts = open.filter(alertOnly).sort(newest);
  main.innerHTML = `<div class="top" style="padding-bottom:0"><button class="burger" id="burger" aria-label="Menu">☰</button><span style="flex:1"></span>${fetchJobsButton}${addJobButton}</div>
  <section class="hero">${SKY}<h1>Find the <em>right</em> working-student role</h1>
  <p>${jobs.length} leads · ${esc(state.meta?.profile?.where || '')} · max ${esc(state.meta?.profile?.max_hours ?? 20)} h/week</p>${searchBar(true)}</section>
  ${setupHtml()}
  <div id="today">${todayHtml()}${progressHtml()}</div>
  <div class="stats">
    <div class="stat" data-go="fresh"><b>${countFor({ scope: 'all', since: '7d', max20: false, hasPay: false })}</b><span>🟢 Alert in the last 7 days</span></div>
    <div class="stat" data-go="alerts"><b>${countFor({ scope: 'alerts', max20: false, hasPay: false })}</b><span>From alerts</span></div>
    <div class="stat" data-go="saved"><b>${jobs.filter(j => j.saved).length}</b><span>Saved</span></div>
    <div class="stat" data-go="pipeline"><b>${state.leads.filter(isApplied).length}</b><span>Applied</span></div>
  </div>
  <h2>🟢 Fresh this week <a class="more" href="#/jobs/all" data-go="fresh">See all →</a></h2>
  ${row(fresh.slice(0, 14))}
  ${alerts.length ? `<h2>📬 New from your alerts <a class="more" href="#/jobs/alerts">See all →</a></h2>${row(alerts.slice(0, 14))}` : ''}`;
  document.getElementById('scat').value = state.F.cat;
  refreshToday().then(paintToday);        // the list is the server's: re-read it whenever Home is shown
}

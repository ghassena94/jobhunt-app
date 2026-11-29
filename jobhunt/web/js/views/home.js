import { esc } from '../util.js';
import { card } from '../card.js';
import { AGE, alertOnly, fitRank, isApplied, state } from '../state.js';
import { appCard } from './pipeline.js';

export const searchBar = big => `<form class="search" id="sf">
  <select id="scat" aria-label="Category"><option value="all">All categories</option><option value="technical">Technical</option><option value="hybrid">Hybrid</option><option value="business">Business / IS</option></select>
  <input id="sq" placeholder="${big ? 'Search role, company, skill… e.g. agent, SAP, data quality' : 'Search jobs'}" value="${esc(state.F.q)}">
  <button class="go" aria-label="Search"><svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/></svg></button></form>`;

export const addJobButton = '<button class="btn add" data-add-job title="Add a job you found yourself" aria-label="Add job">＋<span> Add job</span></button>';
export const topBar = () => `<div class="top"><button class="burger" id="burger" aria-label="Menu">☰</button>${searchBar(false)}${addJobButton}</div>`;

const row = list => `<div class="row">${list.map(card).join('') || '<p class="note">Nothing yet.</p>'}</div>`;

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
  const followUps = state.applications.filter(a => a.follow_up_due || a.possibly_ghosted);
  const closing = state.leads.filter(j => j.closing_soon).sort((a, b) => a.closes_in_days - b.closes_in_days);
  main.innerHTML = `<div class="top" style="padding-bottom:0"><button class="burger" id="burger" aria-label="Menu">☰</button><span style="flex:1"></span>${addJobButton}</div>
  <section class="hero"><h1>Find the <em>right</em> working-student role</h1>
  <p>${jobs.length} leads · Berlin &amp; remote across Germany · max 20 h/week</p>${searchBar(true)}</section>
  <div class="stats">
    <div class="stat" data-go="berlin"><b>${n(j => j.scopes.includes('berlin'))}</b><span>Berlin jobs</span></div>
    <div class="stat" data-go="remote"><b>${n(j => j.scopes.includes('remote'))}</b><span>Remote jobs (DE)</span></div>
    <div class="stat" data-go="fresh"><b>${n(j => j.freshness === 'this week')}</b><span>🟢 Posted this week</span></div>
    <div class="stat" data-go="high"><b>${n(j => j.fit === 'high')}</b><span>High fit</span></div>
    <div class="stat" data-go="saved"><b>${state.leads.filter(j => j.saved).length}</b><span>Saved</span></div>
    <div class="stat" data-go="pipeline"><b>${state.leads.filter(isApplied).length}</b><span>Applied</span></div>
  </div>
  ${followUps.length ? `<h2>⏰ Follow-ups due <a class="more" href="#/pipeline">Pipeline →</a></h2><div class="row">${followUps.map(a => appCard(a, { compact: true })).join('')}</div>` : ''}
  ${closing.length ? `<h2 id="closing-soon">⏳ Closing soon <a class="more" href="#/saved">Saved →</a></h2>${row(closing.slice(0, 14))}` : ''}
  <h2>🟢 Fresh this week · strong fit <a class="more" href="#/jobs/all" data-go="fresh">See all →</a></h2>
  ${row(fresh.slice(0, 14))}
  ${alerts.length ? `<h2>📬 New from your alerts <a class="more" href="#/jobs/alerts">See all →</a></h2>${row(alerts.slice(0, 14))}` : ''}
  <h2>🏠 Remote picks · confirmed open <a class="more" href="#/jobs/remote">See all →</a></h2>
  ${row(remote.slice(0, 14))}`;
  document.getElementById('scat').value = state.F.cat;
}

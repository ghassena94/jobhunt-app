// One job card — the old dashboard's markup, fed by the API.
import { archivedLine } from './archive.js';
import { esc, initials, safeUrl } from './util.js';
import { AGE_ICON, CATEGORY, isApplied } from './state.js';

const LIST_NAME = { berlin: 'Berlin', remote: 'Remote', alerts: 'Alerts', app: 'Added', tracker: 'Tracker' };
const BOOKMARK = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2"><path d="M6 3h12v18l-6-4-6 4z"/></svg>';

// Chips for what the stored posting states (hours, pay, start); nothing when it does not say it.
export function factChips(f) {
  if (!f) return '';
  return [f.hours ? `<span class="chip fact" title="Hours per week stated in the posting">⏱ ${esc(f.hours)}</span>` : '',
          f.pay ? `<span class="chip fact" title="Pay stated in the posting">💶 ${esc(f.pay)}</span>` : '',
          f.start ? `<span class="chip fact" title="Start stated in the posting">▶ ${f.start === 'now' ? 'start now' : 'start ' + esc(f.start)}</span>` : ''].join('');
}

// When applications close (the posting's deadline, else the site's date): shown from two weeks before.
export function deadlineChip(j) {
  const d = j.closes_in_days;
  if (d == null || d > 14) return '';
  const title = `Applications close on ${esc(j.closes_on)} — from the stored posting`;
  if (d < 0) return `<span class="chip closed" title="${title}">closed ${esc(j.closes_on)}</span>`;
  const text = d === 0 ? 'closes today' : d === 1 ? 'closes tomorrow' : `closes in ${d} days`;
  return `<span class="chip ${d <= 7 ? 'due' : 'fact'}" title="${title}">⏳ ${text}</span>`;
}

export function card(j) {
  const url = safeUrl(j.url);
  const title = url
    ? `<a class="title" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(j.title)}</a>`
    : `<span class="title">${esc(j.title)}</span>`;
  const where = j.remote
    ? `<span class="chip">${j.remote === 'fully' ? '🏠 fully remote' : '🔀 remote'}</span>`
    : '<span class="chip">📍 Berlin</span>';
  const origins = j.origins.map(o => `${LIST_NAME[o.list] || o.list} #${o.num}`).join(' · ');
  const plats = j.platforms.filter(p => safeUrl(p.url)).map(p =>
    `<a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.name)}</a>`).join('');
  const applied = isApplied(j);
  return `<div class="card ${j.hidden ? 'is-hidden' : ''}" data-lead="${j.id}">
    <div class="thumb ${esc(j.category)}">
      <div class="ava">${esc(initials(j.company))}</div>
      <div class="co">${esc(j.company)}<small>${esc(j.location)}</small></div>
      <button class="save ${j.saved ? 'on' : ''}" data-save="${j.id}" title="${j.saved ? 'Saved' : 'Save'}" aria-label="Save" aria-pressed="${j.saved}">${BOOKMARK}</button>
    </div>
    <div class="body">
      ${title}
      <div class="chips">
        ${j.fit ? `<span class="chip fit-${esc(j.fit)}">fit: ${esc(j.fit)}</span>` : ''}
        ${j.fit_score != null ? `<a class="chip fitscore" href="#/lead/${j.id}/fit" title="Fit analysis of the posting against your bullet bank">fit ${esc(j.fit_score)}/100</a>` : ''}
        <span class="chip ${esc(j.listing_status)}">${esc(j.listing_status)}</span>
        ${j.scopes.includes('alerts') ? '<span class="chip">📬 alert</span>' : ''}${where}
        ${j.label ? `<span class="chip">${esc(j.label)}</span>` : ''}
        ${factChips(j.posting_facts)}
        ${deadlineChip(j)}
        ${j.reposts ? `<span class="chip repost" title="Posted again ${j.reposts === 1 ? 'once' : j.reposts + ' times'} since ${esc(j.first_posted)} — a job that is posted again is usually still open">🔁 reposted${j.reposts > 1 ? ' ×' + j.reposts : ''}</span>` : ''}
        ${j.relisted ? '<span class="chip repost" title="This job had left your lists and is back">↩ listed again</span>' : ''}
        ${j.also_applied ? `<a class="chip warn" href="#/lead/${j.also_applied.lead_id}/activity" title="You already have an application at this company: ${esc(j.also_applied.title)}${j.also_applied.applied_on ? ' · ' + esc(j.also_applied.applied_on) : ''}">✉ applied here: ${esc(j.also_applied.status)}</a>` : ''}
        ${j.cv_versions ? `<span class="chip cv">CV v${j.cv_versions}</span>` : ''}
        ${j.application_status ? `<span class="chip app">${esc(j.application_status)}</span>` : ''}
        ${j.posting_warning ? `<a class="chip warn" href="#/lead/${j.id}/posting" title="The posting looks full-time, like an internship, or above 20 h/week">⚠ check posting</a>` : ''}
        ${j.gone ? '<span class="chip">no longer listed</span>' : ''}${archivedLine(j)}
      </div>
      <div class="meta"><span>${AGE_ICON[j.freshness] || ''} ${esc(j.freshness)}</span><span>· ${j.newest_posted && j.newest_posted !== j.posted_date ? `${esc(j.newest_posted)} <small title="First posted on that day; posted again since">(first ${esc(j.first_posted)})</small>` : `${j.date_approx ? '≈' : ''}${esc(j.posted_date || '—')}`}</span><span>· ${esc(CATEGORY[j.category] || j.category)}</span><span>· ${esc(origins)}</span></div>
      <div class="plats">${plats}</div>
      <div class="acts">
        <a class="btn pri" href="#/lead/${j.id}/make" title="Opens the job: its posting first, then the CV">Make CV</a>
        ${applied ? `<a class="btn done" href="#/lead/${j.id}/activity" title="Open the application">✓ ${esc(j.application_status)}</a>`
                  : `<button class="btn" data-applied="${j.id}" title="Sets status applied with today's date">Mark applied</button>`}
        <button class="btn icon" data-hide="${j.id}" title="${j.hidden ? 'Bring this job back to your lists' : 'No longer available, or not for you'}">${j.hidden ? 'Restore' : 'Archive'}</button>
      </div>
    </div></div>`;
}

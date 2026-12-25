// One job card — the old dashboard's markup, fed by the API.
import { archiveButton } from './archive.js';
import { esc, initials, safeUrl } from './util.js';
import { AGE_ICON, isApplied, state, targetName, targets, tone } from './state.js';

const BOOKMARK = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M6 3h12v18l-6-4-6 4z"/></svg>';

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

// The job's latest CV run, one badge: queued, making, ready (opens the CV tab) or failed with a short label (the
// reason in full on hover and on the CV tab). "no posting": that CV was tailored to the job title only.
const FAILED = { budget_reached: 'budget used up', interrupted: 'interrupted', compile_failed: 'did not compile',
                 profile_error: 'bank unreadable', no_provider: 'no AI connected', internal: 'error' };
const failedLabel = code => FAILED[code] || (/^provider_|^invalid_output/.test(code || '') ? 'AI error' : 'error');
const versionLink = j => j.cv_versions ? `<a class="chip cv" href="#/lead/${j.id}/cv" title="Open the CV">CV v${j.cv_versions}</a>` : '';

export function runBadge(j) {
  const r = j.cv_run;
  if (!r) return versionLink(j);
  if (r.state === 'queued') return '<span class="chip run" title="Waiting for a free slot — you can keep browsing">CV queued</span>';
  if (r.state === 'running') return '<span class="chip run" title="The CV is being made in the background">CV making…</span>';
  if (r.state === 'failed') return `<a class="chip warn short" href="#/lead/${j.id}/cv" title="${esc(r.reason || 'The CV could not be made')}">CV failed: ${esc(failedLabel(r.code))}</a>${versionLink(j)}`;
  const bare = r.posting === false;
  return `<a class="chip cv" href="#/lead/${j.id}/cv" title="${bare ? 'Made without a posting, from the job title only — paste the posting on the Posting tab and make it again' : 'Open the CV'}">CV${r.n ? ' v' + r.n : ''} ready${bare ? ' · no posting' : ''}</a>`;
}

export const runActive = j => j.cv_run?.state === 'queued' || j.cv_run?.state === 'running';

// The row's Make CV: off while a run is going or today's AI budget is used up; says when there is no posting.
function makeButton(j) {
  const spent = state.meta?.ai_budget?.left === 0;
  const off = runActive(j) || spent;
  const title = runActive(j) ? 'A CV is already being made for this job'
    : spent ? 'Today\'s AI budget is used up — raise it in Settings or try tomorrow'
    : j.has_posting ? 'Makes a CV for this job in the background — the job stays closed, you can keep browsing'
    : 'No posting — from the job title only (paste the posting on the Posting tab for a tailored CV)';
  return `<button class="btn pri" data-make-cv="${j.id}" ${off ? 'disabled' : ''} title="${esc(title)}">Make CV</button>`;
}

// The job page tab where the next step is done.
export const stepTab = step => ({ 'Make the CV': 'cv', 'Write the cover letter': 'letter' })[step] || 'activity';

// In progress: what is done on the job and the one step left (the server's `next_step`).
function progressBlock(j) {
  const mark = (done, text, title) => `<span class="${done ? 'done' : 'todo'}" title="${esc(title)}">${done ? '✓' : '○'} ${text}</span>`;
  const cv = j.cv_versions ? `CV v${j.cv_versions} · ${esc((j.cv_at || '').slice(0, 10))}` : 'CV';
  return `<div class="progress">
        <div class="steps">${mark(j.cv_versions > 0, cv, j.cv_versions ? 'The newest CV version and the day it was made' : 'No CV yet')}${mark(j.has_letter, 'cover letter', j.has_letter ? 'A cover letter is written' : 'No cover letter yet')}${mark(j.has_posting, 'posting', j.has_posting ? 'The posting is stored' : 'No posting stored — paste it on the Posting tab')}</div>
        ${j.next_step ? `<div class="next">Next: <a href="#/lead/${j.id}/${stepTab(j.next_step)}">${esc(j.next_step)}</a></div>` : ''}
      </div>`;
}

export const progressCard = j => card(j, { progress: true });

export function card(j, opts) {
  // the title opens the job in the app (its panel); the external ad stays one click away there, under "Open posting ↗"
  const title = `<a class="title" href="#/lead/${j.id}/posting" title="Open this job">${esc(j.title)}</a>`;
  const where = j.remote
    ? `<span class="chip">${j.remote === 'fully' ? '🏠 fully remote' : '🔀 remote'}</span>`
    : '';
  const cameIn = j.came_in === 'hand' ? 'added by hand' : 'from an alert';
  const plats = j.platforms.filter(p => safeUrl(p.url)).map(p =>
    `<a href="${esc(p.url)}" target="_blank" rel="noopener noreferrer">${esc(p.name)}</a>`).join('');
  const applied = isApplied(j);
  return `<div class="card ${j.hidden ? 'is-hidden' : ''}" data-lead="${j.id}">
    <div class="thumb ${tone(j.category)}">
      <div class="ava">${esc(initials(j.company))}</div>
      <div class="co">${esc(j.company)}<small>${esc(j.location)}</small></div>
      <button class="save ${j.saved ? 'on' : ''}" data-save="${j.id}" title="${j.saved ? 'Saved' : 'Save'}" aria-label="Save" aria-pressed="${j.saved}">${BOOKMARK}</button>
    </div>
    <div class="body">
      ${title}
      <div class="chips">
        ${j.fit_score != null ? `<a class="chip fitscore" href="#/lead/${j.id}/fit" title="Fit analysis of the posting against your bullet bank">fit ${esc(j.fit_score)}/100</a>` : ''}
        ${j.scopes.includes('alerts') ? '<span class="chip">📬 alert</span>' : ''}${where}
        ${j.label ? `<span class="chip">${esc(j.label)}</span>` : ''}
        ${factChips(j.posting_facts)}
        ${deadlineChip(j)}
        ${j.reposts ? `<span class="chip repost" title="Posted again ${j.reposts === 1 ? 'once' : j.reposts + ' times'} since ${esc(j.first_posted)} — a job that is posted again is usually still open">🔁 reposted${j.reposts > 1 ? ' ×' + j.reposts : ''}</span>` : ''}
        ${state.justFetched?.has(j.id) ? '<span class="chip new" title="Added by your last “Fetch new jobs”">✦ new</span>' : ''}
        ${j.also_applied ? `<a class="chip warn" href="#/lead/${j.also_applied.lead_id}/activity" title="You already have an application at this company: ${esc(j.also_applied.title)}${j.also_applied.applied_on ? ' · ' + esc(j.also_applied.applied_on) : ''}">✉ applied here: ${esc(j.also_applied.status)}</a>` : ''}
        ${runBadge(j)}
        ${j.application_status ? `<span class="chip app">${esc(j.application_status)}</span>` : ''}
        ${j.posting_warning ? `<a class="chip warn" href="#/lead/${j.id}/posting" title="The posting looks full-time, like an internship, or asks for more hours a week than your profile">⚠ check posting</a>` : ''}
      </div>
      <div class="meta"><span>${AGE_ICON[j.freshness] || ''} ${esc(j.freshness)}</span><span title="Job date: the earliest alert for it, or the date its posting gives">· ${j.date_approx ? '≈' : ''}${esc(j.job_date || '—')}</span>${j.last_alert && j.last_alert !== j.job_date ? `<span title="${j.came_in === 'hand' ? 'Added by hand on that day' : 'The last alert that announced it'}">· last alert ${esc(j.last_alert)}</span>` : ''}${targets().length ? `<span>· ${esc(targetName(j.category))}</span>` : ''}<span>· ${cameIn}</span></div>
      ${opts?.progress ? progressBlock(j) : ''}
      <div class="plats">${plats}</div>
      <div class="acts">
        ${makeButton(j)}
        ${applied ? `<a class="btn done" href="#/lead/${j.id}/activity" title="Open the application">✓ ${esc(j.application_status)}</a>`
                  : `<button class="btn" data-applied="${j.id}" title="Sets status applied with today's date">Mark applied</button>`}
        ${archiveButton(j, { short: true })}
      </div>
    </div></div>`;
}

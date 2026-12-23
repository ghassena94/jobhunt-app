// Client state. Leads and flags live in the server's database; nothing is kept in localStorage.
import { api } from './api.js';

export const AGE_ICON = { 'this week': '🟢', '1–2 weeks': '🟡', '2–4 weeks': '🟠', 'older': '🔴', 'unknown': '⚪' };
export const CATEGORY = { technical: 'Technical', hybrid: 'Hybrid', business: 'Business / IS' };

export const state = {
  leads: [],
  applications: [],
  replyRates: [],          // Per CV category — sent, replied, interviews, rate
  rejections: null,        // Rejected applications per Rejection stage
  meta: null,
  today: null,          // GET /today — what to do today
  // Jobs filters. `since`: the window on the Last alert (the Jobs list only); `reason`: the Archived view's filter.
  F: { scope: 'all', q: '', cat: 'all', since: '7d', remote: 'all',
       plat: 'all', sort: 'new', savedSort: 'score', hideDone: true, reason: 'all', max20: false, hasPay: false },
};

// The date filter: how many days ago a job's Last alert may be (the server's `since` windows).
export const SINCE = [['24h', '24 h', 1], ['3d', '3 days', 3], ['7d', '7 days', 7], ['14d', '14 days', 14], ['30d', '30 days', 30], ['all', 'All', Infinity]];
// A Touched job (saved, a CV, an application, notes) is always inside.
export const inWindow = (j, since = state.F.since) => j.touched || j.alert_age <= SINCE.find(([k]) => k === since)[2];

export const leadById = id => state.leads.find(l => l.id === Number(id));
export const isApplied = j => !!j.application_status && j.application_status !== 'to-apply';
export const alertOnly = j => j.came_in === 'alert';

export async function loadAll() {
  // the working jobs and the archived ones: the Archived view and the job page need both
  const [leads, archived, meta, apps, today] = await Promise.all([api('GET', '/leads'), api('GET', '/leads?archived=any'), api('GET', '/meta'),
                                                                  api('GET', '/applications'), api('GET', '/today').catch(() => null)]);
  state.leads = [...leads.leads, ...archived.leads];
  state.today = today;
  state.meta = meta;
  state.applications = apps.applications;
  state.replyRates = apps.reply_rates || [];
  state.rejections = apps.rejections || null;
  watchRuns();
}

export async function patchLead(id, patch) {
  const { lead, auto_analysis: queued } = await api('PATCH', `/leads/${id}`, patch);
  const i = state.leads.findIndex(l => l.id === lead.id);
  if (i >= 0) state.leads[i] = lead; else state.leads.push(lead);
  if (queued) awaitAnalysis(lead.id);
  return lead;
}

// A fit analysis was queued in the background (saved job + posting): re-read the lead until it is
// there, then let the cards and the drawer know. Gives up quietly after two minutes.
const awaiting = new Set();
export async function awaitAnalysis(id) {
  if (awaiting.has(id)) return;
  awaiting.add(id);
  try {
    for (let i = 0; i < 60; i++) {
      await new Promise(resolve => setTimeout(resolve, i ? 2000 : 300));
      const detail = await api('GET', `/leads/${id}`).catch(() => null);
      if (!detail) return;
      if (detail.auto_analysis?.pending) continue;
      const at = state.leads.findIndex(l => l.id === detail.lead.id);
      if (at >= 0) state.leads[at] = detail.lead;
      document.dispatchEvent(new CustomEvent('jobhunt:analysis', { detail }));
      document.dispatchEvent(new Event('jobhunt:leads'));
      return;
    }
  } finally { awaiting.delete(id); }
}

// CV runs started from a row (or still going after a reload): each queued / running run is asked for every few
// seconds — the run only, a light read; when one ends its job is read again and the lists redrawn. Stops when none is left.
let watching = null;
export function watchRuns() {
  if (watching) return;
  const tick = async () => {
    const active = state.leads.filter(l => l.cv_run && ['queued', 'running'].includes(l.cv_run.state));
    if (!active.length) { watching = null; return; }
    let changed = false;
    for (const lead of active) {
      const run = await api('GET', `/cv-runs/${lead.cv_run.id}`).catch(() => null);
      if (!run) continue;
      if (run.status === 'done' || run.status === 'failed') { await refreshLead(lead.id).catch(() => null); changed = true; }
      else if (run.status !== lead.cv_run.state) { lead.cv_run = { ...lead.cv_run, state: run.status }; changed = true; }
    }
    if (changed) document.dispatchEvent(new Event('jobhunt:leads'));
    watching = setTimeout(tick, 3000);
  };
  watching = setTimeout(tick, 1500);
}

// Re-read one lead (after a CV run or a status change) so cards show the new chips.
export async function refreshLead(id) {
  const { lead } = await api('GET', `/leads/${id}`);
  const i = state.leads.findIndex(l => l.id === lead.id);
  if (i >= 0) state.leads[i] = lead; else state.leads.push(lead);
  return lead;
}

// An answer that was asked for before a newer one arrived is dropped: "Seen" must not be undone by
// the re-read that Home started a moment earlier (found in a scripted walk through the UI).
let todayAsked = 0;
export async function refreshToday() {
  const mine = ++todayAsked;
  const view = await api('GET', '/today').catch(() => null);
  if (view && mine === todayAsked) state.today = view;
  return state.today;
}
export function setToday(view) {
  todayAsked++;
  state.today = view;
}

export async function refreshMeta() {
  state.meta = await api('GET', '/meta');
  document.dispatchEvent(new Event('jobhunt:meta'));              // the sidebar: counts, AI dot, today's AI requests
  return state.meta;
}

export async function refreshApplications() {
  const fresh = await api('GET', '/applications');
  state.applications = fresh.applications;
  state.replyRates = fresh.reply_rates || [];
  state.rejections = fresh.rejections || null;
  return state.applications;
}

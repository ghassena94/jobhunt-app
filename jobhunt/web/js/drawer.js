// Lead drawer (deep link #/lead/<id>/<tab>). The tabs get their content in T10/T13.
import { $, esc, safeUrl } from './util.js';
import { CATEGORY, leadById } from './state.js';

const TABS = [['cv', 'CV'], ['posting', 'Posting'], ['activity', 'Activity']];

export function openDrawer(id, tab, backHash) {
  const lead = leadById(id);
  const drawer = $('#drawer'), back = $('#drawer-back');
  if (!lead) { closeDrawer(); return false; }
  const active = TABS.some(([t]) => t === tab) ? tab : 'cv';
  const url = safeUrl(lead.url);
  drawer.innerHTML = `<div class="dh">
      <div><h3>${esc(lead.title)}</h3>
        <div class="meta" style="margin-top:6px"><span>${esc(lead.company)}</span><span>· ${esc(lead.location)}</span><span>· ${esc(CATEGORY[lead.category] || lead.category)}</span>${url ? `<span>· <a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open posting ↗</a></span>` : ''}</div></div>
      <a class="btn x" href="${esc(backHash)}" aria-label="Close" style="margin-left:auto">✕</a>
    </div>
    <div class="tabs">${TABS.map(([t, label]) => `<a class="tab ${t === active ? 'on' : ''}" href="#/lead/${lead.id}/${t}">${label}</a>`).join('')}</div>
    <div class="dbody" id="dbody"><div class="empty">Nothing here yet.</div></div>`;
  drawer.hidden = false;
  back.hidden = false;
  back.dataset.back = backHash;
  return true;
}

export function closeDrawer() {
  $('#drawer').hidden = true;
  $('#drawer-back').hidden = true;
}

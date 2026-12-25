// The Profile: where the candidate looks for a working-student job, how many hours a week, which languages.
// One form for Settings and the first-run setup (step 4). The AI prompts, the alert filter and Today read it.
import { esc, toast } from './util.js';
import { act, api } from './api.js';

export function profileForm(p) {
  return `<div class="profile-form" data-profile-form>
    <p class="note">JobHunt is for <b>working-student jobs</b> (Werkstudent). Tell it where you look, how many hours a week you can work during the semester and the languages you work in: the fit analysis and the cover letter start from this, “📬 Fetch new jobs” keeps only alert jobs in these places, and Today offers them first.</p>
    <label class="wide">Cities (comma-separated)<input class="inp" data-pf="places" maxlength="600" placeholder="e.g. Munich, Augsburg" value="${esc((p.places || []).join(', '))}"></label>
    <p class="note">A city counts under its usual other spellings too (Munich, München, Muenchen). No cities and no remote: every job is kept.</p>
    <label class="ctlrow" style="cursor:pointer"><input type="checkbox" data-pf="remote" ${p.remote ? 'checked' : ''}> <span>Also remote jobs in</span>
      <input class="inp" data-pf="country" maxlength="60" style="max-width:160px" value="${esc(p.remote_country || 'Germany')}" aria-label="Country"></label>
    <label class="ctlrow">I am a <select class="sel" data-pf="level" aria-label="Student level">${['Bachelor', 'Master'].map(l => `<option ${(p.student_level || 'Master') === l ? 'selected' : ''}>${l}</option>`).join('')}</select> student</label>
    <label class="ctlrow">At most <input class="inp num" type="number" data-pf="hours" min="1" max="20" step="1" value="${esc(p.max_hours ?? 20)}" aria-label="Hours per week"> hours per week</label>
    <label class="wide">Languages you work in (comma-separated)<input class="inp" data-pf="languages" maxlength="300" placeholder="e.g. German, English" value="${esc((p.languages || []).join(', '))}"></label>
    <div class="acts"><button class="btn pri" data-profile-save>Save profile</button></div>
    <p class="note">After a change of places, the next fetch reads the last 30 days of alerts again, so jobs skipped before can come in; jobs you already have stay.</p></div>`;
}

const list = text => text.split(',').map(s => s.trim()).filter(Boolean);

document.addEventListener('click', async e => {
  const button = e.target.closest('[data-profile-save]');
  if (!button) return;
  const form = button.closest('[data-profile-form]'), get = k => form.querySelector(`[data-pf="${k}"]`);
  const hours = Number(get('hours').value);
  if (!Number.isInteger(hours) || hours < 1 || hours > 20) return toast('Hours per week: a whole number from 1 to 20');
  const r = await act(api('PUT', '/settings', {
    alert_places: list(get('places').value), alert_remote: get('remote').checked, remote_country: get('country').value.trim() || 'Germany',
    max_hours: hours, languages: list(get('languages').value), student_level: get('level').value }));
  if (!r) return;
  toast(`Profile saved — working-student jobs ${r.profile.where}, at most ${r.profile.max_hours} h a week`);
  document.dispatchEvent(new CustomEvent('jobhunt:profile', { detail: r.profile }));
});

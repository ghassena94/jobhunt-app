// Small DOM helpers. Every dynamic string goes through esc() before it reaches innerHTML.
export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const ENT = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ENT[c]);

// Only http(s) links may become an href; anything else (javascript:, data:) is dropped.
export const safeUrl = u => (/^https?:\/\//i.test(String(u ?? '')) ? String(u) : '');

export function toast(text, action = null) {
  const el = $('#toast');
  el.textContent = text;
  if (action) {                       // one button in the toast (Undo), which stays up longer to be clicked
    const b = document.createElement('button');
    b.className = 'btn sm toast-act';
    b.textContent = action.label;
    b.onclick = () => { el.classList.remove('show'); action.run(); };
    el.append(' ', b);
  }
  el.classList.add('show');
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => el.classList.remove('show'), action ? 10000 : 2600);
}

export function initials(company) {
  return (company || '?').replace(/\(.*?\)/g, '').trim().split(/\s+/).slice(0, 2)
    .map(w => w[0] || '').join('').toUpperCase() || '?';
}

export function ago(iso) {
  const mins = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60000));
  if (Number.isNaN(mins)) return '';
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins} min ago`;
  if (mins < 60 * 24) return `${Math.round(mins / 60)} h ago`;
  return `${Math.round(mins / 1440)} d ago`;
}

// The application facts (Settings) a letter was written with.
const FACT_LABEL = { earliest_start: 'start', hours_per_week: 'hours per week', pay: 'pay', notice: 'notice' };
export function factsNote(doc) {
  const facts = Object.entries(doc?.facts || {});
  return facts.length
    ? `<p class="note facts-note"><span class="chip fact">from your settings</span> ${facts.map(([k, v]) => `${esc(FACT_LABEL[k] || k)}: <b>${esc(v)}</b>`).join(' · ')}</p>`
    : '<p class="note facts-note">No application facts were used. Put your start date, hours and pay into <a href="#/settings">Settings → Application facts</a> once and every letter may state them.</p>';
}

// What the app noted about a letter or a follow-up e-mail (one wording for both): a line
// it replaced by a plain one (a greeting, a closing, a subject), a mix of "du" and "Sie", a thing to read — and, in a
// letter stored when the app still took sentences out, such a sentence with its own wording.
// `putBack` (the letter): a taken-out sentence gets a button that puts it back where it stood.
export function notesBox(findings, okText, before = 'you send it', putBack = false) {
  const f = findings || [];
  if (!f.length) return `<div class="okbox">✓ ${esc(okText)}</div>`;
  const n = (k, one, many) => `${k} ${k === 1 ? one : many}`;
  const takenOut = f.filter(x => x.action === 'removed' && x.sentence).length;
  const removed = f.filter(x => x.action === 'removed').length - takenOut;
  const style = f.filter(x => x.action !== 'removed' && x.rule === 'address').length;       // du / Sie mixed — style, not a fact
  const toRead = f.filter(x => x.action !== 'removed' && x.severity === 'warning').length - style;
  const yours = f.length - removed - takenOut - toRead - style;
  const lines = [
    takenOut ? `${n(takenOut, 'sentence was', 'sentences were')} taken out of this letter when it was written — a sentence may be missing.` : '',
    removed ? `${n(removed, 'line was', 'lines were')} replaced by a plain one.` : '',
    toRead ? `${n(toRead, 'thing is', 'things are')} worth a look — read ${toRead === 1 ? 'it' : 'them'} before ${before}.` : '',
    style ? `${n(style, 'sentence mixes', 'sentences mix')} “du” and “Sie” — reword ${style === 1 ? 'it' : 'them'} before ${before}.` : '',
    yours ? `${n(yours, 'thing in your text is', 'things in your text are')} marked. Your text is kept — check it before ${before}.` : ''];
  return `<div class="okbox warn">${lines.filter(Boolean).map(esc).join(' ')}</div>
    <ul class="findings" style="margin-top:10px">${f.map((x, i) => `<li class="${esc(x.severity)}"><span class="st ${esc(x.action)}">${esc(x.action === 'flagged' ? (x.severity === 'warning' ? 'read' : 'check') : x.action)}</span> <b>${esc(x.rule)}</b> · ${esc(x.where)}
      <div>${esc(x.message)}</div>${putBack && x.action === 'removed' && x.sentence ? `<button class="btn sm" data-put-back="${i}" title="The sentence returns to its place in the letter and stays marked here. Nothing is sent to an AI.">Put back</button>` : ''}</li>`).join('')}</ul>`;
}

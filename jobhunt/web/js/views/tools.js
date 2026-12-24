// The CV studio's tools — What changed, Edit this CV, Projects for this job, Header & section titles — as the rows of
// one card. A click anywhere on a row opens it and closes the one that was open; its head stays in sight while you
// scroll through it, so it can be closed from anywhere. `ctx.tool` is the open one ('' for none) and survives a redraw.
// Make CV and Ask the AI for a change are sections: cards of their own with the same head, each opened and closed alone.
// Which ones you closed is remembered in this browser, for every job.
import { $, $$ } from '../util.js';

let ctx = null;
export function bindTools(drawerCtx) { ctx = drawerCtx; }

const svg = d => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const ICON = {
  review: svg('<path d="M4 6h10M4 12h7M4 18h6"/><path d="M14 16l3 3 5-7"/>'),
  edit: svg('<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13 7l4 4"/>'),
  projects: svg('<path d="M12 3l8 4.500v9L12 21l-8-4.500v-9z"/><path d="M4 7.500l8 4.500 8-4.500M12 12v9"/>'),
  layout: svg('<path d="M5 7V4h14v3M12 4v16M9 20h6"/>'),
};
ICON.make = svg('<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4M12 11v6M9 14h6"/>');
ICON.ask = svg('<path d="M4 5h16v11H11l-4 4v-4H4z"/><path d="M8 9h8M8 12h5"/>');
const CHEVRON = svg('<path d="M6 9l6 6 6-6"/>');

// `meta` and `body` are HTML (already escaped); `cls` goes on the body.
export function tool({ name, title, meta = '', body, cls = '' }) {
  return row(name, title, meta, body, cls, `data-tool="${name}" ${ctx?.tool === name ? 'open' : ''}`);
}

function row(name, title, meta, body, cls, attrs) {
  return `<details class="tool" id="cv-${name}" ${attrs}>
      <summary><span class="ticon">${ICON[name]}</span><span class="twords"><b>${title}</b><span class="note">${meta}</span></span><span class="tchev">${CHEVRON}</span></summary>
      <div class="tbody ${cls}">${body}</div>
    </details>`;
}

export const toolCard = (title, rows) => `<div class="tools panel"><div class="tag">${title}</div>${rows}</div>`;

const KEY = 'jobhunt.cv.closed';
const closed = (() => { try { return new Set(JSON.parse(localStorage.getItem(KEY)) || []); } catch { return new Set(); } })();
function setSection(name, open) {
  if (open) closed.delete(name); else closed.add(name);
  try { localStorage.setItem(KEY, JSON.stringify([...closed])); } catch { /* private window: kept until the page is reloaded */ }
}

// `always` (HTML) stays in sight when the section is closed — a running request, an error.
export const section = ({ name, title, meta = '', body, always = '' }) =>
  `<div class="tools panel">${row(name, title, meta, body, '', `data-section="${name}" ${closed.has(name) ? '' : 'open'}`)}${always}</div>`;

export function openSection(name) {
  setSection(name, true);
  const el = $(`#cv-${name}`);
  if (el) el.open = true;
}

// After a redraw with `ctx.tool` set: brings the row to the eye.
export function showTool(name) {
  const row = $(`#cv-${name}`);
  if (!row) return;
  row.scrollIntoView({ block: 'start' });
  row.classList.add('flash');
  setTimeout(() => row.classList.remove('flash'), 900);
}

const drawer = $('#drawer');
drawer.addEventListener('click', e => {
  const head = e.target.closest('.tool>summary');
  if (!head || !ctx) return;
  e.preventDefault();
  const row = head.parentElement, open = !row.open, was = head.getBoundingClientRect().top;
  if (row.dataset.section) setSection(row.dataset.section, open);
  else {
    $$('.tool[data-tool][open]', drawer).forEach(t => { if (t !== row) t.open = false; });
    ctx.tool = open ? row.dataset.tool : '';
  }
  row.open = open;
  drawer.scrollTop += head.getBoundingClientRect().top - was;             // the row stays under the pointer
  const top = head.getBoundingClientRect().top;
  if (open && top > innerHeight * .45) drawer.scrollBy({ top: top - 16, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
});
// opened by the browser itself (find in page)
drawer.addEventListener('toggle', e => { if (ctx && e.target.open && e.target.matches('.tool[data-tool]')) ctx.tool = e.target.dataset.tool; }, true);

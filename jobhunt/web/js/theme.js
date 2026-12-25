// Day and night. A plain script in the page's head, before anything is drawn, so the page never flashes in the other
// mode. Without a choice the app follows the system; the switch in the sidebar (and ⌘K) sets it for this browser.
(() => {
  const KEY = 'jobhunt.theme', root = document.documentElement, light = matchMedia('(prefers-color-scheme: light)');
  let chosen = null;
  try { chosen = localStorage.getItem(KEY); } catch { /* no storage: it follows the system */ }
  const paint = () => {
    root.dataset.theme = chosen === 'day' || chosen === 'night' ? chosen : light.matches ? 'day' : 'night';
    document.getElementById('theme')?.setAttribute('aria-checked', String(root.dataset.theme === 'night'));
  };
  const flip = () => {
    chosen = root.dataset.theme === 'night' ? 'day' : 'night';
    try { localStorage.setItem(KEY, chosen); } catch { /* only for this visit then */ }
    paint();
  };
  paint();
  document.addEventListener('DOMContentLoaded', paint);                 // the switch exists now
  light.addEventListener('change', paint);
  addEventListener('storage', e => { if (e.key === KEY) { chosen = e.newValue; paint(); } });       // another tab
  document.addEventListener('click', e => { if (e.target.closest('#theme')) flip(); });
  document.addEventListener('jobhunt:theme', flip);                     // from the command palette
})();

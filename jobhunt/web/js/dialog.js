// One modal at a time. `body` is HTML built by the caller (already escaped).
// Resolves with true (confirmed), false (cancelled); `onOk` may return false to keep it open.
import { esc } from './util.js';

export function dialog({ title, body, ok = 'OK', cancel = 'Cancel', onOk = null }) {
  document.querySelector('.modal-back')?.remove();
  const back = document.createElement('div');
  back.className = 'modal-back';
  back.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <h3>${esc(title)}</h3><div class="mbody">${body}</div>
      <div class="acts">${cancel ? `<button class="btn" data-m="cancel">${esc(cancel)}</button>` : ''}<button class="btn pri" data-m="ok">${esc(ok)}</button></div>
    </div>`;
  document.body.appendChild(back);
  back.querySelector('input,textarea,select,[data-m="ok"]')?.focus();
  return new Promise(resolve => {
    const close = value => { document.removeEventListener('keydown', onKey, true); back.remove(); resolve(value); };
    const onKey = e => { if (e.key === 'Escape') { e.stopPropagation(); close(false); } };
    document.addEventListener('keydown', onKey, true);
    back.addEventListener('click', async e => {
      if (e.target === back || e.target.dataset.m === 'cancel') return close(false);
      if (e.target.dataset.m !== 'ok') return;
      e.target.disabled = true;
      const keep = onOk ? (await onOk(back)) === false : false;
      if (keep) { e.target.disabled = false; return; }
      close(true);
    });
  });
}

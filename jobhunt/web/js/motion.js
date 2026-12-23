// The page's small movements: the glow and tilt under the pointer, the bar that hides, numbers that count up, confetti,
// and the sidebar's pin. All of it stops for a user whose system asks for reduced motion; nothing here changes data.
import { $, $$ } from './util.js';

const still = matchMedia('(prefers-reduced-motion: reduce)');
const mouse = matchMedia('(hover: hover) and (pointer: fine)');

// ---- hover: the glow follows the pointer; a job card also tilts towards it ----
const GLOW = '.card[data-lead],.stat,.kcard';
let lit = null;
const reset = el => ['--mx', '--my', '--rx', '--ry'].forEach(v => el.style.removeProperty(v));
document.addEventListener('pointermove', e => {
  if (!mouse.matches || e.pointerType !== 'mouse') return;
  const el = e.target.closest?.(GLOW) || null;
  if (lit && lit !== el) reset(lit);
  lit = el;
  if (!el) return;
  const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
  el.style.setProperty('--mx', `${(x * 100).toFixed(1)}%`);
  el.style.setProperty('--my', `${(y * 100).toFixed(1)}%`);
  if (still.matches || !el.classList.contains('card')) return;
  el.style.setProperty('--ry', `${((x - .5) * 7).toFixed(2)}deg`);
  el.style.setProperty('--rx', `${((.5 - y) * 6).toFixed(2)}deg`);
}, { passive: true });
document.documentElement.addEventListener('pointerleave', () => { if (lit) reset(lit); lit = null; });

// ---- the top bar leaves while you scroll down and is back at the first scroll up ----
let lastY = 0;
addEventListener('scroll', () => {
  const y = scrollY, d = y - lastY;
  if (Math.abs(d) < 6) return;
  lastY = y;
  document.body.classList.toggle('bar-away', d > 0 && y > 90 && !document.activeElement?.closest('.top'));
}, { passive: true });

// ---- the sidebar: a slim rail that opens under the pointer, or pinned open (this browser remembers it) ----
const PIN = 'jobhunt.sidebar-pinned';
function pin(on) {
  document.body.classList.toggle('side-pinned', on);
  const b = $('#side-pin');
  b.setAttribute('aria-pressed', String(on));
  b.title = on ? 'Let the sidebar shrink to icons' : 'Keep the sidebar open';
}
let pinned = false;
try { pinned = localStorage.getItem(PIN) === '1'; } catch { /* no storage: it starts slim */ }
pin(pinned);
$('#side-pin').addEventListener('click', () => {
  pinned = !pinned;
  pin(pinned);
  try { localStorage.setItem(PIN, pinned ? '1' : '0'); } catch { /* only for this visit then */ }
});

// ---- opening a page: its cards rise in, its numbers count up (never on a redraw) ----
let entering = null;
export function enter(main) {
  if (still.matches) return;
  main.classList.remove('enter');
  void main.offsetWidth;                                  // so the same class starts the animation again
  main.classList.add('enter');
  clearTimeout(entering);
  entering = setTimeout(() => main.classList.remove('enter'), 700);
  $$('.stat b', main).forEach(el => {
    const goal = Number(el.textContent), t0 = performance.now();
    if (!(goal > 0)) return;
    const tick = now => {
      const k = Math.min(1, Math.max(0, now - t0) / 550);
      el.textContent = Math.round(goal * (1 - (1 - k) ** 3));
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}

// ---- an application sent, an offer: worth a second of confetti ----
const INKS = ['#9cee69', '#6ec8ff', '#ffb86b', '#f2f2f2'];
export function celebrate(big = false) {
  if (still.matches) return;
  const c = document.createElement('canvas'), g = c.getContext('2d'), w = c.width = innerWidth, h = c.height = innerHeight;
  c.className = 'confetti';
  document.body.append(c);
  const bits = Array.from({ length: big ? 220 : 90 }, (_, i) => {
    const left = i % 2, a = (left ? -.32 : -.68) * Math.PI + (Math.random() - .5) * .7, v = h * (.7 + Math.random() * .85);
    return { x: left ? 0 : w, y: h, vx: Math.cos(a) * v, vy: Math.sin(a) * v, s: 5 + Math.random() * 6, r: Math.random() * 6, vr: (Math.random() - .5) * 14, ink: INKS[i % INKS.length] };
  });
  const life = big ? 2.6 : 1.7, t0 = performance.now();
  let last = t0;
  const tick = now => {
    const dt = Math.min(.04, (now - last) / 1000), t = (now - t0) / 1000;
    last = now;
    if (t > life) return c.remove();
    g.clearRect(0, 0, w, h);
    g.globalAlpha = Math.min(1, (life - t) * 2);
    for (const b of bits) {
      b.vy += h * 1.5 * dt; b.vx *= 1 - .9 * dt; b.x += b.vx * dt; b.y += b.vy * dt; b.r += b.vr * dt;
      g.save(); g.translate(b.x, b.y); g.rotate(b.r); g.scale(1, Math.cos(b.r * 1.7)); g.fillStyle = b.ink; g.fillRect(-b.s / 2, -b.s / 3, b.s, b.s * .66); g.restore();
    }
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

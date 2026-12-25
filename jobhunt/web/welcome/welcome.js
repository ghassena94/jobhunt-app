// The landing page: the Universe's own engine (../js/universe) with made-up jobs, flown by scrolling. Each section has a
// stop — what the camera looks at and from where — and the camera flies one curve through all of them. The text and the
// camera follow the same eased scroll position, so they move as one.
import { chart } from '../js/universe/themes.js';
import { FOCAL, aim, buildScene, eyeOf, move, orbitLine, project } from '../js/universe/scene.js';
import { FLOATS, ORBIT_POINTS, painter } from '../js/universe/gl.js';

const $ = s => document.querySelector(s);
const still = matchMedia('(prefers-reduced-motion: reduce)');
const mix = (a, b, k) => a + (b - a) * k;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const turnTo = (a, b) => a + Math.atan2(Math.sin(b - a), Math.cos(b - a));      // b, the short way round from a

// ---- the CV that changes with the job ----
const CVS = {
  data: { role: 'Working student, data analytics',
    bullets: ['Built a *dashboard* of contract deadlines for three teams', 'Cleaned the contract *data* with *Python* and documented the rules', 'Wrote *SQL* checks that find missing entries'],
    skills: '*SQL*, *Python*, Excel, Figma',
    changes: ['Moved the dashboard bullet to the top', 'Put SQL and Python first in the skills', 'Left out the poster bullet'] },
  design: { role: 'Working student, communication design',
    bullets: ['Designed *posters* and slides for the legal advice clinic', 'Asked visitors what confused them and drew a simpler *form*', 'Kept one *template* for all handouts of the clinic'],
    skills: '*Figma*, *InDesign*, *user interviews*, Excel',
    changes: ['Moved the poster bullet to the top', 'Put Figma and InDesign first in the skills', 'Left out the SQL bullet'] },
  law: { role: 'Working student, contract law',
    bullets: ['Checked supplier *contracts* against a list of clauses', 'Answered *data protection* requests with a lawyer', 'Explained forms to clients of the legal *advice* clinic'],
    skills: '*Contract law*, *legal research*, *GDPR basics*, Excel',
    changes: ['Moved the contracts bullet to the top', 'Put contract law first in the skills', 'Left out the dashboard bullet'] },
};
let chosen = 'data';
const marked = text => text.split('*').map((part, i) => i % 2 ? Object.assign(document.createElement('mark'), { textContent: part }) : part);
const items = list => list.map(text => { const li = document.createElement('li'); li.append(...marked(text)); return li; });
$('.pick').addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b || b.dataset.job === chosen) return;
  chosen = b.dataset.job;
  document.querySelectorAll('.pick button').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  const cv = CVS[chosen], paper = $('#paper');
  $('#role').textContent = cv.role;
  $('#bullets').replaceChildren(...items(cv.bullets));
  $('#skills').replaceChildren(...marked(cv.skills));
  $('#changes').replaceChildren(...items(cv.changes));
  paper.classList.remove('swap'); void paper.offsetWidth; paper.classList.add('swap');
  stale = true;
});

$('#copy').addEventListener('click', async e => {
  const b = e.currentTarget;
  try { await navigator.clipboard.writeText($('#cmd').textContent); b.textContent = 'Copied'; }
  catch { getSelection().selectAllChildren($('#cmd')); b.textContent = 'Selected'; }        // no clipboard: ready for Ctrl+C
  setTimeout(() => { b.textContent = 'Copy'; }, 1800);
});

const bar = () => $('header').classList.toggle('on', scrollY > 24);
addEventListener('scroll', bar, { passive: true });
bar();

// ---- the sky ----
// A made-up candidate with three targets: [key, name, its themes: [key, name, jobs]]. A theme's key also picks the paint of
// its planet (scene.js).
const TARGETS = [
  ['data', 'Data', [['data', 'Dashboards', 21], ['ai', 'Machine learning', 11], ['software', 'Data engineering', 8], ['research', 'Statistics', 3]]],
  ['design', 'Design', [['growth', 'Brand design', 17], ['product', 'UX research', 12], ['people', 'Illustration', 5], ['cloud', 'Motion design', 3]]],
  ['law', 'Law', [['sap', 'Contracts', 14], ['finance', 'Tax law', 9], ['security', 'Data protection', 6], ['consulting', 'Labour law', 3]]],
].map(([key, name, themes], color) => ({ key, name, color, themes: themes.map(([k, n, jobs]) => ({ key: k, name: n, jobs })) }));
const JOBS = TARGETS.flatMap((target, a) => target.themes.flatMap((theme, b) => Array.from({ length: theme.jobs }, (_, i) =>
  ({ id: (a * 4 + b) * 40 + i + 1, category: target.key, theme: theme.key, title: theme.name, alert_age: (i * 5 + a * 4 + b) % 30 }))));
const PLANET_OF = { data: 'data', design: 'growth', law: 'sap' };                    // the planet beside each made-up CV

const canvas = $('#sky'), sections = [...document.querySelectorAll('[data-stop]')];
let gl = null, stale = true;
try { gl = painter(canvas); } catch (e) { console.warn('No 3D sky:', e); }
if (gl) start(); else document.documentElement.classList.add('nogl');

function start() {
  const scene = buildScene(chart(JOBS, TARGETS)), planets = scene.flatMap(s => s.planets);
  const bodies = scene.flatMap(s => [s.sun, ...s.planets, ...s.planets.flatMap(p => p.moons)]);
  const data = new Float32Array(bodies.length * FLOATS), sunOf = Object.fromEntries(scene.map(s => [s.key, s.sun]));
  const planet = key => planets.find(p => p.key === key);
  gl.circles(planets.flatMap(p => orbitLine(sunOf[p.system], p, ORBIT_POINTS)));
  const lines = planets.map(p => [...sunOf[p.system].color, .2]);
  const labels = [...scene.map(s => s.sun), ...planets].map(body => {
    const el = document.createElement('span');
    el.textContent = body.name;
    if (body.kind === 'sun') { el.className = 'sun'; el.style.color = `rgb(${body.color.map(c => Math.round(c * 255))})`; }
    $('#names').append(el);
    return { el, body, w: el.offsetWidth, ink: 0 };
  });

  // A stop near a planet: from its lit side (`turn` away from its sun), `far` planet radii off, `x` and `y` where on the
  // page it stands (-1…1 from the middle, down is positive).
  const near = (p, turn, pitch, far, x, y) => {
    const sun = sunOf[p.system].pos;
    return { at: p.pos, yaw: Math.atan2(sun[0] - p.pos[0], sun[2] - p.pos[2]) + turn, pitch, dist: p.r * far, shift: [-x, y] };
  };
  // The right end of a section's text; a planet beside it, as large as the room there allows.
  const FEATURED = { hero: () => planet('data'), cv: () => planet(PLANET_OF[chosen]), track: () => planet('ai'), yours: () => planet('software'), launch: () => sunOf.law };
  const edgeOf = stop => stop === 'launch' ? 0 : sections.find(s => s.dataset.stop === stop).querySelector('.copy').getBoundingClientRect().right;
  function beside(p, turn, pitch, stop) {
    const from = edgeOf(stop), room = w - from, px = Math.min(room * .34, h * .31);
    return near(p, turn, pitch, FOCAL * h / 2 / px, (from + room * .54) * 2 / w - 1, .03);
  }
  const STOPS = {
    hero: slim => slim ? near(planet('data'), 1.3, .16, 9, .1, -.42) : beside(planet('data'), 1.3, .16, 'hero'),
    map: slim => {
      const a = aim(scene, '', slim ? w / h : 2);
      if (slim) return { ...a, yaw: .1, dist: a.dist * .8, shift: [0, .62] };
      const from = edgeOf('map'), room = w - from;                                 // the three systems in the room beside the text
      return { ...a, yaw: .1, dist: a.dist * Math.max(1, 1.25 * h / room), shift: [1 - (from + room * .52) * 2 / w, .05] };
    },
    cv: slim => near(planet(PLANET_OF[chosen]), 1.05, .22, 3.1, slim ? 0 : .1, slim ? .9 : 1.4),
    track: slim => near(planet('ai'), 1.2, .3, slim ? 9 : 7, .62, slim ? -.84 : -.5),
    yours: slim => slim ? near(planet('software'), 1.0, .3, 10, .2, -.7) : beside(planet('software'), 1.0, .3, 'yours'),
    launch: slim => near(sunOf.law, -2.2, .12, slim ? 5 : 3.6, 0, slim ? 1.15 : 1.3),                   // a sunrise
  };

  // A stop as a row of numbers, so that the flight can mix them: at (3), yaw, pitch, distance (log), shift (2).
  const YAW = 3, DIST = 5;
  const row = s => [...s.at, s.yaw, s.pitch, Math.log(s.dist), ...s.shift];
  const pose = r => ({ at: r.slice(0, 3), yaw: r[YAW], pitch: r[4], dist: Math.exp(r[DIST]), shift: r.slice(6) });

  // The camera at the scroll position `y`: a curve through the middle of every section. It slows down at a stop but never
  // stands still there, and it never changes speed or direction with a jerk.
  const turns = [];
  let cv = null;
  function fly(y, slim, dt) {
    const mid = h / 2 - scrollY, x = sections.map(s => { const r = s.getBoundingClientRect(); return r.top + r.height / 2 - mid; });
    const rows = sections.map(s => row(STOPS[s.dataset.stop](slim))), c = sections.findIndex(s => s.dataset.stop === 'cv');
    const e = !cv || still.matches ? 1 : 1 - Math.exp(-dt * 4);                      // another job chosen: glide to its planet
    cv = rows[c] = rows[c].map((v, n) => cv ? mix(cv[n], n === YAW ? turnTo(cv[n], v) : v, e) : v);
    const i = clamp(x.findLastIndex(v => v <= y), 0, x.length - 2), k = clamp((y - x[i]) / (x[i + 1] - x[i]), 0, 1);
    for (let n = 0; n < rows.length - 1; n++) {                                     // turn the short way round, and stay with it while it is in use
      let d = turnTo(rows[n][YAW], rows[n + 1][YAW]) - rows[n][YAW];
      if (turns[n] !== undefined && Math.abs(n - i) < 2) d += 2 * Math.PI * Math.round((turns[n] - d) / (2 * Math.PI));
      turns[n] = d;
      rows[n + 1][YAW] = rows[n][YAW] + d;
    }
    if (still.matches) return { i, k: Math.round(k), cam: pose(rows[i + Math.round(k)]) };
    const speed = (j, n) => n === DIST || j === 0 || j === rows.length - 1 ? 0 : (rows[j + 1][n] - rows[j - 1][n]) / (x[j + 1] - x[j - 1]) / 2;
    const k2 = k * k, k3 = k2 * k, span = x[i + 1] - x[i];
    const at = rows[i].map((a, n) => (2 * k3 - 3 * k2 + 1) * a + (3 * k2 - 2 * k3) * rows[i + 1][n]
      + (k3 - 2 * k2 + k) * span * speed(i, n) + (k3 - k2) * span * speed(i + 1, n));
    at[DIST] += Math.sin(k * Math.PI) ** 2 * .55;                                   // out a little on the way, so it never flies through a sun
    return { i, k, cam: pose(at) };
  }

  let t = 0, last = performance.now(), cam = null, skyY = null, shown = 0, eyeWas = null, sharp = 1.75, pace = .016, frames = 0, w = 0, h = 0, dpr = 1;
  const mouse = [0, 0], lean = [0, 0];
  let edge = 0, stars = [];                              // where the text ends, and the bodies of the two stops around the page
  addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { mouse[0] = e.clientX / innerWidth - .5; mouse[1] = e.clientY / innerHeight - .5; } }, { passive: true });
  addEventListener('scroll', () => { stale = true; }, { passive: true });
  addEventListener('resize', () => { stale = true; });
  canvas.addEventListener('webglcontextlost', () => { document.documentElement.classList.add('nogl'); });

  function look(dt) {
    skyY = skyY === null || still.matches ? scrollY : mix(skyY, scrollY, 1 - Math.exp(-dt * 14));   // soft also when the page jumps
    const slim = w <= 860, flight = fly(skyY, slim, dt), { i, k } = flight, j = i + 1;
    cam = flight.cam;
    edge = slim ? 0 : mix(edgeOf(sections[i].dataset.stop), edgeOf(sections[j].dataset.stop), k);
    stars = [[i, 1 - k], [j, k]].map(([n, part]) => [FEATURED[sections[n].dataset.stop]?.(), clamp(part * 3 - .5, 0, 1)]);
    lean.forEach((v, n) => { lean[n] = still.matches ? 0 : mix(v, mouse[n], 1 - Math.exp(-dt * 3)); });
    const map = sections.findIndex(s => s.dataset.stop === 'map');
    const names = clamp((.42 - (i === map ? k : i === map - 1 ? 1 - k : 1)) / .27, 0, 1);
    return shown = still.matches ? names : mix(shown, names, 1 - Math.exp(-dt * 10));   // how much of the names to show
  }

  function draw(dt, names) {
    const view = { ...cam, yaw: cam.yaw + lean[0] * .16, pitch: cam.pitch + lean[1] * .1, focal: FOCAL }, eye = eyeOf(view), seen = [];
    for (const b of bodies) { b.at = project(b.pos, eye, view, w, h); if (b.at.depth > .3) seen.push(b); }
    seen.sort((a, b) => b.at.depth - a.at.depth);
    seen.forEach((b, i) => {
      const at = i * FLOATS, px = b.r * b.at.unit;
      // nothing bright behind the words, and no sun that fills the page on the way past
      const own = Math.max(...stars.map(([body, part]) => body === b ? part : 0));
      const clear = Math.max(own, clamp((b.at.x - px * (b.kind === 'sun' ? 1.6 : 1.1) - edge) / 60 + (edge ? 0 : 99), 0, 1) * clamp(2 - px / (h * .16), 0, 1));
      if (b.kind === 'moon') {
        const sun = sunOf[b.planet.system], ink = sun.color, fresh = b.job.alert_age <= 7;
        data.set([...b.pos, Math.max(b.r, (fresh ? 1.25 : .8) / b.at.unit), ...ink, 2, ...ink, b.job.id % 89, ...sun.pos, fresh ? 1 : 0, clamp(1.2 - b.at.depth / 160, .4, 1) * clear], at);
      } else if (b.kind === 'planet') data.set([...b.pos, b.r, ...b.paint[0], 1, ...b.paint[1], b.seed, ...sunOf[b.system].pos, b.ring ? 1 : 0, clear], at);
      else data.set([...b.pos, b.r, ...b.color, 0, 0, 0, 0, 3, 0, 0, 0, 0, clear], at);
    });
    const speed = eyeWas && dt ? eye.E.map((v, n) => (v - eyeWas[n]) / dt) : [0, 0, 0], fast = Math.hypot(...speed), long = Math.min(.05, 5 / Math.max(fast, 1));
    eyeWas = eye.E;
    gl.draw({ eye, cam: view, t, dpr, lines, bodies: data, count: seen.length, way: speed.map(v => v * long), haste: still.matches ? 0 : clamp((fast - 6) / 60, 0, .6) });

    const taken = [];
    for (const label of labels) {
      const { el, body, w: wide } = label;
      const x = body.at.x - wide / 2, y = body.at.y + body.r * body.at.unit * (body.kind === 'sun' ? 1.5 : 1.15) + 4;
      const hidden = body.kind !== 'sun' && scene.some(s => Math.abs(s.sun.at.x - body.at.x) < wide / 2 + s.sun.r * s.sun.at.unit && Math.abs(s.sun.at.y - y - 8) < 10 + s.sun.r * s.sun.at.unit);
      const free = names > .01 && !hidden && body.at.depth > 1 && x > edge && !taken.some(r => x < r[0] + r[2] + 6 && x + wide + 6 > r[0] && Math.abs(y - r[1]) < 22);
      if (free) taken.push([x, y, wide]);
      label.ink = still.matches ? +free : mix(label.ink, +free, 1 - Math.exp(-dt * 10));     // a name fades, it does not blink
      el.style.opacity = (label.ink * names).toFixed(3);
      el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
    }
  }

  // A mouse wheel moves the page in steps. Glide to where it points instead, in the same frame that draws the sky. Touch,
  // keys, links and the scrollbar stay with the browser, and so does the wheel when the graphics card is too slow for this.
  let goal = null, pageY = 0;
  const letGo = () => { goal = null; };
  addEventListener('wheel', e => {
    if (still.matches || pace > .03 || e.ctrlKey || e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return letGo();
    e.preventDefault();
    if (goal === null) goal = pageY = scrollY;
    const step = e.deltaMode === 1 ? 32 : e.deltaMode === 2 ? innerHeight : 1;
    goal = clamp(goal + e.deltaY * step, 0, document.documentElement.scrollHeight - innerHeight);
  }, { passive: false });
  for (const type of ['keydown', 'pointerdown', 'click', 'resize']) addEventListener(type, letGo);
  function glide(dt) {
    if (goal === null) return;
    if (still.matches || Math.abs(scrollY - pageY) > 2) return letGo();              // something else moved the page
    pageY = mix(pageY, goal, 1 - Math.exp(-dt * 11));
    if (Math.abs(goal - pageY) < .4) pageY = goal;
    scrollTo({ top: pageY, behavior: 'instant' });
    if (pageY === goal) letGo();
  }

  move(scene, 0);
  requestAnimationFrame(function loop(now) {
    requestAnimationFrame(loop);
    const real = (now - last) / 1000, dt = clamp(real, .001, .05);
    last = now;
    glide(dt);
    w = canvas.clientWidth; h = canvas.clientHeight; dpr = Math.min(devicePixelRatio || 1, sharp);
    const W = Math.round(w * dpr), H = Math.round(h * dpr);
    if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; stale = true; }
    if (still.matches && !stale) return;
    stale = false;
    if (!still.matches) { t += dt; move(scene, t * .35); }
    draw(dt, look(dt));
    pace = mix(pace, Math.min(real, .2), .05);                                    // a slow graphics card gets fewer pixels
    if (pace > .034 && sharp > .75 && ++frames > 60) { sharp = Math.max(.75, sharp - .5); pace = .016; frames = 0; }
  });
}

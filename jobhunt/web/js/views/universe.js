// The Universe: the working jobs as a sky to fly through. A sun per Target, a planet per theme, a moon per job.
// At a planet (or "Latest jobs") distance is time: the newest jobs are right in front, older ones further out, and you
// fly to them. The address says where you are (#/universe/<target>/<theme>), so Back and a reload work.
import { esc, initials } from '../util.js';
import { chart, themeName } from '../universe/themes.js';
import { FOCAL, aim, buildScene, eyeOf, flyer, SKY_BODY, gateLine, move, orbitLine, plot, project, visit } from '../universe/scene.js';
import { FLOATS, ORBIT_POINTS, painter } from '../universe/gl.js';
import { inWindow, isApplied, state, targets, tone } from '../state.js';

const WINDOWS = [['7d', '7 days'], ['14d', '14 days'], ['30d', '30 days'], ['all', 'All']];
let since = '30d';                                   // this page's own window: the filters of All jobs stay as they are
let ui = null;                                       // the sky on the page: { root, scene, cam, … }; null when it is not shown
const still = matchMedia('(prefers-reduced-motion: reduce)');
const link = (...parts) => ['#/universe', ...parts.filter(Boolean)].join('/');
const jobsText = n => `${n} job${n === 1 ? '' : 's'}`;
const age = j => (j.alert_age <= 0 ? 'today' : j.alert_age === 1 ? 'yesterday' : `${j.alert_age} days ago`);
// By day the Sun is in the sky and every Target shines in the same daylight; by night the Moon, and each its own colour.
const isNight = () => document.documentElement.dataset.theme === 'night';
const DAYLIGHT = [.72, .87, 1], SILVER = [.93, .95, 1], HALO = [.55, .68, 1];
const SKY = '@sky', skyName = () => (isNight() ? 'The Moon' : 'The Sun');       // where it is reached: #/universe/@sky (no Target has an @)
const LATEST = 'latest';                            // the flight through all jobs of the Universe or of one system
const byAge = (a, b) => a.alert_age - b.alert_age || b.id - a.id;
const fresh = j => j.alert_age <= 7;

// ---- the panel, the path and the labels (plain HTML: usable with a keyboard, and without WebGL) ----------------
function jobRow(j) {
  return `<a class="ujob ${tone(j.category)}" href="#/lead/${j.id}/posting" data-moon="${j.id}">
    <span class="ava">${esc(initials(j.company))}</span>
    <span class="uwho"><b>${esc(j.title)}</b><span>${esc(j.company)}${j.location ? ' · ' + esc(j.location) : ''}</span>
      <span class="umeta">${fresh(j) ? '<i class="unew">new</i>' : ''}${esc(age(j))}${j.fit_score != null ? ` · fit ${esc(j.fit_score)}/100` : ''}${j.saved ? ' · 🔖 saved' : ''}${isApplied(j) ? ` · ✓ ${esc(j.application_status)}` : ''}</span></span></a>`;
}

function panelHtml() {
  const s = ui.systems.find(x => x.key === ui.system), p = s?.planets.find(x => x.key === ui.theme);
  if (ui.theme === LATEST) {
    const jobs = (s ? [s] : ui.systems).flatMap(x => x.planets.flatMap(q => q.jobs)).sort(byAge);
    return `<div class="uhead"><div><h2>Latest jobs</h2><p>${jobsText(jobs.length)} · ${s ? esc(s.name) : 'the whole Universe'}, newest first</p></div><span class="uhop"><button class="btn uhide" data-uni-list="0" title="Hide the list (L)" aria-label="Hide the list">✕</button></span></div>
      <div class="ulist">${jobs.map(jobRow).join('') || '<p class="note">Nothing here yet. Try a longer time window.</p>'}</div>`;
  }
  if (p) {
    const at = s.planets.indexOf(p), step = d => s.planets[(at + d + s.planets.length) % s.planets.length];
    const hop = (d, sign, name) => (s.planets.length > 1 ? `<a class="btn" href="${link(s.key, step(d).key)}" title="${name}: ${esc(step(d).name)}" aria-label="${name}: ${esc(step(d).name)}">${sign}</a>` : '');
    return `<div class="uhead"><div><h2>${esc(p.name)}</h2><p>${jobsText(p.jobs.length)} · ${esc(s.name)}</p></div><span class="uhop">${hop(-1, '‹', 'Previous planet')}${hop(1, '›', 'Next planet')}<button class="btn uhide" data-uni-list="0" title="Hide the list (L)" aria-label="Hide the list">✕</button></span></div>
      <div class="ulist">${p.jobs.map(jobRow).join('')}</div>`;
  }
  if (s) {
    const gone = ui.theme ? `<p class="note">No job about ${esc(themeName(targets().find(t => t.key === s.key), ui.theme))} in this time window.</p>` : '';
    return `<div class="uhead"><div><h2>${esc(s.name)}</h2><p>${jobsText(s.count)} on ${s.planets.length} planet${s.planets.length === 1 ? '' : 's'}</p></div></div>${gone}
      <div class="ulist">${s.planets.map(x => `<a class="uplanet ${tone(s.key)}" href="${link(s.key, x.key)}" data-planet="${esc(x.key)}"><b>${esc(x.name)}</b>
        <span>${x.jobs.some(fresh) ? `<i class="unew">${x.jobs.filter(fresh).length} new</i>` : ''}${x.jobs.length}</span></a>`).join('') || '<p class="note">Nothing here yet. Try a longer time window.</p>'}</div>`;
  }
  return `<div class="uhead"><div><h2>Universe</h2><p>${jobsText(ui.count)}</p></div></div>
    <div class="ulist">${ui.systems.map(x => `<a class="uplanet ${tone(x.key)}" href="${link(x.key)}"><b>${esc(x.name)}</b><span>${x.count}</span></a>`).join('')}</div>`;
}

function paint() {                                    // everything that is not the canvas
  const { root, system, theme } = ui, sky = theme === SKY, p = ui.systems.find(x => x.key === system)?.planets.find(x => x.key === theme);
  const path = [`<a href="${link()}">Universe</a>`, system ? `<a href="${link(system)}">${esc(ui.systems.find(x => x.key === system)?.name)}</a>` : '', p || theme === LATEST || sky ? `<span>${esc(p?.name || (sky ? skyName() : 'Latest jobs'))}</span>` : ''].filter(Boolean);
  root.querySelector('.upath').innerHTML = path.join('<i>›</i>');
  root.querySelector('.uwindow').innerHTML = WINDOWS.map(([v, label]) => `<button class="f ${since === v ? 'on' : ''}" data-uni-since="${v}" aria-pressed="${since === v}">${label}</button>`).join('');
  root.querySelector('.ucount').textContent = ui.count ? `${jobsText(ui.count)} · ${ui.systems.reduce((n, s) => n + s.planets.length, 0)} planets` : 'No jobs in this time window. Try a longer one.';
  const panel = root.querySelector('.upanel'), html = panelHtml(), y = panel.dataset.at === location.hash ? panel.querySelector('.ulist')?.scrollTop : 0;
  if (ui.panel !== html) { panel.innerHTML = html; ui.panel = html; if (y) panel.querySelector('.ulist').scrollTop = y; }
  panel.dataset.at = location.hash;
  const launch = root.querySelector('.ulaunch');
  launch.hidden = !!theme; launch.href = link(system, LATEST);
  const way = root.querySelector('.usky');
  way.hidden = !!theme || !ui.gl; way.innerHTML = isNight() ? '🌙<span> The Moon</span>' : '☀️<span> The Sun</span>'; way.setAttribute('aria-label', `Fly to ${skyName()}`);
  root.querySelector('.ufly').hidden = !ui.course;
  root.querySelector('.uhelp').textContent = ui.course ? 'Scroll or W / S to fly · A / D to steer · drag to look around · L for the list · Esc to go back' : 'Drag to turn · scroll to zoom · click to fly · Esc to go back';
  root.querySelector('.ulistbtn b').textContent = jobsText(ui.course?.stops.length || 0);
  panel.hidden = !system && (!theme || sky) && !!ui.gl;                  // over the whole Universe only the sky (without WebGL: the way in)
}

// On a flight the list leaves as soon as you move, so the sky has the whole window; the tab at the edge, the right edge
// itself or L bring it back, at the job you have reached.
function away(on) {
  if (!ui?.gl) return;
  on = on && !!ui.course;
  if (ui.away === on) return;
  const panel = ui.root.querySelector('.upanel');
  ui.away = on;
  ui.root.classList.toggle('away', on);
  panel.inert = on;
  if (on) ui.listed = null; else toNear('auto');
  wake();
}

function toNear(behavior) {                           // the list at the job you are at
  const row = ui.root.querySelector('.ujob.near'), list = ui.root.querySelector('.ulist');
  if (row) list.scrollTo({ top: row.offsetTop - list.offsetTop - 8, behavior: still.matches ? 'auto' : behavior });
}

function setLabels() {
  const box = ui.root.querySelector('.ulabels');
  box.innerHTML = '';
  ui.labels = [ui.orb, ...ui.scene.flatMap(s => [s.sun, ...s.planets])].map(body => {
    const a = document.createElement('a'), sun = body.kind === 'sun';
    a.className = `ulabel ${sun ? 'usun ' + tone(body.system) : ''}`;
    a.href = link(body.system, body.key);
    a.innerHTML = body === ui.orb ? `<b>${skyName()}</b>` : sun ? `<b>${esc(body.name)}</b><span>${jobsText(ui.scene.find(s => s.sun === body).count)}</span>` : `<b>${esc(body.name)}</b> <span>${body.jobs.length}</span>`;
    a.onfocus = () => { ui.held = body; wake(); };
    a.onblur = () => { ui.held = null; wake(); };
    box.append(a);
    return { a, body, w: a.offsetWidth, h: a.offsetHeight };
  }).sort((x, y) => (y.body.kind === 'sun') - (x.body.kind === 'sun') || (y.body.jobs?.length || 0) - (x.body.jobs?.length || 0));
}

// ---- the sky --------------------------------------------------------------------------------------------------
function load() {                                     // the jobs again: at the start, for another window, after a change
  const jobs = state.leads.filter(j => !j.hidden && !isApplied(j) && inWindow(j, since));   // jobs still to go for: not archived, not applied to
  ui.count = jobs.length;
  ui.systems = chart(jobs, targets());
  if (!ui.gl) return;
  const flown = new Map(ui.bodies?.filter(b => b.kind === 'moon').map(m => [m.job.id, m]) || []);
  ui.scene = buildScene(ui.systems);
  ui.bodies = ui.scene.flatMap(s => [s.sun, ...s.planets, ...s.planets.flatMap(p => p.moons)]);
  ui.moons = ui.bodies.filter(b => b.kind === 'moon');
  ui.moons.forEach(m => { const was = flown.get(m.job.id); if (was) { m.fly = was.fly; m.lane = was.lane; } });
  move(ui.scene, ui.orbit);
  ui.data = new Float32Array((ui.bodies.length + 2) * FLOATS);          // + the Sun and the Moon
  ui.hot = ui.listed = ui.held = null;
  setLabels();
  setCourse();
}

// The flight of this address: its jobs along a line, newest first — or none, over the Universe or a system.
function setCourse() {
  const { scene, system, theme } = ui, s = scene.find(x => x.key === system), planet = s?.planets.find(p => p.key === theme);
  const moons = theme === LATEST ? (s ? [s] : scene).flatMap(x => x.planets.flatMap(p => p.moons)) : planet?.moons || [];
  ui.course = moons.length ? plot(scene, moons, planet || s?.sun || null) : null;
  ui.along = Math.min(ui.along, ui.course?.end || 0);
  const gates = ui.course?.gates || [], end = ui.course?.end;
  ui.near = null;
  ui.root.querySelector('.umarks').innerHTML = end ? gates.map(g => [within(g.d - 5, 0, end) / end, g.name]).map(([at, name]) =>
    `<button data-uni-at="${at}" style="left:calc(8px + (100% - 16px) * ${at.toFixed(4)})" title="Fly to: ${esc(name)}" aria-label="Fly to: ${esc(name)}"></button>`).join('') : '';
  ui.gl.circles([...scene.flatMap(x => x.planets.flatMap(p => orbitLine(x.sun, p, ORBIT_POINTS))), ...gates.flatMap(g => gateLine(ui.course, g, ORBIT_POINTS))]);
  ui.root.querySelector('.ugates').innerHTML = gates.map(g => `<div>${esc(g.name)}</div>`).join('');
}

function goTo(system, theme) {
  const known = ui.systems.some(s => s.key === system) ? system : '', to = system === LATEST ? LATEST : system === SKY && ui.gl ? SKY : known && theme || '';
  const moved = ui.system !== known || ui.theme !== to;
  Object.assign(ui, { system: known, theme: to });
  if (moved && (to === SKY || ui.was === SKY)) ui.trip = 0;                // a long way: it sets off gently
  ui.was = to;
  if (moved) { Object.assign(ui, { zoom: 1, along: 0, x: 0, y: 0, back: 0, hot: null, listed: null, near: null }); if (ui.gl) setCourse(); away(false); }
  paint();
  wake();
}

const wake = () => { if (ui) ui.dirty = true; };
const up = () => { ui.rest = performance.now() + 500; if (ui.theme) location.hash = link(ui.system); else if (ui.system) location.hash = link(); };

function resize() {
  const { canvas, root } = ui, w = root.clientWidth, h = root.clientHeight, dpr = Math.min(devicePixelRatio || 1, ui.sharp);
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    ui.dirty = true;
  }
  Object.assign(ui, { w, h, dpr });
}

function pick() {                                      // what is under the pointer, the nearest of what can be chosen here
  const { mouse } = ui;
  if (!mouse || ui.drag?.far) return null;
  let best = null, score = 1;
  for (const b of [ui.orb, ...ui.bodies]) {
    if (b === ui.orb ? ui.course || ui.theme === SKY : b.kind === 'moon' ? !ui.course || b.fly < .6 : ui.course && b.system !== ui.system) continue;
    const q = b.at;
    if (!q || q.depth < .3) continue;
    const reach = Math.max(b.px * (b.kind === 'moon' ? 1.5 : 1.08), b.kind === 'moon' ? 11 : 15);
    const d = Math.hypot(q.x - mouse[0], q.y - mouse[1]) / reach;
    if (d >= 1) continue;
    const s = d * .5 + (b.kind === 'moon' ? 0 : b === ui.orb ? .5001 : .5);      // a moon before the planet it passes
    if (b.kind === 'moon' && q.depth > b.planet.at.depth && Math.hypot(q.x - b.planet.at.x, q.y - b.planet.at.y) < b.planet.px) continue;   // behind it
    if (s < score) { score = s; best = b; }
  }
  return best;
}

function tooltip(b) {
  const tip = ui.root.querySelector('.utip');
  if (b?.kind !== 'moon' || !ui.mouse) { tip.hidden = true; return; }
  if (ui.tipFor !== b.job.id || tip.hidden) {
    const j = b.job;
    tip.innerHTML = `<b>${esc(j.title)}</b><span>${esc(j.company)}${j.location ? ' · ' + esc(j.location) : ''}</span><span>${fresh(j) ? '<i class="unew">new</i>' : ''}last alert ${esc(age(j))}${j.fit_score != null ? ` · fit ${esc(j.fit_score)}/100` : ''}</span>`;
    tip.hidden = false;
    ui.tipFor = j.id;
  }
  const x = Math.min(ui.mouse[0] + 18, ui.w - tip.offsetWidth - 12), y = Math.min(ui.mouse[1] + 18, ui.h - tip.offsetHeight - 12);
  tip.style.transform = `translate(${x}px,${y}px)`;
}

function placeLabels() {
  const taken = [];
  for (const l of ui.labels) {
    const { body: b, a, w, h } = l, q = b.at, sun = b.kind === 'sun';
    const here = b === ui.hot || b === ui.held;
    let show = q.depth > .5 && q.x > -40 && q.x < ui.w + 40 && q.y > -20 && q.y < ui.h + 20;
    if (ui.course) show = false;                            // on a flight the jobs have the names
    else if (b === ui.orb) show &&= !ui.system && !ui.theme;
    else if (ui.system) show &&= b.system === ui.system && !sun;
    const x = q.x - w / 2, y = q.y + b.px * (sun ? 1.5 : b === ui.orb && !isNight() ? 1.4 : 1.12) + 5;
    if (show && !here && taken.some(r => x < r[0] + r[2] + 4 && x + w + 4 > r[0] && y < r[1] + r[3] && y + h > r[1])) show = false;
    if (show) taken.push([x, y, w, h]);
    a.classList.toggle('show', show || b === ui.held);
    a.classList.toggle('hot', here);
    a.tabIndex = !ui.course && (b === ui.orb ? !ui.system && !ui.theme : sun ? !ui.system : !ui.system || b.system === ui.system) ? 0 : -1;
    a.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
  }
}

// On a flight: the names of the nearest jobs ahead, the gates' names, the slider, and the row of the panel you are at.
function placeFlight() {
  const { root, course, eye, cam, w, h } = ui, box = root.querySelector('.ujobs');
  while (box.children.length < 9) box.append(document.createElement('div'));
  const right = w >= 824 && !ui.away ? w - 356 : w, flying = course ? course.stops.map(s => s.m).filter(m => m.fly > .9 && m.at.depth > .6) : [];
  const ahead = flying.filter(m => m.at.depth > 2.6 && m.at.depth < 34).sort((a, b) => (b === ui.hot) - (a === ui.hot) || a.at.depth - b.at.depth);
  const balls = [...flying, ...(course ? ui.bodies.filter(b => b.kind !== 'moon' && b.at.depth > .6) : []), ...ui.orbs].filter(b => b.px > 9), taken = [], shown = [];
  const hits = (r, self) => taken.some(t => r[0] < t[0] + t[2] && r[0] + r[2] > t[0] && r[1] < t[1] + t[3] && r[1] + r[3] > t[1])
    || balls.some(b => b !== self && Math.hypot(within(b.at.x, r[0], r[0] + r[2]) - b.at.x, within(b.at.y, r[1], r[1] + r[3]) - b.at.y) < b.px);
  for (const m of ahead) {
    if (shown.length === box.children.length) break;
    // under its moon, else above it, else beside it — first where it was a moment ago, so it does not hop about
    const { x, y } = m.at, r = m.px * 1.25 + 5, sides = [[x - 95, y + r], [x - 95, y - r - 50], [x + r, y - 25], [x - r - 190, y - 25]];
    const order = [m.side || 0, 0, 1, 2, 3];
    const side = order.find(i => { const [l, t] = sides[i]; return l > 4 && l < right - 194 && t > 56 && t < h - 140 && (m === ui.hot || !hits([l, t, 190, 50], m)); });
    if (side === undefined) continue;
    m.side = side;
    taken.push([...sides[side], 190, 50]);
    shown.push([m, ...sides[side]]);
  }
  // a job keeps its own label while it is in sight, so a name fades in and out instead of jumping
  const free = [...box.children].filter(el => !shown.some(([m]) => String(m.job.id) === el.dataset.job));
  for (const el of free) el.style.opacity = 0;
  for (const [m, x, y] of shown) {
    const id = String(m.job.id);
    let el = [...box.children].find(e => e.dataset.job === id);
    if (!el) { el = free.pop(); el.dataset.job = id; el.innerHTML = `<b>${esc(m.job.title)}</b><span>${esc(m.job.company)} · ${esc(age(m.job))}</span>`; }
    el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px)`;
    el.style.opacity = m === ui.hot ? 1 : Math.min(1, Math.max(.4, 1.25 - m.at.depth / 32));
  }
  if (!course) return;
  root.querySelectorAll('.ugates div').forEach((el, i) => {
    const q = project(course.gates[i].top, eye, cam, w, h), show = q.depth > 3 && q.depth < 75 && q.y > 56 && q.x < right;
    el.style.opacity = show ? Math.min(1, 1.3 - q.depth / 70) : 0;
    el.style.transform = `translate(calc(${q.x.toFixed(1)}px - 50%),${(q.y - 22).toFixed(1)}px)`;
  });
  const next = (course.stops.find(s => s.d > ui.along + 3.5) || course.stops.at(-1)).m, slide = root.querySelector('.ufly input');
  slide.value = course.end ? ui.along / course.end * 1000 : 0;
  if (ui.near === next) return;
  ui.near = next;
  root.querySelector('.ufly b').textContent = age(next.job);
  slide.setAttribute('aria-valuetext', `last alert ${age(next.job)}`);
  root.querySelector('.ujob.near')?.classList.remove('near');
  root.querySelector(`.ujob[data-moon="${next.job.id}"]`)?.classList.add('near');
  if (!root.querySelector('.upanel:is(:hover,:focus-within)')) toNear('smooth');
}

const mixTo = (a, b, k) => a + (b - a) * k;
const within = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

// Forward (back when negative) on the course; pulling back at its start leaves for the map.
function fly(d) {
  const was = ui.along;
  ui.along = within(was + d, 0, ui.course.end);
  if (ui.along !== was) away(true);
  ui.back = d < 0 && was === 0 ? ui.back - d : 0;
  if (ui.back > 9) { ui.back = 0; up(); }
  wake();
}

const KEYS = { w: [0, 1], arrowup: [0, 1], s: [0, -1], arrowdown: [0, -1], a: [-1, 0], arrowleft: [-1, 0], d: [1, 0], arrowright: [1, 0] };

function step(dt) {
  const { cam, scene, course } = ui, before = Math.log(cam.dist), place = [ui.system, ui.theme, course?.yaw.toFixed(3)].join('/');
  ui.trip = Math.min(1, ui.trip + dt / 2.2);
  const k = still.matches ? 1 : 1 - Math.exp(-dt * 3.4 * ui.trip ** 1.5);
  const sky = ui.theme === SKY, goal = course ? { dist: .5, pitch: course.pitch } : sky ? visit() : aim(scene, ui.system, ui.w / ui.h);
  if (ui.place !== place) {                                                              // arriving: look the right way, the short way round
    const turn = course || sky ? (course || goal).yaw - ui.yaw : ui.system ? .55 : 0;
    ui.yaw += course || sky ? Math.atan2(Math.sin(turn), Math.cos(turn)) : turn;
    ui.pitch = goal.pitch; ui.place = place;
  }
  if (course && ui.keys.size) {
    const v = dt * (ui.fast ? 34 : 13);
    for (const key of ui.keys) { ui.x = within(ui.x + KEYS[key][0] * v * .5, -7, 7); if (KEYS[key][1]) ui.along = within(ui.along + KEYS[key][1] * v, 0, course.end); }
  }
  ui.slow = mixTo(ui.slow, ui.hot || ui.held ? .04 : 1, 1 - Math.exp(-dt * 6));          // the sky waits while you aim
  if (!still.matches) { ui.t += dt * (course ? 1 : ui.slow); if (!course) ui.orbit += dt * ui.slow; }        // no orbiting during a flight
  const on = new Set(course?.stops.map(s => s.m)), hop = still.matches ? 1 : dt / .9;
  const dusk = isNight() ? 1 : 0;
  let changing = ui.dusk !== dusk;
  if (ui.night !== dusk) { ui.night = dusk; ui.labels.find(l => l.body === ui.orb).a.innerHTML = `<b>${skyName()}</b>`; paint(); }
  ui.dusk = still.matches ? dusk : within(ui.dusk + (dusk ? 1 : -1) * dt / 1.4, 0, 1);
  for (const m of ui.moons) { const to = on.has(m) ? 1 : 0; if (m.fly !== to) { m.fly = within(m.fly + Math.sign(to - m.fly) * hop, 0, 1); changing = true; } }
  move(scene, ui.orbit);
  const at = course ? flyer(course, ui.along, ui.x, ui.y) : goal.at, dist = course ? goal.dist : goal.dist * ui.zoom;
  const gap = Math.hypot(...cam.at.map((v, i) => v - at[i]));
  cam.at = cam.at.map((v, i) => mixTo(v, at[i], k));
  cam.dist = Math.exp(mixTo(before, Math.log(dist), k));
  if (!still.matches && !course && !ui.drag && !ui.hot) ui.yaw += dt * .012;
  cam.yaw = mixTo(cam.yaw, ui.yaw, k); cam.pitch = mixTo(cam.pitch, ui.pitch, k);
  const narrow = ui.w < 824, panel = !!(ui.system || ui.theme) && !sky && !ui.away, shift = [panel && !narrow ? 356 / ui.w : 0, panel && narrow ? -.42 : 0];
  cam.shift = cam.shift.map((v, i) => mixTo(v, shift[i], k));
  const speed = Math.max(Math.abs(Math.log(cam.dist) - before) / dt * .35, course ? gap * k / dt / 70 : 0);
  ui.rush = mixTo(ui.rush, still.matches ? 0 : Math.min(1, speed), 1 - Math.exp(-dt * 8));
  cam.focal = FOCAL * (1 - .26 * ui.rush);                                                 // the view widens at speed
  return changing || ui.keys.size > 0 || gap > .01 || Math.abs(Math.log(cam.dist / dist)) + Math.abs(cam.yaw - ui.yaw) + Math.abs(cam.pitch - ui.pitch) + Math.abs(cam.shift[0] - shift[0]) > .002;
}

function draw() {
  const { cam, scene, course, w, h, data } = ui, eye = ui.eye = eyeOf(cam), seen = [];
  for (const b of ui.bodies) {
    b.at = project(b.pos, eye, cam, w, h);
    b.px = b.r * b.at.unit;
    if (b.at.depth > .6) seen.push(b);
  }
  // the Sun and the Moon share a place: one goes down as the other comes up
  const ease = ui.dusk * ui.dusk * (3 - 2 * ui.dusk), place = b => { b.at = project(b.pos, eye, cam, w, h); b.px = b.r * b.at.unit; return b; };
  let heat;
  place(ui.orb);
  ui.orbs = [];
  for (const [orb, k] of [['sun', 1 - ease], ['moon', ease]]) {
    const b = place({ kind: 'orb', orb, k, r: ui.orb.r * (.5 + .5 * k) * (ui.orb === ui.hot ? 1.03 : 1), pos: ui.orb.pos.map((v, i) => v - (i === 1 ? (1 - k) * ui.orb.r * 2 : 0)) });
    if (k < .01 || b.at.depth < b.r) continue;
    seen.push(b);
    if (orb === 'sun') { heat = [b.at.x / w * 2 - 1, 1 - b.at.y / h * 2, b.px / h * 2, k]; b.px *= 1.3; }      // with its fire: no job's name is written over it
    ui.orbs.push(b);
  }
  const shine = s => s.sun.color.map((v, i) => mixTo(DAYLIGHT[i], v, ease));
  // how the camera itself moves, for the dust that streaks past
  const speed = ui.eyeWas ? eye.E.map((v, i) => (v - ui.eyeWas[i]) / ui.dt) : [0, 0, 0], pace = Math.hypot(...speed), long = Math.min(.05, 5 / Math.max(pace, 1));
  ui.eyeWas = eye.E;
  const lamp = eye.E.map((v, i) => v + (eye.U[i] * 6 - eye.R[i] * 7));
  ui.hot = pick() || ui.listed;
  // the far ones first; the moon of the row you point at last, so it shows even behind a planet
  seen.sort((a, b) => (a === ui.listed) - (b === ui.listed) || b.at.depth - a.at.depth);
  seen.forEach((b, i) => {
    if (b.kind === 'orb') {
      const lit = b.pos.map((v, k) => v - eye.R[k] * .75 * b.r + eye.U[k] * .45 * b.r + eye.D[k] * .55 * b.r);        // the Moon shows its lit side, with a slice of night
      data.set(b.orb === 'sun' ? [...b.pos, b.r, 1, 1, 1, 4, 0, 0, 0, 0, 0, 0, 0, 0, b.k] : [...b.pos, b.r, ...SILVER, 3, ...HALO, 0, ...lit, 0, b.k], i * FLOATS);
      return;
    }
    const system = scene.find(s => s.key === (b.system || b.planet.system)), sun = system.sun, hot = b === ui.hot;
    if (b.kind === 'moon') {
      const j = b.job, r = Math.max(b.r * (hot ? 1.25 : 1), (fresh(j) ? 1.25 : .8) * (1 + b.fly) / b.at.unit);
      const marks = b.fly > .5 ? (j.saved ? 2 : 0) + (isApplied(j) ? 4 : 0) + (hot ? 8 : 0) : 0;
      const far = within(1.2 - b.at.depth / 110, .35, 1) * within((b.at.depth - .6) / 1.6, 0, 1);                       // dim far away, gone as you pass
      const ink = shine(system);
      data.set([...b.pos, r, ...ink, 2, ...ink, j.id % 89, ...(b.fly > .5 ? lamp : sun.pos), (fresh(j) ? 1 : 0) + marks, mixTo(course ? .15 : ui.system && b.planet.system !== ui.system ? .35 : .55, hot ? 1 : far, b.fly)], i * FLOATS);
    } else if (b.kind === 'planet') {
      data.set([...b.pos, b.r * (hot && !course ? 1.1 : 1), ...b.paint[0], 1, ...b.paint[1], b.seed, ...sun.pos, b.ring ? 1 : 0, 1], i * FLOATS);
    } else data.set([...b.pos, b.r * (hot ? 1.05 : 1), ...shine(system), 0, 0, 0, 0, 3, 0, 0, 0, 0, 1], i * FLOATS);
  });
  // (a job on the course is lit from over your shoulder, so its colour shows)
  const lines = [...scene.flatMap(s => s.planets.map(p => [...shine(s), p === ui.hot ? .6 : course ? .07 : ui.system === s.key ? .26 : .15])),
                 ...(course?.gates || []).map(g => [.61, .93, .41, within(.75 - project(g.pos, eye, cam, w, h).depth / 90, .08, .6)])];
  ui.gl.draw({ eye, cam, t: ui.t, dpr: ui.dpr, lines, bodies: data, count: seen.length, heat,
               way: speed.map(v => v * long), haste: still.matches ? 0 : course ? within((pace - 2) / 28, 0, .75) : ui.rush * .6 });
  placeLabels();
  placeFlight();
  tooltip(ui.hot);
  ui.canvas.style.cursor = ui.drag?.far ? 'grabbing' : ui.hot ? 'pointer' : 'grab';
  ui.root.querySelector('.ujob.hot')?.classList.remove('hot');
  if (ui.hot?.kind === 'moon' && ui.mouse) ui.root.querySelector(`.ujob[data-moon="${ui.hot.job.id}"]`)?.classList.add('hot');
}

function loop(mine, now) {
  if (ui !== mine) return;
  if (!mine.root.isConnected) { mine.gl.free(); ui = null; return; }        // another page is shown
  requestAnimationFrame(n => loop(mine, n));
  if (document.body.classList.contains('lead-open')) { mine.last = now; return; }    // under a job page: nothing to draw
  const real = (now - mine.last) / 1000, dt = Math.min(.05, Math.max(.001, real));
  mine.last = now;
  resize();
  mine.dt = dt;
  const moving = step(dt);
  if (still.matches && !moving && !mine.dirty) return;                       // (step() sees a switch of day and night)
  mine.dirty = false;
  draw();
  mine.pace = mixTo(mine.pace, Math.min(real, .2), .05);                      // a slow graphics card gets fewer pixels
  if (mine.pace > .034 && mine.sharp > .75 && ++mine.frames > 60) { mine.sharp = Math.max(.75, mine.sharp - .5); mine.pace = .016; mine.frames = 0; }
}

// ---- the pointer ----------------------------------------------------------------------------------------------
function listen() {
  const { canvas, root } = ui, fingers = new Map();
  const at = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  const spread = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
  const zoomBy = f => {
    if (ui.course) return fly(-Math.log(f) * 22);                              // on a flight: in is forward, into the past
    ui.zoom = Math.min(1.9, Math.max(.4, ui.zoom * f));
    if (ui.zoom >= 1.75 && (ui.system || ui.theme)) up();                                  // far enough out: one level up
    else if (ui.zoom <= .55 && ui.hot && ui.hot.kind !== 'moon' && !(ui.hot.system === ui.system && (ui.hot.key || '') === ui.theme)) location.hash = link(ui.hot.system, ui.hot.key);
    wake();
  };
  canvas.addEventListener('pointerdown', e => {
    canvas.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId, at(e));
    ui.mouse = at(e); ui.drag = { from: at(e), last: at(e), far: fingers.size > 1 };
    wake();
  });
  canvas.addEventListener('pointermove', e => {
    const p = at(e);
    if (fingers.size > 1 && fingers.has(e.pointerId)) {
      const was = spread(); fingers.set(e.pointerId, p);
      return zoomBy(was / Math.max(1, spread()));
    }
    ui.mouse = p;
    if (ui.away && !ui.drag && e.pointerType === 'mouse' && p[0] > ui.w - 8) away(false);
    const d = ui.drag;
    if (d) {
      d.far ||= Math.hypot(p[0] - d.from[0], p[1] - d.from[1]) > 5;
      if (d.far) { away(true); const turn = ui.course ? -.45 : 1; ui.yaw -= (p[0] - d.last[0]) * .006 * turn; ui.pitch = within(ui.pitch + (p[1] - d.last[1]) * .005 * turn, -1.2, 1.45); }
      d.last = p;
    }
    wake();
  });
  const end = e => {
    fingers.delete(e.pointerId);
    const click = ui.drag && !ui.drag.far && e.type === 'pointerup';
    if (!fingers.size) ui.drag = null;
    if (click) {
      const b = pick();
      if (b?.kind === 'moon') location.hash = `#/lead/${b.job.id}/posting`;
      else if (b) location.hash = link(b.system, b.key);
    }
    if (e.pointerType !== 'mouse') ui.mouse = null;
    wake();
  };
  canvas.addEventListener('pointerup', end);
  canvas.addEventListener('pointercancel', end);
  canvas.addEventListener('pointerleave', () => { ui.mouse = null; wake(); });
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    if (performance.now() < ui.rest) { ui.rest = Math.max(ui.rest, performance.now() + 120); return; }      // one long scroll leaves one level, not two
    zoomBy(Math.exp(within(e.deltaY, -60, 60) * .0032));
  }, { passive: false });
  root.querySelector('.ufly input').addEventListener('input', e => { if (ui.course) { ui.along = e.target.value / 1000 * ui.course.end; away(true); wake(); } });
  // a row of the panel shows its moon or its planet in the sky
  const show = e => {
    const row = e.target.closest('[data-moon],[data-planet]');
    ui.listed = !row ? null : row.dataset.moon ? ui.bodies.find(b => b.kind === 'moon' && String(b.job.id) === row.dataset.moon)
      : ui.bodies.find(b => b.kind === 'planet' && b.system === ui.system && b.key === row.dataset.planet);
    wake();
  };
  const panel = root.querySelector('.upanel');
  panel.addEventListener('pointerover', show);
  panel.addEventListener('focusin', show);
  panel.addEventListener('pointerleave', () => { ui.listed = null; wake(); });
  panel.addEventListener('focusout', () => { ui.listed = null; wake(); });
  canvas.addEventListener('webglcontextlost', () => { const r = root; if (ui?.root === r) { ui = null; r.classList.add('nogl'); r.remove(); document.dispatchEvent(new Event('jobhunt:leads')); } });
}

document.addEventListener('click', e => {
  const b = e.target.closest?.('[data-uni-since],[data-uni-at],[data-uni-list]');
  if (!b || !ui) return;
  if (b.dataset.uniAt) { ui.along = b.dataset.uniAt * ui.course.end; away(true); return wake(); }
  if (b.dataset.uniList) {
    away(b.dataset.uniList === '0');
    return ui.root.querySelector(ui.away ? '.ulistbtn' : '.uhide')?.focus({ preventScroll: true });
  }
  since = b.dataset.uniSince;
  load(); goTo(ui.system, ui.theme);                 // the sun you are at may be gone in this window
  ui.root.querySelector(`[data-uni-since="${since}"]`).focus();
});
const onFlight = e => ui?.gl && ui.course && ui.root.isConnected && !e.metaKey && !e.ctrlKey && !e.altKey
  && !document.body.classList.contains('lead-open') && !document.querySelector('.modal-back,.pal-back') && !e.target.closest?.('input,textarea,select,.side');
document.addEventListener('keydown', e => {
  if (e.key.toLowerCase() === 'l' && !e.repeat && onFlight(e)) return away(!ui.away);
  if (KEYS[e.key.toLowerCase()] && onFlight(e)) { e.preventDefault(); ui.keys.add(e.key.toLowerCase()); away(true); ui.fast = e.shiftKey; return wake(); }
  if (e.key !== 'Escape' || e.defaultPrevented || !ui?.root.isConnected || document.body.classList.contains('lead-open')) return;
  up();
});
document.addEventListener('keyup', e => { ui?.keys.delete(e.key.toLowerCase()); if (ui) ui.fast = e.shiftKey; });
addEventListener('blur', () => ui?.keys.clear());

export function renderUniverse(main, system = '', theme = '') {
  if (ui && main.contains(ui.root)) {                   // already here: fly there, with the jobs as they are now
    const jobs = state.leads;
    if (ui.leads !== jobs || ui.stamp !== stamp()) { ui.leads = jobs; ui.stamp = stamp(); ui.listed = null; load(); }
    return goTo(system, theme);
  }
  main.innerHTML = `<div class="uni"><canvas aria-hidden="true"></canvas><div class="ulabels"></div><div class="ugates" aria-hidden="true"></div><div class="ujobs" aria-hidden="true"></div>
    <div class="ubar"><button class="burger" id="burger" aria-label="Menu">☰</button><nav class="upath" aria-label="Where you are"></nav><span class="ucount"></span><a class="btn ulaunch">🚀 Fly through the latest jobs</a><a class="btn ulaunch usky" href="${link(SKY)}"></a><div class="fgroup uwindow" role="group" aria-label="Last alert"></div></div>
    <aside class="upanel" aria-label="Jobs here"></aside>
    <button class="ulistbtn" data-uni-list="1" title="Show the list (L)"><i>‹</i><b></b></button>
    <div class="ufly" hidden><span>Now</span><span class="uslide"><span class="umarks"></span><input type="range" min="0" max="1000" value="0" aria-label="How far back in time"></span><b></b></div>
    <div class="ulegend"><span><i class="l-new"></i>new this week</span><span><i class="l-saved"></i>saved</span><span class="uhelp"></span></div>
    <div class="utip" hidden></div></div>`;
  const root = main.querySelector('.uni'), canvas = root.querySelector('canvas');
  let gl = null;
  try { gl = painter(canvas); } catch (e) { console.warn('Universe: the sky cannot be drawn', e); }
  ui = { root, canvas, gl, leads: state.leads, stamp: stamp(), t: 40, orbit: 40, rush: 0, along: 0, x: 0, y: 0, back: 0, rest: 0, keys: new Set(), course: null, near: null, away: false, dt: .016, eyeWas: null, slow: 1, dusk: isNight() ? 1 : 0, night: isNight() ? 1 : 0, trip: 1, was: '', orbs: [], orb: { kind: 'orb', system: SKY, ...SKY_BODY }, zoom: 1, sharp: 2, pace: .016, frames: 0, last: performance.now(), dirty: true,
         yaw: .35, pitch: .5, place: '/', system: '', theme: '', scene: null, hot: null, listed: null, held: null, mouse: null, drag: null,
         cam: { at: [0, 0, 0], dist: 330, yaw: -.55, pitch: 1.0, shift: [0, 0], focal: FOCAL } };
  root.classList.toggle('nogl', !gl);
  load();
  goTo(system, theme);
  if (!gl) return;
  listen();
  requestAnimationFrame(n => loop(ui, n));
}

// Changes when a job the sky shows changes (saved, applied, archived), so a redraw of the page alone keeps the scene.
const stamp = () => state.leads.reduce((n, j) => (n * 33 + j.id * 8 + (j.saved ? 1 : 0) + (j.hidden ? 2 : 0) + (isApplied(j) ? 4 : 0)) % 2147483647, state.leads.length);

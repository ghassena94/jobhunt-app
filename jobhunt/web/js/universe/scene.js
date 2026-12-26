// Where everything in the Universe is: suns, planets on their orbits, the jobs as moons, and the camera. No DOM, no GL.
// A place, a tilt and a colour for each of the five Targets (`color` 0–4), and the last for the jobs outside them.
const SUN_AT = [[-42, 2, 10], [2, 5, -34], [42, -3, 6], [0, -4, 52], [62, 4, -52], [-60, 3, -52]];
const TILT = [[.10, .16], [-.08, .10], [.14, -.10], [-.12, -.08], [.08, .12], [-.10, .14]];
const SUN_COLOR = [[.61, .93, .41], [.43, .78, 1], [1, .72, .42], [.78, .64, 1], [1, .61, .72], [.24, .25, .28]];
const PAINT = {                      // two colours per theme: the planet's land and sea, or its cloud bands
  ai: [[.62, .38, .95], [.16, .10, .42]], data: [[.25, .72, .90], [.05, .20, .42]], software: [[.42, .80, .45], [.06, .24, .30]],
  automation: [[.95, .62, .28], [.42, .16, .10]], cloud: [[.86, .91, .97], [.30, .45, .66]], sap: [[.96, .80, .38], [.52, .30, .10]],
  security: [[.90, .33, .33], [.28, .07, .12]], finance: [[.72, .84, .52], [.20, .32, .16]], growth: [[.98, .50, .66], [.42, .10, .30]],
  product: [[.40, .88, .78], [.07, .28, .32]], consulting: [[.82, .68, .54], [.34, .22, .18]], people: [[.98, .66, .56], [.46, .18, .24]], operations: [[.58, .72, .82], [.18, .26, .34]],
  research: [[.72, .74, .96], [.20, .20, .46]],
  other: [[.62, .62, .66], [.24, .24, .28]],
};
const TAU = Math.PI * 2;
const rnd = n => { const x = Math.sin(n * 12.9898 + 4.137) * 43758.5453; return x - Math.floor(x); };   // the same for the same job
const text = s => [...s].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 9973, 7);

// A circle of radius r, tipped over: every orbit is one of these.
const onOrbit = (c, r, a, [tx, tz]) => {
  const x = Math.cos(a), z = Math.sin(a);
  return [c[0] + r * x, c[1] + r * (x * tx + z * tz), c[2] + r * z];
};

// The paint of a theme: its own when it is one of the known ones, else one nobody else around this sun has.
function painter(planets) {
  const free = Object.keys(PAINT).filter(k => k !== 'other' && !planets.some(p => p.key === k));
  return key => PAINT[key] || PAINT[free.splice(text(key) % free.length, 1)[0]] || PAINT.other;
}

// The Sun (day mode) and the Moon (night mode) have one place in the middle of the Targets, or above the only one there is.
export function middle(scene) {
  if (scene.length !== 1) return { pos: [0, 1, -3], r: 6.5 };
  const [{ sun, reach }] = scene;
  return { pos: [sun.pos[0] - reach * .7, sun.pos[1] + reach * .55, sun.pos[2] - reach * .3], r: reach * .15 };
}

// Whether a flight along this course stays clear of a body.
export function clearOf(course, { pos, r }) {
  const to = pos.map((v, i) => v - course.base[i]), d = Math.max(0, to.reduce((n, v, i) => n + v * course.F[i], 0));
  return Math.hypot(...to.map((v, i) => v - course.F[i] * d)) > r + 9;
}

export function buildScene(systems) {
  return systems.map(s => {
    const si = s.color, paint = painter(s.planets);
    const sun = { kind: 'sun', system: s.key, name: s.name, pos: SUN_AT[si], r: 2.6 + Math.min(1.6, Math.sqrt(s.count) * .09), color: SUN_COLOR[si] };
    let orbit = sun.r + 2.2;
    // the biggest planets go on the outer orbits, where there is room
    const planets = [...s.planets].sort((a, b) => a.jobs.length - b.jobs.length).map((p, i) => {
      const r = .55 + Math.min(1.7, Math.sqrt(p.jobs.length) * .17), seed = text(s.key + p.key);
      orbit += r + 1.05;
      const planet = { kind: 'planet', system: s.key, key: p.key, name: p.name, jobs: p.jobs, r, orbit, seed: seed % 97,
                       phase: i * 2.4 + si, speed: .22 / Math.sqrt(orbit), tilt: TILT[si], paint: paint(p.key),
                       ring: p.jobs.length > 3 && p === s.planets[0], pos: [0, 0, 0] };
      orbit += r;
      let band = 0, slot = 0;
      planet.moons = p.jobs.map(job => {
        const room = 9 + band * 6;
        const a = (slot + rnd(job.id) * .5) / room * TAU + band;
        const moon = { kind: 'moon', job, planet, band: 1.75 + band * .42, phase: a, speed: .16 / (1 + band * .45),
                       tilt: [(rnd(job.id + .3) - .5) * .7, (rnd(job.id + .7) - .5) * .7], size: .062 + rnd(job.id + .1) * .022, fly: 0, lane: null, r: 0, pos: [0, 0, 0] };
        if (++slot >= room) { slot = 0; band++; }
        return moon;
      });
      return planet;
    });
    return { key: s.key, name: s.name, slot: si, count: s.count, sun, planets, reach: Math.max(orbit, 9) };
  });
}

// `m.fly`: 0 — the job circles its planet; 1 — it stands on the course (`plot`), between the two on the way.
export function move(scene, t) {
  for (const s of scene) for (const p of s.planets) {
    p.pos = onOrbit(s.sun.pos, p.orbit, p.phase + p.speed * t, p.tilt);
    for (const m of p.moons) {
      const home = onOrbit(p.pos, p.r * m.band * .62, m.phase + m.speed * t, m.tilt), k = m.lane ? m.fly * m.fly * (3 - 2 * m.fly) : 0;
      m.pos = k ? home.map((v, i) => v + (m.lane[i] - v) * k) : home;
      m.r = p.r * m.size * (1 - k) + (.2 + m.size * 2) * k;
    }
  }
}

// ---- The course: distance is time. The jobs stand along a line into deep space, the newest nearest to where the
// flight starts, the oldest at its far end; gates mark how long ago. ----
const GATES = [[7, '1 week ago'], [14, '2 weeks ago'], [30, '1 month ago'], [60, '2 months ago'], [90, '3 months ago'], [180, '6 months ago'], [365, '1 year ago']];
const FIRST = 9, GATE_R = 6.4;
const along = (c, d) => c.base.map((v, i) => v + c.F[i] * d);

// Where on the course each job stands (its distance from the start): in order of age, a gap for the days between two.
export function distances(moons) {
  const list = [...moons].sort((a, b) => a.job.alert_age - b.job.alert_age || b.job.id - a.job.id), gates = [];
  let d = FIRST, before = 0;
  const stops = list.map((m, i) => {
    const age = Math.max(0, m.job.alert_age);
    if (i) d += .85 + Math.min(7, (age - before) * 1.1);
    const gate = GATES.filter(([days]) => age > days && (i === 0 || before <= days)).pop();
    if (gate) { gates.push({ d: d + (i ? .6 : -1.5), name: gate[1] }); d += i ? 2 : 0; }
    before = age;
    return { m, d };
  });
  return { stops, gates, end: d };
}

// `at`: a planet, a sun, or null for a flight above all systems. Sets every job's place (`m.lane`).
export function plot(scene, moons, at) {
  const sun = at && scene.find(s => s.key === at.system).sun;
  const yaw = !at ? .3 : at === sun ? .5 : daylight(sun, at), pitch = at ? -.2 : -.05;
  const { R, U, D } = eyeOf({ yaw, pitch, dist: 1, at: [0, 0, 0] }), F = D.map(v => -v);
  // the planet (or the sun) passes on the left, a little way in
  const ahead = at ? 13 + at.r * 3.4 : 0, side = at ? at.r + 4.4 : 0;
  const base = at ? at.pos.map((v, i) => v - F[i] * ahead + R[i] * side + U[i] * .4) : [18, 17, 62];
  const course = { base, F, R, U, yaw, pitch };
  const { stops, gates, end } = distances(moons);
  stops.forEach(({ m, d }, i) => {                       // a loose spiral around the way, never on it
    const a = 2.4 + i * 2.39996, r = (1.5 + rnd(m.job.id + .9) * 2.5) * Math.min(1, .4 + d / 30);     // the newest close to the middle
    m.lane = along(course, d).map((v, k) => v + R[k] * Math.cos(a) * r * 1.25 + U[k] * Math.sin(a) * r * .8);
    m.d = d;
  });
  return { ...course, stops, end: Math.max(0, end - FIRST), gates: gates.map(g => ({ ...g, pos: along(course, g.d), top: along(course, g.d).map((v, i) => v + U[i] * GATE_R) })) };
}

export const gateLine = (c, g, n) => Array.from({ length: n }, (_, i) => {
  const a = i / n * TAU;
  return g.pos.map((v, k) => v + (c.R[k] * Math.cos(a) + c.U[k] * Math.sin(a)) * GATE_R);
}).flat();

// Where the flyer is: `d` along the course, `x` and `y` beside it.
export const flyer = (c, d, x, y) => along(c, d).map((v, i) => v + c.R[i] * x + c.U[i] * y);

// The orbit of a planet as a closed line of `n` points.
export const orbitLine = (sun, p, n) => Array.from({ length: n }, (_, i) => onOrbit(sun.pos, p.orbit, i / n * TAU, p.tilt)).flat();

// What the camera looks at over the whole Universe or one system, and from how far.
export function aim(scene, system, aspect) {
  const s = scene.find(x => x.key === system), wide = Math.max(1, 1.5 / aspect);       // a narrow window needs more distance
  if (s) return { at: s.sun.pos, dist: s.reach * 2.7 * wide, pitch: .55 };
  if (scene.length === 1) return aim(scene, scene[0].key, aspect);
  if (scene.every(x => x.slot < 3) && scene.length === 3) return { at: [3, -3, -2], dist: 132 * wide, pitch: .58 };
  const span = i => { const v = scene.map(x => x.sun.pos[i]); return [Math.min(...v), Math.max(...v)]; };      // the middle of the suns there are
  const [x, z] = [span(0), span(2)], half = Math.max((x[1] - x[0]) / 2, (z[1] - z[0]) / 2) + 24;
  return { at: [(x[0] + x[1]) / 2, -3, (z[0] + z[1]) / 2 + 2], dist: half * 1.8 * wide, pitch: .62 };
}

// The angle to look at a planet from: its lit side, with a slice of night.
const daylight = (sun, p) => Math.atan2(sun.pos[0] - p.pos[0], sun.pos[2] - p.pos[2]) + .95;

export const FOCAL = 1 / Math.tan(Math.PI / 8);               // 45° up and down

// The camera's axes and eye from what it looks at, its angles and its distance.
export function eyeOf(cam) {
  const sy = Math.sin(cam.yaw), cy = Math.cos(cam.yaw), sp = Math.sin(cam.pitch), cp = Math.cos(cam.pitch);
  const D = [sy * cp, sp, cy * cp];
  return { R: [cy, 0, -sy], U: [-sy * sp, cp, -cy * sp], D, E: cam.at.map((v, i) => v + D[i] * cam.dist) };
}

// A point of the world on the page: x and y in pixels, its depth, and the pixels one unit measures there.
export function project(pos, eye, cam, w, h) {
  const d = [pos[0] - eye.E[0], pos[1] - eye.E[1], pos[2] - eye.E[2]];
  const dot = a => a[0] * d[0] + a[1] * d[1] + a[2] * d[2];
  const depth = -dot(eye.D);
  const unit = cam.focal * h / 2 / depth;
  return { x: w / 2 * (1 - cam.shift[0]) + dot(eye.R) * unit, y: h / 2 * (1 + cam.shift[1]) - dot(eye.U) * unit, depth, unit };
}

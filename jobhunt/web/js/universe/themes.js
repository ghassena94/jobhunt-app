// The Universe's map of the jobs, without any drawing: Target → theme → jobs. Pure, so node can test it. Which Target and
// theme a job has is the server's answer (`category` and `theme`, jobhunt/targets.py).
export const OTHER = 'other';
export const OTHER_SLOT = 5;          // the colour and the place of the sun of the jobs outside the Targets
export const themeName = (target, key) => target?.themes.find(t => t.key === key)?.name || 'Other roles';
const MOST_PLANETS = 9;               // per system, "Other roles" included: more would not fit around one sun

// → [{ key, name, color, count, planets: [{ key, name, jobs }] }]: a system per Target, and "Other jobs" when there are any
// (without Targets it is "All jobs", the only one). Planets biggest first. The smallest themes of a full system join
// "Other roles", so every job has exactly one place.
export function chart(jobs, targets) {
  const known = new Set(targets.map(t => t.key)), outside = jobs.some(j => !known.has(j.category));
  const systems = targets.map(t => ({ ...t, mine: jobs.filter(j => j.category === t.key) })).sort((a, b) => a.color - b.color);
  if (!targets.length) systems.push({ key: OTHER, name: 'All jobs', color: 0, mine: jobs });
  else if (outside) systems.push({ key: OTHER, name: 'Other jobs', color: OTHER_SLOT, mine: jobs.filter(j => !known.has(j.category)) });
  return systems.map(({ key, name, color, themes: own, mine }) => {
    const byTheme = new Map();
    for (const j of mine) {
      const theme = own?.some(t => t.key === j.theme) ? j.theme : OTHER;
      if (!byTheme.has(theme)) byTheme.set(theme, []);
      byTheme.get(theme).push(j);
    }
    const other = byTheme.get(OTHER) || [];
    byTheme.delete(OTHER);
    const themes = [...byTheme].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
    const full = themes.length + (other.length ? 1 : 0) > MOST_PLANETS;
    const kept = full ? themes.slice(0, MOST_PLANETS - 1) : themes;
    const rest = [...other, ...themes.slice(kept.length).flatMap(([, list]) => list)];
    if (rest.length) kept.push([OTHER, rest]);
    const newest = (a, b) => a.alert_age - b.alert_age || b.id - a.id;
    return { key, name, color, count: mine.length, planets: kept.map(([theme, list]) => ({ key: theme, name: themeName({ themes: own || [] }, theme), jobs: [...list].sort(newest) })) };
  });
}

// The Universe's map of the jobs, without any drawing: category → theme → jobs. Pure, so node can test it.
// A Theme is read from the job's title (keywords, no AI): the first rule that matches wins, so the narrow ones come first.
export const THEMES = [
  ['sap', 'SAP & ERP', /\b(sap|s\/4|erp|odoo|salesforce|dynamics)\b/],
  ['security', 'Security & Risk', /secur|sicherheit|cyber|audit|compliance|governance|\brisk|risiko|datenschutz|privacy/],
  ['ai', 'AI & Machine Learning', /\b(ai|ki|ml|llms?|genai|mlops|nlp)\b|machine learning|deep learning|intelligenz|artificial|computer vision|\bagent(s|ic|en)?\b/],
  ['automation', 'Automation & Processes', /automati|n8n|workflow|proze(ss|ß)|process/],
  ['data', 'Data & Analytics', /\bdata|daten|analy[ts]|\bbi\b|business intelligence|reporting|statisti/],
  ['cloud', 'Cloud & IT Operations', /cloud|devops|infrastru|\bplatform|plattform|\bsystem|administrat|support|service.?desk|netzwerk|network|\bsre\b/],
  ['software', 'Software Development', /software|develop(er|ment)|entwickl|engineer|backend|frontend|full.?stack|\bweb\b|\bapps?\b|mobile|python|java|testing|\bqa\b|quality assurance/],
  ['finance', 'Finance & Controlling', /financ|finanz|controlling|account|buchhalt|rechnung|pricing|m&a|\btax\b|steuer|treasury|invest/],
  ['growth', 'Sales & Marketing', /sales|vertrieb|marketing|growth|\bgtm\b|go.to.market|customer|kunden|commerce|content|media/],
  ['product', 'Product & Projects', /product|produkt|proje[ck]t|\bpmo\b|innovation|\bux\b|design/],
  ['people', 'People & HR', /\bhr\b|human resources|recruit|talent|payroll|personal(wesen|abteilung)|staffing/],
  ['consulting', 'Consulting & Transformation', /consult|berat|advisory|transformation|digitali[sz]|strateg/],
  ['research', 'Research & Science', /research|forsch|wissenschaft|science|hilfskraft|\bhiwi\b|student assistant|robot|quantum|simulation|labor\b/],
  ['cloud', 'Cloud & IT Operations', /\b(it|iot|tech)\b/],                             // only "IT" and nothing narrower
  ['operations', 'Operations & Office', /operation|supply|logisti|einkauf|purchas|inventory|zoll|versand|office|assist|admin|aushilfe|founder|quality|qualität|management/],
];
export const OTHER = 'other';
const NAMES = { ...Object.fromEntries(THEMES.map(([key, name]) => [key, name])), [OTHER]: 'Other roles' };
export const themeName = key => NAMES[key] || NAMES[OTHER];

export function themeOf(job) {
  const title = String(job.title || '').toLowerCase();
  return THEMES.find(([, , rule]) => rule.test(title))?.[0] || OTHER;
}

export const SYSTEMS = ['technical', 'hybrid', 'business'];
const MOST_PLANETS = 9;              // per system, "Other roles" included: more would not fit around one sun

// → [{ key, count, planets: [{ key, name, jobs }] }], the three systems always, planets biggest first. The smallest
// themes of a full system join "Other roles", so every job has exactly one place.
export function chart(jobs) {
  return SYSTEMS.map(key => {
    const mine = jobs.filter(j => (SYSTEMS.includes(j.category) ? j.category : 'hybrid') === key);
    const byTheme = new Map();
    for (const j of mine) {
      const theme = themeOf(j);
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
    return { key, count: mine.length, planets: kept.map(([theme, list]) => ({ key: theme, name: themeName(theme), jobs: [...list].sort(newest) })) };
  });
}

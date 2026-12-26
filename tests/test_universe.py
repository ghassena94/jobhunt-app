"""The Universe page's map, run in node: every job has one place, and on a flight the newest job is the nearest."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobhunt.targets import FORMER_CATEGORIES, theme_of

WEB = Path(__file__).parent.parent / "jobhunt" / "web" / "js" / "universe"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def node(script: str, data):
    head = f"import * as T from {json.dumps((WEB / 'themes.js').as_uri())};import * as S from {json.dumps((WEB / 'scene.js').as_uri())};const data={json.dumps(data)}, targets={json.dumps(TARGETS)};"
    run = subprocess.run(["node", "--input-type=module", "-e", f"{head}console.log(JSON.stringify((() => {{{script}}})()))"],
                         capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


TARGETS = [t.model_dump() for t in FORMER_CATEGORIES]


def job(id_, title="Werkstudent Data Analytics", category="hybrid", age=0):
    return {"id": id_, "title": title, "category": category, "theme": theme_of(title, FORMER_CATEGORIES[0]), "alert_age": age}


@pytest.mark.parametrize("title, theme", [
    ("Werkstudent KI-Entwicklung (m/w/d)", "ai"), ("Working Student Data Engineering", "data"),
    ("Werkstudent Softwareentwicklung", "software"), ("Werkstudent SAP Prozesse", "sap"),
    ("Werkstudent IT-Support", "cloud"), ("Werkstudent Recruiting", "people"),
    ("Werkstudent Einkauf", "operations"), ("Werkstudent (m/w/d)", "other"),
    ("Working Student Email Marketing", "growth"),             # "ai" only as a word of its own
    ("Werkstudent Marketing Agentur", "growth"), ("Werkstudent Social Media Agentur", "growth"), ("Working Student Agentic Systems", "ai"),
    ("Werkstudent Collaboration Tools", "other"), ("Werkstudent Laborassistenz", "operations"), ("Werkstudent Forschungslabor", "research"),
    ("Working Student Databricks", "data"), ("Werkstudent Datawarehouse", "data"), ("Werkstudent Systemplanung", "cloud"),
    ("Working Student JavaScript", "software"), ("Werkstudent Riskmanagement", "security"),       # as the patterns before Targets read them
])
def test_the_theme_is_read_from_the_title(title, theme):
    assert job(1, title)["theme"] == theme


def test_every_job_is_on_exactly_one_planet_also_when_a_system_has_too_many_themes():
    titles = ["SAP", "Security", "AI", "Workflow", "Data", "Cloud", "Software", "Finance", "Sales", "Produkt", "HR", "Beratung", "Forschung", "Einkauf", "x"]
    jobs = [job(i, t, "technical") for i, t in enumerate(titles, 1)] + [job(99, category="unheard of")]
    systems = node("return T.chart(data, targets).map(s => ({key: s.key, count: s.count, planets: s.planets.map(p => p.jobs.map(j => j.id))}))", jobs)
    assert [s["key"] for s in systems] == ["technical", "hybrid", "business", "other"]          # as in the sky: by colour
    assert len(systems[0]["planets"]) == 9
    assert sorted(i for s in systems for p in s["planets"] for i in p) == [*range(1, 16), 99]
    assert systems[2] == {"key": "business", "count": 0, "planets": []}


def test_without_targets_every_job_is_under_one_sun():
    systems = node("return T.chart(data, []).map(s => [s.key, s.name, s.color, s.count, s.planets.map(p => p.name)])", [job(1), job(2, category="other")])
    assert systems == [["other", "All jobs", 0, 2, ["Other roles"]]]
    assert node("return T.chart(data, targets).map(s => s.key)", []) == ["technical", "hybrid", "business"]      # no "Other jobs" when there are none


def test_five_targets_and_the_other_jobs_have_their_own_places_and_planets_of_their_own_paint():
    sky = node("""const own = [0, 1, 2, 3, 4].map(color => ({key: 't' + color, name: 'T' + color, color, themes: 'abcdefgh'.split('').map(k => ({key: 'theme-' + k, name: k}))}));
      const jobs = own.flatMap((t, i) => t.themes.map((x, k) => ({id: i * 10 + k, category: t.key, theme: x.key, alert_age: 0}))).concat([{id: 99, category: 'gone', alert_age: 0}]);
      const scene = S.buildScene(T.chart(jobs, own));
      return scene.map(s => ({at: s.sun.pos, reach: s.reach, color: s.sun.color, paints: s.planets.map(p => String(p.paint))}))""", None)
    assert len(sky) == 6 and len({str(s["color"]) for s in sky}) == 6
    assert all(len(set(s["paints"])) == len(s["paints"]) for s in sky)
    for i, a in enumerate(sky):
        for b in sky[i + 1:]:
            assert sum((x - y) ** 2 for x, y in zip(a["at"], b["at"])) ** .5 > a["reach"] + b["reach"]


def test_the_orbits_of_three_full_targets_never_cross_on_the_page_from_any_side():
    gaps = node("""const own = [0, 1, 2].map(color => ({key: 't' + color, name: 'T' + color, color, themes: [...'abcdefgh'].map(k => ({key: 'theme-' + k, name: k}))}));
      const jobs = own.flatMap((t, i) => t.themes.flatMap((x, k) => Array.from({length: 2 + k * 3}, (_, n) => ({id: i * 1000 + k * 100 + n, category: t.key, theme: x.key, alert_age: 0}))));
      const scene = S.buildScene(T.chart(jobs, own)), a = S.aim(scene, '', 1.6);
      return Array.from({length: 24}, (_, n) => {
        const cam = {...a, yaw: n / 24 * 2 * Math.PI, shift: [0, 0], focal: S.FOCAL}, eye = S.eyeOf(cam);
        const rings = scene.map(s => { const o = S.orbitLine(s.sun, s.planets.at(-1), 64); return Array.from({length: 64}, (_, i) => S.project(o.slice(i * 3, i * 3 + 3), eye, cam, 1600, 1000)); });
        return Math.min(...rings.flatMap((p, i) => rings.slice(i + 1).flatMap(q => p.flatMap(u => q.map(v => Math.hypot(u.x - v.x, u.y - v.y))))));
      })""", None)
    assert min(gaps) > 20


FLIGHT = """const scene = S.buildScene(T.chart(data, targets)); S.move(scene, 40);
  const p = scene[1].planets[0], c = S.plot(scene, p.moons, p); const start = S.flyer(c, 0, 0, 0);
  return {jobs: c.stops.map(s => [s.m.job.id, s.d]), end: c.end, gates: c.gates.map(g => [g.name, g.d])}"""


def test_on_a_flight_the_newest_job_is_nearest_and_the_gates_stand_between_the_ages():
    flight = node(FLIGHT, [job(1, age=40), job(2, age=0), job(3, age=9), job(4, age=8), job(5, age=0)])
    order, far = zip(*flight["jobs"])
    assert order == (5, 2, 4, 3, 1)
    assert list(far) == sorted(far) and len(set(far)) == 5
    at = dict(flight["jobs"])
    gates = dict(flight["gates"])
    assert list(gates) == ["1 week ago", "1 month ago"]
    assert at[2] < gates["1 week ago"] < at[4] and at[3] < gates["1 month ago"] < at[1]


def test_a_flight_with_one_old_job_starts_right_before_it():
    flight = node(FLIGHT, [job(1, age=200)])
    assert flight["end"] == 0 and flight["gates"][0][0] == "6 months ago"


def test_the_sun_or_moon_is_far_behind_the_targets_and_grows_on_the_way_to_it():
    jobs = [job(i, category=c, age=i * 3) for i, c in enumerate(["technical", "hybrid", "business"] * 60)]
    out = node("""const scene = S.buildScene(T.chart(data, targets)), body = S.SKY_BODY, far = (a, b) => Math.hypot(...a.map((v, i) => v - b[i]));
      S.move(scene, 40);
      const page = cam => { const c = { shift: [0, 0], focal: S.FOCAL, ...cam }, q = S.project(body.pos, S.eyeOf(c), c, 1600, 1000); return { ...q, px: body.r * q.unit }; };
      const there = S.visit(), way = scene.flatMap(s => s.planets).map(p => [p.moons, p]).concat([[scene.flatMap(s => s.planets.flatMap(p => p.moons)), null]])
        .map(([moons, at]) => { const c = S.plot(scene, moons, at); return Math.min(...Array.from({ length: 200 }, (_, i) => far(S.flyer(c, c.end * i / 199, 0, 0), body.pos))) - body.r; });
      return { gap: Math.min(...scene.map(s => far(s.sun.pos, body.pos) - s.reach - body.r)), biggest: body.r / Math.max(...scene.map(s => s.sun.r)), way: Math.min(...way),
               over: page({ ...S.aim(scene, '', 1.6), yaw: .35 }), there: page(there), close: page({ ...there, dist: there.dist * .5 }) };""", jobs)
    assert out["gap"] > 200 and out["biggest"] > 10 and out["way"] > 60            # and no flight through the jobs touches it
    assert 0 < out["over"]["x"] < 1600 and 0 < out["over"]["y"] < 1000             # in sight when the page opens
    assert out["over"]["px"] * 2 < out["there"]["px"] < out["close"]["px"] / 1.9
    assert round(out["there"]["x"]) == 800

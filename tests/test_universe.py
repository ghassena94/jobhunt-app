"""The Universe page's map, run in node: every job has one place, and on a flight the newest job is the nearest."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).parent.parent / "jobhunt" / "web" / "js" / "universe"
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def node(script: str, data):
    head = f"import * as T from {json.dumps((WEB / 'themes.js').as_uri())};import * as S from {json.dumps((WEB / 'scene.js').as_uri())};const data={json.dumps(data)};"
    run = subprocess.run(["node", "--input-type=module", "-e", f"{head}console.log(JSON.stringify((() => {{{script}}})()))"],
                         capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def job(id_, title="Werkstudent Data Analytics", category="hybrid", age=0):
    return {"id": id_, "title": title, "category": category, "alert_age": age}


@pytest.mark.parametrize("title, theme", [
    ("Werkstudent KI-Entwicklung (m/w/d)", "ai"), ("Working Student Data Engineering", "data"),
    ("Werkstudent Softwareentwicklung", "software"), ("Werkstudent SAP Prozesse", "sap"),
    ("Werkstudent IT-Support", "cloud"), ("Werkstudent Recruiting", "people"),
    ("Werkstudent Einkauf", "operations"), ("Werkstudent (m/w/d)", "other"),
    ("Working Student Email Marketing", "growth"),             # "ai" only as a word of its own
])
def test_the_theme_is_read_from_the_title(title, theme):
    assert node("return data.map(T.themeOf)", [job(1, title)]) == [theme]


def test_every_job_is_on_exactly_one_planet_also_when_a_system_has_too_many_themes():
    titles = ["SAP", "Security", "AI", "Workflow", "Data", "Cloud", "Software", "Finance", "Sales", "Produkt", "HR", "Beratung", "Forschung", "Einkauf", "x"]
    jobs = [job(i, t, "technical") for i, t in enumerate(titles, 1)] + [job(99, category="unheard of")]
    systems = node("return T.chart(data).map(s => ({key: s.key, count: s.count, planets: s.planets.map(p => p.jobs.map(j => j.id))}))", jobs)
    assert [s["key"] for s in systems] == ["technical", "hybrid", "business"]
    assert len(systems[0]["planets"]) == 9
    assert sorted(i for s in systems for p in s["planets"] for i in p) == [*range(1, 16), 99]
    assert systems[2] == {"key": "business", "count": 0, "planets": []}


FLIGHT = """const scene = S.buildScene(T.chart(data)); S.move(scene, 40);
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

"""Past projects: what is written up already — in the bank, on a CV of any job, in a draft — goes into the CV of
another job word for word, without an AI request."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jobhunt.pastprojects import collect, rank
from tests.helpers import (CAR, CAR_ID, GERMAN_ID, GERMAN_PROJECT, HABIT, SECTION, TRIAGE, add_job, bank_bytes, counted, draft_of,
                           make_cv, northwind, project_from_chat, start, version_of)

LOCAL = {"op": "add_entry", "section": "projects", "section_title": "AI Projects", "title": "Tram Delay Map",
         "right": "Data Engineering", "bullets": ["Built a map of tram delays with **PostGIS** and Leaflet.", "Tested it with pytest."]}


def past(client, lead_id) -> dict:
    r = client.get(f"/api/leads/{lead_id}/past-projects")
    assert r.status_code == 200, r.text
    return r.json()


def named(client, lead_id, title) -> dict:
    return next(p for p in past(client, lead_id)["projects"] if p["title"] == title)


def tick(project, *bullets, wording=0) -> dict:
    w = project["wordings"][wording]
    return {"wording": w["id"], "bullets": list(bullets) or list(range(len(w["bullets"])))}


def choose(client, version, *ticks, keep):
    return client.post(f"/api/cv-versions/{version['id']}/past-projects", json={"projects": list(ticks), "keep": list(keep)})


def add(client, version, *ticks, replaces=()):
    """What the page sends when the projects of the CV stay ticked, but for `replaces`."""
    return choose(client, version, *ticks, keep=[i for i in projects_in(version) if i not in replaces])


def added(client, version, *ticks, replaces=()) -> dict:
    r = add(client, version, *ticks, replaces=replaces)
    assert r.status_code == 200, r.text
    return version_of(client, r.json()["version_id"])


def projects_in(version) -> list[str]:
    return [p["entry_id"] for p in version["project_entries"]]


def printed(version, entry_id) -> list[str]:
    return next([b["text"] for b in e["bullets"]] for e in version["draft"]["entries"] if e["entry_id"] == entry_id)


def heading(version, entry_id) -> dict:
    return next(c for c in version["draft"]["cv_entries"] if c["entry_id"] == entry_id)


def with_local_project(client, lead_id) -> dict:
    v1 = make_cv(client, lead_id, language="en")
    r = client.post(f"/api/cv-versions/{v1['id']}/edit", json=LOCAL)
    assert r.status_code == 200, r.text
    return version_of(client, r.json()["version_id"])


def test_a_project_of_one_cv_goes_into_the_cv_of_another_job(client, deps, cv_repo):
    provider = counted(deps)
    with_local_project(client, northwind(client))
    other = add_job(client, "Contoso")["id"]
    v1 = make_cv(client, other, language="en")
    asked, bank = len(provider.requests), bank_bytes(cv_repo)
    tram = named(client, other, "Tram Delay Map")
    assert (tram["in_bank"], tram["planned"], tram["wordings"][0]["source"]) == (False, False, "cv")

    v2 = added(client, v1, tick(tram, 0))                                  # one of its two bullets

    assert projects_in(v2) == [TRIAGE, HABIT, "cv-tram-delay-map"]
    assert printed(v2, "cv-tram-delay-map") == [LOCAL["bullets"][0]]
    assert (heading(v2, "cv-tram-delay-map")["right"], heading(v2, "cv-tram-delay-map")["section_title"]) == ("Data Engineering", "AI Projects")
    assert "Put in “Tram Delay Map”" in v2["outcome"]["applied"][0]
    assert "Tram Delay Map" in client.get(f"/api/cv-versions/{v2['id']}/tex").text
    assert len(provider.requests) == asked and bank_bytes(cv_repo) == bank
    assert projects_in(version_of(client, v1["id"])) == [TRIAGE, HABIT]


def test_it_takes_the_place_of_another_project(client, deps):
    with_local_project(client, northwind(client))
    other = add_job(client, "Contoso")["id"]
    v1 = make_cv(client, other, language="en")
    v2 = added(client, v1, tick(named(client, other, "Tram Delay Map")), replaces=[TRIAGE])
    assert projects_in(v2) == ["cv-tram-delay-map", HABIT]                  # where the other one stood
    assert v2["outcome"]["applied"][0].startswith("Replaced “Helpdesk Triage Agent” with “Tram Delay Map”")


def test_a_project_the_cv_has_is_never_printed_twice(client, deps):
    lead_id = northwind(client)
    v2 = with_local_project(client, lead_id)
    tram = named(client, lead_id, "Tram Delay Map")
    r = add(client, v2, tick(tram))
    assert r.status_code == 409 and r.json()["error"]["code"] == "entry_refused"
    v3 = added(client, v2, tick(tram, 1))                                  # another choice of bullets replaces the old one
    assert projects_in(v3) == projects_in(v2) and printed(v3, "cv-tram-delay-map") == [LOCAL["bullets"][1]]


def test_wrong_ticks_change_nothing(client, deps):
    lead_id = northwind(client)
    v2 = with_local_project(client, lead_id)
    tram, triage = named(client, lead_id, "Tram Delay Map"), named(client, lead_id, "Helpdesk Triage Agent")
    for ticks, keep, status in (([{"wording": "nope", "bullets": [0]}], [], 409), ([{**tick(tram), "bullets": [9]}], [], 409),
                                ([tick(tram, 0), tick(tram, 1)], [], 422), ([tick(triage)], ["no-such-entry"], 409),
                                ([], projects_in(v2), 409)):                # nothing changed: no new version
        assert choose(client, v2, *ticks, keep=keep).status_code == status
    assert len(client.get(f"/api/leads/{lead_id}").json()["versions"]) == 2


def test_ticked_before_the_first_cv_it_is_printed_as_ticked(client, deps):
    provider = counted(deps)
    with_local_project(client, northwind(client))
    other = add_job(client, "Contoso")["id"]
    habit = named(client, other, "Habit-Learning Assistant Plugin")
    before = len(provider.requests)

    version = make_cv(client, other, language="en", projects=[tick(named(client, other, "Tram Delay Map")), tick(habit)])

    assert len(provider.requests) == before + 1                             # the one request of every CV
    assert "<chosen_projects>" in provider.requests[-1].user and "Tram Delay Map" in provider.requests[-1].user
    assert projects_in(version) == ["cv-tram-delay-map", HABIT]             # the ticked ones and no other
    assert "Left out, because you did not tick it: “Helpdesk Triage Agent”." in version["outcome"]["applied"]
    assert printed(version, "cv-tram-delay-map") == LOCAL["bullets"]
    assert printed(version, HABIT) == habit["wordings"][0]["bullets"]
    assert any(line.startswith("Printed as you ticked them") for line in version["outcome"]["applied"])
    make_cv(client, other, language="en")
    assert "<chosen_projects>" not in provider.requests[-1].user            # nothing ticked: as before


def test_a_ticked_project_the_ai_wrote_the_same_way_is_no_failure(client, deps):
    counted(deps)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    triage = named(client, lead_id, "Helpdesk Triage Agent")
    habit = named(client, lead_id, "Habit-Learning Assistant Plugin")
    assert projects_in(make_cv(client, lead_id, language="en", projects=[tick(triage), tick(habit)])) == projects_in(v1)


def test_a_project_without_its_tick_leaves_the_cv_and_the_others_stay_as_they_are(client, deps, cv_repo):
    provider = counted(deps)
    v1 = make_cv(client, northwind(client), language="en")
    asked, bank = len(provider.requests), bank_bytes(cv_repo)
    r = choose(client, v1, keep=[HABIT])
    assert r.status_code == 200, r.text
    v2 = version_of(client, r.json()["version_id"])
    assert projects_in(v2) == [HABIT] and printed(v2, HABIT) == printed(v1, HABIT)
    assert v2["outcome"]["applied"][0].startswith("Took out “Helpdesk Triage Agent”") and v2["since_previous"]["count"]
    assert "Helpdesk Triage Agent" not in client.get(f"/api/cv-versions/{v2['id']}/tex").text
    assert len(provider.requests) == asked and bank_bytes(cv_repo) == bank


def test_no_tick_at_all_is_a_cv_without_projects_and_back(client, deps):
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    v2 = version_of(client, choose(client, v1, keep=[]).json()["version_id"])
    assert projects_in(v2) == [] and not [s for s in v2["editor"]["sections"] if s["kind"] == "projects"]
    assert len(v2["draft"]["entries"]) == len(v1["draft"]["entries"]) - 2           # education and work are all there
    v3 = added(client, v2, tick(named(client, lead_id, "Helpdesk Triage Agent")))
    assert projects_in(v3) == [TRIAGE]


def test_a_revision_does_not_bring_an_unticked_project_back_unless_it_is_asked_for(client, deps):
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    v2 = version_of(client, choose(client, v1, keep=[HABIT]).json()["version_id"])
    revised = lambda text: make_cv(client, lead_id, comment=text, parent_version_id=v2["id"])     # the fake AI starts from the base CV again
    v3 = revised("shorter summary")
    assert projects_in(v3) == [HABIT]
    assert any("did not tick" in line and "Helpdesk Triage Agent" in line for line in v3["outcome"]["applied"])
    assert TRIAGE in projects_in(revised("bring the helpdesk agent back"))
    assert TRIAGE in projects_in(revised("add one more project that fits"))


def test_generate_with_no_projects_wanted_or_no_choice_made(client, deps):
    provider = counted(deps)
    lead_id = northwind(client)
    none = make_cv(client, lead_id, language="en", projects=[])
    assert projects_in(none) == [] and "wants no project of the bank" in provider.requests[-1].user
    assert projects_in(make_cv(client, lead_id, language="en")) == [TRIAGE, HABIT]  # the AI chooses


def test_a_planned_project_is_printed_without_its_mark(client, deps, cv_repo):
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said="a RAG chatbot for a cooking website")
    client.put(f"/api/projects/drafts/{draft['id']}", json={"said": "x", **CAR, "subtitle": "Data Science / RAG"})       # the mark is only in a bullet
    other = add_job(client, "Contoso")["id"]
    car = named(client, other, CAR["title"])
    assert car["planned"] and not car["in_bank"]
    v = added(client, make_cv(client, other, language="en"), tick(car, 1))
    entry_id = projects_in(v)[-1]
    assert heading(v, entry_id)["right"] == "Data Science / RAG"                    # a CV never prints "(Planned)"
    assert "(Planned)" not in client.get(f"/api/cv-versions/{v['id']}/tex").text

    body = {"wording": car["wordings"][0]["id"], "right": car["built"]["right"], "bullets": car["built"]["bullets"]}
    assert client.post("/api/past-projects/built", json={**body, "bullets": ["Planned it; not yet built."]}).status_code == 422
    r = client.post("/api/past-projects/built", json=body)
    assert r.status_code == 200 and r.json()["entry_id"] == CAR_ID
    now = named(client, other, CAR["title"])
    assert now["in_bank"] and not now["planned"] and now["built"] is None
    assert not any("not yet built" in b for w in now["wordings"] for b in w["bullets"])


def test_a_planned_project_of_the_bank_is_rewritten_in_place(client, deps, cv_repo):
    lead_id = northwind(client)
    project_from_chat(client, lead_id, "an idea", GERMAN_PROJECT)
    project_from_chat(client, lead_id, "another", CAR)
    german = named(client, lead_id, GERMAN_PROJECT["title"])
    assert german["planned"] and german["built"]["right"] == "Applied AI / RAG"
    assert german["built"]["bullets"][0].startswith("Built a **RAG assistant**") and "not yet built" not in german["built"]["bullets"][0]
    old = (cv_repo / "master_cv.tex").read_text()
    r = client.post("/api/past-projects/built", json={"wording": german["wordings"][0]["id"], "right": "Applied AI / RAG",
                                                      "bullets": ["Built a **RAG assistant** in Python.", "Tested 100% of it."]})
    assert r.status_code == 200, r.text
    new = (cv_repo / "master_cv.tex").read_text()
    assert "\\item Built a \\textbf{RAG assistant} in Python.\n\\item Tested 100\\% of it.\n" in new
    gone = [l for l in old.splitlines() if l not in new.splitlines()]
    assert len(gone) == 2                                                  # its heading and its bullet, nothing else
    v = added(client, make_cv(client, lead_id, language="en"), tick(named(client, lead_id, GERMAN_PROJECT["title"])))
    assert GERMAN_ID in projects_in(v) and not any(p["planned"] for p in v["project_entries"] if p["entry_id"] == GERMAN_ID)


def test_one_project_is_one_row_whatever_it_was_called(client, deps, cv_repo):
    lead_id = northwind(client)
    link = "https://github.com/alex/tram-map"
    for title, address, bullet in (("Tram Delay Map", link, "Built a map of tram delays."),
                                   ("Public Transport Monitor", link + ".git", "Monitored tram delays with Kafka.")):
        draft = draft_of(client, lead_id, said=bullet)
        project = {"said": bullet, "title": title, "subtitle": "", "bullets": [bullet], "link": address}
        assert client.put(f"/api/projects/drafts/{draft['id']}", json=project).status_code == 200
        assert client.post(f"/api/projects/drafts/{draft['id']}/write", json=SECTION).status_code == 200      # twice in the bank, one address
    rows = [p for p in past(client, lead_id)["projects"] if "Tram" in p["title"] or "Transport" in p["title"]]
    assert len(rows) == 1 and {w["title"] for w in rows[0]["wordings"]} == {"Tram Delay Map", "Public Transport Monitor"}
    v2 = added(client, make_cv(client, lead_id, language="en"), tick(rows[0]))
    again = added(client, v2, tick(named(client, lead_id, rows[0]["title"]), wording=1))
    assert len(projects_in(again)) == len(projects_in(v2)) == 3             # the other name takes its place


def test_a_bullet_left_out_once_is_still_offered(client, deps):
    with_local_project(client, northwind(client))
    other = add_job(client, "Contoso")["id"]
    added(client, make_cv(client, other, language="en"), tick(named(client, other, "Tram Delay Map"), 0))
    tram = named(client, other, "Tram Delay Map")
    assert [w["bullets"] for w in tram["wordings"]] == [LOCAL["bullets"]]


def test_the_best_match_with_the_posting_comes_first_and_says_why(client, deps):
    lead_id = northwind(client)
    with_local_project(client, lead_id)
    other = add_job(client, "Contoso")["id"]
    assert past(client, other)["basis"] == "title"
    client.put(f"/api/leads/{other}/posting", json={"text": "Du arbeitest mit PostGIS und Leaflet an Karten. " * 5})
    listed = past(client, other)
    assert listed["basis"] == "posting"
    assert listed["projects"][0]["title"] == "Tram Delay Map" and {"PostGIS", "Leaflet"} <= set(listed["projects"][0]["matches"])


def test_many_wordings_do_not_make_a_better_match(client, deps, cv_repo):
    lead_id = northwind(client)
    v = with_local_project(client, lead_id)
    before = next(p for p in rank(collect(deps.store, cv_repo), "PostGIS and Leaflet") if p.title == "Tram Delay Map").score
    bullet = next(e for e in v["draft"]["entries"] if e["entry_id"] == "cv-tram-delay-map")["bullets"][0]["source_id"]
    client.post(f"/api/cv-versions/{v['id']}/edit", json={"op": "edit_bullet", "bullet_id": bullet, "text": "Mapped delays with PostGIS and Leaflet."})
    after = next(p for p in rank(collect(deps.store, cv_repo), "PostGIS and Leaflet") if p.title == "Tram Delay Map")
    assert len(after.wordings) == 2 and after.score == before


def test_ideas_are_listed_apart_and_only_until_they_are_written_up(client, deps):
    counted(deps)
    lead_id, other = northwind(client), add_job(client, "Contoso")["id"]
    ideas = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"]
    listed = past(client, other)
    assert {i["title"] for i in listed["ideas"]} == {i["title"] for i in ideas}
    assert not {i["title"] for i in ideas} & {p["title"] for p in listed["projects"]}
    assert past(client, lead_id)["ideas"] == []                             # its own are in the panel below
    draft_of(client, lead_id, idea_id=ideas[0]["id"])                       # written from the idea alone: planned, not built
    listed = past(client, other)
    assert ideas[0]["title"] not in {i["title"] for i in listed["ideas"]}
    assert sum(p["planned"] for p in listed["projects"]) == 1


def test_a_german_cv_warns_about_an_english_wording(client, deps):
    lead_id = northwind(client)
    with_local_project(client, lead_id)
    other = add_job(client, "Contoso")["id"]
    v = added(client, make_cv(client, other, language="de"), tick(named(client, other, "Tram Delay Map")))
    assert any(f["rule"] == "language" and "Tram Delay Map" in f["message"] for f in v["notes"])


def test_a_failed_run_keeps_what_was_ticked(client, deps):
    with_local_project(client, northwind(client))
    other = add_job(client, "Contoso")["id"]
    run_id = start(client, other, language="en", projects=[tick(named(client, other, "Tram Delay Map"), 0)])
    assert [p["title"] for p in deps.store.get_run(run_id)["picks"]] == ["Tram Delay Map"]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_page_preselects_the_language_of_the_cv_and_searches_every_word():
    src = (Path(__file__).resolve().parents[1] / "jobhunt/web/js/views/pastprojects.js").read_text()
    cut = lambda name: src[src.index(f"export {name}"):].split("\n}\n" if "function" in name else ";\n", 1)[0].removeprefix("export ")
    script = f"""{cut('function firstWording')}
}}
{cut('const found')};
const p = {{ wordings: [{{ id: 'a', language: 'de' }}, {{ id: 'b', language: 'en' }}, {{ id: 'c', language: 'en' }}] }};
console.log(JSON.stringify([firstWording(p, 'en').id, firstWording(p, 'de').id, firstWording({{ wordings: p.wordings.slice(1) }}, 'de').id,
  found('docker and sql', 'SQL dock'), found('docker', 'sql docker')]));"""
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["b", "a", "b", True, False]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_page_ticks_what_the_cv_prints():
    src = (Path(__file__).resolve().parents[1] / "jobhunt/web/js/views/pastprojects.js").read_text()
    cut = lambda name: src[src.index(f"export function {name}"):].split("\n}\n", 1)[0].removeprefix("export ") + "\n}"
    script = f"""{cut('firstWording')}
{cut('printedIn')}
const p = {{ entry_ids: ['x', 'cv-x'], wordings: [{{ id: 'a', language: 'en', title: 'Old', bullets: ['1', '2'] }}, {{ id: 'b', language: 'en', title: 'X', bullets: ['1', '2', '3'] }}] }};
const cv = (id, texts) => ({{ project_entries: id ? [{{ entry_id: id, title: 'X' }}] : [], draft: {{ entries: [{{ entry_id: id, bullets: texts.map(text => ({{ text }})) }}] }} }});
const said = v => {{ const r = printedIn(p, v, 'en'); return r && [r.wording.id, r.bullets, r.ids]; }};
console.log(JSON.stringify([said(null), said(cv('', [])), said(cv('cv-x', ['1', '3'])), said(cv('x', ['reworded'])), said(cv('other', ['1']))]));"""
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [None, None, ["b", [0, 2], ["cv-x"]], ["a", [0, 1], ["x"]], None]

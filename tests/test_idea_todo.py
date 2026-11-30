"""T132 (IDEAS #130) — an idea becomes a to-do with a date: "Build by <date>" on an idea of the Projects panel. Today
lists it in its last week and asks on the day: "Done? Write what you built" — which opens the panel with "You said"
empty. The plan is a date on an idea and nothing else: it is in no CV, no prompt and not in the bank, and what
the user then writes is checked like any other text. Plans never become facts."""
from tests.test_api_cv import make_cv
from tests.test_api_projects import bank_bytes, counted, draft_of, northwind, used
from tests.test_pipeline_board import at
from tests.test_today import section

T = {"target": "entry", "section": "AI Projects"}


def idea_of(client, deps) -> tuple[int, dict]:
    counted(deps)
    lead_id = northwind(client)
    return lead_id, client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]


def plan(client, idea, build_by):
    return client.put(f"/api/projects/ideas/{idea['id']}/todo", json={"build_by": build_by})


def builds(client) -> list[dict]:
    return section(client, "builds")


def test_build_by_sets_a_date_on_the_idea_and_nothing_else(client, deps, cv_repo):
    lead_id, idea = idea_of(client, deps)
    before, spent = bank_bytes(cv_repo), used(deps)
    r = plan(client, idea, "2026-12-12")
    assert r.status_code == 200, r.text
    assert r.json()["idea"]["todo"] == {"build_by": "2026-12-12", "set_on": "2026-11-28", "done_on": None}
    shown = client.get(f"/api/leads/{lead_id}/projects").json()["ideas"][0]
    assert shown["todo"]["build_by"] == "2026-12-12" and shown["title"] == idea["title"]
    assert used(deps) == spent and bank_bytes(cv_repo) == before
    assert plan(client, idea, "").json()["idea"]["todo"] is None                      # the plan is dropped
    for bad in ("2026-11-27", "2028-01-01", "soon", "2026-13-01"):
        assert plan(client, idea, bad).status_code == 422, bad
    assert client.put("/api/projects/ideas/99999/todo", json={"build_by": "2026-12-12"}).status_code == 404
    assert client.put(f"/api/projects/ideas/{idea['id']}/todo", json={"build_by": "2026-12-12"},
                      headers={"Origin": "http://evil.example"}).status_code == 403


def test_today_lists_the_plan_in_its_last_week_and_asks_on_the_day(client, deps, clock):
    lead_id, idea = idea_of(client, deps)
    plan(client, idea, "2026-12-12")
    assert builds(client) == []                                                       # two weeks away: not yet
    at(clock, 2026, 12, 7)
    [line] = builds(client)
    assert line["company"] == "Northwind AG" and line["title"] == idea["title"]
    assert line["detail"] == f"you planned to build this by 2026-12-12 · in 5 days · ~{idea['effort_hours']} h"
    assert line["action"] == {"label": "Open the idea", "href": f"#/lead/{lead_id}/projects"} and "second" not in line
    at(clock, 2026, 12, 12)
    [line] = builds(client)
    assert line["detail"] == "you planned to build this by 2026-12-12 · today"
    assert line["action"] == {"label": "Done? Write what you built", "href": f"#/lead/{lead_id}/built-{idea['id']}"}
    assert line["second"] == {"label": "Not yet · +7", "path": f"/projects/ideas/{idea['id']}/todo/postpone"}
    at(clock, 2026, 12, 15)
    assert builds(client)[0]["detail"] == "you planned to build this by 2026-12-12 · 3 days ago"
    r = client.post(f"/api/projects/ideas/{idea['id']}/todo/postpone", json={})
    assert r.status_code == 200 and r.json()["idea"]["todo"]["build_by"] == "2026-12-22"
    assert builds(client)[0]["action"]["label"] == "Open the idea"
    assert client.post("/api/projects/ideas/99999/todo/postpone", json={}).status_code == 404
    other = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][-1]
    assert client.post(f"/api/projects/ideas/{other['id']}/todo/postpone", json={}).status_code == 409      # nothing is planned for it


def test_a_plan_never_becomes_a_fact(client, deps, cv_repo, clock):
    provider = counted(deps)
    lead_id = northwind(client)
    idea = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]
    plan(client, idea, "2026-12-01")
    at(clock, 2026, 12, 2)                                                            # the day has passed
    before = bank_bytes(cv_repo)
    version = make_cv(client, lead_id, comment="lead with the thesis", language="en")
    request = next(r for r in reversed(provider.requests) if r.task == "cv_draft")
    tex = client.get(f"/api/cv-versions/{version['id']}/tex").text
    for text in (idea["title"], idea["what_to_build"]):
        assert text not in tex and text not in request.system and text not in request.user
    # "Done?" opens the panel with nothing written: the entry of the idea alone is still no fact …
    from_idea = draft_of(client, lead_id, idea_id=idea["id"])
    assert from_idea["source"] == "idea" and from_idea["added"]
    assert client.post(f"/api/projects/drafts/{from_idea['id']}/write", json=T).status_code == 409
    assert builds(client)                                                             # … and the to-do is still open
    # … and a plan written into "You said" is refused like any plan
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": "TODO: " + idea["title"], "idea_id": idea["id"]})
    assert r.status_code == 422 and "what you did" in r.json()["error"]["message"], r.text
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": "TODO: a dbt pipeline, not started yet", "idea_id": idea["id"]})
    assert r.status_code == 422 and "what you did" in r.json()["error"]["message"], r.text
    assert bank_bytes(cv_repo) == before and builds(client)
    # what the user built, in their words, is theirs — and ends the to-do
    own = draft_of(client, lead_id, said="I built a small Airflow project on public data and published the repository.", idea_id=idea["id"])
    assert own["source"] == "said"
    assert builds(client) == []
    done = client.get(f"/api/leads/{lead_id}/projects").json()["ideas"][0]["todo"]
    assert done["done_on"] == "2026-12-02" and done["build_by"] == "2026-12-01"


def test_a_plan_of_a_hidden_job_is_not_in_today(client, deps, clock):
    lead_id, idea = idea_of(client, deps)
    plan(client, idea, "2026-11-30")
    assert builds(client)
    client.patch(f"/api/leads/{lead_id}", json={"hidden": True})
    assert builds(client) == []

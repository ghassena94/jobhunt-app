"""T45 — S2: saved jobs that can no longer be applied to are listed on Today and removed from Saved
in one step. Dates are literal (the fixture clock starts at 2026-11-28 12:00 UTC)."""
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_pipeline_board import at, put
from tests.test_today import line, section, today

A, B, C = "Northwind AG", MUELLER, "Contoso Energy"
GONE = "Coho Winery"                      # in the alerts list only: one removed row and it is in no list


def save(client, company, deadline: str | None = None) -> dict:
    lead = lead_of(client, company)
    client.patch(f"/api/leads/{lead['id']}", json={"saved": True})
    if deadline:
        client.put(f"/api/leads/{lead['id']}/posting", json={"text": f"Werkstudent, 20 h/Woche. Bewerbungsfrist: {deadline}"})
    return lead


def leave_the_lists(client, cv_repo, company) -> None:
    path = cv_repo / "application_cvs" / "job_leads_alerts.md"
    kept = [l for l in path.read_text(encoding="utf-8").splitlines(keepends=True) if f"| {company} |" not in l]
    path.write_text("".join(kept), encoding="utf-8")
    assert client.post("/api/import", json={"pull": False}).status_code == 200


def test_the_section_is_the_last_one_and_empty_on_a_fresh_install(client):
    view = today(client)
    assert [s["key"] for s in view["sections"]] == ["interviews", "follow_ups", "deadlines", "ready", "builds", "new", "start", "best5", "next5", "closed"]
    last = view["sections"][-1]
    assert (last["title"], last["items"], last["total"]) == ("Closed or gone", [], 0)
    assert last["bulk"] == {"label": "Remove from Saved", "path": "/today/unsave-closed"}
    assert all(s["bulk"] is None for s in view["sections"][:-1] if s["key"] != "best5")


def test_a_saved_job_whose_deadline_has_passed_is_listed_and_one_closing_today_is_not(client, clock):
    lead = save(client, A, "28.11.2026")
    assert line(client, "closed", A) is None and line(client, "deadlines", A)["detail"].startswith("closes today")
    at(clock, 2026, 11, 29)
    assert line(client, "closed", A) == {
        "lead_id": lead["id"], "company": A, "title": lead["title"], "category": lead["category"],
        "detail": "applications closed on 2026-11-28 · no CV yet",
        "action": {"label": "Look", "href": f"#/lead/{lead['id']}/posting"}}
    assert line(client, "deadlines", A) is None


def test_a_saved_job_that_left_the_lists_is_listed_with_the_day_it_went(client, clock, cv_repo):
    lead = save(client, GONE)
    at(clock, 2026, 11, 30)
    leave_the_lists(client, cv_repo, GONE)
    assert line(client, "closed", GONE)["detail"] == "no longer in the job lists since 2026-11-30 · no CV yet"
    assert line(client, "closed", GONE)["lead_id"] == lead["id"]


def test_applied_unsaved_and_hidden_jobs_are_not_listed(client, clock, cv_repo):
    applied, unsaved, hidden = save(client, A, "20.11.2026"), save(client, B, "20.11.2026"), save(client, C, "20.11.2026")
    put(client, applied, status="applied")
    client.patch(f"/api/leads/{unsaved['id']}", json={"saved": False})
    client.patch(f"/api/leads/{hidden['id']}", json={"hidden": True})
    assert section(client, "closed") == []


def test_a_closed_job_with_a_complete_pack_is_closed_not_ready_to_send(client, clock):
    lead = save(client, B, "30.11.2026")
    run = client.post(f"/api/leads/{lead['id']}/apply-pack", json={}).json()
    assert client.get(f"/api/cv-runs/{run['run_id']}").json()["status"] == "done"
    at(clock, 2026, 12, 2)
    assert line(client, "ready", B) is None
    assert line(client, "closed", B)["detail"] == "applications closed on 2026-11-30 · CV v1"


def test_remove_from_saved_unsaves_exactly_the_listed_jobs_and_deletes_nothing(client, clock, cv_repo):
    closed, gone, open_ = save(client, A, "27.11.2026"), save(client, GONE), save(client, B, "20.12.2026")
    client.post(f"/api/leads/{closed['id']}/cv-runs", json={})
    leave_the_lists(client, cv_repo, GONE)
    assert sorted(i["company"] for i in section(client, "closed")) == sorted([A, GONE])
    r = client.post("/api/today/unsave-closed", json={})
    assert r.status_code == 200 and r.json()["removed"] == 2
    assert next(s for s in r.json()["sections"] if s["key"] == "closed")["items"] == []
    assert lead_of(client, A)["saved"] is False and lead_of(client, B)["saved"] is True
    detail = client.get(f"/api/leads/{closed['id']}").json()
    assert detail["posting"] is not None and len(detail["versions"]) == 1          # nothing was deleted
    assert client.get(f"/api/leads/{gone['id']}").json()["lead"]["saved"] is False
    assert client.post("/api/today/unsave-closed", json={}).json()["removed"] == 0

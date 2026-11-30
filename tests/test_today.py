"""T36 — S2: the Today view. What to do today, each line with one next action. Dates are literal;
the injected clock is moved by hand (the fixture clock starts at 2026-11-28 12:00 UTC)."""
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_pipeline_board import at, put


def today(client) -> dict:
    r = client.get("/api/today")
    assert r.status_code == 200, r.text
    return r.json()


def section(client, key) -> list[dict]:
    return next(s for s in today(client)["sections"] if s["key"] == key)["items"]


def line(client, key, company) -> dict | None:
    return next((i for i in section(client, key) if i["company"] == company), None)


def add_job(client, company, **more) -> dict:
    r = client.post("/api/leads", json={"company": company, "title": "Werkstudent Data", "category": "technical", **more})
    assert r.status_code == 201, r.text
    return r.json()["lead"]


def test_sections_come_in_the_order_of_urgency_and_a_fresh_install_has_nothing_new(client):
    view = today(client)
    assert [(s["key"], s["title"]) for s in view["sections"]] == [
        ("interviews", "Upcoming interviews"), ("follow_ups", "Follow-ups due"), ("deadlines", "Closing this week"), ("ready", "Ready to send"),
        ("builds", "Projects you planned to build"), ("new", "New since your last visit"),
        ("start", "Start here — the best of your leads"), ("best5", "This week's best 5 to apply to"),
        ("next5", "Next up — if you want more"), ("closed", "Closed or gone")]
    assert section(client, "new") == [] and view["since"] == "2026-11-28T12:00:00+00:00" and view["date"] == "2026-11-28"


def test_lead_first_seen_after_the_mark_is_new_until_the_user_says_seen(client, clock):
    at(clock, 2026, 11, 29)
    lead = add_job(client, "Lucerne Publishing", url="https://lucerne.example/jobs/7", fit="high", location="Berlin")
    assert section(client, "new") == [{
        "lead_id": lead["id"], "company": "Lucerne Publishing", "title": "Werkstudent Data", "category": "technical",
        "detail": "fit: high · Berlin · added by you",
        "action": {"label": "Review", "href": f"#/lead/{lead['id']}/posting"}}]
    assert section(client, "new") != []                                  # looking at the list does not empty it
    seen = client.post("/api/today/seen", json={})
    assert seen.status_code == 200 and seen.json()["since"] == "2026-11-29T12:00:00+00:00"
    assert section(client, "new") == []
    at(clock, 2026, 11, 30)
    add_job(client, "Margie's Travel")
    assert [i["company"] for i in section(client, "new")] == ["Margie's Travel"]


def test_new_leads_the_user_has_dealt_with_are_not_listed_and_the_best_fit_comes_first(client, clock):
    at(clock, 2026, 11, 29)
    low = add_job(client, "Low Fit Ltd", fit="low")
    high = add_job(client, "High Fit Ltd", fit="high")
    hidden = add_job(client, "Hidden Ltd", fit="high")
    applied = add_job(client, "Applied Ltd", fit="high")
    client.patch(f"/api/leads/{hidden['id']}", json={"hidden": True})
    put(client, applied, status="applied")
    assert [i["lead_id"] for i in section(client, "new")] == [high["id"], low["id"]]
    new = next(s for s in today(client)["sections"] if s["key"] == "new")
    assert new["total"] == 2


def test_only_twelve_new_leads_are_shown_and_the_total_says_how_many_there_are(client, clock):
    at(clock, 2026, 11, 29)
    for n in range(14):
        add_job(client, f"Company {n:02d}")
    new = next(s for s in today(client)["sections"] if s["key"] == "new")
    assert len(new["items"]) == 12 and new["total"] == 14


def test_due_follow_up_is_listed_with_the_draft_action(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")                                    # follow-up on 2026-12-05
    assert line(client, "follow_ups", MUELLER) is None
    at(clock, 2026, 12, 5)
    assert line(client, "follow_ups", MUELLER) == {
        "lead_id": lead["id"], "company": MUELLER, "title": "Werkstudent (m/w/d) KI/Agenten", "category": "hybrid",
        "detail": "applied on 2026-11-28 · follow-up is due today",              # T84: on the day itself
        "action": {"label": "Draft e-mail", "href": f"#/lead/{lead['id']}/activity"},
        "second": {"label": "Done · +7", "path": f"/leads/{lead['id']}/application/followed-up"}}      # T130


def test_deadline_within_seven_days_is_listed_and_the_action_depends_on_the_cv(client, clock):
    lead = lead_of(client, MUELLER)
    client.patch(f"/api/leads/{lead['id']}", json={"saved": True})
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent, 20 h/Woche. Bewerbungsfrist: 06.12.2026"})
    assert line(client, "deadlines", MUELLER) is None                      # 8 days left
    at(clock, 2026, 11, 29)
    assert line(client, "deadlines", MUELLER) == {
        "lead_id": lead["id"], "company": MUELLER, "title": "Werkstudent (m/w/d) KI/Agenten", "category": "hybrid",
        "detail": "closes in 7 days · 2026-12-06 · no CV yet",
        "action": {"label": "Make CV", "href": f"#/lead/{lead['id']}/cv"}}
    run = client.post(f"/api/leads/{lead['id']}/cv-runs", json={}).json()
    assert client.get(f"/api/cv-runs/{run['run_id']}").json()["status"] == "done"
    item = line(client, "deadlines", MUELLER)
    assert (item["detail"], item["action"]) == ("closes in 7 days · 2026-12-06 · CV v1",
                                                {"label": "Apply", "href": f"#/lead/{lead['id']}/activity"})
    put(client, lead, status="applied")
    assert line(client, "deadlines", MUELLER) is None


def test_job_with_cv_letter_and_answers_is_ready_to_send_until_it_is_applied_to(client):
    lead = lead_of(client, MUELLER)
    assert line(client, "ready", MUELLER) is None
    run = client.post(f"/api/leads/{lead['id']}/apply-pack", json={}).json()
    assert client.get(f"/api/cv-runs/{run['run_id']}").json()["status"] == "done"
    # T164: the job is one of this week's five — it stays there, as "ready" (a job is listed once)
    assert line(client, "ready", MUELLER) is None and line(client, "best5", MUELLER) == {
        "lead_id": lead["id"], "company": MUELLER, "title": "Werkstudent (m/w/d) KI/Agenten", "category": "hybrid",
        "detail": "ready — CV v1 · cover letter · form answers", "state": "ready",
        "action": {"label": "Review & send", "href": f"#/lead/{lead['id']}/activity"}}
    client.post("/api/today/best5/seen", json={})                           # the five put away: "Ready to send" has it
    assert line(client, "ready", MUELLER) == {
        "lead_id": lead["id"], "company": MUELLER, "title": "Werkstudent (m/w/d) KI/Agenten", "category": "hybrid",
        "detail": "CV v1 · cover letter · form answers",
        "action": {"label": "Review & send", "href": f"#/lead/{lead['id']}/activity"}}
    put(client, lead, status="applied")
    assert line(client, "ready", MUELLER) is None


def test_count_is_the_number_of_lines_and_every_line_has_exactly_one_action(client, clock):
    at(clock, 2026, 11, 29)
    add_job(client, "Lucerne Publishing")
    lead = lead_of(client, MUELLER)
    client.post(f"/api/leads/{lead['id']}/apply-pack", json={})
    view = today(client)
    waiting = [s for s in view["sections"] if s["key"] not in ("start", "best5", "next5")]      # a suggestion is not something that waits (T133)
    items = [i for s in waiting for i in s["items"]]
    items += [i for s in view["sections"] if s["key"] == "best5" for i in s["items"] if i["state"] == "ready"]     # … a ready pack of the five is (T164)
    assert view["count"] == len(items)
    assert all(set(i["action"]) == {"label", "href"} for i in items)
    assert {(i["company"]) for i in items} >= {"Lucerne Publishing", MUELLER}

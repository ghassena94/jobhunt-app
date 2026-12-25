"""Over HTTP: the Today view. What to do today, each line with one next action. Dates are literal;
the injected clock is moved by hand (the fixture clock starts at 2026-11-28 12:00 UTC)."""
import pytest

from jobhunt.candidate import CandidateProfile
from jobhunt.today import Twins, in_the_profile_places
from tests.helpers import BERLIN, MUELLER, add_job, at, cv_and_letter, fresh, lead_of, line, make_cv, put, section, start_items, today


def test_sections_come_in_the_order_of_urgency_and_a_fresh_install_has_nothing_new(client):
    view = today(client)
    assert [(s["key"], s["title"]) for s in view["sections"]] == [
        ("interviews", "Upcoming interviews"), ("follow_ups", "Follow-ups due"), ("ghosted", "Probably ghosted"),
        ("deadlines", "Closing this week"), ("ready", "Ready to send"),
        ("builds", "Projects you planned to build"), ("new", "New since your last visit"),
        ("start", "Start here — your newest leads"), ("closed", "Closed or gone")]
    assert section(client, "new") == [] and view["since"] == "2026-11-28T12:00:00+00:00" and view["date"] == "2026-11-28"


def test_lead_first_seen_after_the_mark_is_new_until_the_user_says_seen(client, clock):
    at(clock, 2026, 11, 29)
    lead = add_job(client, "Lucerne Publishing", url="https://lucerne.example/jobs/7", location="Berlin")
    assert section(client, "new") == [{
        "lead_id": lead["id"], "company": "Lucerne Publishing", "title": "Werkstudent Data", "category": "technical",
        "detail": "Berlin · added by you",
        "action": {"label": "Review", "href": f"#/lead/{lead['id']}/posting"}}]
    assert section(client, "new") != []                                  # looking at the list does not empty it
    seen = client.post("/api/today/seen", json={})
    assert seen.status_code == 200 and seen.json()["since"] == "2026-11-29T12:00:00+00:00"
    assert section(client, "new") == []
    at(clock, 2026, 11, 30)
    add_job(client, "Margie's Travel")
    assert [i["company"] for i in section(client, "new")] == ["Margie's Travel"]


def test_new_leads_the_user_has_dealt_with_are_not_listed_and_the_newest_comes_first(client, clock):
    at(clock, 2026, 11, 29)
    older = add_job(client, "Older Ltd")
    hidden = add_job(client, "Hidden Ltd")
    applied = add_job(client, "Applied Ltd")
    at(clock, 2026, 11, 30)
    newer = add_job(client, "Newer Ltd")
    client.patch(f"/api/leads/{hidden['id']}", json={"hidden": True})
    put(client, applied, status="applied")
    assert [i["lead_id"] for i in section(client, "new")] == [newer["id"], older["id"]]
    new = next(s for s in today(client)["sections"] if s["key"] == "new")
    assert new["total"] == 2


def test_new_leads_follow_the_profile_places_like_start_here(client, clock):
    assert client.put("/api/settings", json={"alert_places": ["Munich"], "alert_remote": False}).status_code == 200
    at(clock, 2026, 11, 29)
    add_job(client, "Munich Ltd", location="München")
    add_job(client, "Hamburg Ltd", location="Hamburg")
    add_job(client, "Hessen Ltd", location="Wiesbaden, Hessen")
    assert [i["company"] for i in section(client, "new")] == ["Munich Ltd"]
    assert next(s for s in today(client)["sections"] if s["key"] == "new")["total"] == 1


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
        "detail": "applied on 2026-11-28 · follow-up is due today",              # on the day itself
        "action": {"label": "Draft e-mail", "href": f"#/lead/{lead['id']}/activity"},
        "second": {"label": "Done · +7", "path": f"/leads/{lead['id']}/application/followed-up"}}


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




def test_job_with_cv_and_letter_is_ready_to_send_until_it_is_applied_to(client):
    lead = lead_of(client, MUELLER)
    assert line(client, "ready", MUELLER) is None
    run = client.post(f"/api/leads/{lead['id']}/cv-runs", json={}).json()
    assert client.get(f"/api/cv-runs/{run['run_id']}").json()["status"] == "done"
    assert line(client, "ready", MUELLER) is None                       # a CV alone: the letter is missing
    assert client.post(f"/api/leads/{lead['id']}/cover-letter", json={}).status_code == 200
    assert line(client, "ready", MUELLER) == {
        "lead_id": lead["id"], "company": MUELLER, "title": "Werkstudent (m/w/d) KI/Agenten", "category": "hybrid",
        "detail": "CV v1 · cover letter",
        "action": {"label": "Review & send", "href": f"#/lead/{lead['id']}/activity"}}
    put(client, lead, status="applied")
    assert line(client, "ready", MUELLER) is None


def test_count_is_the_number_of_lines_and_every_line_has_exactly_one_action(client, clock):
    at(clock, 2026, 11, 29)
    add_job(client, "Lucerne Publishing")
    lead = lead_of(client, MUELLER)
    cv_and_letter(client, lead["id"])
    view = today(client)
    waiting = [s for s in view["sections"] if s["key"] != "start"]      # a suggestion is not something that waits
    items = [i for s in waiting for i in s["items"]]
    assert view["count"] == len(items)
    assert all(set(i["action"]) == {"label", "href"} for i in items)
    assert {(i["company"]) for i in items} >= {"Lucerne Publishing", MUELLER}


def test_a_job_ready_to_send_takes_its_company_out_of_start_here(client):
    from tests.helpers import fresh, start_items
    fresh(client)
    ready = add_job(client, "Ready GmbH", title="Werkstudent BI", location="Berlin")
    add_job(client, "Ready", title="Werkstudent Data Engineering", location="Berlin")
    add_job(client, "Other AG", location="Berlin")
    assert sorted(start_items(client)) == ["Other AG | Werkstudent Data", "Ready GmbH | Werkstudent BI"]     # the company once
    cv_and_letter(client, ready["id"])
    # a CV and a letter wait to be sent: the user is at this company, so its other job is not offered either
    assert [i["lead_id"] for i in section(client, "ready")] == [ready["id"]]
    assert start_items(client) == ["Other AG | Werkstudent Data"]


def test_the_answers_and_apply_pack_routes_are_gone(client):
    lead = lead_of(client, MUELLER)
    for path in (f"/api/leads/{lead['id']}/form-answers", f"/api/leads/{lead['id']}/apply-pack"):
        assert client.post(path, json={}).status_code in (404, 405), path
    assert "form_answers" not in client.get(f"/api/leads/{lead['id']}").json()["docs"]


# ---- "Start here": what a working student in Berlin or remote can take, each job and company once ------------------

DQM = "Werkstudent (w/m/d) im Bereich Data Quality Management"


def offered(client) -> list[int]:
    return [i["lead_id"] for i in section(client, "start")]


def test_start_here_offers_only_what_a_working_student_can_take_in_the_profile_places_or_remote(client):
    fresh(client)
    client.put("/api/settings", json=BERLIN)
    job = lambda company, title="Werkstudent Data", **more: add_job(client, company, title=title, **more)
    job("Berlin Ltd", location="Berlin")
    job("Remote Ltd", location="Köln / Germany (Homeoffice)")
    job("Munich Ltd", location="München")
    job("Onsite Ltd", location="Hamburg, no remote work")
    job("Intern Ltd", title="Praktikum Data Engineering", location="Berlin")
    job("Fulltime Ltd", title="Data Engineer (Vollzeit)", location="Berlin")
    job("Hours Ltd", title="Werkstudent Data (30 h)", location="Berlin")
    job("Senior Ltd", title="Senior Data Engineer", location="Berlin")
    assert sorted(i["company"] for i in section(client, "start")) == ["Berlin Ltd", "Remote Ltd"]


def test_start_here_leaves_out_what_the_title_rules_out(client):
    for lead in client.get("/api/leads").json()["leads"]:
        client.patch(f"/api/leads/{lead['id']}", json={"hidden": True})
    for n, title in enumerate(["Senior Data Engineer", "Ausbildung Fachinformatiker", "Master Thesis Data Quality",
                               "Data Engineer, Teilzeit 30 Stunden", "Data Engineer 32 hours", "Werkstudent Git Go German go-to-market"]):
        add_job(client, f"Company {n}", title=title, location="Berlin")
    assert [i["title"] for i in section(client, "start")] == ["Werkstudent Git Go German go-to-market"]


def test_a_location_that_says_no_remote_is_not_remote():
    berlin = CandidateProfile(places=("Berlin",), remote=True)
    fits = lambda location: in_the_profile_places({"location": location, "scopes": []}, berlin)
    assert not fits("No remote work, Munich") and fits("Remote (Germany)") and not fits("kein Homeoffice, Köln")


def test_start_here_offers_no_company_the_user_is_at_and_each_company_once(client):
    from tests.helpers import fresh, start_items
    fresh(client)
    applied = add_job(client, "Busy GmbH", title="Werkstudent BI", location="Berlin")
    put(client, applied, status="applied")
    add_job(client, "Busy", title="Werkstudent Data Engineering", location="Berlin")             # the user is at this company already
    add_job(client, "Twice AG", title="Werkstudent Data", location="Berlin")
    add_job(client, "Twice", title="Werkstudent Softwareentwicklung", location="Berlin")
    add_job(client, "Once Ltd", location="Berlin")
    assert sorted(start_items(client)) == ["Once Ltd | Werkstudent Data", "Twice AG | Werkstudent Data"]


def test_the_same_job_from_two_sources_is_offered_once(client):
    fresh(client)
    one = add_job(client, "Siemens AG", title=DQM, location="Berlin")
    two = add_job(client, "Siemens", title="Werkstudent (m/w/d) im Bereich Data Quality Management", location="Berlin")
    assert len([i for i in offered(client) if i in (one["id"], two["id"])]) == 1


def test_a_job_the_user_has_a_cv_for_is_not_offered_again_under_its_other_source(client):
    fresh(client)
    one = add_job(client, "Siemens AG", title=DQM, location="Berlin")
    make_cv(client, one["id"], language="en")
    two = add_job(client, "Siemens", title=DQM, location="Berlin")
    assert two["id"] not in offered(client) and start_items(client) == []


@pytest.mark.parametrize("done", ["applied", "hidden", "saved"])
def test_what_the_user_did_with_a_job_counts_for_its_twin(client, done):
    fresh(client)
    one = add_job(client, "Siemens AG", title=DQM, location="Berlin")
    two = add_job(client, "Siemens", title=DQM, location="Berlin")
    if done == "applied":
        put(client, one, status="applied")
    else:
        client.patch(f"/api/leads/{one['id']}", json={done: True})
    assert two["id"] not in [i["lead_id"] for i in section(client, "start")]
    if done != "saved":
        assert two["id"] not in offered(client) and one["id"] not in offered(client)


def test_another_job_of_the_same_company_is_no_twin(client):
    fresh(client)
    first = add_job(client, "Siemens AG", title=DQM, location="Berlin")
    add_job(client, "Siemens", title="Werkstudent (w/m/d) Softwareentwicklung", location="Berlin")
    assert "Siemens AG | " + DQM in start_items(client)                # a company once in "Start here" — its newest lead
    assert "Siemens | Werkstudent (w/m/d) Softwareentwicklung" not in start_items(client)
    client.patch(f"/api/leads/{first['id']}", json={"hidden": True})       # … but it is another job: hiding one does not put the other away
    assert "Siemens | Werkstudent (w/m/d) Softwareentwicklung" in start_items(client)


def twin_lead(id, **more):
    return {"id": id, "company": "Siemens", "title": "Werkstudent (w/m/d) Softwareentwicklung", "location": "Berlin", "hidden": False, "saved": False,
            "gone": False, "scopes": ["berlin"], "application_status": None, "cv_versions": 0, "posting_facts": None, **more}


def test_the_same_title_in_another_city_is_another_job():
    munich, berlin = twin_lead(17, company="Siemens AG", location="München", hidden=True), twin_lead(18)
    twins = Twins([munich, berlin])
    assert twins.stands_for(berlin) and not twins.put_away(berlin)
    same = Twins([twin_lead(3, company="Siemens AG", location="Berlin (also Düsseldorf, Hamburg)", cv_versions=7), twin_lead(403)])
    assert not same.stands_for(twin_lead(403)) and same.touched(twin_lead(403))


# ---- the week's goal -----------------------------------------------------------------------------------------------

def test_today_counts_the_applications_sent_this_week_against_the_goal(client, clock):
    assert today(client)["week"] == {"sent": 0, "goal": 5, "from": "2026-11-23", "to": "2026-11-29"}       # 28 Nov 2026 is a Saturday
    first, second, third = (lead_of(client, name) for name in ("Northwind AG", "Contoso Energy", "Fabrikam"))
    put(client, first, status="applied")                                         # today
    put(client, second, status="applied", applied_on="2026-11-23")               # Monday of this week
    put(client, third, status="applied", applied_on="2026-11-22")                # Sunday before: last week
    assert today(client)["week"]["sent"] == 2
    put(client, first, status="rejected", rejection_stage="before_interview")                                      # an answer does not unsend it
    assert today(client)["week"]["sent"] == 2


def test_the_goal_is_a_setting(client):
    assert client.get("/api/settings").json()["weekly_goal"] == 5
    assert client.put("/api/settings", json={"weekly_goal": 3}).status_code == 200
    assert today(client)["week"]["goal"] == 3
    assert client.put("/api/settings", json={"weekly_goal": 0}).status_code == 200            # 0: no goal
    assert today(client)["week"]["goal"] == 0
    for bad in (-1, 51, "five", True, 2.5):
        assert client.put("/api/settings", json={"weekly_goal": bad}).status_code == 422, bad

"""T163–T164 — a smarter weekly pick: a company the user already has a pack or an application for is not offered
again, a posting whose start date has passed is flagged and pushed down, the five stay the same five for the week
(a prepared one is "ready", a sent one "sent"; more are under "Next up"), and a list's label alone does not make a job
"AI / ML". Literal dates; the fixture clock is Saturday 2026-11-28 12:00 UTC."""
import pytest

from jobhunt.posting.facts import posting_facts
from tests.test_best_five import best, clear, names
from tests.test_pipeline_board import at, put
from tests.test_today import add_job, section, today

WS = "Werkstudent (m/w/d), 16–20 Stunden pro Woche, Berlin. Python, SQL und Datenanalyse. "


def job(client, company, **more):
    return add_job(client, company, **{"location": "Berlin", "fit": "high", **more})


def posting(client, lead, text):
    r = client.put(f"/api/leads/{lead['id']}/posting", json={"text": WS + text})
    assert r.status_code == 200, r.text


def pack(client, lead):
    """The lead gets what makes a pack ready to send: a CV, a cover letter, form answers."""
    from tests.test_api_cv import make_cv
    make_cv(client, lead["id"])
    assert client.post(f"/api/leads/{lead['id']}/cover-letter", json={}).status_code == 200
    assert client.post(f"/api/leads/{lead['id']}/form-answers", json={}).status_code == 200


# ---- start dates ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, day", [
    ("Wir suchen dich zum 1. Juli 2026 als Werkstudent.", "2026-07-01"),
    ("Start: ab dem 01.03.2027 in Berlin.", "2027-03-01"),
    ("Eintrittstermin: 15. Januar 2027", "2027-01-15"),
    ("Beginn ab Oktober 2026, 20 h pro Woche.", "2026-10-01"),
    ("Starting July 1, 2026 you will join our data team.", "2026-07-01"),
    ("Start date: 1 February 2027", "2027-02-01"),
    ("We are hiring a working student as of March 2027.", "2027-03-01"),
    ("Bewirb dich bis zum 1. Juli 2026 bei uns.", None),                    # a deadline, not a start
    ("Please apply by July 1, 2026.", None),
    ("Start ab sofort, befristet bis zum 31. Dezember 2027.", None),
    ("Seit Juli 2020 bauen wir KI-Agenten. Gegründet zum 1. Januar 2019.", None),       # history, not a start
    ("Zum 31.02.2027 suchen wir dich.", None),                             # no day of the calendar
])
def test_the_start_date_of_a_posting_is_read_in_german_and_english(text, day):
    assert posting_facts(text)["start_date"] == day


def test_a_posting_whose_start_date_has_passed_is_flagged_and_pushed_down(client):
    clear(client)
    old = job(client, "Old Start Ltd")
    posting(client, old, "Wir suchen dich zum 1. Juli 2026.")
    job(client, "Fresh Ltd", fit="med")
    ahead = job(client, "Ahead Ltd", fit="med")
    posting(client, ahead, "Start zum 1. Februar 2027.")
    client.post("/api/today/seen", json={})
    assert names(client)[-1] == "Old Start Ltd" and set(names(client)) == {"Old Start Ltd", "Fresh Ltd", "Ahead Ltd"}
    assert "start date 2026-07-01 has passed — check that it is still open" in best(client)[-1]["detail"]
    assert all("has passed" not in i["detail"] for i in best(client)[:-1])


# ---- one company once: also the ones the user is already at ----------------------------------------------------

def test_a_company_with_a_pack_or_an_application_is_not_offered_again(client):
    clear(client)
    ready = job(client, "Ready Ltd", title="Werkstudent BI")
    pack(client, ready)
    job(client, "Ready Ltd", title="Werkstudent Data Engineering")               # the same company: one is enough
    waiting = job(client, "Waiting GmbH", title="Werkstudent BI")
    put(client, waiting, status="to-apply")
    job(client, "Waiting", title="Werkstudent Analytics")                        # … whatever its legal form
    job(client, "Other Ltd")
    client.post("/api/today/seen", json={})
    assert names(client) == ["Waiting GmbH", "Other Ltd"]                         # the job that waits may be offered itself
    assert [i["company"] for i in section(client, "ready")] == ["Ready Ltd"]


# ---- the same five all week ------------------------------------------------------------------------------------

def test_the_five_stay_the_same_all_week_and_more_are_under_next_up(client, clock):
    clear(client)
    for n in range(7):
        job(client, f"Company {n}", fit="med")
    client.post("/api/today/seen", json={})
    five = names(client)
    assert five == [f"Company {n}" for n in range(5)]
    assert [i["company"] for i in section(client, "next5")] == ["Company 5", "Company 6"]
    view = {s["key"]: s for s in today(client)["sections"]}
    assert view["next5"]["title"] == "Next up — if you want more" and "prepare" not in view["next5"]
    job(client, "Better Ltd")                                                    # a better lead arrives during the week
    client.post("/api/today/seen", json={})
    assert names(client) == five and section(client, "next5")[0]["company"] == "Better Ltd"
    at(clock, 2026, 11, 30)                                                      # Monday: a new pick
    assert names(client)[0] == "Better Ltd"


def test_a_prepared_job_stays_in_the_five_as_ready_and_a_sent_one_as_sent(client):
    clear(client)
    leads = [job(client, f"Company {n}", fit="med") for n in range(6)]
    client.post("/api/today/seen", json={})
    assert all(i["state"] == "open" for i in best(client))
    pack(client, leads[1])
    put(client, leads[2], status="applied")
    client.patch(f"/api/leads/{leads[3]['id']}", json={"hidden": True})          # not for me: its place goes to the next
    five = best(client)
    assert [(i["company"], i["state"]) for i in five] == [("Company 0", "open"), ("Company 1", "ready"), ("Company 2", "sent"),
                                                          ("Company 4", "open"), ("Company 5", "open")]
    assert five[1]["detail"] == "ready — CV v1 · cover letter · form answers" and five[1]["action"] == {
        "label": "Review & send", "href": f"#/lead/{leads[1]['id']}/activity"}
    assert five[2]["detail"] == "sent on 2026-11-28 ✓" and five[2]["action"]["label"] == "Open"
    assert section(client, "ready") == []                                        # a job is listed once
    view = today(client)
    offer = next(s for s in view["sections"] if s["key"] == "best5")["prepare"]
    assert (offer["jobs"], offer["label"]) == (3, "Prepare the 3 open")          # only what is still to prepare
    assert view["count"] == 2                                                    # the fixture's due follow-up — and the ready pack waits too
    client.post("/api/today/best5/seen", json={})                                # the list is put away: ready is where it was
    assert [i["company"] for i in section(client, "ready")] == ["Company 1"] and best(client) == []


# ---- AI / ML is what the job says, not what a list calls it ----------------------------------------------------

def test_a_label_alone_does_not_make_a_job_ai(client):
    clear(client)
    job(client, "Label Ltd", title="Werkstudent Controlling", label="AI Engineering")
    said = job(client, "Posting Ltd", title="Werkstudent Controlling", label="AI Engineering")
    posting(client, said, "Du arbeitest an Machine-Learning-Modellen für die Planung.")
    job(client, "Title Ltd", title="Werkstudent KI-Agenten", label="")
    job(client, "Data Ltd", title="Werkstudent Controlling", label="Data analytics (Python/SQL)")
    client.post("/api/today/seen", json={})
    detail = {i["company"]: i["detail"] for i in best(client)}
    assert "AI / ML" not in detail["Label Ltd"]
    assert "AI / ML" in detail["Posting Ltd"] and "AI / ML" in detail["Title Ltd"]
    assert "· data ·" in detail["Data Ltd"] + " ·"                              # a label may still say what else a job is about

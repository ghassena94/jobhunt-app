"""T133 (IDEAS #136) — "This week's best 5 to apply to": every week Today offers the five leads not applied to yet
that score best — the lists' fit, how fresh the posting is, how many words of the title, label and posting your
bullet bank has — without internships, full-time jobs and more than 20 h a week. One company once. Nothing is sent
to the AI until "Make CV" is clicked; "Seen" puts the card away until next Monday."""
from tests.test_api_projects import counted, used
from tests.test_pipeline_board import at, put
from tests.test_today import add_job, section, today


def best(client) -> list[dict]:
    return section(client, "best5")


def names(client) -> list[str]:
    return [i["company"] for i in best(client)]


def clear(client):
    """Hide every lead of the fixture lists: the tests below rank their own."""
    for lead in client.get("/api/leads").json()["leads"]:
        client.patch(f"/api/leads/{lead['id']}", json={"hidden": True})
    client.post("/api/today/seen", json={})


def test_the_five_best_leads_by_fit_freshness_and_the_words_of_the_bank(client, clock):
    clear(client)
    job = lambda company, **more: add_job(client, company, **{"location": "Berlin", **more})
    job("Low Ltd", fit="low")
    job("Med Ltd", fit="med")
    job("High Ltd", fit="high")
    job("Odoo Ltd", fit="high", title="Werkstudent Data Odoo Python")            # two words of the bank in the title
    job("MedHigh Ltd", fit="med-high")
    job("Sixth Ltd", fit="med-low")
    client.post("/api/today/seen", json={})                                         # none of them is "new" any more
    assert names(client) == ["Odoo Ltd", "High Ltd", "MedHigh Ltd", "Med Ltd", "Sixth Ltd"]
    first = best(client)[0]
    assert first["detail"].startswith("fit: high · ") and first["detail"].endswith("your bank has: Python, Odoo")
    assert first["action"] == {"label": "Make CV", "href": f"#/lead/{first['lead_id']}/make"}       # no posting yet: it starts there
    view = next(s for s in today(client)["sections"] if s["key"] == "best5")
    assert view["title"] == "This week's best 5 to apply to" and view["bulk"] == {"label": "Seen — until next Monday", "path": "/today/best5/seen"}
    waiting = sum(len(s["items"]) for s in today(client)["sections"] if s["key"] not in ("best5", "next5"))
    assert today(client)["count"] == waiting                                        # a suggestion is not something that waits


def test_what_a_working_student_can_not_take_and_what_is_dealt_with_is_left_out(client, clock):
    clear(client)
    keep = add_job(client, "Keep Ltd", fit="high")
    add_job(client, "Intern Ltd", fit="high", title="Praktikum Data Engineering")
    add_job(client, "Fulltime Ltd", fit="high", title="Data Engineer (Vollzeit)")
    long_hours = add_job(client, "Hours Ltd", fit="high")
    client.put(f"/api/leads/{long_hours['id']}/posting", json={"text": "Werkstudent Data, 30 Stunden pro Woche, Python und SQL. " * 3})
    hidden = add_job(client, "Hidden Ltd", fit="high")
    client.patch(f"/api/leads/{hidden['id']}", json={"hidden": True})
    applied = add_job(client, "Applied Ltd", fit="high")
    put(client, applied, status="applied")
    add_job(client, "Applied Ltd", fit="high", title="Werkstudent BI")              # the same company again
    add_job(client, "Keep Ltd", fit="med", title="Werkstudent BI")                  # one company once: its best lead
    client.post("/api/today/seen", json={})
    assert [(i["company"], i["lead_id"]) for i in best(client)] == [("Keep Ltd", keep["id"])]


def test_make_cv_spends_nothing_until_it_is_clicked(client, deps, clock):
    counted(deps)
    clear(client)
    lead = add_job(client, "Posting Ltd", fit="high")
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent Data (m/w/d), 16–20 Stunden pro Woche. Python, SQL und Odoo. " * 3})
    client.post("/api/today/seen", json={})
    spent = used(deps)
    [line] = best(client)
    assert used(deps) == spent
    assert line["action"] == {"label": "Make CV — 1 AI request", "href": f"#/lead/{lead['id']}/cv"}
    assert line["start"] == {"path": f"/leads/{lead['id']}/cv-runs"}
    run = client.post("/api" + line["start"]["path"], json={})                      # the click
    assert run.status_code in (200, 202) and used(deps) == spent + 1
    [line] = best(client)                                                            # it has a CV now: the next step is to look at it
    assert line["action"] == {"label": "Open CV", "href": f"#/lead/{lead['id']}/cv"} and "start" not in line


def test_seen_puts_the_card_away_until_next_monday(client, clock):
    clear(client)
    add_job(client, "Keep Ltd", fit="high")
    client.post("/api/today/seen", json={})
    assert names(client) == ["Keep Ltd"]                                            # Saturday 28 November
    r = client.post("/api/today/best5/seen", json={})
    assert r.status_code == 200 and [s["items"] for s in r.json()["sections"] if s["key"] == "best5"] == [[]]
    at(clock, 2026, 11, 29)
    assert names(client) == []                                                      # Sunday: the same week
    at(clock, 2026, 11, 30)
    assert names(client) == ["Keep Ltd"]                                            # Monday: this week's five
    assert client.post("/api/today/best5/seen", json={}, headers={"Origin": "http://evil.example"}).status_code == 403


def test_the_first_day_has_both_lists(client):
    view = today(client)                                    # a fresh install: "Start here", and the best five beside it (T138)
    start = next(s for s in view["sections"] if s["key"] == "start")["items"]
    assert start and best(client) and not {i["lead_id"] for i in start} & {i["lead_id"] for i in best(client)}

"""T37 — S2: deadlines and follow-up dates as an iCalendar file, and the to-apply column in the order
of urgency. Literal dates; the fixture clock is 2026-11-28 12:00 UTC."""
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_pipeline_board import at, put
from tests.test_today import add_job

HEAD = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//JobHunt//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
        "X-WR-CALNAME:JobHunt"]


def ics(client) -> str:
    r = client.get("/api/calendar.ics")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    assert r.headers["content-disposition"] == 'attachment; filename="jobhunt.ics"'
    return r.content.decode("utf-8")


def events(text: str) -> list[list[str]]:
    """The VEVENT blocks, lines unfolded."""
    lines = text.replace("\r\n ", "").split("\r\n")
    out, current = [], None
    for line in lines:
        if line == "BEGIN:VEVENT":
            current = []
        elif line == "END:VEVENT":
            out.append(current)
            current = None
        elif current is not None:
            current.append(line)
    return out


def deadline(client, company, text, saved=True) -> dict:
    lead = lead_of(client, company)
    if saved:
        client.patch(f"/api/leads/{lead['id']}", json={"saved": True})
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": f"Werkstudent, 20 h/Woche. {text}"})
    return lead


def test_one_deadline_and_one_follow_up_make_a_literal_calendar(client, clock):
    for app in client.get("/api/applications").json()["applications"]:      # the fixture's own applications: closed
        put(client, {"id": app["lead_id"]}, status="rejected")
    mueller = deadline(client, MUELLER, "Bewerbungsfrist: 04.12.2026")
    wide = lead_of(client, "Northwind AG")
    put(client, wide, status="applied", next_step="Call Ms Weber\nask about the start; bring CV, letter")
    text = ics(client)
    assert text.endswith("END:VCALENDAR\r\n") and "\n" not in text.replace("\r\n", "")
    assert text.split("\r\n")[:6] == HEAD
    assert events(text) == [
        [f"UID:jobhunt-deadline-{mueller['id']}@jobhunt.local", "DTSTAMP:20261128T120000Z",
         "DTSTART;VALUE=DATE:20261204", "DTEND;VALUE=DATE:20261205",
         "SUMMARY:Deadline: Müller & Söhne GmbH — Werkstudent (m/w/d) KI/Agenten",
         f"DESCRIPTION:Applications close on 2026-12-04. No CV yet.\\nhttp://127.0.0.1:8765/#/lead/{mueller['id']}/cv",
         "TRANSP:TRANSPARENT", "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Deadline tomorrow: Müller & Söhne GmbH",
         "TRIGGER:-PT15H", "END:VALARM"],
        [f"UID:jobhunt-followup-{wide['id']}@jobhunt.local", "DTSTAMP:20261128T120000Z",
         "DTSTART;VALUE=DATE:20261205", "DTEND;VALUE=DATE:20261206",
         f"SUMMARY:Follow up: Northwind AG — {wide['title']}",
         "DESCRIPTION:Applied on 2026-11-28. Next step: Call Ms Weber\\nask about the start\; bring CV\\, letter"
         f"\\nhttp://127.0.0.1:8765/#/lead/{wide['id']}/activity",
         "TRANSP:TRANSPARENT"]]


def test_uids_stay_the_same_so_a_second_import_updates_the_calendar(client, clock):
    deadline(client, MUELLER, "Bewerbungsfrist: 04.12.2026")
    first = [e[0] for e in events(ics(client))]
    at(clock, 2026, 11, 30)
    assert [e[0] for e in events(ics(client))] == first and len(set(first)) == len(first)


def test_long_lines_are_folded_at_75_octets_and_unfold_to_the_same_text(client):
    long = add_job(client, "Überlange Gesellschaft für angewandte Künstliche Intelligenz und Prozessautomatisierung mbH")
    deadline(client, long["company"], "Bewerbungsfrist: 04.12.2026")
    text = ics(client)
    assert all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n"))
    assert ("SUMMARY:Deadline: Überlange Gesellschaft für angewandte Künstliche Intelligenz und "
            "Prozessautomatisierung mbH — Werkstudent Data") in [l for e in events(text) for l in e]


def test_jobs_that_need_no_reminder_have_no_event(client, clock):
    mueller = deadline(client, MUELLER, "Bewerbungsfrist: 04.12.2026")
    deadline(client, "Northwind AG", "Bewerbungsfrist: 04.12.2026", saved=False)       # not saved: not mine
    uid = f"UID:jobhunt-deadline-{mueller['id']}@jobhunt.local"
    assert [e[0] for e in events(ics(client)) if "deadline" in e[0]] == [uid]
    at(clock, 2026, 12, 5)                                                              # passed
    assert [e[0] for e in events(ics(client)) if "deadline" in e[0]] == []
    at(clock, 2026, 11, 28)
    put(client, mueller, status="applied")                                              # applied: a follow-up instead
    assert [e[0] for e in events(ics(client)) if str(mueller["id"]) in e[0]] == [f"UID:jobhunt-followup-{mueller['id']}@jobhunt.local"]
    put(client, mueller, status="rejected")
    assert [e[0] for e in events(ics(client)) if str(mueller["id"]) in e[0]] == []


def test_to_apply_applications_come_soonest_deadline_first(client, clock):
    names = ["Northwind AG", MUELLER, "Contoso Energy", "Adatum SE"]
    for name in names:
        put(client, lead_of(client, name), status="to-apply")
    deadline(client, MUELLER, "Bewerbungsfrist: 04.12.2026", saved=False)
    deadline(client, "Contoso Energy", "Bewerbungsfrist: 01.12.2026", saved=False)
    deadline(client, "Adatum SE", "Bewerbungsfrist: 20.11.2026", saved=False)          # passed
    board = client.get("/api/applications").json()["applications"]
    waiting = [(a["company"], a["closes_on"], a["closes_in_days"]) for a in board if a["status"] == "to-apply" and a["company"] in names]
    assert waiting == [("Contoso Energy", "2026-12-01", 3), (MUELLER, "2026-12-04", 6), ("Northwind AG", None, None),
                       ("Adatum SE", "2026-11-20", -8)]
    assert [a["status"] for a in board][:len([a for a in board if a["status"] == "to-apply"])] == ["to-apply"] * len(
        [a for a in board if a["status"] == "to-apply"])

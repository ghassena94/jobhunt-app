"""T156–T158 — the interview stage: an application that is in an interview is not nudged like one nobody answered;
it has a date (place, interviewer), Today counts down to it and links the Prep tab, the calendar file has the event,
and the e-mail the app drafts is the one the stage needs (a thank-you after the interview, a follow-up some days
later). Literal dates; the fixture clock is 2026-11-28 12:00 UTC."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_follow_up
from jobhunt.profile import load_profile
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_calendar import events as ics_events, ics
from tests.test_pipeline_board import at, board, events, put
from tests.test_today import line, section, today

WHEN = {"at": "2026-12-03T14:00", "place": "Zoom — https://zoom.example/j/1", "interviewer": "Frau Weber"}


def interview(client, lead, **more):
    put(client, lead, status="applied")
    return put(client, lead, interview={**WHEN, **more})


# ---- no follow-up nudges while the interview runs ------------------------------------------------------------

def test_an_application_in_an_interview_is_not_nudged_to_follow_up(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")                                     # follow-up on 2026-12-05 (set by the app)
    put(client, lead, status="interview")
    at(clock, 2026, 12, 6)
    assert board(client)[MUELLER]["follow_up_due"] is False and board(client)[MUELLER]["nudge"] is None
    assert line(client, "follow_ups", MUELLER) is None
    assert not [e for e in ics_events(ics(client)) if e[0].startswith(f"UID:jobhunt-followup-{lead['id']}@")]
    put(client, lead, status="applied")                                     # back to waiting: a follow-up in a week, as for any
    at(clock, 2026, 12, 13)
    assert board(client)[MUELLER]["follow_up_due"] is True


def test_an_interview_without_a_date_asks_for_the_date(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    put(client, lead, status="interview")
    assert line(client, "interviews", MUELLER) == {
        "lead_id": lead["id"], "company": MUELLER, "title": lead["title"], "category": lead["category"],
        "detail": "in the interview stage — no date yet: add it for the countdown, the calendar and the thank-you",
        "action": {"label": "Set the date", "href": f"#/lead/{lead['id']}/activity"}}


# ---- the date -------------------------------------------------------------------------------------------------

def test_an_interview_date_moves_the_application_to_interview_and_is_in_the_timeline(client, clock):
    lead = lead_of(client, MUELLER)
    done = interview(client, lead)
    assert done["application"]["status"] == "interview"
    assert done["application"]["interview"] == {**WHEN, "thanked_on": None, "followed_up_on": None}
    assert events(client, lead)[-2:] == [("status", "applied → interview"),
                                         ("interview", "2026-12-03 14:00 · Zoom — https://zoom.example/j/1 · Frau Weber")]
    assert board(client)[MUELLER]["interview"]["at"] == "2026-12-03T14:00" and board(client)[MUELLER]["interview_in_days"] == 5
    put(client, lead, interview={"at": "2026-12-04"})                       # moved, a day without a time; the rest is kept
    assert board(client)[MUELLER]["interview"] == {**WHEN, "at": "2026-12-04", "thanked_on": None, "followed_up_on": None}
    put(client, lead, interview={"at": ""})                                 # cleared: the status is the user's to change
    assert board(client)[MUELLER]["interview"] is None and board(client)[MUELLER]["status"] == "interview"


def test_a_date_that_is_none_is_refused_and_nothing_changes(client):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    for bad in ({"at": "next Tuesday"}, {"at": "2026-02-30"}, {"at": "2026-12-03T25:00"}, {"at": "2026-12-03", "place": "x" * 400},
                {"at": "2026-12-03", "more": 1}):
        r = client.put(f"/api/leads/{lead['id']}/application", json={"interview": bad})
        assert r.status_code == 422, bad
    assert board(client)[MUELLER]["status"] == "applied" and board(client)[MUELLER]["interview"] is None


# ---- Today ----------------------------------------------------------------------------------------------------

def test_today_counts_down_to_the_interview_and_links_the_prep_tab(client, clock):
    lead = lead_of(client, MUELLER)
    interview(client, lead)
    view = today(client)
    assert [(s["key"], s["title"]) for s in view["sections"]][0] == ("interviews", "Upcoming interviews")
    assert line(client, "interviews", MUELLER) == {
        "lead_id": lead["id"], "company": MUELLER, "title": lead["title"], "category": lead["category"],
        "detail": "Interview in 5 days · Thursday 3 December, 14:00 · Zoom — https://zoom.example/j/1 · with Frau Weber",
        "action": {"label": "Prep", "href": f"#/lead/{lead['id']}/prep"}}
    at(clock, 2026, 12, 2)
    assert line(client, "interviews", MUELLER)["detail"].startswith("Interview tomorrow · Thursday 3 December, 14:00")
    at(clock, 2026, 12, 3)
    assert line(client, "interviews", MUELLER)["detail"].startswith("Interview today · 14:00 · Zoom")
    assert "afterwards: a thank-you within 24 h" in line(client, "interviews", MUELLER)["detail"]
    at(clock, 2026, 12, 4)
    assert line(client, "interviews", MUELLER) is None                      # it is over: the thank-you is the line now


def test_after_the_interview_a_thank_you_is_due_for_a_day_and_done_ends_it(client, clock):
    lead = lead_of(client, MUELLER)
    interview(client, lead)
    at(clock, 2026, 12, 4)
    due = line(client, "follow_ups", MUELLER)
    assert due["detail"] == "interview was yesterday (2026-12-03) — send a short thank-you within 24 h"
    assert due["action"] == {"label": "Draft thank-you", "href": f"#/lead/{lead['id']}/activity"}
    assert due["second"] == {"label": "Sent", "path": f"/leads/{lead['id']}/application/thanked"}
    assert board(client)[MUELLER]["thank_you_due"] is True
    r = client.post(f"/api/leads/{lead['id']}/application/thanked", json={})
    assert r.status_code == 200 and r.json()["application"]["interview"]["thanked_on"] == "2026-12-04"
    assert line(client, "follow_ups", MUELLER) is None and events(client, lead)[-1] == ("thank_you", "sent")
    assert client.post(f"/api/leads/{lead_of(client, 'Northwind AG')['id']}/application/thanked", json={}).status_code == 409


def test_the_thank_you_line_goes_away_by_itself_and_a_follow_up_comes_after_five_quiet_days(client, clock):
    lead = lead_of(client, MUELLER)
    interview(client, lead)
    at(clock, 2026, 12, 6)                                                  # three days: a thank-you is late now
    assert line(client, "follow_ups", MUELLER) is None
    at(clock, 2026, 12, 8)
    due = line(client, "follow_ups", MUELLER)
    assert due["detail"] == "5 days since your interview (2026-12-03), no word — a short follow-up is fine now"
    assert due["action"]["label"] == "Draft e-mail" and due["second"] == {
        "label": "Done · +7", "path": f"/leads/{lead['id']}/application/followed-up"}
    assert board(client)[MUELLER]["interview_follow_up_due"] is True
    client.post(f"/api/leads/{lead['id']}/application/followed-up", json={})
    assert line(client, "follow_ups", MUELLER) is None
    at(clock, 2026, 12, 15)                                                 # a week after the follow-up: once more
    assert "12 days since your interview" in line(client, "follow_ups", MUELLER)["detail"]
    put(client, lead, status="offer")                                       # an answer ends it
    assert line(client, "follow_ups", MUELLER) is None


def test_news_after_the_interview_ends_the_follow_up_reminder(client, clock):
    lead = lead_of(client, MUELLER)
    interview(client, lead)
    at(clock, 2026, 12, 7)
    put(client, lead, notes="They called: second round next week")
    at(clock, 2026, 12, 9)
    assert line(client, "follow_ups", MUELLER) is None
    at(clock, 2026, 12, 14)                                                 # a quiet week after that news
    assert line(client, "follow_ups", MUELLER) is not None


# ---- the calendar file ---------------------------------------------------------------------------------------

def test_the_calendar_file_has_the_interview_with_its_time_and_place(client, clock):
    for app in client.get("/api/applications").json()["applications"]:
        put(client, {"id": app["lead_id"]}, status="rejected")
    lead = lead_of(client, MUELLER)
    interview(client, lead)
    assert ics_events(ics(client)) == [
        [f"UID:jobhunt-interview-{lead['id']}@jobhunt.local", "DTSTAMP:20261128T120000Z",
         "DTSTART;TZID=Europe/Berlin:20261203T140000", "DTEND;TZID=Europe/Berlin:20261203T150000",
         f"SUMMARY:Interview: {MUELLER} — {lead['title']}",
         f"DESCRIPTION:With Frau Weber. Prepare: http://127.0.0.1:8765/#/lead/{lead['id']}/prep",
         "LOCATION:Zoom — https://zoom.example/j/1",
         "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:Interview tomorrow: {MUELLER}", "TRIGGER:-P1D", "END:VALARM",
         "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:Interview in 30 minutes: {MUELLER}", "TRIGGER:-PT30M", "END:VALARM"]]
    put(client, lead, interview={"at": "2026-12-04", "place": "", "interviewer": ""})
    assert ics_events(ics(client))[0][2:6] == ["DTSTART;VALUE=DATE:20261204", "DTEND;VALUE=DATE:20261205",
                                              f"SUMMARY:Interview: {MUELLER} — {lead['title']}",
                                              f"DESCRIPTION:Prepare: http://127.0.0.1:8765/#/lead/{lead['id']}/prep"]


# ---- the e-mails ---------------------------------------------------------------------------------------------

LEAD = LeadInfo(company="Müller & Söhne GmbH", title="Werkstudent (m/w/d) KI/Agenten", label="AI Automation")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def test_a_thank_you_may_thank_for_the_interview_and_names_no_other_date(profile):
    answer = {"language": "en", "subject": "Thank you — Werkstudent KI/Agenten", "greeting": "Dear Ms Weber,",
              "paragraphs": ["Thank you for the interview on 3 December 2026 and for your time.",
                             "After 4 rounds at other firms I know what I want.",
                             "I am still very interested in the position and happy to send anything you need."],
              "closing": "Kind regards,\nAlex Example"}
    provider = FakeProvider({"follow_up": answer})
    mail, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "en", provider, kind="thank_you",
                              interview_on=date(2026, 12, 3), contact="Ms Weber")
    assert mail.kind == "thank_you" and mail.subject == "Thank you — Werkstudent KI/Agenten"
    assert mail.text.startswith("Dear Ms Weber,\n\nThank you for the interview on 3 December 2026 and for your time.\n\nI am still")
    assert [f.rule for f in mail.findings] and all("4 rounds" in f.message for f in mail.findings)    # the invented number went
    request = provider.requests[0]
    assert "<interview_on>2026-12-03</interview_on>" in request.user and "<contact>Ms Weber</contact>" in request.user
    assert "thank-you" in request.system and "has not been answered" not in request.system


def test_a_status_follow_up_still_may_not_speak_of_an_interview_nobody_had(profile):
    answer = {"language": "en", "subject": "Follow-up", "greeting": "Dear Hiring Team,",
              "paragraphs": ["Thank you for the interview last week.", "I am still very interested in the position."],
              "closing": "Kind regards,\nAlex Example"}
    mail, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "en", FakeProvider({"follow_up": answer}))
    assert mail.kind == "status" and "interview" not in mail.text and [f.rule for f in mail.findings] == ["contact"]


def test_the_fake_provider_writes_each_kind_in_both_languages(profile):
    for kind, word in (("thank_you", "Thank you"), ("after_interview", "interview on")):
        mail, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "en", FakeProvider(), kind=kind, interview_on=date(2026, 12, 3))
        assert mail.findings == [] and word in mail.text, (kind, mail.text)
        german, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "de", FakeProvider(), kind=kind, interview_on=date(2026, 12, 3))
        assert german.findings == [] and "Gespräch" in german.text and german.language == "de", (kind, german.text)


def test_the_route_drafts_the_e_mail_the_stage_needs(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied", applied_on="2026-11-21")
    kind = lambda **body: client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en", **body}).json()["follow_up"]["kind"]
    assert kind() == "status"
    put(client, lead, interview=WHEN)
    r = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"})      # before the interview there is nothing to send (T177)
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_send"
    at(clock, 2026, 12, 4)
    made = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"}).json()["follow_up"]
    assert made["kind"] == "thank_you" and "Thank you" in made["text"] and made["findings"] == []
    at(clock, 2026, 12, 9)
    assert kind() == "after_interview"
    assert kind(kind="thank_you") == "thank_you"                            # the user's choice wins
    r = client.post(f"/api/leads/{lead_of(client, 'Northwind AG')['id']}/follow-up", json={"kind": "thank_you"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_applied"

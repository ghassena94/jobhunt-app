"""The interview stage: an application that is in an interview is not nudged like one nobody answered;
it has a date (place, interviewer), Today counts down to it and links the Prep tab,
and the e-mail the app drafts is the one the stage needs (a thank-you after the interview, a follow-up some days
later). Literal dates; the fixture clock is 2026-11-28 12:00 UTC."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_follow_up
from jobhunt.profile import load_profile
from tests.helpers import MUELLER, at, board, events, lead_of, line, put, today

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
    put(client, lead, status="applied")                                     # back to waiting: a follow-up in a week, as for any
    at(clock, 2026, 12, 13)
    assert board(client)[MUELLER]["follow_up_due"] is True


def test_an_interview_without_a_date_asks_for_the_date(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    put(client, lead, status="interview")
    assert line(client, "interviews", MUELLER) == {
        "lead_id": lead["id"], "company": MUELLER, "title": lead["title"], "category": lead["category"],
        "detail": "in the interview stage — no date yet: add it for the countdown and the thank-you",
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


# ---- the e-mails ---------------------------------------------------------------------------------------------

LEAD = LeadInfo(company="Müller & Söhne GmbH", title="Werkstudent (m/w/d) KI/Agenten", label="AI Automation")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def test_a_thank_you_thanks_for_the_interview(profile):
    answer = {"language": "en", "subject": "Thank you — Werkstudent KI/Agenten", "greeting": "Dear Ms Weber,",
              "paragraphs": ["Thank you for the interview on 3 December 2026 and for your time.",
                             "After 4 rounds at other firms I know what I want.",
                             "I am still very interested in the position and happy to send anything you need."],
              "closing": "Kind regards,\nAlex Example"}
    provider = FakeProvider({"follow_up": answer})
    mail, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "en", provider, kind="thank_you",
                              interview_on=date(2026, 12, 3), contact="Ms Weber")
    assert mail.kind == "thank_you" and mail.subject == "Thank you — Werkstudent KI/Agenten"
    assert mail.text.startswith("Dear Ms Weber,\n\nThank you for the interview on 3 December 2026 and for your time.\n\nAfter 4 rounds")
    assert mail.findings == []
    request = provider.requests[0]
    assert "<interview_on>2026-12-03</interview_on>" in request.user and "<contact>Ms Weber</contact>" in request.user
    assert "thank-you" in request.system and "has not been answered" not in request.system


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
    r = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"})      # before the interview there is nothing to send
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_send"
    at(clock, 2026, 12, 4)
    made = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"}).json()["follow_up"]
    assert made["kind"] == "thank_you" and "Thank you" in made["text"] and made["findings"] == []
    at(clock, 2026, 12, 9)
    assert kind() == "after_interview"
    assert kind(kind="thank_you") == "thank_you"                            # the user's choice wins
    r = client.post(f"/api/leads/{lead_of(client, 'Northwind AG')['id']}/follow-up", json={"kind": "thank_you"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_applied"


# ---- the thank-you and what there is to send around an interview ---------------------------------------------------

def test_an_interview_on_a_job_never_marked_applied_can_still_be_thanked_for(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, interview={"at": "2026-11-27T10:00"})
    assert board(client)[MUELLER]["status"] == "interview" and board(client)[MUELLER]["applied_on"] == "2026-11-28"
    made = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"})
    assert made.status_code == 200 and made.json()["follow_up"]["kind"] == "thank_you"


def test_between_the_thank_you_and_day_five_there_is_nothing_to_send(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied", applied_on="2026-11-21")
    put(client, lead, interview={"at": "2026-12-03T14:00"})
    at(clock, 2026, 12, 4)
    assert client.post(f"/api/leads/{lead['id']}/application/thanked", json={}).status_code == 200
    assert client.post(f"/api/leads/{lead['id']}/application/thanked", json={}).status_code == 200
    assert [e for e in events(client, lead) if e[0] == "thank_you"] == [("thank_you", "sent")]          # once
    r = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_send"
    put(client, lead, interview={"at": "2026-12-03T15:00"})                 # the time corrected: the thank-you stays sent
    assert board(client)[MUELLER]["interview"]["thanked_on"] == "2026-12-04" and line(client, "follow_ups", MUELLER) is None
    at(clock, 2026, 12, 8)
    assert client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"}).json()["follow_up"]["kind"] == "after_interview"


def test_a_year_no_calendar_has_is_refused(client):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    for bad in ("9999-12-31T23:30", "9999-12-31", "0001-01-01"):
        assert client.put(f"/api/leads/{lead['id']}/application", json={"interview": {"at": bad}}).status_code == 422, bad


def test_the_thank_you_has_the_address_of_the_interviewer_who_is_a_contact(client, clock):
    from tests.helpers import MUELLER, lead_of
    lead = lead_of(client, MUELLER)
    people = [{"name": "Tom Recruiter", "role": "recruiter", "email": "tom@mueller.example", "linkedin": ""},
              {"name": "Frau Dr. Jana Weber", "role": "hiring manager", "email": "jana.weber@mueller.example", "linkedin": ""}]
    assert client.put(f"/api/leads/{lead['id']}/contacts", json={"contacts": people}).status_code == 200
    put(client, lead, status="applied")
    make = lambda: client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"})
    for typed in ("Frau Weber", "Jana Weber", "jana weber", "Ms Weber", "Dr. Weber"):
        put(client, lead, interview={"at": "2026-11-27T14:00", "interviewer": typed})
        mail = make().json()["follow_up"]
        assert (mail["kind"], mail["to"], mail["to_name"]) == ("thank_you", "jana.weber@mueller.example", typed), typed
    put(client, lead, interview={"at": "2026-11-27T14:00", "interviewer": "Herr Schmidt"})       # nobody of the list: no address is guessed
    mail = make().json()["follow_up"]
    assert (mail["to"], mail["to_name"]) == ("", "Herr Schmidt")
    put(client, lead, interview={"at": "2026-11-27T14:00", "interviewer": "Petra Weber"})        # another Weber
    assert make().json()["follow_up"]["to"] == ""


def test_before_an_interview_the_server_has_nothing_to_send_either(client, clock):
    from tests.helpers import MUELLER, lead_of
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    put(client, lead, interview={"at": "2026-12-03T14:00"})
    r = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_send", r.text
    assert "interview" in r.json()["error"]["message"] and client.get(f"/api/leads/{lead['id']}").json()["docs"].get("follow_up") is None
    put(client, lead, interview={"at": ""})                                    # in the interview stage without a date: the same
    assert client.get(f"/api/leads/{lead['id']}").json()["application"]["status"] == "interview"
    assert client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"}).status_code == 409
    put(client, lead, status="applied")                                        # nobody answered after all: the question is fine again
    assert client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"}).json()["follow_up"]["kind"] == "status"


def test_after_an_interview_the_checklist_has_no_follow_up_date(client, clock):
    from tests.helpers import MUELLER, lead_of
    lead = lead_of(client, MUELLER)
    steps = lambda: {s["key"]: s["done"] for s in client.get(f"/api/leads/{lead['id']}").json()["checklist"]["steps"]}
    put(client, lead, status="applied")
    assert steps()["follow_up"] is True
    put(client, lead, interview={"at": "2026-12-03T14:00"})
    assert "follow_up" not in steps() and client.get(f"/api/leads/{lead['id']}").json()["checklist"]["next"] is None or "follow_up" not in steps()
    put(client, lead, status="applied")
    assert "follow_up" in steps()


def test_a_thank_you_greets_with_the_surname(cv_repo):
    from datetime import date

    from jobhunt.ai.fake import FakeProvider
    from jobhunt.letters import write_follow_up
    from jobhunt.profile import load_profile
    from tests.helpers import LETTER_LEAD
    answer = {"language": "de", "subject": "Vielen Dank", "greeting": "Sehr geehrte Frau Özlem,",
              "paragraphs": ["vielen Dank für das Gespräch am 3. Dezember 2026."], "closing": "Mit freundlichen Grüßen\nAlex Example"}
    mail, _ = write_follow_up(LETTER_LEAD, date(2026, 11, 21), load_profile(cv_repo, "hybrid"), "de", FakeProvider({"follow_up": answer}),
                              kind="thank_you", interview_on=date(2026, 12, 3), contact="Frau Özlem Yılmaz")
    assert mail.text.startswith("Sehr geehrte Frau Yılmaz,")


def test_the_company_is_no_person_whose_name_repairs_a_greeting(cv_repo):
    from jobhunt.ai.fake import FakeProvider
    from jobhunt.letters import write_follow_up
    from jobhunt.profile import load_profile
    from jobhunt.prompts import LeadInfo
    answer = {"language": "de", "subject": "Vielen Dank", "greeting": "Sehr geehrte Frau Fischer,",
              "paragraphs": ["vielen Dank für das Gespräch am 3. Dezember 2026."], "closing": "Mit freundlichen Grüßen\nAlex Example"}
    info = LeadInfo(company="Fischer Consulting GmbH", title="Werkstudent Data", label="", location="Berlin", url="")
    mail, _ = write_follow_up(info, date(2026, 11, 21), load_profile(cv_repo, "hybrid"), "de", FakeProvider({"follow_up": answer}),
                              kind="thank_you", interview_on=date(2026, 12, 3), contact="Frau Fischer")
    assert mail.text.startswith("Sehr geehrte Frau Fischer,")

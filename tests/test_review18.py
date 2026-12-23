"""The independent review of iteration 18 (VERIFICATION §21.2) — each finding that was fixed, with the reviewer's
inputs. Red before the fix."""
import pytest

from jobhunt.contacts import extract_contacts
from jobhunt.language import form_of_address, percent_style
from jobhunt.letterpdf import subject_title
from jobhunt.letters import du_greeting
from jobhunt.posting.documents import required_documents
from jobhunt.posting.facts import start_day
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_pipeline_board import at, board, events, put
from tests.test_today import line


# 7 — a start date needs a word that says it is one
@pytest.mark.parametrize("text, day", [
    ("Wir sind zum 1. Januar 2025 nach Berlin umgezogen.", None), ("As of December 2023 we have 200 employees.", None),
    ("Per 01.01.2024 gilt ein neuer Tarif.", None), ("Seit dem Start im Januar 2021 wachsen wir.", None),
    ("Ab März 2022 Marktführer; Start: 01.02.2027", "2027-02-01"), ("Rückmeldung zum 5. Januar 2027.", None),
    ("Wir suchen dich ab 1. März 2027.", "2027-03-01"), ("Wir suchen zum 1. Juli 2026 eine:n Werkstudent:in.", "2026-07-01"),
    ("We are looking for a working student as of March 2027.", "2027-03-01"),
])
def test_history_is_no_start_date(text, day):
    assert start_day(text) == day


# 8 — who is a contact
@pytest.mark.parametrize("text", [
    "Contact Us Today! Apply Now", "Kontakt: Berlin Mitte, Friedrichstraße 1", "Kontakt: Deutsche Bahn AG",
    "Get in touch with Machine Learning Operations", "Recruiter Python Developer wanted. Contact Software Engineering Berlin",
])
def test_these_name_nobody(text):
    assert [c["name"] for c in extract_contacts(text) if c["name"]] == []


def test_a_name_with_an_apostrophe_after_a_role():
    assert extract_contacts("Hiring Manager: Sarah O'Connor")[0]["name"] == "Sarah O'Connor"


# 9 — "not needed" belongs to the document it stands with
@pytest.mark.parametrize("text, needed", [
    ("Ein Anschreiben ist nicht nötig, dein CV reicht.", {"cv": True, "cover_letter": False}),
    ("A cover letter is not required but a CV is.", {"cv": True, "cover_letter": False}),
    ("Anschreiben nicht vergessen! Ohne Lebenslauf geht es nicht.", {"cv": True, "cover_letter": True}),
    ("We do not require a cover letter.", {"cover_letter": False}),
    ("Wir verzichten bewusst auf Anschreiben und Zeugnisse.", {"cover_letter": False, "certificates": False}),
    ("Sende uns dein Anschreiben und kein Foto.", {"cover_letter": True}),
])
def test_what_is_not_needed(text, needed):
    assert {d["key"]: d["needed"] for d in required_documents(text)} == needed


# 10–14 — the interview's edges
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


# 15–18 — words
def test_a_sie_posting_that_mentions_its_du_culture_is_formal():
    text = "Ihre Aufgaben: Sie entwickeln. Ihr Profil: Sie studieren. Wir bieten: Duz-Kultur (per du), flache Hierarchien, du-Kultur."
    assert form_of_address(text) == "sie"
    assert form_of_address("The DU-145 cell line. DU and du Pont. Dir. of Eng. Dir. Dir.") is None
    assert form_of_address("Das bringst Du mit: Du studierst Informatik. Wir freuen uns auf Dich!") == "du"


def test_per_cent_inside_a_link_or_a_word_is_left_alone():
    assert percent_style("https://x.de/a%20b?q=50%25 und 100%ig, aber 50% mehr", "de") == "https://x.de/a%20b?q=50%25 und 100%ig, aber 50 % mehr"


@pytest.mark.parametrize("title, said", [
    ("Plug/in Developer", "Plug/in Developer"), ("Dev/in-house", "Dev/in-house"), ("Sign_in Flow Engineer", "Sign_in Flow Engineer"),
    ("Check:in", "Check:in"), ("Opt*in Manager", "Opt*in Manager"), ("Stand/in Teacher", "Stand/in Teacher"),
    ("Praktikant/-in Marketing", "Praktikant Marketing"), ("Berater:in Data", "Berater Data"), ("Entwickler*innen KI", "Entwickler KI"),
])
def test_only_a_gender_ending_is_cut_from_a_title(title, said):
    assert subject_title(title) == said


@pytest.mark.parametrize("company, greeting", [
    ("Company, Inc.", "Liebes Team von Company,"), ("ACME GmbH,", "Liebes Team von ACME,"), ("Müller AG (Berlin)", "Liebes Team von Müller,"),
    ("", "Hallo zusammen,"), ("Horn & Company GmbH", "Liebes Team von Horn & Company,"),
])
def test_the_du_greeting_of_odd_company_names(company, greeting):
    assert du_greeting(company) == greeting

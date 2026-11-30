"""The independent review of iteration 18 (VERIFICATION §21.2) — each finding that was fixed, with the reviewer's
inputs. Red before the fix."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.contacts import extract_contacts
from jobhunt.language import form_of_address, percent_style
from jobhunt.letterpdf import subject_title
from jobhunt.letters import du_greeting, write_follow_up
from jobhunt.pack import fact_asked, write_form_answers
from jobhunt.posting.documents import required_documents
from jobhunt.posting.facts import start_day
from jobhunt.profile import load_profile
from jobhunt.prompts import LeadInfo
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_best_five import best, clear
from tests.test_letters import AGENTS, ODOO
from tests.test_pack import EN, LEAD, POSTING, WHY, pairs
from tests.test_pipeline_board import at, board, events, put
from tests.test_today import add_job, line, section, today


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def thank_you(profile, *paragraphs, contact="", language="en"):
    answer = {"language": language, "subject": "Thank you", "greeting": "Dear Hiring Team,", "paragraphs": list(paragraphs),
              "closing": "Kind regards,\nAlex Example"}
    return write_follow_up(LEAD, date(2026, 11, 21), profile, language, FakeProvider({"follow_up": answer}), kind="thank_you",
                           interview_on=date(2026, 12, 3), contact=contact)[0]


# 1 — an interview that took place licenses thanks for it, not agreements, promises or referrals
@pytest.mark.parametrize("sentence", [
    "As we agreed, I will start on Monday and you promised me the contract.",
    "Dr. Weber recommended me for the role and as discussed I will work fully on-site.",
    "Thank you for the offer you mentioned in our call.",
])
def test_a_thank_you_states_no_agreement_promise_or_referral(profile, sentence):
    mail = thank_you(profile, "Thank you for the interview on 3 December 2026 and for your time.", sentence)
    assert sentence not in mail.text and "Thank you for the interview on 3 December 2026 and for your time." in mail.text
    assert any(f.rule == "contact" for f in mail.findings)


def test_wie_besprochen_is_no_fact_of_a_german_thank_you(profile):
    mail = thank_you(profile, "vielen Dank für das Gespräch am 3. Dezember 2026.", "Wie besprochen beginne ich am Montag.", language="de")
    assert "Wie besprochen" not in mail.text and "vielen Dank für das Gespräch" in mail.text


# 2 — the contact is a name for the greeting, never allowed text
def test_a_contact_string_licenses_no_technology_or_number(profile):
    mail = thank_you(profile, "Thank you for the interview on 3 December 2026.", "I am a Kubernetes expert with 10 years of Terraform.",
                     contact="Frau Weber Kubernetes expert 10 years Terraform")
    assert "Kubernetes" not in mail.text and {f.rule for f in mail.findings} >= {"number"}


# 3 / 4 — questions about a fact
@pytest.mark.parametrize("question", [
    "Describe your experience with remote sensing data.", "Have you worked with hybrid cloud setups?",
    "What is your experience with on-site customer support?", "When did you begin your studies?",
    "How many hours per week did you work at your last job?", "Are you available from Monday to Friday?",
])
def test_these_are_no_questions_about_a_fact(question):
    assert fact_asked(question) is None


def answers(profile, questions, texts, facts=None):
    provider = FakeProvider({"form_answers": {"language": "en", "answers": texts}})
    return write_form_answers(LEAD, POSTING, profile, questions, "", "en", provider, facts=facts)[0], provider


def test_an_answer_that_survived_is_never_replaced_by_a_bare_fact(profile):
    result, _ = answers(profile, ["How many hours per week can you work?"], [WHY, AGENTS, ODOO, "I am flexible."], facts={"hours_per_week": "16"})
    assert result.answers[3].answer == "I am flexible."
    said = [f for f in result.findings if f.rule == "fact_unstated"]
    assert len(said) == 1 and "16" in said[0].message and said[0].severity == "warning"


def test_without_the_fact_the_ais_guess_about_availability_is_not_kept(profile):
    result, _ = answers(profile, ["When can you start?"], [WHY, AGENTS, ODOO, "I can start immediately and work on-site every day."])
    assert result.answers[3].answer == "" and [f.rule for f in result.findings] == ["fact_missing"]


# 5 — a standard question is dropped only for a question that asks the same
@pytest.mark.parametrize("question", [
    "Why did you apply for a Master's programme?", "Warum hast du bei deinem letzten Arbeitgeber gekündigt?",
    "Why are you interested in data engineering?", "What makes you unique outside of work?", "Sind Sie für Nachtschichten geeignet?",
    "Nenne deine Gehaltsvorstellung und deine Erfahrung in Jahren.",
])
def test_an_unrelated_question_drops_no_standard_question(profile, question):
    result, _ = answers(profile, [question], [WHY, AGENTS, ODOO, ""])
    assert [q for q, _ in pairs(result)][:3] == EN


@pytest.mark.parametrize("question, left", [
    ("Why do you want to join us?", EN[1:]), ("Warum möchtest du bei uns arbeiten?", EN[1:]), ("Why should we hire you?", [EN[0], EN[2]]),
    ("Warum passt du zu uns?", [EN[0], EN[2]]), ("Tell us about a project you are proud of.", EN[:2]),
])
def test_the_forms_own_version_of_a_standard_question_still_replaces_it(profile, question, left):
    result, _ = answers(profile, [question], [WHY, AGENTS, ODOO])
    assert [q for q, _ in pairs(result)] == [*left, question]


# 6 — a pinned job whose company (or twin) the user dealt with elsewhere leaves the five
def test_a_pinned_job_leaves_the_five_when_the_user_applied_elsewhere_at_the_company(client):
    clear(client)
    job = lambda company, **more: add_job(client, company, **{"location": "Berlin", "fit": "high", **more})
    job("Xco GmbH")
    for n in range(4):
        job(f"Company {n}", fit="med")
    client.post("/api/today/seen", json={})
    assert "Xco GmbH" in [i["company"] for i in best(client)]
    other = job("Xco", title="Werkstudent BI")
    client.post("/api/today/seen", json={})
    put(client, other, status="applied")
    assert "Xco GmbH" not in [i["company"] for i in best(client)]
    offer = next(s for s in today(client)["sections"] if s["key"] == "best5")["prepare"]
    assert offer["jobs"] == 4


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
    assert client.get("/api/calendar.ics").status_code == 200


@pytest.mark.parametrize("state", ["[1,2]", "null", '{"week": "2026-W48", "leads": 5}', "7", '"x"'])
def test_garbage_in_the_stored_pick_is_a_new_pick(client, deps, state):
    deps.store.set_state("best5_pick", state)
    assert client.get("/api/today").status_code == 200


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

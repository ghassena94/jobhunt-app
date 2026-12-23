"""Posting facts as chips. Pure: `posting.posting_facts` on literal texts and the JSON-LD fields
kept by `fetch_posting`; over HTTP: the facts on the lead card data. Nothing is guessed."""
import pytest

from jobhunt.posting import posting_facts, working_student_check
from jobhunt.posting.facts import start_day
from jobhunt.store import Store
from tests.conftest import make_client, make_deps
from tests.helpers import BODY, Web, json_ld, lead_of, page

NOTHING = {"hours": None, "max_hours": None, "pay": None, "start": None, "employment": None, "posted": None,
           "valid_through": None, "remote": None, "deadline": None, "start_date": None}


def facts(text, meta=None) -> dict:
    return {k: v for k, v in posting_facts(text, meta).items() if v is not None}


# ---- from the text ------------------------------------------------------------------------------

def test_text_that_says_nothing_gives_no_chip():
    assert posting_facts("We are a friendly team in Berlin and we like Python. Founded in 2019, 40 colleagues.") == NOTHING
    assert posting_facts("") == NOTHING


@pytest.mark.parametrize("text, pay", [
    ("Vergütung: 15 € pro Stunde", "15 €/h"),
    ("Wir zahlen 14,50 €/Std. und ein Deutschlandticket", "14.50 €/h"),
    ("Stundenlohn von 16 Euro", "16 €/h"),
    ("You earn €18 per hour.", "18 €/h"),
    ("Salary: 13-15 EUR/hour depending on experience", "13–15 €/h"),
    ("13,90 € bis 16 € je Stunde", "13.90–16 €/h"),
    ("Hourly rate: 17.5 €", "17.50 €/h"),
])
def test_hourly_pay_is_read_literally(text, pay):
    assert facts(text) == {"pay": pay}


@pytest.mark.parametrize("text", [
    "Our product costs 15 € per month.", "Budget of 2000 € for your equipment", "We raised 15 Mio. € last year",
    "20 Stunden pro Tag erreichbar? Nein.", "Ticket für 49 Euro", "Gehalt nach Vereinbarung",
])
def test_other_amounts_are_not_pay(text):
    assert "pay" not in facts(text)


@pytest.mark.parametrize("text, start", [
    ("Start: ab sofort", "now"),
    ("Wir suchen dich zum nächstmöglichen Zeitpunkt.", "now"),
    ("Starting immediately or as soon as possible", "now"),
    ("Eintrittsdatum: 01.03.2027", "2027-03-01"),
    ("Beginn ab dem 1. März 2027", "2027-03-01"),
    ("Start date: 15 January 2027", "2027-01-15"),
    ("Starting from March 2027 for at least 6 months", "March 2027"),
    ("ab Januar 2027, 20 Stunden pro Woche", "Januar 2027"),
])
def test_start_is_read_literally(text, start):
    assert facts(text).get("start") == start


@pytest.mark.parametrize("text", [
    "Founded on 01.03.2019 in Berlin", "Apply until 15 January 2027", "Our start-up culture is great",
    "Bewerbungsfrist: 31.12.2026", "We started in March 2020",
])
def test_other_dates_are_not_a_start(text):
    assert "start" not in facts(text)


def test_hours_come_from_the_same_reading_as_the_working_student_check():
    assert facts("Werkstudent, 16–20 h/Woche, 15 €/h, ab sofort") == {
        "hours": "16–20 h/week", "max_hours": 20, "pay": "15 €/h", "start": "now"}
    assert facts("Vollzeit, 40 Stunden pro Woche") == {"hours": "40 h/week", "max_hours": 40}


# ---- from JSON-LD -------------------------------------------------------------------------------

JOB = {"@context": "https://schema.org", "@type": "JobPosting", "title": "Werkstudent", "description": f"<p>{BODY}</p>",
       "employmentType": ["PART_TIME", "INTERN"], "datePosted": "2026-11-20T08:00:00+01:00", "validThrough": "2026-12-31",
       "jobLocationType": "TELECOMMUTE",
       "baseSalary": {"@type": "MonetaryAmount", "currency": "EUR",
                      "value": {"@type": "QuantitativeValue", "minValue": 14, "maxValue": 16.5, "unitText": "HOUR"}}}


def test_fetch_keeps_the_structured_fields_of_the_job_posting():
    web = Web({"https://jobs.example/1": page(head=json_ld(JOB), body="<main>teaser</main>")})
    posting = web.fetch("https://jobs.example/1")
    assert posting.text == BODY
    assert posting.meta == {"employment": ["PART_TIME", "INTERN"], "posted": "2026-11-20", "valid_through": "2026-12-31",
                            "remote": True, "pay": "14–16.50 €/h"}
    assert posting_facts(posting.text, posting.meta) == {
        "hours": "16–20 h/week", "max_hours": 20, "pay": "14–16.50 €/h", "start": None, "employment": ["PART_TIME", "INTERN"],
        "posted": "2026-11-20", "valid_through": "2026-12-31", "remote": True, "deadline": None, "start_date": None}


@pytest.mark.parametrize("salary, pay", [
    ({"@type": "MonetaryAmount", "currency": "EUR", "value": {"value": 15, "unitText": "HOUR"}}, "15 €/h"),
    ({"@type": "MonetaryAmount", "currency": "EUR", "value": {"value": "2100", "unitText": "MONTH"}}, "2100 €/month"),
    ({"@type": "MonetaryAmount", "currency": "EUR", "value": {"minValue": 30000, "maxValue": 36000, "unitText": "YEAR"}}, "30000–36000 €/year"),
    ({"@type": "MonetaryAmount", "currency": "USD", "value": {"value": 20, "unitText": "HOUR"}}, "20 USD/h"),
    ({"@type": "MonetaryAmount", "currency": "EUR", "value": {"value": 0, "unitText": "HOUR"}}, None),
    ({"@type": "MonetaryAmount", "currency": "EUR", "value": {"value": 15}}, None),                 # per what? not said
    ("competitive", None), (15, None),
])
def test_base_salary_is_shown_only_with_amount_and_unit(salary, pay):
    web = Web({"https://jobs.example/2": page(head=json_ld({**JOB, "baseSalary": salary}), body="<main>x</main>")})
    assert web.fetch("https://jobs.example/2").meta.get("pay") == pay


def test_page_without_structured_data_has_no_meta_and_odd_values_are_dropped():
    web = Web({"https://acme.example/a": page(body=f"<main><p>{BODY}</p></main>"),
               "https://acme.example/b": page(head=json_ld({"@type": "JobPosting", "description": BODY, "employmentType": 7,
                                                            "datePosted": "yesterday", "validThrough": None,
                                                            "jobLocationType": "ONSITE"}), body="<main>x</main>")})
    assert web.fetch("https://acme.example/a").meta == {}
    assert web.fetch("https://acme.example/b").meta == {}


def test_text_pay_wins_over_nothing_and_structured_pay_wins_over_the_text():
    assert posting_facts("15 € pro Stunde", {})["pay"] == "15 €/h"
    assert posting_facts("15 € pro Stunde", {"pay": "16 €/h"})["pay"] == "16 €/h"


# ---- employmentType feeds the working-student check ----------------------------------------------

def test_full_time_employment_type_is_a_warning_unless_the_posting_is_for_working_students():
    check = working_student_check("Backend Engineer in our platform team in Berlin.", employment=["FULL_TIME"])
    assert check.ok is False and "full-time" in check.reasons[0] and len(check.reasons) == 1
    assert working_student_check("Backend Engineer, Vollzeit.", employment=["FULL_TIME"]).reasons.__len__() == 1    # said once
    assert working_student_check("Werkstudent Backend, 20 h/Woche", employment=["FULL_TIME"]).ok is True
    assert working_student_check("Backend Engineer in Berlin.", employment=["FULL_TIME", "PART_TIME"]).ok is True
    assert working_student_check("Backend Engineer in Berlin.", employment=["PART_TIME"]).ok is True


# ---- on the card (over HTTP) ----------------------------------------------------------------------------

def test_fetched_posting_puts_its_facts_on_the_lead(paths, clock):
    web = Web({"https://mueller-soehne.example/jobs/ki-agenten": page(
        head=json_ld({**JOB, "description": f"<p>{BODY} Start: ab sofort.</p>"}), body="<main>x</main>")})
    client = make_client(make_deps(paths, clock, fetch_posting=web.fetch))
    lead = lead_of(client, "Müller & Söhne GmbH")
    assert lead["posting_facts"] is None
    posting = client.post(f"/api/leads/{lead['id']}/posting/fetch", json={}).json()["posting"]
    expected = {"hours": "16–20 h/week", "max_hours": 20, "pay": "14–16.50 €/h", "start": "now",
                "employment": ["PART_TIME", "INTERN"], "posted": "2026-11-20", "valid_through": "2026-12-31", "remote": True, "deadline": None, "start_date": None}
    assert posting["facts"] == expected
    assert lead_of(client, "Müller & Söhne GmbH")["posting_facts"] == expected


def test_pasted_posting_has_the_facts_of_its_text_and_loses_them_when_removed(client):
    lead = lead_of(client, "Northwind AG")
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Working student, 20 hours per week, 15 € pro Stunde"})
    assert lead_of(client, "Northwind AG")["posting_facts"] == {**NOTHING, "hours": "20 h/week", "max_hours": 20, "pay": "15 €/h"}
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": ""})
    assert lead_of(client, "Northwind AG")["posting_facts"] is None


def test_full_time_site_listing_reaches_the_card_warning(paths, clock):
    body = BODY.replace("Werkstudent (m/w/d)", "Engineer").replace("16–20 h/Woche, ", "")
    web = Web({"https://mueller-soehne.example/jobs/ki-agenten": page(
        head=json_ld({"@type": "JobPosting", "description": body, "employmentType": "FULL_TIME"}), body="<main>x</main>")})
    client = make_client(make_deps(paths, clock, fetch_posting=web.fetch))
    lead = lead_of(client, "Müller & Söhne GmbH")
    check = client.post(f"/api/leads/{lead['id']}/posting/fetch", json={}).json()["posting"]["ws_check"]
    assert check["ok"] is False and "full-time" in check["reasons"][0]
    assert lead_of(client, "Müller & Söhne GmbH")["posting_warning"] is True


def test_postings_stored_before_this_version_get_their_facts_on_start(paths, clock):
    client = make_client(make_deps(paths, clock))
    lead = lead_of(client, "Northwind AG")
    store = Store(paths.db_path)
    store.put_posting(lead["id"], "Werkstudent, 18 Stunden pro Woche, 15 € pro Stunde", "pasted", "2026-11-01T10:00:00+00:00")
    assert lead_of(client, "Northwind AG")["posting_facts"] is None                       # an old row
    again = make_client(make_deps(paths, clock))
    assert lead_of(again, "Northwind AG")["posting_facts"]["pay"] == "15 €/h"
    assert lead_of(again, "Northwind AG")["posting_facts"]["max_hours"] == 18


# ---- deadline reminder ----------------------------------------------------------------------------

@pytest.mark.parametrize("text, day", [
    ("Bewerbungsfrist: 15.12.2026", "2026-12-15"),
    ("Bewerbungsschluss ist der 5. Dezember 2026.", "2026-12-05"),
    ("Bitte bewirb dich bis zum 03.12.2026 über unser Portal.", "2026-12-03"),
    ("Bewerben Sie sich bis 1. Januar 2027", "2027-01-01"),
    ("Please apply by December 4, 2026.", "2026-12-04"),
    ("Application deadline: 2026-12-10", "2026-12-10"),
    ("Applications close on 12 December 2026", "2026-12-12"),
    ("Closing date: 7 Dec 2026", "2026-12-07"),
])
def test_application_deadline_is_read_next_to_a_deadline_word(text, day):
    assert facts(text) == {"deadline": day}


@pytest.mark.parametrize("text", [
    "Start: 15.12.2026", "Founded on 1 January 2019.", "Our next release is on 2026-12-10.",
    "Bewerbungsfrist: so bald wie möglich", "Bewerbungsfrist: 31.02.2027", "Apply by sending us your CV. We were founded 01.03.2015.",
    "We respect every deadline. The office moved on 5 December 2026.",
])
def test_a_date_without_a_deadline_word_right_before_it_is_no_deadline(text):
    assert "deadline" not in facts(text)


def closing(client, company) -> tuple:
    lead = lead_of(client, company)
    return lead["closes_on"], lead["closes_in_days"], lead["closing_soon"]


def with_posting(client, company, text, saved=True) -> int:
    lead = lead_of(client, company)
    if saved:
        client.patch(f"/api/leads/{lead['id']}", json={"saved": True})
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": text})
    return lead["id"]


def test_saved_job_with_a_deadline_within_a_week_is_closing_soon(client, clock):
    from datetime import datetime, timezone
    with_posting(client, "Northwind AG", "Working student. Application deadline: 2026-12-05")
    assert closing(client, "Northwind AG") == ("2026-12-05", 7, True)                      # today is 2026-11-28
    clock.now = datetime(2026, 11, 27, 12, tzinfo=timezone.utc)
    assert closing(client, "Northwind AG") == ("2026-12-05", 8, False)
    clock.now = datetime(2026, 12, 5, 12, tzinfo=timezone.utc)
    assert closing(client, "Northwind AG") == ("2026-12-05", 0, True)
    clock.now = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
    assert closing(client, "Northwind AG") == ("2026-12-05", -1, False)                    # closed: not in the row


def test_job_that_is_not_saved_hidden_or_already_applied_is_never_closing_soon(client):
    lead_id = with_posting(client, "Northwind AG", "Bewerbungsfrist: 01.12.2026", saved=False)
    assert closing(client, "Northwind AG") == ("2026-12-01", 3, False)
    client.patch(f"/api/leads/{lead_id}", json={"saved": True, "hidden": True})
    assert closing(client, "Northwind AG")[2] is False
    client.patch(f"/api/leads/{lead_id}", json={"hidden": False})
    assert closing(client, "Northwind AG")[2] is True
    client.put(f"/api/leads/{lead_id}/application", json={"status": "applied"})
    assert closing(client, "Northwind AG")[2] is False


def test_job_waiting_in_to_apply_counts_like_a_saved_one(client):
    lead_id = with_posting(client, "Northwind AG", "Bewerbungsfrist: 01.12.2026", saved=False)
    client.put(f"/api/leads/{lead_id}/application", json={"status": "to-apply"})
    assert closing(client, "Northwind AG") == ("2026-12-01", 3, True)


def test_deadline_in_the_text_wins_over_the_sites_valid_through_and_no_date_means_no_reminder(paths, clock):
    web = Web({"https://mueller-soehne.example/jobs/ki-agenten": page(
        head=json_ld({**JOB, "description": f"<p>{BODY} Bewerbungsfrist: 02.12.2026</p>"}), body="<main>x</main>")})
    client = make_client(make_deps(paths, clock, fetch_posting=web.fetch))
    lead = lead_of(client, "Müller & Söhne GmbH")
    assert (lead["closes_on"], lead["closes_in_days"], lead["closing_soon"]) == (None, None, False)
    client.post(f"/api/leads/{lead['id']}/posting/fetch", json={})
    assert lead_of(client, "Müller & Söhne GmbH")["closes_on"] == "2026-12-02"              # validThrough says 2026-12-31


def test_valid_through_is_the_deadline_when_the_text_names_none(paths, clock):
    web = Web({"https://mueller-soehne.example/jobs/ki-agenten": page(head=json_ld({**JOB, "description": f"<p>{BODY}</p>"}),
                                                                       body="<main>x</main>")})
    client = make_client(make_deps(paths, clock, fetch_posting=web.fetch))
    lead = lead_of(client, "Müller & Söhne GmbH")
    client.post(f"/api/leads/{lead['id']}/posting/fetch", json={})
    assert closing(client, "Müller & Söhne GmbH") == ("2026-12-31", 33, False)


def test_postings_stored_before_this_version_get_their_deadline_on_start(paths, clock):
    client = make_client(make_deps(paths, clock))
    lead = lead_of(client, "Northwind AG")
    Store(paths.db_path).put_posting(lead["id"], "Werkstudent. Bewerbungsfrist: 04.12.2026", "pasted", "2026-11-01T10:00:00+00:00",
                                     facts={"hours": None, "pay": "15 €/h", "valid_through": None})     # facts as older versions stored them
    assert lead_of(client, "Northwind AG")["closes_on"] is None
    again = make_client(make_deps(paths, clock))
    assert lead_of(again, "Northwind AG")["closes_on"] == "2026-12-04"
    assert lead_of(again, "Northwind AG")["posting_facts"]["pay"] == "15 €/h"               # what was stored stays


# ---- the start date ---------------------------------------------------------------------------------------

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


# ---- the start date, as postings write it --------------------------------------------------------------------------

@pytest.mark.parametrize("text, day, shown", [
    ("Start: as of 1 March 2026", "2026-03-01", "2026-03-01"),
    ("Start: as of March 2027", "2027-03-01", "March 2027"),
    ("Starting date: 01.03.2026", "2026-03-01", "2026-03-01"),
    ("Start date: as of 01.03.2026", "2026-03-01", "2026-03-01"),
    ("Start: March 1, 2026", "2026-03-01", "2026-03-01"),
    ("Starting date: March 1st, 2026 in Berlin", "2026-03-01", "2026-03-01"),
    ("Earliest start: from 1st of March 2027", "2027-03-01", "2027-03-01"),
    ("Eintrittsdatum: per 01.04.2027", "2027-04-01", "2027-04-01"),
    ("Wir suchen dich, z.B. im Bereich Daten, ab 1. März 2027.", "2027-03-01", "2027-03-01"),
    ("Start: ab sofort", None, "now"),
    ("Start: zum nächstmöglichen Zeitpunkt", None, "now"),
    ("Wir suchen dich zum nächstmöglichen Zeitpunkt. Gegründet 2019.", None, "now"),
    ("Start date: as soon as possible", None, "now"),
    ("Start: ab sofort oder zum 01.03.2027", None, "now"),                  # "now" first: the posting is open today
    ("As of March 2024 we are 200 people. Starting date: flexible.", None, None),
])
def test_start_dates_as_postings_write_them(text, day, shown):
    from jobhunt.posting.facts import posting_facts
    facts = posting_facts(text)
    assert (facts["start_date"], facts["start"]) == (day, shown)


def test_a_posting_that_starts_now_has_no_start_date():
    from jobhunt.posting.facts import posting_facts
    assert posting_facts("Start: ab sofort. Wir wurden zum 1. Januar 2020 gegründet.")["start_date"] is None
    assert posting_facts("Start date: as of 01.03.2026")["start_date"] == "2026-03-01"


@pytest.mark.parametrize("text, day", [
    ("Wir sind zum 1. Januar 2025 nach Berlin umgezogen.", None), ("As of December 2023 we have 200 employees.", None),
    ("Per 01.01.2024 gilt ein neuer Tarif.", None), ("Seit dem Start im Januar 2021 wachsen wir.", None),
    ("Ab März 2022 Marktführer; Start: 01.02.2027", "2027-02-01"), ("Rückmeldung zum 5. Januar 2027.", None),
    ("Wir suchen dich ab 1. März 2027.", "2027-03-01"), ("Wir suchen zum 1. Juli 2026 eine:n Werkstudent:in.", "2026-07-01"),
    ("We are looking for a working student as of March 2027.", "2027-03-01"),
])
def test_history_is_no_start_date(text, day):
    assert start_day(text) == day


def test_the_start_of_the_company_is_no_start_of_the_job():
    facts = posting_facts("Nach unserem Start im März 2020 sind wir auf 40 Leute gewachsen. Start: ab sofort.")
    assert (facts["start"], facts["start_date"]) == ("now", None)
    assert posting_facts("Since our start in March 2020 we have grown. Start date: 1 February 2027")["start_date"] == "2027-02-01"

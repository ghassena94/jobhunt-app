"""T28 — posting facts as chips. S10: `posting.posting_facts` on literal texts and the JSON-LD fields
kept by `fetch_posting`; S2: the facts on the lead card data. Nothing is guessed."""
import pytest

from jobhunt.posting import posting_facts, working_student_check
from jobhunt.store import Store
from tests.conftest import make_client, make_deps
from tests.test_api_leads import lead_of
from tests.test_posting import BODY, Web, json_ld, page

NOTHING = {"hours": None, "max_hours": None, "pay": None, "start": None, "employment": None, "posted": None,
           "valid_through": None, "remote": None}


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
        "posted": "2026-11-20", "valid_through": "2026-12-31", "remote": True}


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


# ---- on the card (S2) ----------------------------------------------------------------------------

def test_fetched_posting_puts_its_facts_on_the_lead(paths, clock):
    web = Web({"https://mueller-soehne.example/jobs/ki-agenten": page(
        head=json_ld({**JOB, "description": f"<p>{BODY} Start: ab sofort.</p>"}), body="<main>x</main>")})
    client = make_client(make_deps(paths, clock, fetch_posting=web.fetch))
    lead = lead_of(client, "Müller & Söhne GmbH")
    assert lead["posting_facts"] is None
    posting = client.post(f"/api/leads/{lead['id']}/posting/fetch", json={}).json()["posting"]
    expected = {"hours": "16–20 h/week", "max_hours": 20, "pay": "14–16.50 €/h", "start": "now",
                "employment": ["PART_TIME", "INTERN"], "posted": "2026-11-20", "valid_through": "2026-12-31", "remote": True}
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

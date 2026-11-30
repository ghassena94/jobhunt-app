"""The independent review of iteration 19 (VERIFICATION §22.2) — each finding that was fixed, with the reviewer's
inputs. Red before the fix. No test uses the network."""
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from jobhunt import careers
from jobhunt.contacts import match_contact, surname_greeting
from jobhunt.language import natural_dates
from jobhunt.posting import Page, PostingBlocked, fetch_page, fetch_posting
from jobhunt.posting.conflicts import fact_conflicts
from jobhunt.posting.documents import required_documents
from jobhunt.posting.facts import posting_facts
from jobhunt.posting.sentences import sentences, spans
from tests.test_best_five import best, clear, names
from tests.test_careers import Boards, CONTENTBIRD, LINKEDIN, NOW, PERSONIO, lead, linkedin_job
from tests.test_pipeline_board import put
from tests.test_posting import Web as MockWeb
from tests.test_today import today


# 1 — a greeting is repaired with a person's name only, and never into another person's
@pytest.mark.parametrize("greeting, names_", [
    ("Sehr geehrter Herr Martin,", ["Peter Martin", "Martin Schulz"]), ("Dear Mr. Kim,", ["Kim Lee", "Frau Kim"]),
])
def test_a_greeting_with_a_family_name_stays(greeting, names_):
    assert surname_greeting(greeting, names_) == greeting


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


def test_a_one_word_contact_is_not_everybody_whose_name_ends_in_it():
    assert match_contact("Max Jana", [{"name": "Jana", "email": "jana@x.example"}]) is None
    assert match_contact("Frau Weber", [{"name": "Weber", "email": "w@x.example"}])["email"] == "w@x.example"


# 2 — LinkedIn is LinkedIn with a dot behind it too
@pytest.mark.parametrize("url", ["https://www.linkedin.com./jobs/view/1", "https://www.linkedin.com.:443/a", "https://LinkedIn.com./x"])
def test_linkedin_with_a_trailing_dot_is_never_requested(url):
    web = MockWeb({url: "<html><body>" + "x " * 400 + "</body></html>"})
    for fetch in (fetch_posting, fetch_page):
        with pytest.raises(PostingBlocked):
            fetch(url, http=web.client, resolve=web.resolve)
    assert web.requests == [] and careers._never(url)
    assert careers.eligible({"url": url, "platforms": []}) is True


# 3 — an answer no parser can read is no board, never an error
def test_a_listing_nested_beyond_reading_is_no_board():
    with pytest.raises(ValueError):
        careers.parse_offers("greenhouse", "x", "[" * 200_000)


# 4, 5 — a stranger's text costs time in proportion to its length
@pytest.mark.parametrize("kind, text", [
    ("personio", "<workzag-jobs>" + "<position>" * 40_000),
    ("personio", "<workzag-jobs><position>" + "<jobDescription>" * 40_000 + "</position></workzag-jobs>"),
    ("join", '<script id="__NEXT_DATA__">' * 40_000),
])
def test_a_hostile_listing_is_read_in_linear_time(kind, text):
    started = time.perf_counter()
    try:
        careers.parse_offers(kind, "x", text)
    except ValueError:
        pass
    assert time.perf_counter() - started < 2.0


def test_sentences_of_a_long_text_in_linear_time():
    started = time.perf_counter()
    assert len(spans("a. " * 60_000)) > 0
    assert time.perf_counter() - started < 2.0


# 6 — the same city under its other name, a country, the second of two places
@pytest.mark.parametrize("mine, theirs, is_it", [
    ("München", "Munich", True), ("Munich, Bavaria, Germany", "München", True), ("Köln", "Cologne", True),
    ("Germany", "Berlin", True), ("Deutschland (Remote)", "Berlin", True), ("Hamburg", "Berlin, Hamburg", True),
    ("Berlin", "Berlin, Berlin, Germany", True), ("Berlin", "München", False), ("Hamburg", "Berlin, Germany", False),
])
def test_the_city_of_an_offer(mine, theirs, is_it):
    offers = [{"title": "Werkstudent Data Science", "url": "https://x.example/1", "location": theirs, "employment": "", "student": True, "text": ""}]
    assert bool(careers.candidates(lead(title="Werkstudent Data Science", location=mine), offers)) is is_it


# 7 — a conflict is said only where the two can not both be true
@pytest.mark.parametrize("posting, facts", [
    ("10–15 Stunden pro Woche.", {"hours_per_week": "up to 20"}), ("10–15 Stunden pro Woche.", {"hours_per_week": "max. 20"}),
    ("10–15 Stunden pro Woche.", {"hours_per_week": "bis zu 20 Stunden"}), ("Mindestens 16 Stunden pro Woche.", {"hours_per_week": "20"}),
    ("At least 16 hours per week.", {"hours_per_week": "20"}),
    ("20 Stunden pro Woche.", {"hours_per_week": "2 days a week"}), ("20 Stunden pro Woche.", {"hours_per_week": "3 Tage"}),
    ("Bewirb dich ab sofort! Start: 1. April 2027.", {"earliest_start": "1 March 2027"}),
])
def test_no_conflict_where_both_can_be_true(posting, facts):
    assert fact_conflicts(posting, facts, date(2026, 11, 28)) == []


def test_a_conflict_that_is_one_is_still_said():
    assert [c["key"] for c in fact_conflicts("Mindestens 16 Stunden pro Woche.", {"hours_per_week": "up to 10"}, date(2026, 11, 28))] == ["hours"]
    assert [c["key"] for c in fact_conflicts("Bewirb dich ab sofort! Start: 1. April 2027.", {"earliest_start": "1 June 2027"}, date(2026, 11, 28))] == ["start"]


# 8 — "optional" and "later" belong to the document, not to what comes after it
@pytest.mark.parametrize("text, status", [
    ("Bitte sende uns deinen Lebenslauf plus Zeugnisse.", {"cv": "needed", "certificates": "needed"}),
    ("Please send your CV plus a cover letter.", {"cv": "needed", "cover_letter": "needed"}),
    ("Bitte sende deinen Lebenslauf (optional mit Foto) und ein Anschreiben.", {"cv": "needed", "cover_letter": "needed"}),
    ("Schick uns deinen Lebenslauf, später lernen wir uns im Gespräch kennen.", {"cv": "needed"}),
    ("Please send your CV, later we will invite you to a call.", {"cv": "needed"}),
    ("We will later review your CV and get back to you.", {"cv": "needed"}),
    ("Dein Lebenslauf kann auch später aktualisiert werden.", {"cv": "needed"}),
    ("Das Anschreiben ist bei uns kein Muss.", {"cover_letter": "optional"}),
    ("A cover letter is a plus.", {"cover_letter": "optional"}),
    ("Zeugnisse kannst du später nachreichen.", {"certificates": "later"}),
])
def test_optional_and_later_belong_to_the_document(text, status):
    assert {d["key"]: d["status"] for d in required_documents(text)} == status


# 9 — the five do not change between two looks
def test_the_five_are_the_same_on_the_second_look(client):
    from tests.test_iteration19 import two_of_one_company
    a, b, _ = two_of_one_company(client)
    put(client, b, status="applied")
    client.patch(f"/api/leads/{b['id']}", json={"hidden": True})
    first = names(client)
    assert names(client) == first and names(client) == first


# 10 — what the search says is what happened
def test_a_known_board_that_is_not_there_is_not_an_empty_one(deps):
    deps.store.set_company_source("contentbird", "personio", "contentbird", "https://contentbird.jobs.personio.de/", "leads", "2026-11-28T12:00:00+00:00")
    found = careers.search(lead(), deps.store, Boards(), NOW)                     # the board answers 404
    assert found["state"] == "none" and "possibly gone" not in found["message"]
    assert found["message"].startswith("contentbird.jobs.personio.de did not show a job list")


def test_a_listing_that_was_cut_does_not_say_possibly_gone(deps):
    import json
    deps.store.set_company_source("scalable", "smartrecruiters", "ScalableGmbH", "https://jobs.smartrecruiters.com/ScalableGmbH", "leads", "2026-11-28T12:00:00+00:00")
    listing = json.dumps({"offset": 0, "limit": 100, "totalFound": 450, "content": [
        {"id": str(n), "name": f"Account Executive {n}", "company": {"identifier": "ScalableGmbH"}, "location": {"city": "Berlin"},
         "typeOfEmployment": {"label": "Full-time"}} for n in range(100)]})
    web = Boards({"https://api.smartrecruiters.com/v1/companies/ScalableGmbH/postings?limit=100": listing})
    found = careers.search(lead(company="Scalable GmbH", title="Werkstudent Data Science"), deps.store, web, NOW)
    assert found["state"] == "none" and "possibly gone" not in found["message"] and "only the first 100" in found["message"]


def test_boards_that_did_not_answer_are_not_called_searched(deps):
    web = Boards({"https://contentbird.jobs.personio.de/xml": PostingBlocked("the site did not answer (ConnectTimeout)"),
                  "https://join.com/companies/contentbird": PostingBlocked("the site did not answer (ConnectTimeout)")})
    found = careers.search(lead(), deps.store, web, NOW)
    assert "Personio and join.com did not answer" in found["message"] and "tried Personio" not in found["message"]


def test_a_company_without_a_name_says_so(deps):
    found = careers.search(lead(company="°°°"), deps.store, Boards(), NOW)
    assert found["requests"] == 0 and "no name the app could look for" in found["message"]


# 11 — a busy robots.txt allows nothing and is asked again
def test_too_many_requests_on_robots_txt_is_not_an_allowance(deps):
    web = Boards({**PERSONIO, "https://contentbird.jobs.personio.de/robots.txt": (429, "", "")})
    assert careers.search(lead(), deps.store, web, NOW)["candidates"] == [] and "https://contentbird.jobs.personio.de/xml" not in web.asked
    assert careers.search(lead(), deps.store, Boards(PERSONIO), NOW + timedelta(minutes=5))["state"] == "found"


def test_a_wildcard_rule_of_robots_txt_is_obeyed(deps):
    rules = "User-agent: *\nDisallow: /*/boards/\n"
    web = Boards({"https://boards-api.greenhouse.io/robots.txt": (200, "text/plain", rules),
                  "https://boards-api.greenhouse.io/v1/boards/contentbird/jobs": '{"jobs": []}'})
    careers.search(lead(), deps.store, web, NOW)
    assert "https://boards-api.greenhouse.io/v1/boards/contentbird/jobs" not in web.asked


# 12 — five letters in common are not the same word
@pytest.mark.parametrize("title, offer", [("Werkstudent Marketing", "Werkstudent Marketplace Operations"),
                                          ("Werkstudent International Sales", "Intern Sales")])
def test_words_that_only_begin_alike(title, offer):
    offers = [{"title": offer, "url": "https://x.example/1", "location": "Berlin", "employment": "", "student": True, "text": ""}]
    assert careers.candidates(lead(title=title), offers) == []


# 13 — the company's own start is no start date
def test_the_start_of_the_company_is_no_start_of_the_job():
    facts = posting_facts("Nach unserem Start im März 2020 sind wir auf 40 Leute gewachsen. Start: ab sofort.")
    assert (facts["start"], facts["start_date"]) == ("now", None)
    assert posting_facts("Since our start in March 2020 we have grown. Start date: 1 February 2027")["start_date"] == "2027-02-01"


# 14 — a date in a link's query stays, a day no calendar has too
@pytest.mark.parametrize("text", ["https://x.de/a?d=2026-12-03", "https://x.de/a?from=1&to=2026-12-03", "Stand 2026-02-31.", "Version 2026-12-03.5"])
def test_what_is_no_date_to_write_out(text):
    assert natural_dates(text, "en") == text


# 15 — a letter before a full stop may end a sentence; a month is a whole word
def test_sentence_ends_after_a_single_capital_and_before_a_word_that_begins_like_a_month():
    assert sentences("Führerschein Klasse B. Bitte sende uns deinen Lebenslauf.") == ["Führerschein Klasse B.", "Bitte sende uns deinen Lebenslauf."]
    assert sentences("Wir sind ein Team von 12. Marketing ist unser Fach.") == ["Wir sind ein Team von 12.", "Marketing ist unser Fach."]
    assert sentences("z. B. Python. Dr. J. Weber kommt am 3. März.") == ["z. B. Python.", "Dr. J. Weber kommt am 3. März."]


# suspected by the review, confirmed here
def test_the_link_the_user_picked_is_not_where_the_job_was_found(paths, clock):
    """`job.md` says "Found via:" — the lists' platforms, not the page the user picked for the posting."""
    from jobhunt.applications import render_job_md
    from tests.conftest import make_client, make_deps
    deps = make_deps(paths, clock)
    client = make_client(deps)
    job = linkedin_job(client)
    client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": "https://contentbird.jobs.personio.de/job/2902984"})
    stored = deps.store.get_lead(job["id"])
    assert stored["platforms"][0]["name"] == "Company site"
    from jobhunt.applications import found_via_of
    assert found_via_of(stored) == "Link"


def test_this_is_the_job_fetches_the_page_that_was_picked(paths, clock):
    """Also for a job that has another link the app may read: the picked page is the one that is read."""
    from jobhunt.posting import PostingText
    from tests.conftest import make_client, make_deps
    from tests.test_today import add_job
    asked = []

    def fetch(url):
        asked.append(url)
        return PostingText(text="Werkstudent Data, 16–20 Stunden pro Woche in Berlin. " * 12, url=url)
    deps = make_deps(paths, clock, fetch_posting=fetch)
    client = make_client(deps)
    job = add_job(client, "Own Page Ltd", url="https://ownpage.example/jobs/1", location="Berlin")
    r = client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": "https://ownpage.jobs.personio.de/job/7"})
    assert r.status_code == 200 and asked == ["https://ownpage.jobs.personio.de/job/7"] and r.json()["posting"]["url"] == "https://ownpage.jobs.personio.de/job/7"
    for bad in ("https://user:pw@x.example/job", "http://127.0.0.1:8765/api", "http://localhost/x", "https://10.0.0.5/job"):
        assert client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": bad}).status_code == 422, bad


def test_a_wrong_pick_can_be_taken_back(paths, clock):
    from tests.conftest import make_client, make_deps
    deps = make_deps(paths, clock)
    client = make_client(deps)
    job = linkedin_job(client)
    client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": "https://contentbird.jobs.personio.de/job/1"})
    assert client.get(f"/api/leads/{job['id']}").json()["company_posting"]["link"] == "https://contentbird.jobs.personio.de/job/1"
    back = client.delete(f"/api/leads/{job['id']}/company-posting/link")
    assert back.status_code == 200 and back.json()["company_posting"]["link"] is None and back.json()["company_posting"]["eligible"] is True
    assert [p["name"] for p in back.json()["lead"]["platforms"]] == ["Link"]

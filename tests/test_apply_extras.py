"""T165–T169 — what else an application needs: the documents the posting asks for in the Apply checklist, the people
of the job (read from the posting, the user's to edit; follow-ups and thank-yous are addressed to them; a LinkedIn
people search as a link, nothing is fetched), one timeline entry per saved letter, reply rates that do not credit a CV
the app never made, a read-only report on the bullet bank, and Friday's review of the week."""
import shutil

from jobhunt.bankhygiene import bank_report
from jobhunt.contacts import extract_contacts, people_search
from jobhunt.posting.documents import required_documents
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_pipeline_board import at, events, put
from tests.test_today import add_job, today

POSTING = """Werkstudent (m/w/d) Data & AI — 20 Stunden pro Woche, Berlin.

Bitte sende uns deine vollständigen Bewerbungsunterlagen: Lebenslauf, Zeugnisse, einen aktuellen Notenspiegel
(Transcript of Records) und deine Immatrikulationsbescheinigung. Ein Anschreiben ist nicht nötig.
Gerne mit Link zu deinem GitHub-Profil oder Portfolio. Bitte nenne uns auch deine Gehaltsvorstellung
und deinen frühestmöglichen Eintrittstermin.

Unser Produktportfolio umfasst drei Plattformen.

Deine Ansprechpartnerin: Frau Dr. Jana Weber (Recruiting), jana.weber@horn-company.example
https://www.linkedin.com/in/jana-weber-123
Fragen zum Datenschutz: datenschutz@horn-company.example
"""


# ---- required documents ---------------------------------------------------------------------------------------

def test_the_documents_a_posting_asks_for_are_read_from_its_text():
    found = required_documents(POSTING)
    assert [(d["key"], d["label"], d["needed"]) for d in found] == [
        ("cv", "CV (Lebenslauf)", True), ("cover_letter", "Cover letter — the posting says none is needed", False),
        ("certificates", "Certificates (Zeugnisse)", True), ("transcript", "Transcript of records (Notenspiegel)", True),
        ("enrolment", "Certificate of enrolment (Immatrikulationsbescheinigung)", True),
        ("portfolio", "Portfolio / GitHub link", True), ("salary", "Salary expectation", True), ("start", "Earliest start date", True)]
    assert found[2]["said"].startswith("Bitte sende uns deine vollständigen Bewerbungsunterlagen: Lebenslauf, Zeugnisse")
    assert all(len(d["said"]) <= 160 for d in found)


def test_english_postings_and_postings_that_ask_for_nothing():
    english = required_documents("Please apply with your CV, a cover letter, your transcript of records and a certificate of enrollment. "
                                 "References are welcome. Our portfolio of clients is large.")
    assert [d["key"] for d in english] == ["cv", "cover_letter", "transcript", "enrolment", "references"]
    assert all(d["needed"] for d in english)
    assert required_documents("We build AI agents. Join our team in Berlin.") == [] and required_documents("") == []
    assert [d["needed"] for d in required_documents("Send your CV — no cover letter required.")] == [True, False]


def test_the_checklist_lists_the_documents_and_the_user_ticks_what_the_app_can_not_see(client):
    lead = lead_of(client, MUELLER)
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": POSTING})
    docs = lambda: {d["key"]: d for d in client.get(f"/api/leads/{lead['id']}").json()["checklist"]["documents"]}
    assert list(docs()) == ["cv", "cover_letter", "certificates", "transcript", "enrolment", "portfolio", "salary", "start"]
    assert not any(d["done"] for d in docs().values()) and docs()["cv"]["auto"] and not docs()["transcript"]["auto"]
    r = client.put(f"/api/leads/{lead['id']}/documents", json={"key": "transcript", "done": True})
    assert r.status_code == 200 and {d["key"]: d["done"] for d in r.json()["checklist"]["documents"]}["transcript"] is True
    make_cv(client, lead["id"])
    assert docs()["cv"]["done"] is False                                    # made is not saved: the file is not in the folder yet
    version = client.get(f"/api/leads/{lead['id']}").json()["versions"][-1]
    assert client.post(f"/api/cv-versions/{version['id']}/save", json={}).status_code == 200
    assert docs()["cv"]["done"] is True and docs()["transcript"]["done"] is True
    client.put(f"/api/leads/{lead['id']}/documents", json={"key": "transcript", "done": False})
    assert docs()["transcript"]["done"] is False
    assert client.put(f"/api/leads/{lead['id']}/documents", json={"key": "cv", "done": True}).status_code == 422       # the app's to see
    assert client.put(f"/api/leads/{lead['id']}/documents", json={"key": "passport", "done": True}).status_code == 422
    assert client.put("/api/leads/99999/documents", json={"key": "transcript", "done": True}).status_code == 404


# ---- contacts -------------------------------------------------------------------------------------------------

def test_contacts_are_read_from_the_posting():
    assert extract_contacts(POSTING) == [{"name": "Frau Dr. Jana Weber", "role": "recruiter", "email": "jana.weber@horn-company.example",
                                          "linkedin": "https://www.linkedin.com/in/jana-weber-123"}]
    english = extract_contacts("Questions? Your contact: Max Mustermann, Hiring Manager. Apply via jobs@northwind.example.")
    assert english == [{"name": "Max Mustermann", "role": "hiring manager", "email": "", "linkedin": ""},
                       {"name": "", "role": "applications", "email": "jobs@northwind.example", "linkedin": ""}]
    assert extract_contacts("Kontakt: Unser Recruiting Team freut sich auf dich. Ansprechpartner: Human Resources") == []
    assert extract_contacts("") == [] and extract_contacts("We build AI agents with Claude Code in Berlin.") == []


def test_the_people_search_is_a_link_and_nothing_else():
    links = people_search("Horn & Company GmbH")
    assert links == {"recruiters": "https://www.linkedin.com/search/results/people/?keywords=Horn%20%26%20Company%20recruiter",
                     "team": "https://www.linkedin.com/search/results/people/?keywords=Horn%20%26%20Company"}


def test_a_job_shows_the_postings_people_and_the_user_edits_them(client):
    lead = lead_of(client, MUELLER)
    people = lambda: client.get(f"/api/leads/{lead['id']}").json()["people"]
    assert people()["contacts"] == [] and people()["source"] == "none" and "keywords=M%C3%BCller%20%26%20S%C3%B6hne" in people()["search"]["team"]
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": POSTING})
    assert people()["source"] == "posting" and people()["contacts"][0]["name"] == "Frau Dr. Jana Weber"
    mine = [{"name": "Tom Berg", "role": "hiring manager", "email": "tom.berg@mueller.example", "linkedin": "https://www.linkedin.com/in/tom-berg"}]
    r = client.put(f"/api/leads/{lead['id']}/contacts", json={"contacts": mine})
    assert r.status_code == 200 and r.json()["people"]["contacts"] == mine and people()["source"] == "you"
    for bad in ([{"name": "x", "email": "not an address"}], [{"name": "x", "linkedin": "https://evil.example/in/x"}],
                [{"name": "x", "linkedin": "javascript:alert(1)"}], [{"name": "y" * 200}], [{"name": "x"}] * 9, [{"name": "x", "phone": "1"}]):
        assert client.put(f"/api/leads/{lead['id']}/contacts", json={"contacts": bad}).status_code == 422, bad
    assert people()["contacts"] == mine
    assert client.put("/api/leads/99999/contacts", json={"contacts": []}).status_code == 404


def test_a_follow_up_is_addressed_to_the_contact_and_a_thank_you_to_the_interviewer(client, clock, deps):
    from tests.test_api_cv import with_provider
    provider = with_provider(deps)
    lead = lead_of(client, MUELLER)
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": POSTING})
    put(client, lead, status="applied", applied_on="2026-11-21")
    mail = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"}).json()["follow_up"]
    assert "<contact>Frau Dr. Jana Weber</contact>" in provider.requests[-1].user and mail["to"] == "jana.weber@horn-company.example"
    put(client, lead, interview={"at": "2026-12-03T14:00", "interviewer": "Tom Berg"})
    at(clock, 2026, 12, 4)
    mail = client.post(f"/api/leads/{lead['id']}/follow-up", json={"language": "en"}).json()["follow_up"]
    assert mail["text"].startswith("Dear Tom Berg,") and "<contact>Tom Berg</contact>" in provider.requests[-1].user
    assert mail["to"] == ""                                                 # the interviewer's address is not the recruiter's


# ---- minor: one timeline entry per saved letter ---------------------------------------------------------------

def test_saving_the_same_letter_again_is_one_timeline_entry(client):
    lead = lead_of(client, MUELLER)
    assert client.post(f"/api/leads/{lead['id']}/cover-letter", json={}).status_code == 200
    version = make_cv(client, lead["id"])
    assert client.post(f"/api/cv-versions/{version['id']}/save", json={}).status_code == 200      # the letter goes along
    assert client.post(f"/api/leads/{lead['id']}/cover-letter/save", json={}).status_code == 200  # … and "Save" on the letter tab
    saved = [e for e in events(client, lead) if e[0] == "letter_saved"]
    assert len(saved) == 1
    text = client.get(f"/api/leads/{lead['id']}").json()["docs"]["cover_letter"]["text"]
    client.put(f"/api/leads/{lead['id']}/cover-letter", json={"text": text + "\n\nPS: I can start in February."})
    assert client.post(f"/api/leads/{lead['id']}/cover-letter/save", json={}).status_code == 200
    assert len([e for e in events(client, lead) if e[0] == "letter_saved"]) == 2                  # another text: another entry


# ---- minor: reply rates -----------------------------------------------------------------------------------------

def test_an_application_without_a_cv_from_the_app_is_not_counted_under_a_cv_category(client):
    rates = lambda: {r["category"]: r for r in client.get("/api/applications").json()["reply_rates"]}
    before = rates()
    lead = lead_of(client, MUELLER)                                         # a hybrid job, no CV made in the app
    put(client, lead, status="applied")
    put(client, lead, status="interview")
    after = rates()
    assert after["no_cv"]["sent"] == before.get("no_cv", {"sent": 0})["sent"] + 1 and after["no_cv"]["interviews"] >= 1
    assert after.get("hybrid", {"sent": 0})["sent"] == before.get("hybrid", {"sent": 0})["sent"]
    assert list(after)[-2:] == ["no_cv", "all"] and after["all"]["sent"] == before["all"]["sent"] + 1


# ---- the bank's hygiene ------------------------------------------------------------------------------------------

BANK_MORE = r"""
\begin{rSubsection}{Data Intern}{Jan 2023 -- Mar 2023}{Tailspin Toys}{Berlin}
\item Automated the weekly sales report with Python, cutting manual work by \textbf{50\%}.
\item Automated the weekly sales report with Python and cut manual work by \textbf{40\%}.
\item Reduced ticket handling time by 50\% with a triage script.
\end{rSubsection}
"""


def test_the_report_lists_repeated_numbers_conflicts_and_near_identical_bullets(cv_repo):
    path = cv_repo / "master_cv.tex"
    before = path.read_text(encoding="utf-8")
    marker = "\\begin{rSubsection}"
    at_ = before.index(marker)
    path.write_text(before[:at_] + BANK_MORE.lstrip("\n") + "\n" + before[at_:], encoding="utf-8")
    written = path.read_text(encoding="utf-8")
    report = bank_report(cv_repo)
    fifty = next(n for n in report["numbers"] if n["number"] == "50%")
    assert fifty["count"] >= 3 and any("Tailspin Toys" in w["entry"] for w in fifty["where"])
    assert all(n["count"] >= 2 for n in report["numbers"]) and report["numbers"][0]["count"] >= report["numbers"][-1]["count"]
    pair = next(p for p in report["similar"] if "weekly sales report" in p["a"]["text"])
    assert pair["conflict"] == ["40%", "50%"] and pair["similarity"] >= 70 and "weekly sales report" in pair["b"]["text"]
    assert report["bullets"] > 3 and report["file"] == "master_cv.tex"
    assert path.read_text(encoding="utf-8") == written                       # read-only: the bank is the owner's


def test_the_report_route_is_read_only_and_says_when_the_bank_can_not_be_read(client, cv_repo):
    before = (cv_repo / "master_cv.tex").read_bytes()
    r = client.get("/api/bank/hygiene")
    assert r.status_code == 200 and set(r.json()) == {"file", "bullets", "numbers", "similar"}
    assert (cv_repo / "master_cv.tex").read_bytes() == before
    shutil.move(cv_repo / "master_cv.tex", cv_repo / "gone.tex")
    assert client.get("/api/bank/hygiene").json()["error"]["code"] == "profile_error"


# ---- Friday's review ---------------------------------------------------------------------------------------------

def test_from_friday_on_today_has_the_review_of_the_week(client, clock):
    at(clock, 2026, 12, 3)                                                  # Thursday
    assert today(client)["review"] is None
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    put(client, lead, status="interview")
    other = add_job(client, "Sent Ltd", location="Berlin", fit="high")
    put(client, other, status="applied")
    at(clock, 2026, 12, 4)                                                  # Friday
    review = today(client)["review"]
    assert review["title"] == "Your week — 30 November to 6 December"
    assert (review["sent"], review["goal"]) == (2, 5) and review["text"] == "2 of 5 sent — 3 to go"
    assert [(s["company"], s["status"]) for s in review["applications"]] == [(MUELLER, "interview"), ("Sent Ltd", "applied")]
    assert review["replies"] == {"replied": 1, "interviews": 1, "rejections": 0}
    assert {r["category"] for r in review["by_category"]} >= {"no_cv", "all"}
    assert review["open_follow_ups"] == len(next(s for s in today(client)["sections"] if s["key"] == "follow_ups")["items"])
    assert review["interviews_ahead"] == 1                                  # the interview stage, no date yet: counted
    assert review["next_five"] and set(review["next_five"][0]) == {"lead_id", "company", "title"}
    at(clock, 2026, 12, 7)                                                  # Monday: a new week
    assert today(client)["review"] is None


def test_a_number_of_the_summary_counts_too(cv_repo):
    """On the owner's bank "50 %" is said three times: twice in bullets and once in the summary."""
    path = cv_repo / "master_cv.tex"
    text = path.read_text(encoding="utf-8")
    opening = "\\textbf{Computer Science Master student} at Example University"
    assert opening in text
    path.write_text(text.replace(opening, "Cut manual effort by 50\\% as a " + opening, 1), encoding="utf-8")
    fifty = next(n for n in bank_report(cv_repo)["numbers"] if n["number"] == "50%")
    assert fifty["count"] == 3 and [w["entry"] for w in fifty["where"]].count("Summary") == 1

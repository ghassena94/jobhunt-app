"""Iteration 19 — the tester's findings on iteration 18 (T173–T181). Literal inputs; the fixture clock is Saturday
2026-11-28 12:00 UTC. Red before each fix."""
import pytest

from tests.test_best_five import best, clear, names
from tests.test_pipeline_board import at, put
from tests.test_today import add_job, section, today
from tests.test_weekly_pick import job, pack, posting


# ---- T173: preparing the week's five never changes the five ----------------------------------------------------

def two_of_one_company(client):
    """The five hold two jobs of one company (the second-posting rule, T154): [Twice A, Twice B, Company 0..2]."""
    clear(client)
    a = job(client, "Twice Energy GmbH", title="Werkstudent Data Engineering")
    b = job(client, "Twice Energy", title="Werkstudent BI")
    rest = [job(client, f"Company {n}", fit="med") for n in range(4)]
    client.post("/api/today/seen", json={})
    assert names(client) == ["Twice Energy GmbH", "Twice Energy", "Company 0", "Company 1", "Company 2"]
    return a, b, rest


def test_preparing_two_jobs_of_one_company_keeps_both_in_the_five(client):
    a, b, _ = two_of_one_company(client)
    pack(client, a)
    pack(client, b)
    assert [(i["company"], i["state"]) for i in best(client)] == [
        ("Twice Energy GmbH", "ready"), ("Twice Energy", "ready"), ("Company 0", "open"), ("Company 1", "open"), ("Company 2", "open")]
    put(client, a, status="applied")                                             # … and sending one does not throw the other out
    assert [(i["company"], i["state"]) for i in best(client)][:2] == [("Twice Energy GmbH", "sent"), ("Twice Energy", "ready")]


def test_a_job_outside_the_five_still_frees_the_place(client):
    a, b, _ = two_of_one_company(client)
    other = job(client, "Twice Energy AG", title="Werkstudent Controlling", fit="low")
    put(client, other, status="applied")                                         # the user is at the company with a third job
    assert "Twice Energy GmbH" not in names(client) and "Twice Energy" not in names(client)


def test_prepare_all_says_when_two_jobs_are_at_one_company(client):
    two_of_one_company(client)
    offer = next(s for s in today(client)["sections"] if s["key"] == "best5")["prepare"]
    assert offer["same_company"] == [{"company": "Twice Energy GmbH", "jobs": 2}]
    clear(client)
    for n in range(3):
        job(client, f"Single {n}")
    client.post("/api/today/seen", json={})
    assert next(s for s in today(client)["sections"] if s["key"] == "best5")["prepare"]["same_company"] == []


# ---- T174: sentences of a posting — an abbreviation ends none ---------------------------------------------------

def test_an_abbreviation_or_an_ordinal_ends_no_sentence():
    from jobhunt.posting.sentences import sentences
    assert sentences("Bitte sende uns deinen Lebenslauf, Zeugnisse (z.B. Abitur) und ggf. ein Anschreiben. Wir melden uns bzw. rufen an!") == [
        "Bitte sende uns deinen Lebenslauf, Zeugnisse (z.B. Abitur) und ggf. ein Anschreiben.", "Wir melden uns bzw. rufen an!"]
    assert sentences("Start zum 1. März 2027, ca. 20 Std. pro Woche, d.h. zwei Tage. Ref. Nr. 12 bitte angeben.") == [
        "Start zum 1. März 2027, ca. 20 Std. pro Woche, d.h. zwei Tage.", "Ref. Nr. 12 bitte angeben."]
    assert sentences("Send your CV, e.g. as a PDF, i.e. one file. We use Python, SQL etc. Dr. Weber answers questions.") == [
        "Send your CV, e.g. as a PDF, i.e. one file.", "We use Python, SQL etc.", "Dr. Weber answers questions."]
    assert sentences("Tools u. a. Python\numbrochen. Ende\n\nNeuer Absatz ohne Punkt") == ["Tools u. a. Python umbrochen.", "Ende", "Neuer Absatz ohne Punkt"]
    assert sentences("Wir wurden 2019 gegründet. Heute sind wir 40.") == ["Wir wurden 2019 gegründet.", "Heute sind wir 40."]
    assert sentences("") == []


def documents(text):
    from jobhunt.posting.documents import required_documents
    return {d["key"]: d["status"] for d in required_documents(text)}


@pytest.mark.parametrize("text, status", [
    ("Bitte sende uns deinen Lebenslauf, Zeugnisse (z.B. Abitur, Bachelor) und ggf. ein Anschreiben.",
     {"cv": "needed", "certificates": "needed", "cover_letter": "optional"}),
    ("Unterlagen: Lebenslauf, Anschreiben (optional), Notenspiegel.", {"cv": "needed", "cover_letter": "optional", "transcript": "needed"}),
    ("Please send your CV and, if available, references.", {"cv": "needed", "references": "optional"}),
    ("Please apply with your CV and work samples if available.", {"cv": "needed", "portfolio": "optional"}),
    ("Lebenslauf genügt. Anschreiben und Zeugnisse sind keine Pflicht.", {"cv": "needed", "cover_letter": "optional", "certificates": "optional"}),
    ("Send us your CV. A cover letter is nice to have.", {"cv": "needed", "cover_letter": "optional"}),
    ("Ein Motivationsschreiben ist freiwillig, der Lebenslauf nicht.", {"cover_letter": "optional", "cv": "needed"}),
    ("Bewirb dich mit Lebenslauf. Die Immatrikulationsbescheinigung reicht später.", {"cv": "needed", "enrolment": "later"}),
    ("Please send your CV; the certificate of enrolment can be handed in later.", {"cv": "needed", "enrolment": "later"}),
    ("Deine Immatrikulationsbescheinigung kannst du gerne nachreichen, den Lebenslauf brauchen wir jetzt.", {"enrolment": "later", "cv": "needed"}),
    ("Ein Anschreiben ist nicht nötig, dein CV reicht.", {"cover_letter": "not_needed", "cv": "needed"}),
    ("Sende uns deinen Lebenslauf (gerne auch ohne Anschreiben).", {"cv": "needed", "cover_letter": "not_needed"}),
])
def test_a_document_is_needed_optional_for_later_or_not_needed(text, status):
    assert documents(text) == status


def test_only_a_needed_document_counts_as_needed_and_the_label_says_the_rest(client):
    from jobhunt.posting.documents import required_documents
    rows = {d["key"]: d for d in required_documents("Lebenslauf, Anschreiben (optional). Die Immatrikulationsbescheinigung reicht später. Kein Foto, keine Referenzen.")}
    assert [(k, d["needed"]) for k, d in rows.items()] == [("cv", True), ("cover_letter", False), ("enrolment", False)]
    assert rows["cover_letter"]["label"] == "Cover letter (Anschreiben) — optional"
    assert rows["enrolment"]["label"] == "Certificate of enrolment (Immatrikulationsbescheinigung) — can be handed in later"


# ---- T175: the start date, as postings write it ----------------------------------------------------------------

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


def test_a_posting_that_starts_now_is_not_stale(client):
    from jobhunt.today import stale_start
    from datetime import date
    from jobhunt.posting.facts import posting_facts
    assert stale_start({"posting_facts": posting_facts("Start: ab sofort. Wir wurden zum 1. Januar 2020 gegründet.")}, date(2026, 11, 28)) is None
    assert stale_start({"posting_facts": posting_facts("Start date: as of 01.03.2026")}, date(2026, 11, 28)) == "2026-03-01"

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


# ---- T176: the people of a posting — names as people write them --------------------------------------------------

@pytest.mark.parametrize("text, name", [
    ("Ansprechpartnerin: Frau Özlem Yılmaz | Recruiting", "Frau Özlem Yılmaz"),
    ("Kontakt: Jana van der Berg, Recruiterin", "Jana van der Berg"),
    ("Your contact: Łukasz Żółkowski (Talent Acquisition)", "Łukasz Żółkowski"),
    ("Ansprechpartner: Herr von der Heide, Tel. 030 1234", "Herr von der Heide"),
    ("Hiring Manager: María José de la Cruz", "María José de la Cruz"),
    ("Recruiter: Søren Ångström, soren@northwind.example", "Søren Ångström"),
    ("Ansprechpartnerin: Çağla Öztürk-Şahin", "Çağla Öztürk-Şahin"),
])
def test_names_with_other_letters_and_particles(text, name):
    from jobhunt.contacts import extract_contacts
    assert [c["name"] for c in extract_contacts(text) if c["name"]] == [name]


@pytest.mark.parametrize("greeting, contact, said", [
    ("Sehr geehrte Frau Özlem,", "Frau Özlem Yılmaz", "Sehr geehrte Frau Yılmaz,"),
    ("Sehr geehrte Frau Jana,", "Jana van der Berg", "Sehr geehrte Frau van der Berg,"),
    ("Dear Ms. Jana,", "Jana van der Berg", "Dear Ms. van der Berg,"),
    ("Sehr geehrte Frau Dr. Jana,", "Frau Dr. Jana Weber", "Sehr geehrte Frau Dr. Weber,"),
    ("Sehr geehrte Frau Yılmaz,", "Frau Özlem Yılmaz", "Sehr geehrte Frau Yılmaz,"),
    ("Sehr geehrte Frau Özlem Yılmaz,", "Frau Özlem Yılmaz", "Sehr geehrte Frau Özlem Yılmaz,"),
    ("Liebe Özlem,", "Frau Özlem Yılmaz", "Liebe Özlem,"),                    # du: a first name is how one says it
    ("Sehr geehrte Frau Weber,", "", "Sehr geehrte Frau Weber,"),
])
def test_a_greeting_never_says_frau_and_a_first_name(greeting, contact, said):
    from jobhunt.contacts import surname_greeting
    assert surname_greeting(greeting, [contact]) == said


def test_a_thank_you_greets_with_the_surname(cv_repo):
    from datetime import date
    from jobhunt.ai.fake import FakeProvider
    from jobhunt.letters import write_follow_up
    from jobhunt.profile import load_profile
    from tests.test_pack import LEAD
    answer = {"language": "de", "subject": "Vielen Dank", "greeting": "Sehr geehrte Frau Özlem,",
              "paragraphs": ["vielen Dank für das Gespräch am 3. Dezember 2026."], "closing": "Mit freundlichen Grüßen\nAlex Example"}
    mail, _ = write_follow_up(LEAD, date(2026, 11, 21), load_profile(cv_repo, "hybrid"), "de", FakeProvider({"follow_up": answer}),
                              kind="thank_you", interview_on=date(2026, 12, 3), contact="Frau Özlem Yılmaz")
    assert mail.text.startswith("Sehr geehrte Frau Yılmaz,")


# ---- T177: the thank-you goes to the interviewer's address; nothing to send before the interview ------------------

def test_the_thank_you_has_the_address_of_the_interviewer_who_is_a_contact(client, clock):
    from tests.test_api_leads import lead_of
    from tests.test_applications import MUELLER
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
    from tests.test_api_leads import lead_of
    from tests.test_applications import MUELLER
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
    from tests.test_api_leads import lead_of
    from tests.test_applications import MUELLER
    lead = lead_of(client, MUELLER)
    steps = lambda: {s["key"]: s["done"] for s in client.get(f"/api/leads/{lead['id']}").json()["checklist"]["steps"]}
    put(client, lead, status="applied")
    assert steps()["follow_up"] is True
    put(client, lead, interview={"at": "2026-12-03T14:00"})
    assert "follow_up" not in steps() and client.get(f"/api/leads/{lead['id']}").json()["checklist"]["next"] is None or "follow_up" not in steps()
    put(client, lead, status="applied")
    assert "follow_up" in steps()


# ---- T179: the calendar file — the interview's time is Berlin's, with a reminder a calendar shows -----------------

def calendar(client):
    """The file as a calendar application reads it (the `icalendar` parser)."""
    import icalendar
    from tests.test_calendar import ics
    return icalendar.Calendar.from_ical(ics(client))


def test_a_timed_interview_is_in_berlin_time_with_its_timezone_and_two_reminders(client, clock):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    from tests.test_api_leads import lead_of
    from tests.test_applications import MUELLER
    from tests.test_calendar import events, ics
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    put(client, lead, interview={"at": "2026-12-03T14:00", "place": "Zoom"})
    raw = [e for e in events(ics(client)) if e[0].startswith("UID:jobhunt-interview-")][0]
    assert raw[2:4] == ["DTSTART;TZID=Europe/Berlin:20261203T140000", "DTEND;TZID=Europe/Berlin:20261203T150000"]
    cal = calendar(client)
    event = next(e for e in cal.walk("VEVENT") if str(e["UID"]).startswith("jobhunt-interview-"))
    start = event.decoded("DTSTART")
    assert start.utcoffset() == timedelta(hours=1) and start.astimezone(ZoneInfo("UTC")) == datetime(2026, 12, 3, 13, 0, tzinfo=ZoneInfo("UTC"))
    assert sorted(a.decoded("TRIGGER") for a in event.walk("VALARM")) == [timedelta(days=-1), timedelta(minutes=-30)]
    assert [str(a["DESCRIPTION"]) for a in event.walk("VALARM")] == [f"Interview tomorrow: {MUELLER}", f"Interview in 30 minutes: {MUELLER}"]
    zones = cal.walk("VTIMEZONE")
    assert [str(z["TZID"]) for z in zones] == ["Europe/Berlin"]
    # the rules of the file say what the tz database says: summer and winter, this year and in ten
    tz = zones[0].to_tz()
    for moment in (datetime(2026, 12, 3, 14), datetime(2027, 3, 28, 1, 59), datetime(2027, 3, 28, 3, 0), datetime(2027, 7, 1, 9),
                   datetime(2027, 10, 31, 3, 0), datetime(2036, 8, 15, 12), datetime(2036, 1, 15, 12)):
        assert moment.replace(tzinfo=tz).utcoffset() == moment.replace(tzinfo=ZoneInfo("Europe/Berlin")).utcoffset(), moment
    put(client, lead, interview={"at": "2027-07-01T09:30"})                    # summer: two hours ahead of UTC
    summer = next(e for e in calendar(client).walk("VEVENT") if str(e["UID"]).startswith("jobhunt-interview-")).decoded("DTSTART")
    assert summer.utcoffset() == timedelta(hours=2)


def test_an_interview_without_a_time_is_an_all_day_event_with_a_reminder_the_morning_before(client, clock):
    from datetime import date, timedelta
    from tests.test_api_leads import lead_of
    from tests.test_applications import MUELLER
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    put(client, lead, interview={"at": "2026-12-04"})
    cal = calendar(client)
    event = next(e for e in cal.walk("VEVENT") if str(e["UID"]).startswith("jobhunt-interview-"))
    assert event.decoded("DTSTART") == date(2026, 12, 4) and event.decoded("DTEND") == date(2026, 12, 5)
    assert [a.decoded("TRIGGER") for a in event.walk("VALARM")] == [timedelta(hours=-15)]       # 09:00 the day before, as for a deadline
    assert cal.walk("VTIMEZONE") == []                                           # no time, no time zone


def test_the_whole_file_is_one_a_parser_accepts(client, clock):
    from tests.test_api_leads import lead_of
    from tests.test_applications import MUELLER
    from tests.test_calendar import deadline
    deadline(client, "Northwind AG", "Bewerbungsfrist: 04.12.2026")
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")
    put(client, lead, interview={"at": "2026-12-03T14:00", "place": "Raum 2; 5. Stock, Müllerstraße 1", "interviewer": "Frau Özlem Yılmaz"})
    cal = calendar(client)
    assert cal.errors == [] and len(cal.walk("VEVENT")) >= 1
    assert all(not e.errors and e.get("UID") and e.get("DTSTAMP") and e.get("DTSTART") for e in cal.walk("VEVENT"))


# ---- T180: small things of Today ---------------------------------------------------------------------------------

def test_start_here_offers_no_company_the_user_is_at_and_each_company_once(client):
    for lead in client.get("/api/leads").json()["leads"]:           # the first day, with only the test's own jobs
        client.patch(f"/api/leads/{lead['id']}", json={"hidden": True})
    start = lambda client: [f"{i['company']} | {i['title']}" for i in section(client, "start")]
    for n in range(5):                                           # the best five take these; the rest is "Start here"
        add_job(client, f"Company {n}", title="Werkstudent AI Agents", fit="high", location="Berlin")
    applied = add_job(client, "Busy GmbH", title="Werkstudent BI", location="Berlin")
    put(client, applied, status="applied")
    add_job(client, "Busy", title="Werkstudent Data Engineering", location="Berlin")             # the user is at this company already
    add_job(client, "Twice AG", title="Werkstudent Data", fit="high", location="Berlin")
    add_job(client, "Twice", title="Werkstudent Softwareentwicklung", fit="med", location="Berlin")
    add_job(client, "Once Ltd", location="Berlin")
    assert sorted(start(client)) == ["Once Ltd | Werkstudent Data", "Twice AG | Werkstudent Data"]


def test_the_note_of_a_finished_shortlist_goes_after_two_days(paths, clock):
    from datetime import datetime, timezone
    from tests.test_shortlist_restart import notes, started
    client, provider, ids, run_next = started(paths, clock, n=1)
    clock.now = datetime(2026, 11, 28, 12, 5, tzinfo=timezone.utc)
    run_next()
    assert notes(client) == ["Your shortlist finished: 1 pack is ready to review."]
    clock.now = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)          # two days later it is still said …
    assert len(notes(client)) == 1
    clock.now = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)            # … on the third it is old news
    assert notes(client) == []


def best_note(client):
    return next(s for s in today(client)["sections"] if s["key"] == "best5").get("short")


def test_fewer_than_five_rows_say_why(client, clock):
    clear(client)
    for n in range(3):
        job(client, f"Company {n}")
    client.post("/api/today/seen", json={})
    assert len(best(client)) == 3
    assert best_note(client) == "3 jobs, not 5: no other lead qualifies right now (a working-student job in Berlin or remote you have not applied to)."
    for n in range(3, 6):
        job(client, f"Company {n}")
    client.post("/api/today/seen", json={})
    assert len(best(client)) == 5 and best_note(client) is None


def test_a_job_of_the_five_that_is_shown_further_up_is_named(client, clock):
    clear(client)
    leads = [job(client, f"Company {n}") for n in range(6)]
    client.post("/api/today/seen", json={})
    assert len(best(client)) == 5
    client.patch(f"/api/leads/{leads[0]['id']}", json={"saved": True})
    posting(client, leads[0], "Bewerbungsfrist: 02.12.2026")                # it closes this week: listed under "Closing this week"
    assert [i["company"] for i in section(client, "deadlines")] == ["Company 0"] and len(best(client)) == 4
    assert best_note(client) == "4 rows, not 5: Company 0 is one of this week's five and is shown further up (Closing this week)."


# ---- T181: one form of address per document; dates as the language writes them --------------------------------------

DU = ("Wir suchen dich als Werkstudent (m/w/d) für unser Team in Berlin. Du arbeitest 16–20 Stunden pro Woche mit uns an "
      "KI-Agenten für Support-Teams. Deine Aufgaben: du baust Automatisierungen und bringst deine Ideen ein. Bewirb dich jetzt!")
SIE = ("Wir suchen Sie als Werkstudent (m/w/d) für unser Team in Berlin. Sie arbeiten 16–20 Stunden pro Woche an KI-Agenten "
       "für Support-Teams. Ihre Aufgaben: Sie bauen Automatisierungen. Wir freuen uns auf Ihre Bewerbung.")


@pytest.mark.parametrize("text, expected, words", [
    ("Ich freue mich auf euer Team. Gerne stelle ich mich Ihnen vor und zeige Ihre Stärken.", "du", ["Ihnen", "Ihre"]),
    ("Ich freue mich darauf, dich kennenzulernen. Sie sucht Daten.", "du", []),          # "Sie" at a sentence's start may be "she"
    ("Ich habe gesehen, dass Sie Python nutzen.", "du", ["Sie"]),
    ("Gerne zeige ich dir meine Arbeit und freue mich auf eure Antwort.", "sie", ["dir", "eure"]),
    ("Ich freue mich auf Ihre Antwort und stehe Ihnen gerne zur Verfügung.", "sie", []),
    ("Ich arbeite mit Du Pont und im du-Format.", "sie", []),
])
def test_words_of_the_other_form_of_address(text, expected, words):
    from jobhunt.language import address_mix
    assert address_mix(text, expected) == words


def test_a_du_letter_that_says_sie_gets_a_yellow_note(cv_repo):
    from jobhunt.ai.fake import FakeProvider
    from jobhunt.letters import write_cover_letter
    from jobhunt.profile import load_profile
    from tests.test_letters import letter
    from tests.test_pack import LEAD
    profile = load_profile(cv_repo, "hybrid")
    mixed = letter("ich bewerbe mich auf die Stelle Werkstudent KI/Agenten bei Müller & Söhne GmbH.",
                   "Gerne stelle ich mich Ihnen persönlich vor.", greeting="Hallo liebes Team,", closing="Viele Grüße\nAlex Example", language="de")
    made, _ = write_cover_letter(LEAD, DU, profile, "", "de", FakeProvider({"cover_letter": mixed}))
    notes = [f for f in made.findings if f.rule == "address"]
    assert "Gerne stelle ich mich Ihnen persönlich vor." in made.text                       # kept: it is no invented fact
    assert [(f.severity, f.action, f.excerpt) for f in notes] == [("warning", "flagged", "Gerne stelle ich mich Ihnen persönlich vor.")]
    assert notes[0].message == "The posting says “du”, this sentence says “Ihnen” — reword it before you send it."
    formal = letter("ich bewerbe mich auf die Stelle Werkstudent KI/Agenten bei Müller & Söhne GmbH.", "Gerne zeige ich dir meine Arbeit.",
                    greeting="Sehr geehrte Damen und Herren,", closing="Mit freundlichen Grüßen\nAlex Example", language="de")
    made, _ = write_cover_letter(LEAD, SIE, profile, "", "de", FakeProvider({"cover_letter": formal}))
    assert [f.message for f in made.findings if f.rule == "address"] == [
        "A German letter is formal (“Sie”) unless the posting says “du” — this sentence says “dir”. Reword it before you send it."]
    clean, _ = write_cover_letter(LEAD, DU, profile, "", "de", FakeProvider({"cover_letter": letter(
        "ich bewerbe mich auf die Stelle Werkstudent KI/Agenten bei Müller & Söhne GmbH.", "Gerne zeige ich dir meine Arbeit.",
        greeting="Hallo liebes Team,", closing="Viele Grüße\nAlex Example", language="de")}))
    assert [f for f in clean.findings if f.rule == "address"] == []
    english, _ = write_cover_letter(LEAD, DU, profile, "", "en", FakeProvider({"cover_letter": letter(
        "I am applying for the Werkstudent KI/Agenten position at Müller & Söhne GmbH.", greeting="")}))
    assert [f for f in english.findings if f.rule == "address"] == []                        # a German matter


def test_answers_and_mails_are_checked_for_the_form_of_address_too(cv_repo):
    from datetime import date
    from jobhunt.ai.fake import FakeProvider
    from jobhunt.letters import write_follow_up
    from jobhunt.pack import write_form_answers
    from jobhunt.profile import load_profile
    from tests.test_pack import LEAD
    profile = load_profile(cv_repo, "hybrid")
    texts = ["Ich möchte bei Ihnen arbeiten, weil mich KI-Agenten interessieren.", "Ich passe zu euch.", "Ich habe Automatisierungen gebaut."]
    made, _ = write_form_answers(LEAD, DU, profile, [], "", "de", FakeProvider({"form_answers": {"language": "de", "answers": texts}}))
    assert [(f.where, f.rule) for f in made.findings if f.rule == "address"] == [("answer 1", "address")]
    answer = {"language": "de", "subject": "Nachfrage", "greeting": "Hallo zusammen,",
              "paragraphs": ["am 21. November 2026 habe ich mich bei euch beworben.", "Ich freue mich auf Ihre Rückmeldung."],
              "closing": "Viele Grüße\nAlex Example"}
    mail, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "de", FakeProvider({"follow_up": answer}), address="du")
    assert [f.excerpt for f in mail.findings if f.rule == "address"] == ["Ich freue mich auf Ihre Rückmeldung."]
    mail, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "de", FakeProvider({"follow_up": answer}))      # formal: "euch" is the odd one
    assert [f.excerpt for f in mail.findings if f.rule == "address"] == ["am 21. November 2026 habe ich mich bei euch beworben."]


@pytest.mark.parametrize("text, language, said", [
    ("Ich kann ab dem 2027-02-01 starten.", "de", "Ich kann ab dem 1. Februar 2027 starten."),
    ("I applied on 2026-11-21 and can start on 2027-02-01.", "en", "I applied on 21 November 2026 and can start on 1 February 2027."),
    ("Version 2026-13-45 und Ticket 12026-11-211.", "de", "Version 2026-13-45 und Ticket 12026-11-211."),      # no day of the calendar
    ("Siehe https://example.org/a/2026-11-21/b", "de", "Siehe https://example.org/a/2026-11-21/b"),
])
def test_an_iso_date_is_written_as_the_language_writes_it(text, language, said):
    from jobhunt.language import natural_dates
    assert natural_dates(text, language) == said


def test_letters_answers_and_mails_write_dates_naturally_and_the_prompts_say_so(cv_repo):
    from datetime import date
    from jobhunt.ai.fake import FakeProvider
    from jobhunt.letters import FOLLOW_UP_SYSTEM, KIND_SYSTEM, write_cover_letter, write_follow_up
    from jobhunt.letters import system_prompt
    from jobhunt.pack import SYSTEM
    from jobhunt.profile import load_profile
    from tests.test_pack import LEAD
    profile = load_profile(cv_repo, "hybrid")
    for prompt in (system_prompt(profile), FOLLOW_UP_SYSTEM, KIND_SYSTEM["thank_you"], KIND_SYSTEM["after_interview"], SYSTEM):
        assert "never as 2026-12-03" in prompt
    answer = {"language": "de", "subject": "Nachfrage zur Bewerbung vom 2026-11-21", "greeting": "Guten Tag,",
              "paragraphs": ["am 2026-11-21 habe ich mich bei Ihnen beworben."], "closing": "Mit freundlichen Grüßen\nAlex Example"}
    mail, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "de", FakeProvider({"follow_up": answer}))
    assert "am 21. November 2026 habe ich mich" in mail.text and mail.subject == "Nachfrage zur Bewerbung vom 21. November 2026"
    assert "2026-11-21" not in mail.text


# ---- T182: where the posting and your facts disagree — one line in the Apply checklist --------------------------------

@pytest.mark.parametrize("posting_text, facts, lines", [
    ("Start: 1. Januar 2027. 20 Stunden pro Woche.", {"earliest_start": "1 February 2027", "hours_per_week": "20"},
     ["The posting starts on 1 January 2027 — your facts say you can start “1 February 2027”."]),
    ("Start: 1. Januar 2027.", {"earliest_start": "01.12.2026"}, []),                       # you can start before: fine
    ("Start: 1. Januar 2027.", {"earliest_start": "ab sofort"}, []),
    ("Start: March 2027.", {"earliest_start": "15 March 2027"}, []),                         # the posting names a month: the same month fits
    ("Start: March 2027.", {"earliest_start": "April 2027"}, ["The posting starts in March 2027 — your facts say you can start “April 2027”."]),
    ("Start: ab sofort.", {"earliest_start": "2027-04-01"}, ["The posting wants a start right away — your facts say you can start “2027-04-01”."]),
    ("Start: ab sofort.", {"earliest_start": "2026-12-15"}, []),                              # within a month is "right away" enough
    ("Wir bieten 20 Stunden pro Woche.", {"hours_per_week": "10–12"}, ["The posting says 20 h a week — your facts say “10–12”."]),
    ("16–20 Stunden pro Woche.", {"hours_per_week": "20"}, []),
    ("16–20 Stunden pro Woche.", {"hours_per_week": "up to 18 h"}, []),
    ("Maximal 10 Stunden pro Woche.", {"hours_per_week": "16-20"}, ["The posting says 10 h a week — your facts say “16-20”."]),
    ("Start: 1. Januar 2027. 20 Stunden pro Woche.", {}, []),
    ("Wir bauen KI-Agenten.", {"earliest_start": "1 February 2027", "hours_per_week": "20"}, []),
    ("Start: 1. Januar 2027.", {"earliest_start": "nach Absprache"}, []),                    # no day in the fact: nothing to compare
])
def test_conflicts_between_the_posting_and_the_facts(posting_text, facts, lines):
    from datetime import date
    from jobhunt.posting.conflicts import fact_conflicts
    assert [c["text"] for c in fact_conflicts(posting_text, facts, date(2026, 11, 28))] == lines


def test_the_apply_checklist_has_the_conflict_line(client, deps):
    lead = job(client, "Conflict Ltd")
    posting(client, lead, "Start: 1. Januar 2027.")
    checklist = lambda: client.get(f"/api/leads/{lead['id']}").json()["checklist"]
    assert checklist()["conflicts"] == []
    r = client.put("/api/settings", json={"application_facts": {"earliest_start": "1 February 2027", "hours_per_week": "10", "remote": "hybrid"}})
    assert r.status_code == 200, r.text
    assert checklist()["conflicts"] == [
        {"key": "start", "text": "The posting starts on 1 January 2027 — your facts say you can start “1 February 2027”."},
        {"key": "hours", "text": "The posting says 16–20 h a week — your facts say “10”."}]

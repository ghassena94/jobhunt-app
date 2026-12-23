"""What an application says about you and how it speaks: the application facts are asked for until they are set
(start, hours, remote — never guessed), a posting that says "du" gets a letter in "du", a subject line has no gender
suffix, and per cent is written the way the document's language writes it."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.render import printed_text, render_cv
from jobhunt.language import form_of_address, natural_dates, percent_style
from jobhunt.letterpdf import subject_line
from jobhunt.letters import du_greeting, write_cover_letter
from jobhunt.profile import load_profile
from tests.helpers import AGENTS, LETTER_LEAD, letter, today

DU = ("Wir suchen dich als Werkstudent (m/w/d) für unser Team in Berlin. Du arbeitest 16–20 Stunden pro Woche mit uns an "
      "KI-Agenten für Support-Teams. Deine Aufgaben: du baust Automatisierungen und bringst deine Ideen ein. Bewirb dich jetzt!")
SIE = ("Wir suchen Sie als Werkstudent (m/w/d) für unser Team in Berlin. Sie arbeiten 16–20 Stunden pro Woche an KI-Agenten "
       "für Support-Teams. Ihre Aufgaben: Sie bauen Automatisierungen. Wir freuen uns auf Ihre Bewerbung.")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


# ---- the facts card -------------------------------------------------------------------------------------------

def facts(client, **values):
    r = client.put("/api/settings", json={"application_facts": values})
    assert r.status_code == 200, r.text


def test_today_asks_for_start_hours_and_remote_until_they_are_set(client):
    card = today(client)["setup_facts"]
    assert card == {"missing": [{"key": "earliest_start", "label": "Earliest start"}, {"key": "hours_per_week", "label": "Hours per week"},
                                {"key": "remote", "label": "Remote / on-site"}],
                    "href": "#/settings/facts",
                    "text": "Set your application facts before you apply — 3 are missing: Earliest start, Hours per week, Remote / on-site",
                    "detail": "Only you know them. Until they are set, your cover letters say nothing about your availability. "
                              "The app never guesses them."}
    facts(client, earliest_start="1 February 2027", hours_per_week="16")
    assert [m["key"] for m in today(client)["setup_facts"]["missing"]] == ["remote"]
    facts(client, earliest_start="1 February 2027", hours_per_week="16", remote="hybrid in Berlin, or remote")
    assert today(client)["setup_facts"] is None                           # pay and notice are yours to leave open


# ---- du / Sie -------------------------------------------------------------------------------------------------

def test_the_form_of_address_is_read_from_the_posting():
    assert form_of_address(DU) == "du" and form_of_address(SIE) == "sie"
    assert form_of_address("We are looking for you. Join our team in Berlin.") is None
    assert form_of_address("Sie sind Studentin. Du hast Lust auf KI.") is None       # one each: nothing is clear
    assert form_of_address("") is None and form_of_address(None) is None


def test_a_letter_to_a_du_posting_does_not_open_with_sehr_geehrte(profile):
    draft = letter("ich bewerbe mich auf die Stelle Werkstudent KI/Agenten bei Müller & Söhne GmbH.",
                   greeting="Sehr geehrte Damen und Herren,", closing="Viele Grüße\nAlex Example", language="de")
    provider = FakeProvider({"cover_letter": draft})
    made, _ = write_cover_letter(LETTER_LEAD, DU, profile, "", "de", provider)
    assert made.text.startswith("Liebes Team von Müller & Söhne,\n\n") and "<address>du</address>" in provider.requests[0].user
    own = FakeProvider({"cover_letter": {**draft, "greeting": "Hallo liebes Müller & Söhne Team,"}})
    assert write_cover_letter(LETTER_LEAD, DU, profile, "", "de", own)[0].text.startswith("Hallo liebes Müller & Söhne Team,\n\n")
    formal, _ = write_cover_letter(LETTER_LEAD, SIE, profile, "", "de", FakeProvider({"cover_letter": draft}))
    assert formal.text.startswith("Sehr geehrte Damen und Herren,\n\n")
    english, _ = write_cover_letter(LETTER_LEAD, DU, profile, "", "en", FakeProvider({"cover_letter": letter(AGENTS, greeting="")}))
    assert english.text.startswith("Dear Hiring Team,\n\n")                 # the form of address is a German matter


# ---- the subject line -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("title, said", [
    ("Werkstudent:in Data & AI (m/w/d)", "Werkstudent Data & AI"),
    ("Werkstudent*in Business Intelligence", "Werkstudent Business Intelligence"),
    ("Werkstudent/in (w/m/x) Produktmanagement", "Werkstudent Produktmanagement"),
    ("Working Student (all genders) – AI Engineering", "Working Student – AI Engineering"),
    ("Entwickler_innen für KI (gn)", "Entwickler für KI"),
    ("Werkstudent (m/w/d) im Bereich Data Quality", "Werkstudent im Bereich Data Quality"),
    ("Werkstudentin / Werkstudent Controlling", "Werkstudentin / Werkstudent Controlling"),      # two words: both stay
    ("Admin: Linux", "Admin: Linux"),
])
def test_a_subject_line_has_no_gender_suffix(title, said):
    assert subject_line(title, "de") == f"Bewerbung als {said}"


# ---- per cent -------------------------------------------------------------------------------------------------

def test_per_cent_is_written_as_the_language_writes_it():
    assert percent_style("um 50% und 12,5% gesenkt, zu 100 % sicher", "de") == "um 50 % und 12,5 % gesenkt, zu 100 % sicher"
    assert percent_style("by 50 % and 12.5 % — 100% sure", "en") == "by 50% and 12.5% — 100% sure"
    assert percent_style("**50%** weniger", "de") == "**50 %** weniger" and percent_style("5 %-Hürde, % allein", "de") == "5 %-Hürde, % allein"


def test_a_german_cv_and_its_letter_write_per_cent_the_same_way(profile):
    german = profile.base_draft.model_copy(update={"language": "de"})
    tex, text = render_cv(profile, german), " ".join(printed_text(profile, german))
    assert "50 \\%" in tex and "50\\%" not in tex and "50 %" in text and "50%" not in text
    english = render_cv(profile, profile.base_draft)
    assert "50\\%" in english and "50 \\%" not in english
    draft = letter("bei Acme Motors habe ich KI-Agenten mit Claude Code gebaut, die den manuellen Aufwand um 50% gesenkt haben.",
                   greeting="Sehr geehrte Damen und Herren,", closing="Mit freundlichen Grüßen\nAlex Example", language="de")
    made, _ = write_cover_letter(LETTER_LEAD, SIE, profile, "", "de", FakeProvider({"cover_letter": draft}))
    assert "um 50 % gesenkt" in made.text and made.findings == []


def test_the_subject_of_an_e_mail_the_ai_wrote_has_no_gender_suffix_either(profile):
    """Found with a real request: "Danke für das Gespräch – Werkstudent:in Data & AI (m/w/d)"."""
    from datetime import date

    from jobhunt.letters import write_follow_up
    from jobhunt.prompts import LeadInfo
    lead = LeadInfo(company="Horn & Company GmbH", title="Werkstudent:in Data & AI (m/w/d)")
    answer = {"language": "de", "subject": "Danke für das Gespräch – Werkstudent:in Data & AI (m/w/d)", "greeting": "Guten Tag,",
              "paragraphs": ["vielen Dank für das Gespräch am 3. Dezember 2026."], "closing": "Viele Grüße\nAlex Example"}
    mail, _ = write_follow_up(lead, date(2026, 11, 20), profile, "de", FakeProvider({"follow_up": answer}), kind="thank_you",
                              interview_on=date(2026, 12, 3))
    assert mail.subject == "Danke für das Gespräch – Werkstudent Data & AI"


# ---- one form of address per document ------------------------------------------------------------------------------

def test_a_sie_posting_that_mentions_its_du_culture_is_formal():
    text = "Ihre Aufgaben: Sie entwickeln. Ihr Profil: Sie studieren. Wir bieten: Duz-Kultur (per du), flache Hierarchien, du-Kultur."
    assert form_of_address(text) == "sie"
    assert form_of_address("The DU-145 cell line. DU and du Pont. Dir. of Eng. Dir. Dir.") is None
    assert form_of_address("Das bringst Du mit: Du studierst Informatik. Wir freuen uns auf Dich!") == "du"


@pytest.mark.parametrize("company, greeting", [
    ("Company, Inc.", "Liebes Team von Company,"), ("ACME GmbH,", "Liebes Team von ACME,"), ("Müller AG (Berlin)", "Liebes Team von Müller,"),
    ("", "Hallo zusammen,"), ("Horn & Company GmbH", "Liebes Team von Horn & Company,"),
])
def test_the_du_greeting_of_odd_company_names(company, greeting):
    assert du_greeting(company) == greeting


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
    from tests.helpers import LETTER_LEAD, letter
    profile = load_profile(cv_repo, "hybrid")
    mixed = letter("ich bewerbe mich auf die Stelle Werkstudent KI/Agenten bei Müller & Söhne GmbH.",
                   "Gerne stelle ich mich Ihnen persönlich vor.", greeting="Hallo liebes Team,", closing="Viele Grüße\nAlex Example", language="de")
    made, _ = write_cover_letter(LETTER_LEAD, DU, profile, "", "de", FakeProvider({"cover_letter": mixed}))
    notes = [f for f in made.findings if f.rule == "address"]
    assert "Gerne stelle ich mich Ihnen persönlich vor." in made.text                       # kept: it is no invented fact
    assert [(f.severity, f.action, f.excerpt) for f in notes] == [("warning", "flagged", "Gerne stelle ich mich Ihnen persönlich vor.")]
    assert notes[0].message == "The posting says “du”, this sentence says “Ihnen” — reword it before you send it."
    formal = letter("ich bewerbe mich auf die Stelle Werkstudent KI/Agenten bei Müller & Söhne GmbH.", "Gerne zeige ich dir meine Arbeit.",
                    greeting="Sehr geehrte Damen und Herren,", closing="Mit freundlichen Grüßen\nAlex Example", language="de")
    made, _ = write_cover_letter(LETTER_LEAD, SIE, profile, "", "de", FakeProvider({"cover_letter": formal}))
    assert [f.message for f in made.findings if f.rule == "address"] == [
        "A German letter is formal (“Sie”) unless the posting says “du” — this sentence says “dir”. Reword it before you send it."]
    clean, _ = write_cover_letter(LETTER_LEAD, DU, profile, "", "de", FakeProvider({"cover_letter": letter(
        "ich bewerbe mich auf die Stelle Werkstudent KI/Agenten bei Müller & Söhne GmbH.", "Gerne zeige ich dir meine Arbeit.",
        greeting="Hallo liebes Team,", closing="Viele Grüße\nAlex Example", language="de")}))
    assert [f for f in clean.findings if f.rule == "address"] == []
    english, _ = write_cover_letter(LETTER_LEAD, DU, profile, "", "en", FakeProvider({"cover_letter": letter(
        "I am applying for the Werkstudent KI/Agenten position at Müller & Söhne GmbH.", greeting="")}))
    assert [f for f in english.findings if f.rule == "address"] == []                        # a German matter


def test_mails_are_checked_for_the_form_of_address_too(cv_repo):
    from datetime import date

    from jobhunt.ai.fake import FakeProvider
    from jobhunt.letters import write_follow_up
    from jobhunt.profile import load_profile
    from tests.helpers import LETTER_LEAD
    profile = load_profile(cv_repo, "hybrid")
    answer = {"language": "de", "subject": "Nachfrage", "greeting": "Hallo zusammen,",
              "paragraphs": ["am 21. November 2026 habe ich mich bei euch beworben.", "Ich freue mich auf Ihre Rückmeldung."],
              "closing": "Viele Grüße\nAlex Example"}
    mail, _ = write_follow_up(LETTER_LEAD, date(2026, 11, 21), profile, "de", FakeProvider({"follow_up": answer}), address="du")
    assert [f.excerpt for f in mail.findings if f.rule == "address"] == ["Ich freue mich auf Ihre Rückmeldung."]
    mail, _ = write_follow_up(LETTER_LEAD, date(2026, 11, 21), profile, "de", FakeProvider({"follow_up": answer}))      # formal: "euch" is the odd one
    assert [f.excerpt for f in mail.findings if f.rule == "address"] == ["am 21. November 2026 habe ich mich bei euch beworben."]


# ---- per cent and dates as the language writes them ----------------------------------------------------------------

def test_per_cent_inside_a_link_or_a_word_is_left_alone():
    assert percent_style("https://x.de/a%20b?q=50%25 und 100%ig, aber 50% mehr", "de") == "https://x.de/a%20b?q=50%25 und 100%ig, aber 50 % mehr"


@pytest.mark.parametrize("text, language, said", [
    ("Ich kann ab dem 2027-02-01 starten.", "de", "Ich kann ab dem 1. Februar 2027 starten."),
    ("I applied on 2026-11-21 and can start on 2027-02-01.", "en", "I applied on 21 November 2026 and can start on 1 February 2027."),
    ("Version 2026-13-45 und Ticket 12026-11-211.", "de", "Version 2026-13-45 und Ticket 12026-11-211."),      # no day of the calendar
    ("Siehe https://example.org/a/2026-11-21/b", "de", "Siehe https://example.org/a/2026-11-21/b"),
])
def test_an_iso_date_is_written_as_the_language_writes_it(text, language, said):
    from jobhunt.language import natural_dates
    assert natural_dates(text, language) == said


@pytest.mark.parametrize("text", ["https://x.de/a?d=2026-12-03", "https://x.de/a?from=1&to=2026-12-03", "Stand 2026-02-31.", "Version 2026-12-03.5"])
def test_what_is_no_date_to_write_out(text):
    assert natural_dates(text, "en") == text


def test_letters_and_mails_write_dates_naturally_and_the_prompts_say_so(cv_repo):
    from datetime import date

    from jobhunt.ai.fake import FakeProvider
    from jobhunt.letters import FOLLOW_UP_SYSTEM, KIND_SYSTEM, system_prompt, write_follow_up
    from jobhunt.profile import load_profile
    from tests.helpers import LETTER_LEAD
    profile = load_profile(cv_repo, "hybrid")
    for prompt in (system_prompt(profile), FOLLOW_UP_SYSTEM, KIND_SYSTEM["thank_you"], KIND_SYSTEM["after_interview"]):
        assert "never as 2026-12-03" in prompt
    answer = {"language": "de", "subject": "Nachfrage zur Bewerbung vom 2026-11-21", "greeting": "Guten Tag,",
              "paragraphs": ["am 2026-11-21 habe ich mich bei Ihnen beworben."], "closing": "Mit freundlichen Grüßen\nAlex Example"}
    mail, _ = write_follow_up(LETTER_LEAD, date(2026, 11, 21), profile, "de", FakeProvider({"follow_up": answer}))
    assert "am 21. November 2026 habe ich mich" in mail.text and mail.subject == "Nachfrage zur Bewerbung vom 21. November 2026"
    assert "2026-11-21" not in mail.text

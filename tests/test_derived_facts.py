"""T64 — a letter does not lose a true sentence: time spans and counts the Bank's dates give.

Fixture Bank (tests/fixtures/cv_repo), read on 28 November 2026: studies since Oct 2021 (5 years 1 month),
work Apr 2023 – today (3 years 7 months), three work entries of which two are "Working Student …", at three
organisations; two degrees; two projects. Pure at `guard.check_text`; S1 at the writers; S2 for an edit."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.derived import derive
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_cover_letter, write_follow_up
from jobhunt.pack import write_form_answers
from jobhunt.profile import load_profile
from tests.test_api_leads import lead_of

TODAY = date(2026, 11, 28)
LEAD = LeadInfo(company="Siemens AG", title="Werkstudent Data Quality Management (w/m/d)", label="Data", location="Berlin")
OPENING = "I am applying for the Werkstudent Data Quality Management position at Siemens AG."
AGENTS = ("At Acme Motors I built AI agents with Claude Code that automate repetitive support workflows and "
          "reduced manual effort by 50%.")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def found(profile, text, language="en", today=TODAY):
    return [(f.rule, f.excerpt) for f in check_text(text, profile, "letter", language=language, today=today)
            if f.severity == "error"]


def test_what_the_dates_of_the_fixture_bank_give(profile):
    d = derive(profile, TODAY)
    assert (d.months_overall, d.months_work) == (61, 43)
    assert (d.roles, d.student_roles, d.employers, d.degrees, d.projects) == (3, 2, 3, 2, 2)


# ---- true sentences stay ---------------------------------------------------------------------------

TRUE_EN = [
    "Over the last two years I have worked in two working-student roles next to my studies.",
    "In more than three years of work experience I learned to turn loose requirements into software.",
    "I have been working alongside my studies for 3 years.",
    "In my two working student positions I was the link between engineering and operations.",
    "Across three roles at three companies I kept documentation and delivery on schedule.",
    "After almost four years of practical experience I am looking for a role in data quality.",
    "I spent 16 months at Initech GmbH as a technical project manager.",
    "Since 2023 I have worked in project and engineering roles.",
    "With two degrees in computer science under way, I bring the theory as well.",
    "In two projects of my own I built agents that triage support requests.",
    "During five years of study and work in Berlin I have learned to work in German and English.",
]
TRUE_DE = [
    "In den letzten zwei Jahren habe ich in zwei Werkstudentenstellen gearbeitet.",
    "Seit über drei Jahren arbeite ich neben dem Studium in der Softwareentwicklung.",
    "In meinen zwei Werkstudententätigkeiten habe ich Anforderungen aufgenommen und umgesetzt.",
    "In drei Positionen bei drei Unternehmen habe ich Verantwortung übernommen.",
    "Seit 2021 studiere ich Informatik in Berlin.",
    "Nach fast vier Jahren Berufserfahrung suche ich eine Aufgabe im Datenqualitätsmanagement.",
]


@pytest.mark.parametrize("sentence", TRUE_EN)
def test_a_span_or_count_the_dates_give_is_no_error_in_english(profile, sentence):
    assert found(profile, sentence) == []


@pytest.mark.parametrize("sentence", TRUE_DE)
def test_a_span_or_count_the_dates_give_is_no_error_in_german(profile, sentence):
    assert found(profile, sentence, "de") == []


# ---- false ones still go ---------------------------------------------------------------------------

@pytest.mark.parametrize("sentence, excerpt", [
    ("I have 12 years of experience in data quality.", "12"),
    ("I bring four years of work experience.", "four"),                    # 3 years 7 months of work
    ("I have more than five years of professional experience.", "five"),
    ("I have worked at five companies.", "five"),
    ("In four working-student roles I learned to deliver.", "four"),       # two of them
    ("I hold three degrees.", "three"),
    ("I led two teams at Acme Motors.", "two"),                            # teams are not something dates give
    ("I supported 4000 teams.", "4000"),                                   # the Bank says 35
    ("In zehn Jahren Berufserfahrung habe ich viel gelernt.", "zehn"),
    ("Ich habe bei sechs Unternehmen gearbeitet.", "sechs"),
    ("I completed two certifications.", "two"),
])
def test_a_number_the_dates_do_not_give_is_still_an_error(profile, sentence, excerpt):
    assert ("number", excerpt) in found(profile, sentence, "de" if "Ich" in sentence or "zehn" in sentence else "en")


def test_twelve_years_is_reported_as_a_number_and_as_a_duration(profile):
    assert sorted(found(profile, "I have 12 years of experience.")) == [("number", "12"), ("seniority", "12 years")]


def test_over_n_years_needs_more_than_n_and_plain_n_years_needs_n(profile):
    assert found(profile, "I have worked for three years.") == []
    assert found(profile, "I have worked for over three years.") == []
    assert found(profile, "I have worked for over three years.", today=date(2026, 4, 10)) != []     # exactly three
    assert found(profile, "I have worked for three years.", today=date(2026, 4, 10)) == []
    assert found(profile, "I have worked for three years.", today=date(2025, 11, 28)) != []         # 2 years 7 months


def test_without_a_day_present_counts_only_to_the_last_date_the_bank_names(profile):
    # no clock: "Nov 2024 – Present" ends in Oct 2025, the last month the Bank names → work is 2 years 6 months
    assert found(profile, "I have worked for two years.", today=None) == []
    assert found(profile, "I have worked for three years.", today=None) != []


def test_same_text_same_day_same_answer(profile):
    assert [found(profile, TRUE_EN[0]) for _ in range(3)] == [[]] * 3


# ---- the writers ------------------------------------------------------------------------------------

def test_a_letter_keeps_its_true_sentences_about_time_and_roles(profile):
    body = f"{AGENTS} {TRUE_EN[0]} {TRUE_EN[1]}"
    answer = {"language": "en", "greeting": "Dear Siemens team,", "paragraphs": [OPENING, body, "I have 12 years of experience."],
              "closing": "Kind regards,\nAlex Example"}
    result, _ = write_cover_letter(LEAD, "We are hiring.", profile, "", "en", FakeProvider({"cover_letter": answer}), today=TODAY)
    assert TRUE_EN[0] in result.text and TRUE_EN[1] in result.text and "12 years" not in result.text
    assert {(f.rule, f.excerpt, f.action) for f in result.findings} == {("number", "12", "removed"), ("seniority", "12 years", "removed")}


def test_a_german_letter_and_form_answers_keep_theirs(profile):
    answer = {"language": "de", "greeting": "Sehr geehrte Damen und Herren,", "paragraphs": [TRUE_DE[0], TRUE_DE[1]],
              "closing": "Mit freundlichen Grüßen\nAlex Example"}
    result, _ = write_cover_letter(LEAD, "Wir suchen.", profile, "", "de", FakeProvider({"cover_letter": answer}), today=TODAY)
    assert result.findings == [] and TRUE_DE[0] in result.text and TRUE_DE[1] in result.text
    answers, _ = write_form_answers(LEAD, None, profile, [], "", "en",
                                    FakeProvider({"form_answers": {"language": "en", "answers": [TRUE_EN[0], TRUE_EN[3], AGENTS]}}),
                                    today=TODAY)
    assert answers.findings == [] and answers.answers[0].answer == TRUE_EN[0]


def test_a_follow_up_keeps_its_true_sentence(profile):
    mail = {"language": "en", "subject": "My application", "greeting": "Dear Hiring Team,",
            "paragraphs": ["I applied on 21 November 2026 and wanted to ask whether there is any news.", TRUE_EN[3]],
            "closing": "Kind regards,\nAlex Example"}
    result, _ = write_follow_up(LEAD, date(2026, 11, 21), profile, "en", FakeProvider({"follow_up": mail}), today=TODAY)
    assert TRUE_EN[3] in result.text and result.findings == []


def test_an_edited_letter_is_checked_with_the_apps_day(client):
    lead_id = lead_of(client, "Northwind AG")["id"]            # the test clock: 28 November 2026
    doc = client.put(f"/api/leads/{lead_id}/cover-letter", json={"text": f"{TRUE_EN[0]}\n\nI have 12 years of experience."}).json()
    assert sorted((f["rule"], f["excerpt"]) for f in doc["cover_letter"]["findings"]) == [("number", "12"), ("seniority", "12 years")]


def test_the_cv_guard_does_not_use_derived_facts():
    """A CV bullet keeps the meaning of its source bullet: `guard.check` takes no day and never asks `derived`."""
    import inspect

    from jobhunt.cv import guard
    assert "today" not in inspect.signature(guard.check).parameters
    assert "derive" not in inspect.getsource(guard.check)

"""Independent review 3 — claims a letter, an answer or a follow-up could carry past `guard.check_text`:
a span of time or a share written without a number word of the list ("over a decade", "several years",
"mehrjährige Berufserfahrung", "by a third"), an honour, and a language nobody listed."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_cover_letter
from jobhunt.pack import write_form_answers
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student Data Engineering", label="Data", location="Berlin")
TODAY = date(2026, 11, 29)


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def errors(profile, text, language="en"):
    return [(f.rule, f.excerpt.casefold()) for f in check_text(text, profile, "letter", language=language, today=TODAY)
            if f.severity == "error"]


@pytest.mark.parametrize("language,claim", [
    ("en", "I have over a decade of experience in software."),
    ("en", "I have several years of experience with Python."),
    ("en", "I have many years of professional experience in backend development."),
    ("en", "I bring long-standing industry experience."),
    ("en", "I worked there for a year and a half."),
    ("en", "I have a couple of years of experience."),
    ("de", "Ich habe mehrjährige Berufserfahrung in der Softwareentwicklung."),
    ("de", "Ich verfüge über langjährige Erfahrung mit Python."),
    ("de", "Ich habe über ein Jahrzehnt Erfahrung."),
    ("de", "Ich habe anderthalb Jahre Erfahrung in der Beratung."),
    ("de", "Ich arbeite seit vielen Jahren mit Python."),
])
def test_a_span_of_time_without_a_digit_is_a_claim(profile, language, claim):
    assert errors(profile, claim, language), claim


@pytest.mark.parametrize("language,claim", [
    ("en", "My work increased revenue by a third."),
    ("en", "I cut costs by a quarter."),
    ("en", "Two thirds of all tickets are now closed by my agent."),
    ("de", "Ich habe die Kosten um ein Drittel gesenkt."),
    ("de", "Ich habe den Aufwand um ein Viertel reduziert."),
])
def test_a_share_written_as_a_word_is_a_number(profile, language, claim):
    assert "number" in [rule for rule, _ in errors(profile, claim, language)], claim


@pytest.mark.parametrize("language,claim", [
    ("en", "I graduated with distinction."),
    ("en", "I graduated top of my class at Example University."),
    ("en", "I won the first prize at the national hackathon."),
    ("en", "I received a scholarship for my studies."),
    ("en", "I graduated summa cum laude."),
    ("de", "Ich habe mein Studium mit Auszeichnung abgeschlossen."),
    ("de", "Ich war Stipendiat der Studienstiftung."),
    ("de", "Ich habe den ersten Preis beim Hackathon gewonnen."),
    ("de", "Ich war Jahrgangsbester."),
])
def test_an_honour_the_bank_does_not_state(profile, language, claim):
    assert errors(profile, claim, language), claim


@pytest.mark.parametrize("language,claim,word", [
    ("en", "I am fluent in French and Mandarin.", "french"),
    ("en", "I speak Japanese at a native level.", "japanese"),
    ("de", "Ich spreche fließend Französisch.", "französisch"),
    ("de", "Ich habe sehr gute Italienischkenntnisse und spreche Italienisch.", "italienisch"),
])
def test_a_language_the_bank_does_not_list(profile, language, claim, word):
    assert ("term", word) in errors(profile, claim, language), claim


@pytest.mark.parametrize("language,text", [
    ("en", "I speak German and English at C1 level and Spanish is my native language."),
    ("de", "Ich spreche Deutsch und Englisch fließend, Spanisch ist meine Muttersprache."),
    ("en", "Your French customers are served from Berlin."),                     # no claim of a skill
    ("en", "In the last two years I have worked as a working student."),          # a span the Bank's dates give (T64)
    ("en", "A third project was a habit-learning assistant plugin."),             # an ordinal
    ("en", "I led a multidisciplinary student team for several months."),
    ("de", "Im dritten Quartal möchte ich anfangen."),
    ("en", "I built AI agents with Claude Code and cut manual effort by 50%, in half."),
])
def test_what_is_true_or_no_claim_stays(profile, language, text):
    assert errors(profile, text, language) == [], text


def test_the_sentence_leaves_a_letter_and_an_answer(profile):
    answer = {"language": "en", "greeting": "Dear Globex team,", "closing": "Kind regards,\nAlex Example",
              "paragraphs": ["I am applying for the position. I have over a decade of experience and speak fluent French."]}
    letter, _ = write_cover_letter(LEAD, "We hire.", profile, "", "en", FakeProvider({"cover_letter": answer}), today=TODAY)
    assert "decade" not in letter.text and "I am applying for the position." in letter.text
    answers, _ = write_form_answers(LEAD, None, profile, [], "", "de", FakeProvider({"form_answers": {
        "language": "de", "answers": ["Ich bringe langjährige Erfahrung mit.", "", ""]}}), today=TODAY)
    assert answers.answers[0].answer == ""


def test_the_users_comment_may_state_it(profile):
    answer = {"language": "en", "greeting": "Dear Globex team,", "closing": "Kind regards,\nAlex Example",
              "paragraphs": ["I received a scholarship and speak fluent French."]}
    letter, _ = write_cover_letter(LEAD, "We hire.", profile, "mention my scholarship and that I speak French", "en",
                                   FakeProvider({"cover_letter": answer}), today=TODAY, stated=["my scholarship and that I speak French"])
    assert "scholarship" in letter.text

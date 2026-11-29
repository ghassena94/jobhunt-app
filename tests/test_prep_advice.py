"""T71 — prep advice is not a claim (IDEAS #80): "answer in three sentences", "name two examples" say how
to answer, not what the candidate did. Pure at `guard.check_text(advice=True)`, S1 at `interview_prep`."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_cover_letter
from jobhunt.prep import interview_prep
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student Support Automation", label="Automation")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def flagged(profile, text, language="en", **kw):
    return [f.excerpt for f in check_text(text, profile, "talking points", language=language, **kw) if f.severity == "error"]


ADVICE = ["Answer in three sentences.", "Situation, what you did yourself, the result — in 3 sentences.",
          "Name two examples from your work.", "Have 2 or 3 examples ready.", "Keep it to two to three sentences.",
          "Prepare four questions for the interviewer.", "Tell it in 60 words at most.", "Bring two short stories.",
          "Make three key points and stop.", "Give 2-3 bullet points."]
ADVICE_DE = ["Antworten Sie in drei Sätzen.", "Nennen Sie zwei Beispiele aus Ihrer Arbeit.", "Bereiten Sie vier Fragen vor.",
             "Fassen Sie es in 3 Stichpunkten zusammen.", "Zwei bis drei Sätze genügen."]


@pytest.mark.parametrize("text", ADVICE)
def test_advice_about_the_answer_is_no_finding_in_a_prep_sheet(profile, text):
    assert flagged(profile, text, advice=True) == []


@pytest.mark.parametrize("text", ADVICE_DE)
def test_german_advice_is_no_finding_either(profile, text):
    assert flagged(profile, text, "de", advice=True) == []


def test_without_the_flag_the_same_numbers_are_still_checked(profile):
    assert flagged(profile, "Answer in three sentences.") == ["three"]
    assert flagged(profile, "Have 4 examples ready.") == ["4"]


def test_a_claim_stays_a_claim_beside_advice(profile):
    assert flagged(profile, "Say in three sentences that you cut handling time by 73% across 4000 tickets.", advice=True) == ["73%", "4000"]
    assert flagged(profile, "Name two examples of the 12 teams you led.", advice=True) == ["12"]
    assert flagged(profile, "In two sentences: you saved 30 minutes per ticket.", advice=True) == ["30"]   # minutes are no part of an answer
    assert flagged(profile, "You improved the score by 5 points.", advice=True) == ["5"]
    assert flagged(profile, "Mention that you labelled 900 sentences by hand.", advice=True) == ["900"]   # no answer has 900


def test_the_prep_sheet_lists_claims_but_not_advice(profile):
    answer = {"questions": [
        {"question": "Tell us about automation.", "why": "", "bullet_ids": [],
         "talking_points": "Situation, what you did yourself, the result — in three sentences. Name two examples."},
        {"question": "And the results?", "why": "", "bullet_ids": [],
         "talking_points": "Answer in two sentences and say that you cut handling time by 73%."}],
        "questions_to_ask": [], "gaps": []}
    sheet, _ = interview_prep(LEAD, "We automate support.", profile, FakeProvider({"interview_prep": answer}))
    assert sheet.questions[0].unverified == []
    assert sheet.questions[1].unverified == ["73%"]


def test_the_fake_providers_own_talking_points_have_nothing_to_flag(profile):
    sheet, _ = interview_prep(LEAD, "We automate support.", profile, FakeProvider())
    assert sheet.questions and all(q.unverified == [] for q in sheet.questions)


def test_in_a_letter_three_examples_is_still_a_claim(profile):
    answer = {"language": "en", "greeting": "Dear Hiring Team,",
              "paragraphs": ["I am applying for the position.", "I can show you three examples of agents I built."],
              "closing": "Kind regards,\nAlex Example"}
    letter, _ = write_cover_letter(LEAD, "We automate support.", profile, "", "en", FakeProvider({"cover_letter": answer}))
    assert "three examples" not in letter.text and [f.excerpt for f in letter.findings] == ["three"]

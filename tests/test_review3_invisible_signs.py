"""Independent review 3 — a sign nobody sees must not hide a word from the fact check. A soft hyphen or a
zero-width space inside "Kubernetes" made two harmless words for the guard; the PDF (`tex_escape` drops
those signs) and every screen showed "Kubernetes"."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_cover_letter
from jobhunt.prep import interview_prep
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student Data Engineering", label="Data", location="Berlin")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


@pytest.mark.parametrize("text,rule,excerpt", [
    ("I have used Kuber­netes daily.", "term", "Kubernetes"),
    ("I have used Kuber​netes daily.", "term", "Kubernetes"),
    ("I have used Terra⁠form and Ku﻿bernetes.", "term", "Terraform"),
    ("I improved throughput by 7​5%.", "number", "75%"),
    ("I am a se­nior engineer.", "seniority", "senior"),
])
def test_an_invisible_sign_hides_nothing(profile, text, rule, excerpt):
    assert (rule, excerpt) in [(f.rule, f.excerpt) for f in check_text(text, profile, "letter")]


def test_the_letter_and_the_prep_sheet_carry_no_invisible_signs(profile):
    answer = {"language": "en", "greeting": "Dear Globex team,", "closing": "Kind regards,\nAlex Example",
              "paragraphs": ["I am applying for the position.", "I have used Kuber­netes daily.",
                             "I built AI agents with Claude​ Code."]}
    letter, _ = write_cover_letter(LEAD, "We hire.", profile, "", "en", FakeProvider({"cover_letter": answer}))
    assert "netes" not in letter.text and "Claude Code" in letter.text
    assert not any(ch in letter.text for ch in "­​⁠﻿")
    sheet, _ = interview_prep(LEAD, None, profile, FakeProvider({"interview_prep": {"questions": [
        {"question": "Why?", "why": "x", "bullet_ids": [], "talking_points": "Say you ran Kuber­netes in production."}],
        "questions_to_ask": [], "gaps": []}}))
    assert sheet.questions[0].unverified == ["Kubernetes"] and "­" not in sheet.questions[0].talking_points

"""Review 3 (T57) — can an invented fact reach a cover letter, a form answer or a follow-up e-mail?

`guard.check_text` had the `number` rule for digits and the `term` rule; the CV's rules for numbers
written as words and for titles of rank (review 2) were never applied to free text, and every word of
the job title was allowed anywhere — also in "I have used Kubernetes in production"."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import check_letter, write_cover_letter, write_follow_up
from jobhunt.pack import write_form_answers
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Globex GmbH", title="Working Student DevOps (Kubernetes, Terraform)", label="DevOps",
                location="Berlin")
OPENING = "I am applying for the Working Student DevOps (Kubernetes, Terraform) position at Globex GmbH."
AGENTS = ("At Acme Motors I built AI agents with Claude Code that automate repetitive support workflows and "
          "reduced manual effort by 50%.")
MOTIVE = "I would like to bring this experience to your team."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def letter(profile, *paragraphs, greeting="Dear Globex team,", comment="", posting="We are hiring a working student.",
           lead=LEAD, language="en"):
    answer = {"language": language, "greeting": greeting, "paragraphs": list(paragraphs), "closing": "Kind regards,\nAlex Example"}
    result, _ = write_cover_letter(lead, posting, profile, comment, language, FakeProvider({"cover_letter": answer}), stated=[comment] if comment else ())
    return result


def rules(result):
    return [(f.rule, f.severity, f.excerpt, f.action) for f in result.findings]


# ---- R3-4: what the comment states may be said (the prompt says so; pack.py already allowed it) ------

def test_a_start_date_and_hours_from_the_comment_stay_in_the_letter(profile):
    start = "I can start on 15 January 2027 and work 18 hours per week."
    result = letter(profile, OPENING, AGENTS, start, comment="start 15 January 2027, 18 hours per week")
    assert start in result.text and result.findings == []
    without = letter(profile, OPENING, AGENTS, start)
    assert start not in without.text and without.findings

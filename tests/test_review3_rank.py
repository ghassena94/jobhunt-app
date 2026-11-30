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


# ---- R3-2: rank, credentials, degrees ---------------------------------------------------------------

@pytest.mark.parametrize("claim,excerpt", [
    ("As a senior engineer I know how production systems fail.", "senior"),
    ("I am a certified solutions engineer.", "certified"),
    ("As head of engineering support I ran the on-call rota.", "head of"),
    ("Ich war Teamleiter im Support.", "Teamleiter"),
    ("I hold a doctorate in computer science.", "doctorate"),
])
def test_a_rank_or_credential_the_bank_does_not_state_costs_the_sentence(profile, claim, excerpt):
    result = letter(profile, OPENING, f"{AGENTS} {claim}", MOTIVE)
    assert claim not in result.text and AGENTS in result.text
    assert ("seniority", "error", excerpt, "removed") in rules(result)


def test_what_the_bank_or_the_job_states_is_no_claim(profile):
    lead = LeadInfo(company="Globex GmbH", title="Working Student Senior Leadership Office", label="", location="Berlin")
    result = letter(profile, "I am applying for the Working Student Senior Leadership Office position at Globex GmbH.",
                    "I am a Computer Science Master student with a B.Sc. in Computer Science.",
                    "At Initech GmbH I worked as Technical Project Manager.", lead=lead, greeting="Dear Hiring Manager,")
    assert result.findings == [] and result.text.startswith("Dear Hiring Manager,")


def test_words_that_are_often_not_about_the_candidate_only_warn(profile):
    result = letter(profile, OPENING, "Your expertise in logistics is the reason I am writing.",
                    "These projects lead to fewer manual steps.")
    assert "Your expertise in logistics" in result.text and "lead to fewer" in result.text
    assert sorted(rules(result)) == [("seniority", "warning", "expertise", "flagged"), ("seniority", "warning", "lead", "flagged")]

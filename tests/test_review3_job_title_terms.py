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


# ---- R3-3: a technology of the job title is a name, not experience ----------------------------------

def test_naming_the_job_is_allowed(profile):
    result = letter(profile, OPENING, AGENTS, "Kubernetes and Terraform are new to me and I look forward to learning them.")
    assert result.findings == [] and OPENING in result.text


@pytest.mark.parametrize("claim", [
    "I have used Kubernetes and Terraform in production.",
    "My hands-on Terraform work covers three cloud accounts." .replace("three ", ""),
    "Ich habe Kubernetes beruflich eingesetzt.",
])
def test_claiming_a_technology_only_the_job_title_has_costs_the_sentence(profile, claim):
    result = letter(profile, OPENING, f"{AGENTS} {claim}", MOTIVE)
    assert claim not in result.text and AGENTS in result.text
    assert all(f.rule == "term" and f.severity == "error" and f.action == "removed" for f in result.findings)
    assert {f.excerpt for f in result.findings} <= {"Kubernetes", "Terraform"} and result.findings


def test_a_sentence_about_the_position_that_also_says_built_is_kept_and_flagged(profile):
    sentence = ("I am applying for the Working Student DevOps (Kubernetes, Terraform) position because I have built "
                "AI agents with Claude Code.")
    result = letter(profile, sentence, AGENTS)
    assert sentence in result.text
    assert {(f.rule, f.severity, f.action) for f in result.findings} == {("term", "warning", "flagged")}


def test_saying_you_have_not_used_it_is_no_claim(profile):
    result = letter(profile, OPENING, "I have not used Kubernetes yet.", MOTIVE)
    assert result.findings == []


def test_a_technology_the_bank_has_too_is_still_fine_in_a_claim(profile):
    lead = LeadInfo(company="Globex GmbH", title="Working Student Python / Docker", label="", location="Berlin")
    result = letter(profile, "At Initech GmbH I automated workflows with Docker.", lead=lead)
    assert result.findings == []

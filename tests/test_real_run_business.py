"""T80 — what the real run for a business / consulting job found (VERIFICATION §12), on the copy of the real bank.

1. The AI chose, of two Bank wordings of the same point, the one that fits a consulting job ("Managed a
   multidisciplinary student team across planning, system design, implementation, and milestone tracking") — and
   `normalise` put the other one back as "more informative" because it names React, Node.js and PostgreSQL, which
   the posting does not ask for.
2. The letter lost a sentence about the *company*, taken from the posting: "Brightline Advisory … introduces the
   systems behind them: ERP, CRM and AI assistants …" — CRM is not in the Bank, and nobody said it was."""
from datetime import date
from pathlib import Path

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.draft import BulletDraft, normalise
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import allowed_names, job_words, write_cover_letter
from jobhunt.profile import load_profile

FIXTURES = Path(__file__).parent / "fixtures"
POSTING = (FIXTURES / "postings" / "business_consulting_en.txt").read_text(encoding="utf-8")
LEAD = LeadInfo(company="Brightline Advisory GmbH", label="Consulting", location="Berlin",
                title="Working Student Business Consulting – Process & Digital Transformation (m/f/d)")
TODAY = date(2026, 11, 29)
MANAGED = "Managed a multidisciplinary student team across planning, system design, implementation, and milestone tracking."
ABOUT_THEM = ("Brightline Advisory redesigns core processes for mid-sized companies and introduces the systems behind "
              "them: ERP, CRM and AI assistants in operations and customer service.")


@pytest.fixture(scope="module")
def profile():
    return load_profile(FIXTURES / "real_bank", "business")


def with_managed(profile):
    """The business Base CV with the TU Berlin project told by the Bank's planning-and-milestones wording."""
    managed = next(b for b in profile.bullets.values() if b.text.replace("**", "") == MANAGED)
    draft = profile.base_draft.model_copy(deep=True)
    entry = next(e for e in draft.entries if e.entry_id == managed.entry_id)
    entry.bullets = [BulletDraft(source_id=managed.id, text=managed.text, priority=2)]
    return draft, managed


# ---- 1. which of two Bank wordings ------------------------------------------------------------------

def test_a_bank_wording_the_ai_chose_is_not_swapped_for_tools_the_posting_does_not_ask_for(profile):
    draft, managed = with_managed(profile)
    fixed, findings = normalise(draft, profile, POSTING + " " + LEAD.title)
    entry = next(e for e in fixed.entries if e.entry_id == managed.entry_id)
    assert [b.source_id for b in entry.bullets] == [managed.id]
    assert not [f for f in findings if f.where == managed.id]


def test_the_wording_with_the_tools_still_wins_where_the_posting_asks_for_them(profile):
    draft, managed = with_managed(profile)
    posting = "Working student for our web team: React, Node.js and PostgreSQL; you build a project management web app."
    fixed, findings = normalise(draft, profile, posting)
    entry = next(e for e in fixed.entries if e.entry_id == managed.entry_id)
    assert "React" in entry.bullets[0].text and [f.action for f in findings if f.where == managed.id] == ["repaired"]


def test_in_a_technical_cv_the_wording_with_the_tools_wins_as_before():
    """T28's real run was the same pair for an AI job: there the tools are the point."""
    profile = load_profile(FIXTURES / "real_bank", "hybrid")
    draft, managed = with_managed(profile)
    fixed, findings = normalise(draft, profile, "Working student for our AI team. You automate support workflows with agents.")
    entry = next(e for e in fixed.entries if e.entry_id == managed.entry_id)
    assert "React" in entry.bullets[0].text


def test_a_result_in_numbers_is_informative_for_every_posting():
    from jobhunt.words import content_words, informativeness
    posting = set(content_words(POSTING))
    with_number = informativeness("Improved framework stability by 60%.", posting, any_name=False)
    assert with_number > informativeness("Improved framework stability.", posting, any_name=False)
    assert informativeness("Built a web app (React, Node.js, PostgreSQL).", posting, any_name=False) < 3
    assert informativeness("Built a web app (React, Node.js, PostgreSQL).", posting) >= 3


# ---- 2. a sentence about the company ---------------------------------------------------------------------

def check(profile, sentence, language="en", posting=POSTING):
    found = check_text(sentence, profile, "paragraph 1", language=language, allowed=allowed_names(profile, LEAD),
                       mention_only=job_words(LEAD), known=(LEAD.company, LEAD.title, posting, ""), today=TODAY, employer=LEAD.company)
    return [(f.rule, f.excerpt) for f in found if f.severity == "error"]


@pytest.mark.parametrize("language,sentence", [
    ("en", ABOUT_THEM),
    ("en", "You help mid-sized companies introduce ERP and CRM systems, which is the work I want to learn."),
    ("en", "Your projects with SAP S/4HANA and Microsoft Dynamics are where I would like to contribute."),
    ("de", "Brightline Advisory führt bei mittelständischen Unternehmen ERP- und CRM-Systeme ein."),
    ("de", "Sie begleiten die Einführung von SAP S/4HANA und Microsoft Dynamics bei Ihren Kunden."),
])
def test_what_the_posting_says_about_the_company_is_no_claim_of_the_candidate(profile, language, sentence):
    assert check(profile, sentence, language) == []


@pytest.mark.parametrize("language,sentence", [
    ("en", "I have introduced CRM systems for clients."),                       # the candidate's own claim
    ("en", "At Flavora I worked with SAP S/4HANA."),
    ("en", "Hands-on CRM experience is what I would bring to your team."),      # no "I", still the candidate's
    ("en", "Your consultants and I share a background in CRM and BPMN."),
    ("en", "Brightline Advisory introduces Salesforce and Kubernetes."),        # not in the posting
    ("de", "Ich habe CRM-Systeme bei Kunden eingeführt."),
    ("de", "Fundierte Kenntnisse in SAP S/4HANA bringe ich für Ihr Team mit."),
    ("de", "Mit CRM-Systemen habe ich bei Flavora gearbeitet."),
])
def test_a_tool_of_the_posting_is_still_no_experience_of_the_candidate(profile, language, sentence):
    assert any(rule == "term" for rule, _ in check(profile, sentence, language))


def test_without_the_posting_the_sentence_is_checked_as_before(profile):
    assert ("term", "CRM") in check(profile, ABOUT_THEM, posting="")


def test_the_real_letter_keeps_its_sentence_about_the_company(profile):
    provider = FakeProvider({"cover_letter": {
        "language": "en", "greeting": "Dear Ms. Brandt,",
        "paragraphs": ["I am applying for the working student position in Business Consulting. " + ABOUT_THEM,
                       "At Flavora GmbH I built a custom Odoo module from concept to deployment, which reduced manual data entry by 90%."],
        "closing": "Kind regards,\nAlex Example"}})
    letter, _ = write_cover_letter(LEAD, POSTING, profile, "", "en", provider, today=TODAY)
    assert ABOUT_THEM in letter.text and "Dear Ms. Brandt," in letter.text
    assert [f for f in letter.findings if f.action == "removed"] == []

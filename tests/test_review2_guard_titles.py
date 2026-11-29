"""Independent review 2 — titles of rank and credentials the Bank does not state passed the
fact-guard. S6 (`guard.check`) and S1 (`generate_cv`): none of the review's fabrications is in the finished CV."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.compile import FakeCompiler
from jobhunt.cv.guard import check
from jobhunt.cv.pipeline import CvRequest, LeadInfo, generate_cv
from jobhunt.profile import load_profile
from tests.test_guard_normalise import AGENTS, entry_of, reword
from tests.test_profile import ACME, INITECH

LEAD = LeadInfo(company="Northwind AG", title="AI Platform Working Student", label="MLOps", location="Berlin")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def draft(profile):
    return profile.base_draft.model_copy(deep=True)


def errors(report, where) -> list[tuple[str, str]]:
    return sorted((f.rule, f.excerpt.casefold()) for f in report.findings if f.where == where and f.severity == "error")


# ---- titles of rank, credentials -------------------------------------------------------------------

@pytest.mark.parametrize("text, excerpt", [
    ("As head of engineering, built AI agents with **Claude Code**, reducing manual effort by **50%**.", "head of"),
    ("As engineering manager, built AI agents with **Claude Code**, reducing manual effort by **50%**.", "manager"),
    ("As director of support, built AI agents with **Claude Code**, reducing manual effort by **50%**.", "director"),
    ("As a certified solutions architect, built AI agents with **Claude Code**, reducing manual effort by **50%**.", None),
    ("As co-founder, built AI agents with **Claude Code**, reducing manual effort by **50%**.", "founder"),
])
def test_a_title_of_rank_the_bank_does_not_state_is_a_seniority_error(profile, draft, text, excerpt):
    where = reword(draft, ACME, 0, text)
    found = errors(check(draft, profile), where)
    assert found and {rule for rule, _ in found} == {"seniority"}
    assert excerpt is None or ("seniority", excerpt) in found


@pytest.mark.parametrize("text", [
    "Als Teamleiter KI-Agenten mit **Claude Code** entwickelt, Aufwand um **50%** reduziert.",
    "KI-Agenten mit **Claude Code** entwickelt und die Leitung des Supports übernommen, Aufwand um **50%** reduziert.",
    "Als zertifizierter Entwickler KI-Agenten mit **Claude Code** entwickelt, Aufwand um **50%** reduziert.",
])
def test_german_titles_of_rank_are_seniority_errors(profile, draft, text):
    draft.language = "de"
    where = reword(draft, ACME, 0, text)
    assert {rule for rule, _ in errors(check(draft, profile), where)} == {"seniority"}


def test_a_title_the_entry_header_states_is_fine(profile, draft):
    # the entry is "Working Student: Technical Project Manager" at Initech
    where = reword(draft, INITECH, 3, "As technical project manager, gathered requirements from sales, HR and finance "
                                      "and turned them into a prioritized backlog.")
    assert errors(check(draft, profile), where) == []


# ---- the whole promise: none of it is in the CV that is stored ------------------------------------

def test_no_fabrication_of_these_kinds_reaches_the_finished_cv(profile):
    fabricated = ("As head of platform, built AI agents with **Claude Code** on kubernetes for a dozen teams over five "
                  "years, reducing manual effort by ninety percent.")

    def invent(req):
        if req.task != "cv_draft":
            return None
        draft = profile.base_draft.model_copy(deep=True)
        entry_of(draft, ACME).bullets[0].text = fabricated
        draft.summary = "Team manager with ten years of experience in terraform."
        return draft.model_dump()

    result = generate_cv(CvRequest(lead=LEAD), profile=profile, provider=FakeProvider(invent), compiler=FakeCompiler())
    assert result.guard.ok and result.pages == 1
    for word in ("head of", "kubernetes", "dozen", "five years", "ninety", "ten years", "terraform", "manager with"):
        assert word not in result.tex
    assert entry_of(result.draft, ACME).bullets[0].text == AGENTS
    assert result.draft.summary == profile.base_summary


# ---- a new proper noun: the owner's switch (review 2 R2-5, T60) --------------------------------------
# Review 2 left this open as a strict xfail: whether a company name the Bank does not have is an error is the
# owner's decision. It is now a setting (`strict_names`, default off) — the tests are in test_strict_names.py;
# this one keeps the review's own sentence.

GLOBEX = "Built AI agents with **Claude Code** for Globex and Siemens, reducing manual effort by **50%**."


def test_an_employer_the_bank_does_not_name_is_a_warning_by_default(profile, draft):
    where = reword(draft, ACME, 0, GLOBEX)
    report = check(draft, profile)
    assert errors(report, where) == [] and report.ok
    assert sorted(f.excerpt for f in report.findings if f.rule == "new-capitalised") == ["Globex", "Siemens"]


def test_an_employer_the_bank_does_not_name_does_not_stay_in_the_cv_when_strict(profile, draft):
    where = reword(draft, ACME, 0, GLOBEX)
    assert errors(check(draft, profile, strict_names=True), where) == [("new-capitalised", "globex"), ("new-capitalised", "siemens")]

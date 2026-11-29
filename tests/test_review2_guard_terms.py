"""Independent review 2 — a technology the Bank does not have passed the fact-guard when it was
written in lower case. S6 (`guard.check`)."""
import pytest

from jobhunt.cv.guard import check
from jobhunt.profile import load_profile
from tests.test_guard_normalise import reword
from tests.test_profile import ACME



@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def draft(profile):
    return profile.base_draft.model_copy(deep=True)


def errors(report, where) -> list[tuple[str, str]]:
    return sorted((f.rule, f.excerpt.casefold()) for f in report.findings if f.where == where and f.severity == "error")


# ---- technology names in lower case ---------------------------------------------------------------

def test_a_well_known_technology_in_lower_case_is_a_term_error(profile, draft):
    where = reword(draft, ACME, 0, "Built AI agents with **Claude Code** on kubernetes and terraform, reducing manual effort by **50%**.")
    assert errors(check(draft, profile), where) == [("term", "kubernetes"), ("term", "terraform")]


def test_a_technology_name_that_is_also_an_ordinary_word_needs_its_capital(profile, draft):
    where = reword(draft, ACME, 0, "Built AI agents with **Claude Code** that react to tickets in the spring release, "
                                   "reducing manual effort by **50%**.")
    assert errors(check(draft, profile), where) == []

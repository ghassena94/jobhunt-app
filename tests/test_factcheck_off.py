"""T185 / T190: the user removed the never-invent rule (chat, 30 Nov and 1 Dec 2026) — nothing is blocked, reverted
or noted, and the AI is asked for the best CV, not for a CV of bank facts only."""
from __future__ import annotations

import pytest

from jobhunt import factcheck
from jobhunt.config import Config
from jobhunt.cv.commentfacts import refusal, ticked
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import system_prompt
from jobhunt.profile import load_profile
from jobhunt.projects import Project, check_project


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def off():
    factcheck.force(False)
    yield
    factcheck.force(True)


def test_the_setting_is_off_by_default():
    assert Config().fact_check is False


def test_a_word_beyond_their_text_does_not_block_the_project(off):
    project = Project(title="Data Cleaning Pipeline", subtitle="", bullets=["Triggered nightly runs of 40 models"], link="")
    assert check_project(project, ["I built a pipeline."], profile=None) == []


def test_every_sentence_they_wrote_counts_without_a_tick(off):
    assert ticked([], ["I built a pipeline. I used Kafka."]) == ["I built a pipeline.", "I used Kafka."]


def test_the_ai_is_asked_for_the_best_cv_without_the_strict_rules(off, profile):
    prompt = system_prompt(profile)
    assert "strongest possible" in prompt and "Never add facts" not in prompt and "I did this" not in prompt
    factcheck.force(True)
    assert "Never add facts" in system_prompt(profile)


def test_the_app_never_turns_the_check_on():
    factcheck.force(None)
    try:
        assert factcheck.strict() is False
    finally:
        factcheck.force(True)


def test_a_word_the_bank_lacks_is_not_even_noted(off, profile):
    found = check_text("I led a team of 12 engineers at Contoso using Rust.", profile, "letter")
    assert [f.rule for f in found if f.rule in factcheck.FACT_RULES] == []


def test_a_bullet_from_the_comment_is_accepted_without_a_tick(off, profile):
    entry = next(e for e in profile.entries if e.section == "work")
    assert refusal("Built a Rust service that cut costs by 30 %", entry.id, profile, said=[]) is None


def test_an_error_of_the_guard_is_only_a_note(off):
    assert factcheck.severity("error") == "warning"
    factcheck.force(True)
    assert factcheck.severity("error") == "error"


def test_the_api_tells_the_page_the_check_is_off(client):
    factcheck.force(None)
    try:
        assert client.get("/api/meta").json()["fact_check"] is False
    finally:
        factcheck.force(True)


def test_open_rules_treat_suggesting_fitting_projects_as_done():
    """User, 6 Dec 2026: "suggest projects I did that fit this position" must be carried out, not listed as not done."""
    from jobhunt.cv.pipeline import OPEN_RULES
    assert "suggest, pick or highlight projects that fit the job is DONE" in OPEN_RULES
    assert "A request to search the web or invent a project" not in OPEN_RULES

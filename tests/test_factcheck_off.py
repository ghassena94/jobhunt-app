"""T185: the user switched the never-invent rule off (chat, 30 Nov 2026) — nothing is blocked or reverted."""
from __future__ import annotations

import pytest

from jobhunt import factcheck
from jobhunt.config import Config
from jobhunt.cv.commentfacts import ticked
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


def test_the_ai_is_told_the_check_is_off(off, profile):
    assert "Fact check: OFF" in system_prompt(profile)
    factcheck.force(True)
    assert "Fact check: OFF" not in system_prompt(profile)


def test_an_error_of_the_guard_is_only_a_note(off):
    assert factcheck.severity("error") == "warning"
    factcheck.force(True)
    assert factcheck.severity("error") == "error"


def test_the_switch_is_saved_and_read(client, deps):
    response = client.put("/api/settings", json={"fact_check": True}, headers={"x-jobhunt": "1", "origin": "http://127.0.0.1:%d" % deps.paths.port})
    assert response.status_code == 200, response.text
    assert deps.config.load().fact_check is True

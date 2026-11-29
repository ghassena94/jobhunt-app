"""Found in the real German run of iteration 8 (VERIFICATION §11): the Bank says "Initiated and led a
multidisciplinary student team …"; the German CV said "Initiierung und Leitung eines … Teams" — the guard
called "Leitung" a rank the Bank does not state and put the English bullet back into the German CV.
"Leitung" of something is what "led" says; "Leitung" without a "led" in the source stays a claim."""
import pytest

from jobhunt.cv.guard import check, check_text
from jobhunt.profile import load_profile

LED = "Initiated and led a multidisciplinary student team"
GERMAN = ("Initiierung und Leitung eines multidisziplinären studentischen Teams beim Aufbau einer **project management web app** "
          "(React, Node.js, PostgreSQL).")


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def led_bullet(profile, draft):
    source = next(b for e in profile.entries for b in e.bullets if b.text.startswith(LED))
    entry = next(e for e in draft.entries if e.entry_id == source.entry_id)
    bullet = next((b for b in entry.bullets if b.source_id == source.id), None)
    if bullet is None:
        bullet = entry.bullets[0]
        bullet.source_id = source.id
    return bullet


def seniority(report, where):
    return [f.excerpt for f in report.findings if f.where == where and f.rule == "seniority"]


def test_leitung_translates_led(profile):
    draft = profile.base_draft.model_copy(deep=True)
    draft.language = "de"
    bullet = led_bullet(profile, draft)
    bullet.text = GERMAN
    assert seniority(check(draft, profile), bullet.source_id) == []


def test_leitung_where_the_source_led_nothing_is_still_a_claim(profile):
    draft = profile.base_draft.model_copy(deep=True)
    draft.language = "de"
    other = next(b for e in draft.entries for b in e.bullets
                 if not any(w in profile.bullets[b.source_id].text.casefold() for w in ("led", "lead")))
    other.text = "Leitung des Teams und " + other.text
    assert seniority(check(draft, profile), other.source_id) == ["Leitung"]


def test_a_title_made_of_leitung_is_still_a_rank(profile):
    draft = profile.base_draft.model_copy(deep=True)
    draft.language = "de"
    bullet = led_bullet(profile, draft)
    bullet.text = "Als Teamleiter ein multidisziplinäres studentisches Team geführt (React, Node.js, PostgreSQL)."
    assert seniority(check(draft, profile), bullet.source_id) == ["Teamleiter"]


def test_in_a_letter_leitung_is_fine_when_the_bank_says_led(profile):
    found = check_text("Im Studium habe ich die Leitung eines studentischen Teams übernommen.", profile, "paragraph 2", language="de")
    assert [f.excerpt for f in found if f.rule == "seniority"] == []

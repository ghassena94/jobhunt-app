"""T70 — a letter follows its CV (IDEAS #77): when the job already has a CV, "Auto" for the letter, the
answers, the prep sheet and the follow-up is the CV's language. Pure for `resolve`, S2 for the routes."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.language import describe, resolve
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_language import ENGLISH, GERMAN, asked_languages, paste


# ---- resolve --------------------------------------------------------------------------------------

def test_the_cv_of_the_job_decides_before_settings_and_posting():
    r = resolve("auto", cv_language="de", default="en", posting_language="en", has_posting=True)
    assert (r.language, r.reason) == ("de", "cv")
    assert describe(r) == "German — like your CV for this job"
    assert resolve("auto", cv_language="en", posting_language="de").language == "en"


def test_the_button_and_a_comment_still_win_over_the_cv():
    assert resolve("en", cv_language="de").reason == "chosen"
    r = resolve("auto", comment="please write it in English", cv_language="de")
    assert (r.language, r.reason) == ("en", "comment")


def test_a_regenerate_keeps_its_own_version_and_without_a_cv_nothing_changes():
    assert resolve("auto", previous="en", cv_language="de").reason == "previous"
    assert resolve("auto", cv_language=None, posting_language="de").reason == "posting"
    assert resolve("auto", cv_language="fr", posting_language="de").reason == "posting"      # not a language of the app


# ---- the routes -----------------------------------------------------------------------------------

@pytest.fixture
def wired(paths, clock):
    deps = make_deps(paths, clock)
    provider = FakeProvider()
    deps.provider_factory = lambda: provider
    return make_client(deps), deps, provider


def documents(client, lead_id, version, **body) -> dict:
    letter = client.post(f"/api/leads/{lead_id}/cover-letter", json=body).json()["cover_letter"]
    answers = client.post(f"/api/leads/{lead_id}/form-answers", json=body).json()["form_answers"]
    client.post(f"/api/cv-versions/{version['id']}/save", json={})
    assert client.put(f"/api/leads/{lead_id}/application", json={"status": "applied"}).status_code == 200
    mail = client.post(f"/api/leads/{lead_id}/follow-up", json={k: v for k, v in body.items() if k == "language"}).json()["follow_up"]
    prep = client.post(f"/api/leads/{lead_id}/interview-prep", json={k: v for k, v in body.items() if k == "language"}).json()["interview_prep"]
    return {"letter": letter["language"], "answers": answers["language"], "follow_up": mail["language"], "prep": prep["language"]}


def test_a_german_cv_for_an_english_posting_gets_german_documents_on_auto(wired):
    client, _, provider = wired
    lead = lead_of(client, "Northwind AG")
    paste(client, lead["id"], ENGLISH)
    version = make_cv(client, lead["id"], language="de")                      # the DE button, against the posting
    assert version["language"] == "de"
    provider.requests.clear()
    assert documents(client, lead["id"], version) == {"letter": "de", "answers": "de", "follow_up": "de", "prep": "de"}
    asked = asked_languages(provider)
    assert {task: asked[task] for task in ("cover_letter", "form_answers", "follow_up", "interview_prep")} == \
        {"cover_letter": {"de"}, "form_answers": {"de"}, "follow_up": {"de"}, "interview_prep": {"de"}}


def test_the_button_and_a_comment_overrule_the_cv(wired):
    client, _, _ = wired
    lead = lead_of(client, "Northwind AG")
    paste(client, lead["id"], ENGLISH)
    version = make_cv(client, lead["id"], language="de")
    assert documents(client, lead["id"], version, language="en") == {"letter": "en", "answers": "en", "follow_up": "en", "prep": "en"}
    letter = client.post(f"/api/leads/{lead['id']}/cover-letter", json={"comment": "write the letter in English"}).json()["cover_letter"]
    assert letter["language"] == "en"


def test_the_newest_cv_decides_and_without_a_cv_the_posting_does(wired):
    client, _, _ = wired
    lead = lead_of(client, "Northwind AG")
    paste(client, lead["id"], GERMAN)
    assert client.post(f"/api/leads/{lead['id']}/cover-letter", json={}).json()["cover_letter"]["language"] == "de"     # no CV yet
    make_cv(client, lead["id"], language="de")
    make_cv(client, lead["id"], language="en")                                # v2, the one that will be sent
    assert client.post(f"/api/leads/{lead['id']}/cover-letter", json={}).json()["cover_letter"]["language"] == "en"


def test_the_cv_run_itself_does_not_follow_an_older_cv(wired):
    client, _, _ = wired
    lead = lead_of(client, "Northwind AG")
    paste(client, lead["id"], ENGLISH)
    make_cv(client, lead["id"], language="de")
    assert make_cv(client, lead["id"])["language"] == "en"                    # a new CV on Auto: the posting, as before (T63)


def test_a_pack_that_keeps_the_cv_writes_its_documents_in_the_cvs_language(wired):
    client, _, provider = wired
    lead = lead_of(client, "Northwind AG")
    paste(client, lead["id"], ENGLISH)
    make_cv(client, lead["id"], language="de")
    provider.requests.clear()
    run_id = client.post(f"/api/leads/{lead['id']}/apply-pack", json={}).json()["run_id"]
    assert client.get(f"/api/cv-runs/{run_id}").json()["status"] == "done"
    docs = client.get(f"/api/leads/{lead['id']}").json()["docs"]
    assert docs["cover_letter"]["language"] == "de" and docs["form_answers"]["language"] == "de"
    assert all(langs == {"de"} for langs in asked_languages(provider).values())


def test_the_lead_says_what_auto_means_for_the_documents_before_a_request_is_spent(wired):
    client, _, provider = wired
    lead = lead_of(client, "Northwind AG")
    paste(client, lead["id"], ENGLISH)
    shown = client.get(f"/api/leads/{lead['id']}").json()["language"]
    assert shown["documents"] == shown["choices"] and shown["cv"] is None     # no CV: one answer for everything
    make_cv(client, lead["id"], language="de")
    provider.requests.clear()
    shown = client.get(f"/api/leads/{lead['id']}").json()["language"]
    assert shown["cv"] == "de"
    assert shown["choices"]["auto"]["reason"] == "posting" and shown["choices"]["auto"]["language"] == "en"      # the next CV
    assert shown["documents"]["auto"] == {"language": "de", "reason": "cv", "text": "German — like your CV for this job"}
    assert shown["documents"]["en"]["reason"] == "chosen"
    r = client.get(f"/api/leads/{lead['id']}/language", params={"asked": "auto", "comment": "", "document": "true"})
    assert r.json()["reason"] == "cv"
    r = client.get(f"/api/leads/{lead['id']}/language", params={"asked": "auto", "comment": "auf Englisch bitte", "document": "true"})
    assert r.json() == {"language": "en", "reason": "comment", "text": "English — your comment asks for it"}
    assert client.get(f"/api/leads/{lead['id']}/language", params={"asked": "auto"}).json()["reason"] == "posting"
    assert provider.requests == []

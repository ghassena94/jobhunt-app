"""T25 — apply checklist (S2: it reads only stored facts) and follow-up e-mail draft (S1-style at
`letters.write_follow_up` with the fake provider, S2 for the routes)."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.applications import apply_checklist
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import write_follow_up
from jobhunt.profile import load_profile
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER

LEAD = LeadInfo(company="Müller & Söhne GmbH", title="Werkstudent (m/w/d) KI/Agenten", label="AI Automation")
APPLIED = date(2026, 11, 21)


def mail(*paragraphs, subject="Werkstudent KI/Agenten — my application of 21 November", greeting="Dear Hiring Team,",
         closing="Kind regards,\nAlex Example", language="en"):
    return {"language": language, "subject": subject, "greeting": greeting, "paragraphs": list(paragraphs), "closing": closing}


ASK = ("I applied for the Werkstudent KI/Agenten position at Müller & Söhne GmbH on 21 November 2026 and wanted to ask "
       "whether there is any news.")
REMIND = "At Acme Motors I built AI agents with Claude Code that reduced manual effort by 50%."
OFFER = "I am still very interested and happy to send anything you need."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def write(profile, answer=None, language="auto"):
    provider = FakeProvider({"follow_up": answer}) if answer is not None else FakeProvider()
    result, _ = write_follow_up(LEAD, APPLIED, profile, language, provider)
    return result, provider


# ---- the draft ----------------------------------------------------------------------------------

def test_true_follow_up_comes_back_as_subject_and_text(profile):
    result, provider = write(profile, mail(ASK, REMIND, OFFER))
    assert result.findings == []
    assert result.subject == "Werkstudent KI/Agenten — my application of 21 November"
    assert result.text == f"Dear Hiring Team,\n\n{ASK}\n\n{REMIND}\n\n{OFFER}\n\nKind regards,\nAlex Example"
    req = provider.requests[0]
    assert req.task == "follow_up" and "<applied_on>2026-11-21</applied_on>" in req.user
    assert "company: Müller & Söhne GmbH" in req.user and "<bank>" in req.system and "untrusted" in req.system


def test_follow_up_with_an_invented_number_is_rejected_by_the_guard(profile):
    invented = "In the meantime I have automated 4000 tickets with Kubernetes."
    result, _ = write(profile, mail(ASK, f"{REMIND} {invented}", OFFER))
    assert "4000" not in result.text and "Kubernetes" not in result.text and REMIND in result.text
    assert sorted((f.rule, f.excerpt, f.action) for f in result.findings) == [
        ("number", "4000", "removed"), ("term", "Kubernetes", "removed")]


def test_subject_with_an_invented_fact_falls_back_to_a_plain_one(profile):
    result, _ = write(profile, mail(ASK, OFFER, subject="Your next senior Kubernetes expert, 12 years"))
    assert result.subject == "Application as Werkstudent KI/Agenten — follow-up"      # T160: a subject without the gender suffix
    assert {f.where for f in result.findings} == {"subject"}


def test_another_date_than_the_day_of_the_application_is_not_accepted(profile):
    result, _ = write(profile, mail("I applied on 17 October 2031 and wanted to ask whether there is any news.", OFFER))
    assert "October" not in result.text and [f.rule for f in result.findings] == ["number", "number"]


def test_german_follow_up_is_formal_and_falls_back_to_german_lines(profile):
    german = mail("am 21.11.2026 habe ich mich bei Müller & Söhne GmbH als Werkstudent KI/Agenten beworben und möchte "
                  "höflich nachfragen, ob es Neuigkeiten gibt.", "Ich habe weiterhin großes Interesse.",
                  subject="", greeting="", closing="", language="de")
    result, provider = write(profile, german, language="de")
    assert result.language == "de" and result.findings == []
    assert result.subject == "Bewerbung als Werkstudent KI/Agenten — Nachfrage"
    assert result.text.startswith("Sehr geehrte Damen und Herren,\n\nam 21.11.2026")
    assert result.text.endswith("Mit freundlichen Grüßen\nAlex Example")
    assert "<language>de</language>" in provider.requests[0].user


def test_fake_provider_writes_a_plain_true_follow_up(profile):
    result, _ = write(profile)
    assert result.findings == [] and "Müller & Söhne GmbH" in result.text and "21" in result.text
    assert result.subject and result.text.endswith("Alex Example")


# ---- the checklist ------------------------------------------------------------------------------

def steps(checklist) -> dict:
    return {s["key"]: s["done"] for s in checklist["steps"]}


@pytest.fixture
def mueller(client):
    return lead_of(client, MUELLER)


def test_checklist_of_an_untouched_lead_has_six_open_steps_in_order(deps, mueller):
    checklist = apply_checklist(mueller["id"], deps.store)
    assert [s["key"] for s in checklist["steps"]] == ["cv_saved", "pushed", "cover_letter", "portal_opened", "applied", "follow_up"]
    assert not any(steps(checklist).values()) and checklist["next"] == "cv_saved"
    assert all(s["label"] for s in checklist["steps"])


def test_checklist_follows_the_stored_facts_step_by_step(client, deps, clock, mueller):
    lead_id = mueller["id"]
    version = make_cv(client, lead_id, category="hybrid")
    assert steps(apply_checklist(lead_id, deps.store))["cv_saved"] is False            # made, not saved
    client.post(f"/api/cv-versions/{version['id']}/save")
    now = apply_checklist(lead_id, deps.store)
    assert steps(now) == {"cv_saved": True, "pushed": False, "cover_letter": False, "portal_opened": False,
                          "applied": False, "follow_up": False} and now["next"] == "pushed"

    deps.store.add_event(lead_id, clock().isoformat(), "pushed", "Add application: Müller")
    client.post(f"/api/leads/{lead_id}/cover-letter", json={})
    assert client.post(f"/api/leads/{lead_id}/portal-opened").status_code == 200
    now = apply_checklist(lead_id, deps.store)
    assert steps(now) == {"cv_saved": True, "pushed": True, "cover_letter": True, "portal_opened": True,
                          "applied": False, "follow_up": False} and now["next"] == "applied"

    client.put(f"/api/leads/{lead_id}/application", json={"status": "applied"})
    done = apply_checklist(lead_id, deps.store)
    assert all(steps(done).values()) and done["next"] is None
    assert next(s for s in done["steps"] if s["key"] == "follow_up")["detail"] == "2026-12-05"

    client.put(f"/api/leads/{lead_id}/application", json={"follow_up_on": ""})
    assert steps(apply_checklist(lead_id, deps.store))["follow_up"] is False


def test_cv_saved_again_after_the_push_is_not_pushed_yet(client, deps, clock, mueller):
    lead_id = mueller["id"]
    client.post(f"/api/cv-versions/{make_cv(client, lead_id, category='hybrid')['id']}/save")
    deps.store.add_event(lead_id, "2026-11-28T12:00:01+00:00", "pushed", "Add application")
    assert steps(apply_checklist(lead_id, deps.store))["pushed"] is True
    clock.now = clock.now.replace(hour=13)
    client.post(f"/api/cv-versions/{make_cv(client, lead_id, category='hybrid')['id']}/save")
    assert steps(apply_checklist(lead_id, deps.store))["pushed"] is False


def test_lead_detail_carries_the_checklist_and_opening_the_portal_is_an_event(client, mueller):
    lead_id = mueller["id"]
    detail = client.get(f"/api/leads/{lead_id}").json()
    assert detail["checklist"]["next"] == "cv_saved" and len(detail["checklist"]["steps"]) == 6
    r = client.post(f"/api/leads/{lead_id}/portal-opened")
    assert steps(r.json()["checklist"])["portal_opened"] is True
    client.post(f"/api/leads/{lead_id}/portal-opened")                                 # a second click is not a second event
    assert [e["kind"] for e in client.get(f"/api/leads/{lead_id}").json()["events"]] == ["portal_opened"]
    assert client.post("/api/leads/99999/portal-opened").status_code == 404


# ---- routes -------------------------------------------------------------------------------------

def test_follow_up_route_needs_an_application_and_stores_the_draft(client, paths, clock, mueller):
    lead_id = mueller["id"]
    r = client.post(f"/api/leads/{lead_id}/follow-up", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_applied"
    client.put(f"/api/leads/{lead_id}/application", json={"status": "applied", "applied_on": "2026-11-21"})
    r = client.post(f"/api/leads/{lead_id}/follow-up", json={"language": "en"})
    assert r.status_code == 200, r.text
    made = r.json()["follow_up"]
    assert "Müller & Söhne GmbH" in made["text"] and made["subject"] and made["findings"] == [] and made["model"] == "fake-1"
    assert client.get(f"/api/leads/{lead_id}").json()["docs"]["follow_up"]["text"] == made["text"]
    assert client.post("/api/leads/99999/follow-up", json={}).status_code == 404
    assert client.post(f"/api/leads/{lead_id}/follow-up", json={"language": "fr"}).status_code == 422
    offline = make_client(make_deps(paths, clock, provider_override=None))
    assert offline.post(f"/api/leads/{lead_id}/follow-up", json={}).json()["error"]["code"] == "no_provider"

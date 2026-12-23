"""Over HTTP: the Profile in Settings — places (cities, and remote in one country), the most hours per week, the
languages — for working-student jobs only. The AI prompts, the alert filter and Today read it; the defaults are the
owner's values, so nothing changes for them."""
import pytest

from jobhunt.ai.fake import FakeProvider
from tests.helpers import LINKEDIN_TEXT, FakeImap, _raw, add_job, fresh, lead_of, section, with_provider

MUNICH = {"alert_places": ["Munich", "München"], "alert_remote": True, "remote_country": "Germany", "max_hours": 16,
          "languages": ["German", "English"]}
POSTING = ("Werkstudent Data Engineering (m/w/d), 12–16 Stunden pro Woche. Du arbeitest mit Python und SQL. "
           "Wir suchen eingeschriebene Studierende. Standort: München oder remote.")


def system_of(provider: FakeProvider, task: str) -> str:
    return next(r.system for r in provider.requests if r.task == task)


def test_the_profile_defaults_are_the_owners_values(client):
    profile = client.get("/api/settings").json()["profile"]
    assert profile == {"places": ["Berlin", "Potsdam", "Teltow"], "remote": True, "remote_country": "Germany", "max_hours": 20,
                       "languages": ["German", "English"], "where": "in Berlin, Potsdam or Teltow, or remote in Germany",
                       "student_level": "Master"}


def test_a_profile_is_saved_and_checked(client):
    saved = client.put("/api/settings", json=MUNICH)
    assert saved.status_code == 200, saved.text
    assert saved.json()["profile"]["where"] == "in Munich or München, or remote in Germany"
    assert saved.json()["profile"]["max_hours"] == 16
    for bad in ({"max_hours": 30}, {"max_hours": 0}, {"max_hours": "16"}, {"languages": "German"}, {"remote_country": ""}):
        r = client.put("/api/settings", json=bad)
        assert r.status_code == 422, bad
    assert client.get("/api/settings").json()["profile"]["max_hours"] == 16


def test_the_analysis_and_the_letter_prompts_name_the_profile(client, deps):
    provider = with_provider(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    assert client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING}).status_code == 200
    client.put("/api/settings", json={**MUNICH, "alert_places": ["Munich"]})
    assert client.post(f"/api/leads/{lead_id}/analysis").status_code == 200
    assert client.post(f"/api/leads/{lead_id}/cover-letter", json={}).status_code == 200
    analysis, letter = system_of(provider, "fit_analysis"), system_of(provider, "cover_letter")
    for prompt in (analysis, letter):
        assert "in Munich, or remote in Germany" in prompt and "at most 16 hours per week" in prompt
        assert "They work in German and English." in prompt
        assert "Berlin" not in prompt.split("<bank>")[0] and "20 hours" not in prompt
    assert "asks for more than 16 h/week" in analysis
    assert "A role that is not open to working students scores below 30." in analysis       # the cap stays


def test_with_the_defaults_the_prompts_say_what_they_said(client, deps):
    provider = with_provider(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    client.post(f"/api/leads/{lead_id}/analysis")
    analysis = system_of(provider, "fit_analysis")
    assert "(at most 20 hours per week during the semester) in Berlin, Potsdam or Teltow, or remote in Germany." in analysis
    assert "asks for more than 20 h/week" in analysis


def test_today_keeps_munich_jobs_and_drops_berlin_only_ones(client):
    client.put("/api/settings", json={**MUNICH, "alert_places": ["Munich"]})
    fresh(client)
    add_job(client, "Munich Ltd", location="München")
    add_job(client, "Berlin Ltd", location="Berlin")
    add_job(client, "Remote Ltd", location="Köln / Germany (Homeoffice)")
    add_job(client, "Hours Ltd", title="Werkstudent Data (18 h)", location="München")     # more than the Profile's 16 h
    assert sorted(i["company"] for i in section(client, "start")) == ["Munich Ltd", "Remote Ltd"]


def test_the_alert_filter_keeps_munich_jobs_and_drops_berlin_only_ones(deps, client):
    deps.mail_connect = FakeImap([_raw("LinkedIn <jobalerts-noreply@linkedin.com>", "Neue Jobs", "Thu, 03 Dec 2026 07:00:00 +0100",
                                       text=LINKEDIN_TEXT, ident="<li-1@linkedin.com>")])
    client.put("/api/settings", json={**MUNICH, "alert_places": ["Munich"], "alert_remote": False})     # the alert says "München"
    client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "abcd abcd abcd abcd"})
    done = client.post("/api/alerts/fetch").json()
    assert done["new"] == 1
    assert lead_of(client, "Woodgrove")["location"] == "München"
    titles = {l["title"] for l in client.get("/api/leads").json()["leads"]}
    assert "Werkstudent KI-Agenten (m/w/d)" not in titles                                         # Berlin only: dropped


@pytest.mark.parametrize("country, location, remote", [
    ("Germany", "Deutschland", True), ("Germany", "Remote", True), ("Austria", "Österreich", True),
    ("Austria", "Deutschland", False), ("Germany", "Berlin", False)])
def test_remote_means_remote_in_the_profiles_country(country, location, remote):
    from jobhunt.mailalerts.rules import is_remote
    assert is_remote(location, country) is remote


HOURS_POSTING = ("Werkstudent Data Engineering (m/w/d). Umfang: 18-20 Stunden pro Woche während des Semesters. "
                 "Du arbeitest mit Python und SQL und bist an einer Hochschule eingeschrieben.")


def test_the_posting_check_follows_the_profiles_max_hours(client):
    client.put("/api/settings", json={"alert_places": ["Munich"], "max_hours": 16})
    fresh(client)
    lead = add_job(client, "Hours GmbH", location="München")
    posting = client.put(f"/api/leads/{lead['id']}/posting", json={"text": HOURS_POSTING}).json()["posting"]
    assert posting["ws_check"]["ok"] is False and posting["ws_check"]["hours"] == "18–20 h/week"
    assert "at most 16 h/week" in posting["ws_check"]["reasons"][0]
    assert section(client, "start") == []
    client.put("/api/settings", json={"max_hours": 20})                   # a change of the Profile checks again
    check = client.get(f"/api/leads/{lead['id']}").json()["posting"]["ws_check"]
    assert check == {"ok": True, "reasons": [], "hours": "18–20 h/week"}
    assert [i["company"] for i in section(client, "start")] == ["Hours GmbH"]
    client.put("/api/settings", json={"max_hours": 12})
    assert client.get(f"/api/leads/{lead['id']}").json()["posting"]["ws_check"]["ok"] is False
    assert section(client, "start") == []


def test_a_title_with_more_hours_than_the_profile_is_no_working_student_job_for_today():
    from jobhunt.posting.check import working_student_check
    assert working_student_check("Werkstudent (18 h/Woche)").ok is True
    assert working_student_check("Werkstudent (18 h/Woche)", max_hours=16).ok is False


def test_the_prompts_say_bachelor_or_master_as_the_profile_does(client, deps):
    assert client.get("/api/settings").json()["profile"]["student_level"] == "Master"
    assert client.put("/api/settings", json={"student_level": "PhD"}).status_code == 422
    provider = with_provider(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    client.put(f"/api/leads/{lead_id}/posting", json={"text": POSTING})
    saved = client.put("/api/settings", json={"student_level": "Bachelor"})
    assert saved.status_code == 200 and saved.json()["profile"]["student_level"] == "Bachelor"
    client.post(f"/api/leads/{lead_id}/analysis")
    client.post(f"/api/leads/{lead_id}/cover-letter", json={})
    client.post(f"/api/leads/{lead_id}/interview-prep", json={})
    for task in ("fit_analysis", "cover_letter", "interview_prep"):
        prompt = system_of(provider, task).split("<bank>")[0]                  # the bank may say "Master" of itself
        assert "a Bachelor student" in prompt and "Master student" not in prompt, task

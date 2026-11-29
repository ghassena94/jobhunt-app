"""T43 — S2 / S9: a second application to one company needs a second, informed click."""
import pytest

from jobhunt.applications import AlreadyApplied, set_status
from tests.test_api_leads import lead_of
from tests.test_applications import tracker
from tests.test_pipeline_board import events, put
from tests.test_today import add_job

FIRST = {"title": "Working Student Solutions Engineering", "status": "applied", "applied_on": "2026-11-20"}


def apply(client, lead, **body):
    return client.put(f"/api/leads/{lead['id']}/application", json={"status": "applied", **body})


def test_marking_a_second_job_of_the_company_applied_asks_first_and_changes_nothing(client, cv_repo):
    wingtip = lead_of(client, "Wingtip Consulting")                       # the fixture tracker: applied on 2026-11-20
    other = add_job(client, "Wingtip Consulting GmbH")
    before = tracker(cv_repo)
    r = apply(client, other)
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_applied"
    assert r.json()["error"]["message"] == ("You already applied at Wingtip Consulting: Working Student Solutions Engineering "
                                            "(applied, 2026-11-20). Apply for this job as well?")
    assert r.json()["also_applied"] == {"lead_id": wingtip["id"], **FIRST}
    assert lead_of(client, "Wingtip Consulting GmbH")["application_status"] is None
    assert events(client, other) == [] and tracker(cv_repo) == before


def test_with_the_confirmation_the_second_application_is_recorded(client):
    other = add_job(client, "Wingtip Consulting GmbH")
    r = apply(client, other, confirm_duplicate=True)
    assert r.status_code == 200 and r.json()["application"]["status"] == "applied"
    assert events(client, other) == [("status", "applied")]
    assert put(client, other, status="interview")["application"]["status"] == "interview"      # later moves are never asked


def test_only_the_step_into_a_sent_application_asks(client):
    other = add_job(client, "Wingtip Consulting GmbH")
    assert put(client, other, status="to-apply")["application"]["status"] == "to-apply"      # planning is no application
    assert put(client, other, next_step="ask Sam")["application"]["next_step"] == "ask Sam"
    assert client.put(f"/api/leads/{other['id']}/application", json={"status": "interview"}).status_code == 409
    assert apply(client, other).status_code == 409


def test_the_first_application_and_other_companies_are_never_asked(client):
    wingtip = lead_of(client, "Wingtip Consulting")
    assert put(client, wingtip, status="interview")["application"]["status"] == "interview"   # the applied job itself
    assert apply(client, lead_of(client, "Northwind AG")).status_code == 200
    assert apply(client, lead_of(client, "Contoso Energy")).status_code == 200                # a second company: no question


def test_a_planned_application_elsewhere_at_the_company_is_no_reason_to_ask(client):
    first = add_job(client, "Globex Robotics GmbH", title="Working Student A")
    second = add_job(client, "Globex Robotics", title="Working Student B")
    put(client, first, status="to-apply")
    assert apply(client, second).status_code == 200
    assert apply(client, first).status_code == 409                       # now the other one is sent


def test_set_status_raises_with_the_other_application(deps, client):
    other = add_job(client, "Wingtip Consulting GmbH")
    with pytest.raises(AlreadyApplied) as caught:
        set_status(other["id"], "applied", store=deps.store, cv_repo=deps.cv_repo(), clock=deps.clock)
    assert caught.value.other["title"] == "Working Student Solutions Engineering"
    done = set_status(other["id"], "applied", confirm_duplicate=True, store=deps.store, cv_repo=deps.cv_repo(), clock=deps.clock)
    assert done["status"] == "applied"

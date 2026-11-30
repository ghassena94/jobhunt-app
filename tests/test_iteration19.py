"""Iteration 19 — the tester's findings on iteration 18 (T173–T181). Literal inputs; the fixture clock is Saturday
2026-11-28 12:00 UTC. Red before each fix."""
import pytest

from tests.test_best_five import best, clear, names
from tests.test_pipeline_board import at, put
from tests.test_today import add_job, section, today
from tests.test_weekly_pick import job, pack, posting


# ---- T173: preparing the week's five never changes the five ----------------------------------------------------

def two_of_one_company(client):
    """The five hold two jobs of one company (the second-posting rule, T154): [Twice A, Twice B, Company 0..2]."""
    clear(client)
    a = job(client, "Twice Energy GmbH", title="Werkstudent Data Engineering")
    b = job(client, "Twice Energy", title="Werkstudent BI")
    rest = [job(client, f"Company {n}", fit="med") for n in range(4)]
    client.post("/api/today/seen", json={})
    assert names(client) == ["Twice Energy GmbH", "Twice Energy", "Company 0", "Company 1", "Company 2"]
    return a, b, rest


def test_preparing_two_jobs_of_one_company_keeps_both_in_the_five(client):
    a, b, _ = two_of_one_company(client)
    pack(client, a)
    pack(client, b)
    assert [(i["company"], i["state"]) for i in best(client)] == [
        ("Twice Energy GmbH", "ready"), ("Twice Energy", "ready"), ("Company 0", "open"), ("Company 1", "open"), ("Company 2", "open")]
    put(client, a, status="applied")                                             # … and sending one does not throw the other out
    assert [(i["company"], i["state"]) for i in best(client)][:2] == [("Twice Energy GmbH", "sent"), ("Twice Energy", "ready")]


def test_a_job_outside_the_five_still_frees_the_place(client):
    a, b, _ = two_of_one_company(client)
    other = job(client, "Twice Energy AG", title="Werkstudent Controlling", fit="low")
    put(client, other, status="applied")                                         # the user is at the company with a third job
    assert "Twice Energy GmbH" not in names(client) and "Twice Energy" not in names(client)


def test_prepare_all_says_when_two_jobs_are_at_one_company(client):
    two_of_one_company(client)
    offer = next(s for s in today(client)["sections"] if s["key"] == "best5")["prepare"]
    assert offer["same_company"] == [{"company": "Twice Energy GmbH", "jobs": 2}]
    clear(client)
    for n in range(3):
        job(client, f"Single {n}")
    client.post("/api/today/seen", json={})
    assert next(s for s in today(client)["sections"] if s["key"] == "best5")["prepare"]["same_company"] == []

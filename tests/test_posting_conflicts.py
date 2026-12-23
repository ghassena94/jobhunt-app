"""Where the posting and your application facts disagree (`posting.conflicts.fact_conflicts`): a conflict is said
only where both can not be true, and it is a line in the Apply checklist."""
from datetime import date

import pytest

from jobhunt.posting.conflicts import fact_conflicts
from tests.helpers import add_job

# ---- where the posting and your facts disagree ---------------------------------------------------------------------

WS = "Werkstudent (m/w/d), 16–20 Stunden pro Woche, Berlin. Python, SQL und Datenanalyse. "


def job(client, company, **more):
    return add_job(client, company, **{"location": "Berlin", **more})


def posting(client, lead, text):
    r = client.put(f"/api/leads/{lead['id']}/posting", json={"text": WS + text})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("posting_text, facts, lines", [
    ("Start: 1. Januar 2027. 20 Stunden pro Woche.", {"earliest_start": "1 February 2027", "hours_per_week": "20"},
     ["The posting starts on 1 January 2027 — your facts say you can start “1 February 2027”."]),
    ("Start: 1. Januar 2027.", {"earliest_start": "01.12.2026"}, []),                       # you can start before: fine
    ("Start: 1. Januar 2027.", {"earliest_start": "ab sofort"}, []),
    ("Start: March 2027.", {"earliest_start": "15 March 2027"}, []),                         # the posting names a month: the same month fits
    ("Start: March 2027.", {"earliest_start": "April 2027"}, ["The posting starts in March 2027 — your facts say you can start “April 2027”."]),
    ("Start: ab sofort.", {"earliest_start": "2027-04-01"}, ["The posting wants a start right away — your facts say you can start “2027-04-01”."]),
    ("Start: ab sofort.", {"earliest_start": "2026-12-15"}, []),                              # within a month is "right away" enough
    ("Wir bieten 20 Stunden pro Woche.", {"hours_per_week": "10–12"}, ["The posting says 20 h a week — your facts say “10–12”."]),
    ("16–20 Stunden pro Woche.", {"hours_per_week": "20"}, []),
    ("16–20 Stunden pro Woche.", {"hours_per_week": "up to 18 h"}, []),
    ("Maximal 10 Stunden pro Woche.", {"hours_per_week": "16-20"}, ["The posting says 10 h a week — your facts say “16-20”."]),
    ("Start: 1. Januar 2027. 20 Stunden pro Woche.", {}, []),
    ("Wir bauen KI-Agenten.", {"earliest_start": "1 February 2027", "hours_per_week": "20"}, []),
    ("Start: 1. Januar 2027.", {"earliest_start": "nach Absprache"}, []),                    # no day in the fact: nothing to compare
])
def test_conflicts_between_the_posting_and_the_facts(posting_text, facts, lines):
    from datetime import date

    from jobhunt.posting.conflicts import fact_conflicts
    assert [c["text"] for c in fact_conflicts(posting_text, facts, date(2026, 11, 28))] == lines


@pytest.mark.parametrize("posting, facts", [
    ("10–15 Stunden pro Woche.", {"hours_per_week": "up to 20"}), ("10–15 Stunden pro Woche.", {"hours_per_week": "max. 20"}),
    ("10–15 Stunden pro Woche.", {"hours_per_week": "bis zu 20 Stunden"}), ("Mindestens 16 Stunden pro Woche.", {"hours_per_week": "20"}),
    ("At least 16 hours per week.", {"hours_per_week": "20"}),
    ("20 Stunden pro Woche.", {"hours_per_week": "2 days a week"}), ("20 Stunden pro Woche.", {"hours_per_week": "3 Tage"}),
    ("Bewirb dich ab sofort! Start: 1. April 2027.", {"earliest_start": "1 March 2027"}),
])
def test_no_conflict_where_both_can_be_true(posting, facts):
    assert fact_conflicts(posting, facts, date(2026, 11, 28)) == []


def test_a_conflict_that_is_one_is_still_said():
    assert [c["key"] for c in fact_conflicts("Mindestens 16 Stunden pro Woche.", {"hours_per_week": "up to 10"}, date(2026, 11, 28))] == ["hours"]
    assert [c["key"] for c in fact_conflicts("Bewirb dich ab sofort! Start: 1. April 2027.", {"earliest_start": "1 June 2027"}, date(2026, 11, 28))] == ["start"]


def test_the_apply_checklist_has_the_conflict_line(client, deps):
    lead = job(client, "Conflict Ltd")
    posting(client, lead, "Start: 1. Januar 2027.")
    checklist = lambda: client.get(f"/api/leads/{lead['id']}").json()["checklist"]
    assert checklist()["conflicts"] == []
    r = client.put("/api/settings", json={"application_facts": {"earliest_start": "1 February 2027", "hours_per_week": "10", "remote": "hybrid"}})
    assert r.status_code == 200, r.text
    assert checklist()["conflicts"] == [
        {"key": "start", "text": "The posting starts on 1 January 2027 — your facts say you can start “1 February 2027”."},
        {"key": "hours", "text": "The posting says 16–20 h a week — your facts say “10”."}]

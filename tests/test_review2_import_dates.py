"""Independent review 2 — one impossible date in a lead list (2026-02-30: a typo, or a slip of the
alerts routine) stopped the whole import at that row: every job after it and tracker.md were not
read. S3 and S2."""
from datetime import date

from jobhunt.leads.importer import import_all
from tests.legacy import import_every_list
from jobhunt.leads.markdown import parse_date
from jobhunt.store import Store

TODAY = date(2026, 11, 28)


def with_typo(cv_repo, day="2026-02-30") -> str:
    """Give the first row of the Berlin list a date that is no day of the calendar; returns its company."""
    path = cv_repo / "application_cvs" / "job_leads.md"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    at = next(i for i, line in enumerate(lines) if line.startswith("| 1 |"))
    cells = lines[at].split(" | ")
    cells[2] = day
    lines[at] = " | ".join(cells)
    path.write_text("".join(lines), encoding="utf-8")
    return cells[4]


def test_a_date_that_is_no_day_of_the_calendar_is_no_date():
    assert parse_date("2026-02-30") == (None, False)
    assert parse_date("≈2026-13-01") == (None, False)
    assert parse_date("≈2026-02-28") == ("2026-02-28", True)


def test_an_impossible_date_in_a_list_does_not_stop_the_import(cv_repo, tmp_path):
    clean, typo = Store(tmp_path / "clean.db"), Store(tmp_path / "typo.db")
    expected = import_every_list(cv_repo, clean, TODAY)
    company = with_typo(cv_repo)
    stats = import_every_list(cv_repo, typo, TODAY)
    assert stats.to_dict()["lists"] == expected.to_dict()["lists"]
    assert len(typo.list_leads()) == len(clean.list_leads()) > 5
    lead = next(l for l in typo.list_leads() if l["company"] == company)
    assert lead["posted_date"] is None


def test_the_app_still_lists_its_leads(client, cv_repo, deps):
    with_typo(cv_repo)
    assert client.post("/api/import", json={}).json()["error"] is None
    leads = client.get("/api/leads")
    assert leads.status_code == 200 and len(leads.json()["leads"]) > 5

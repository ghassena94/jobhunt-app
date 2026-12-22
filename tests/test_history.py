"""T39 — S3: the importer keeps what repost detection needs (a posting date that moved forward, a
job that left the lists and came back); S2: what the routes show from it, and "applied at this
company". Dates are literal."""
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from jobhunt.leads.importer import import_all
from tests.legacy import import_every_list
from jobhunt.store import Store
from tests.test_api_leads import lead_of
from tests.test_importer import by_company
from tests.test_today import add_job, section

LIST = "job_leads.md"
ROW = "| ≈2026-11-20 | med-high | Contoso Energy |"


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "data" / "jobhunt.db")


def redate(repo: Path, old: str, new: str) -> None:
    path = repo / "application_cvs" / LIST
    text = path.read_text(encoding="utf-8")
    assert text.count(ROW.replace("≈2026-11-20", old)) == 1
    path.write_text(text.replace(ROW.replace("≈2026-11-20", old), ROW.replace("≈2026-11-20", new)), encoding="utf-8")


def redate_alert(repo: Path, old: str, new: str, company: str = "Coho Winery") -> None:
    """The date of a job of the alerts list — the list the app still reads (T202)."""
    path = repo / "application_cvs" / "job_leads_alerts.md"
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    hit = [i for i, l in enumerate(lines) if f"| {company} |" in l and f"| {old} |" in l]
    assert len(hit) == 1
    lines[hit[0]] = lines[hit[0]].replace(f"| {old} |", f"| {new} |")
    path.write_text("".join(lines), encoding="utf-8")


def run(repo, store, day: int, month: int = 11) -> None:
    import_every_list(repo, store, date(2026, month, day), now=f"2026-{month:02d}-{day:02d}T08:00:00+00:00")


def history(store, company) -> list[tuple[str, str, str]]:
    return [(h["at"][:10], h["kind"], h["detail"]) for h in store.lead_history(by_company(store, company)["id"])]


def test_fresh_import_has_no_history_and_the_first_posting_date_is_the_date(cv_repo, store):
    run(cv_repo, store, 28)
    lead = by_company(store, "Contoso Energy")
    assert (lead["posted_date"], lead["first_posted"], lead["reposts"], lead["relisted"]) == ("2026-11-20", "2026-11-20", 0, False)
    assert history(store, "Contoso Energy") == []


def test_posting_date_that_moves_forward_by_a_week_is_a_repost_recorded_once(cv_repo, store):
    run(cv_repo, store, 28)
    redate(cv_repo, "≈2026-11-20", "≈2026-11-28")
    run(cv_repo, store, 29)
    run(cv_repo, store, 30)                                               # the same list again: nothing new
    lead = by_company(store, "Contoso Energy")
    assert (lead["posted_date"], lead["first_posted"], lead["reposts"]) == ("2026-11-28", "2026-11-20", 1)
    assert history(store, "Contoso Energy") == [("2026-11-29", "reposted", "2026-11-20 → 2026-11-28")]


def test_second_repost_counts_and_the_first_date_stays(cv_repo, store):
    run(cv_repo, store, 28)
    redate(cv_repo, "≈2026-11-20", "≈2026-11-28")
    run(cv_repo, store, 29)
    redate(cv_repo, "≈2026-11-28", "2026-12-10")
    run(cv_repo, store, 11, month=12)
    lead = by_company(store, "Contoso Energy")
    assert (lead["posted_date"], lead["first_posted"], lead["reposts"]) == ("2026-12-10", "2026-11-20", 2)


@pytest.mark.parametrize("new", ["≈2026-11-23", "≈2026-11-26", "≈2026-11-10", "—"])
def test_small_correction_an_earlier_date_or_a_lost_date_is_no_repost(cv_repo, store, new):
    run(cv_repo, store, 28)
    redate(cv_repo, "≈2026-11-20", new)
    run(cv_repo, store, 29)
    assert by_company(store, "Contoso Energy")["reposts"] == 0 and history(store, "Contoso Energy") == []


def test_job_that_leaves_the_lists_and_comes_back_is_relisted(cv_repo, store):       # Fabrikam is in one list only
    path = cv_repo / "application_cvs" / LIST
    original = path.read_text(encoding="utf-8")
    run(cv_repo, store, 28)
    path.write_text("".join(l for l in original.splitlines(keepends=True) if "Fabrikam" not in l), encoding="utf-8")
    run(cv_repo, store, 29)
    assert by_company(store, "Fabrikam")["gone"] is True and by_company(store, "Fabrikam")["relisted"] is False
    path.write_text(original, encoding="utf-8")
    run(cv_repo, store, 30)
    run(cv_repo, store, 30)
    lead = by_company(store, "Fabrikam")
    assert (lead["gone"], lead["relisted"], lead["reposts"]) == (False, True, 0)
    assert history(store, "Fabrikam") == [("2026-11-29", "gone", ""), ("2026-11-30", "relisted", "")]


# ---- S2 -------------------------------------------------------------------------------------------

def test_routes_show_the_repost_and_today_lists_it_as_news(client, clock, cv_repo):
    assert lead_of(client, "Coho Winery")["reposts"] == 0
    redate_alert(cv_repo, "2026-11-24", "2026-12-01")
    clock.now = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    assert client.post("/api/import", json={}).status_code == 200
    lead = lead_of(client, "Coho Winery")
    assert (lead["reposts"], lead["first_posted"], lead["relisted"]) == (1, "2026-11-24", False)
    detail = client.get(f"/api/leads/{lead['id']}").json()
    assert [(h["kind"], h["detail"]) for h in detail["history"]] == [("reposted", "2026-11-24 → 2026-12-01")]
    assert detail["lead"]["reposts"] == 1
    news = [i for i in section(client, "new") if i["company"] == "Coho Winery"]
    assert [i["detail"] for i in news] == ["fit: med · Berlin · from alert · posted 2026-12-01 · reposted ×1 (first posted 2026-11-24)"]
    client.post("/api/today/seen", json={})
    assert section(client, "new") == []


def test_second_job_at_a_company_the_user_applied_to_says_so(client):
    wingtip = lead_of(client, "Wingtip Consulting")                       # the fixture tracker: applied on 2026-11-20
    assert wingtip["also_applied"] is None
    other = add_job(client, "Wingtip Consulting GmbH")
    expected = {"lead_id": wingtip["id"], "title": "Working Student Solutions Engineering", "status": "applied",
                "applied_on": "2026-11-20"}
    assert other["also_applied"] == expected
    assert lead_of(client, "Wingtip Consulting GmbH")["also_applied"] == expected
    assert client.patch(f"/api/leads/{other['id']}", json={"saved": True}).json()["lead"]["also_applied"] == expected
    assert client.get(f"/api/leads/{other['id']}").json()["lead"]["also_applied"] == expected
    assert lead_of(client, "Northwind AG")["also_applied"] is None


def test_today_says_that_a_new_lead_is_at_a_company_already_applied_to(client, clock):
    clock.now = datetime(2026, 11, 29, 9, 0, tzinfo=timezone.utc)
    add_job(client, "Wingtip Consulting GmbH")
    assert [i["detail"] for i in section(client, "new")] == ["added by you · you applied at this company (applied)"]

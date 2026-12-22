"""Independent review 2 — two things at once on the same data. The start-up pull-then-import runs in
the background while the user presses Sync or adds a job: `Store.upsert_lead` looked a job up and
inserted it in two steps, so two imports could both find "not there" and both insert it; and two
changes of applications wrote tracker.md through the same temporary file. S3 / S9 with real threads."""
import threading
from datetime import date

from jobhunt.applications import set_status
from jobhunt.leads.importer import import_all
from tests.legacy import import_every_list
from jobhunt.leads.markdown import parse_tracker_line, split_tracker
from jobhunt.store import Store

TODAY = date(2026, 11, 28)
THREADS = 8


def together(work) -> list[BaseException]:
    """Run `work(i)` in THREADS threads that start at the same moment; returns what they raised."""
    barrier, raised = threading.Barrier(THREADS), []

    def run(i):
        try:
            barrier.wait(timeout=10)
            work(i)
        except BaseException as exc:            # noqa: BLE001 — the test reports it
            raised.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return raised


def lead(n: int) -> dict:
    return {"company": f"Company {n}", "title": "Working Student", "url": "", "category": "technical", "fit": "",
            "label": "", "location": "", "remote": "", "posted_date": None, "date_approx": False,
            "listing_status": "listed", "platforms": [], "origins": [{"list": "berlin", "num": n}]}


def test_the_same_job_upserted_from_several_threads_is_one_lead(tmp_path):
    store = Store(tmp_path / "jobhunt.db")
    for round_ in range(5):                       # five chances for the two steps to interleave
        raised = together(lambda i: [store.upsert_lead(lead(n), {f"ct:company{n}|workingstudent"}, "2026-11-28T12:00:00+00:00")
                                     for n in range(round_ * 20, round_ * 20 + 20)])
        assert raised == []
    assert len(store.list_leads(include_gone=True)) == 100


def test_imports_at_the_same_time_leave_every_job_once(cv_repo, tmp_path):
    alone, shared = Store(tmp_path / "alone.db"), Store(tmp_path / "shared.db")
    import_every_list(cv_repo, alone, TODAY)
    assert together(lambda i: import_every_list(cv_repo, shared, TODAY)) == []
    assert sorted((l["company"], l["title"]) for l in shared.list_leads(include_gone=True)) == \
        sorted((l["company"], l["title"]) for l in alone.list_leads(include_gone=True))


def test_status_changes_at_the_same_time_all_reach_tracker_md(cv_repo, tmp_path, clock):
    store = Store(tmp_path / "jobhunt.db")
    import_every_list(cv_repo, store, TODAY)
    leads = [l for l in store.list_leads() if l["application_status"] is None][:THREADS]
    assert len(leads) == THREADS
    raised = together(lambda i: set_status(leads[i]["id"], "applied", confirm_duplicate=True, store=store,
                                           cv_repo=cv_repo, clock=clock))
    assert raised == []
    _, lines, _ = split_tracker((cv_repo / "application_cvs" / "tracker.md").read_text(encoding="utf-8"))
    in_file = {(row["company"], row["status"]) for row in map(parse_tracker_line, lines) if row}
    assert {(l["company"], "applied") for l in leads} <= in_file
    assert not list((cv_repo / "application_cvs").glob("*.tmp"))

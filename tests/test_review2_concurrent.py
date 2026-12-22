"""Two things at once on the same data: two fetches or hand-adds of one job must make one lead (the look-up and the
insert are one step), and two changes of applications must not write tracker.md through the same temporary file.
Real threads."""
import threading
from datetime import date

from jobhunt.applications import set_status
from jobhunt.leads.trackermd import parse_tracker_line, split_tracker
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
            "label": "", "location": "", "remote": "", "posted_date": "2026-11-28", "date_approx": False,
            "platforms": [], "came_in": "alert"}


def test_the_same_job_from_several_threads_is_one_lead(tmp_path):
    store = Store(tmp_path / "jobhunt.db")
    for round_ in range(5):                       # five chances for the two steps to interleave
        add = store.record_alert if round_ % 2 else store.add_lead
        raised = together(lambda i: [add(lead(n), {f"ct:company{n}|workingstudent"}, "2026-11-28T12:00:00+00:00")
                                     for n in range(round_ * 20, round_ * 20 + 20)])
        assert raised == []
    assert len(store.list_leads()) == 100


def test_status_changes_at_the_same_time_all_reach_tracker_md(cv_repo, tmp_path, clock):
    store = Store(tmp_path / "jobhunt.db")
    from tests.seed import seed_leads
    seed_leads(store, "2026-11-28T12:00:00+00:00")
    leads = [l for l in store.list_leads() if l["application_status"] is None][:THREADS]
    assert len(leads) == THREADS
    raised = together(lambda i: set_status(leads[i]["id"], "applied", confirm_duplicate=True, store=store,
                                           cv_repo=cv_repo, clock=clock))
    assert raised == []
    _, lines, _ = split_tracker((cv_repo / "application_cvs" / "tracker.md").read_text(encoding="utf-8"))
    in_file = {(row["company"], row["status"]) for row in map(parse_tracker_line, lines) if row}
    assert {(l["company"], "applied") for l in leads} <= in_file
    assert not list((cv_repo / "application_cvs").glob("*.tmp"))

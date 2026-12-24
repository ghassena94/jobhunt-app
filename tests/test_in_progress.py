"""Over HTTP: the In progress list — Jobs with a CV version or a cover letter that are not applied to yet. The job
list item says what is done and what is next; the sidebar count comes from /api/meta. Dates are literal; the
injected clock is moved by hand (the fixture clock starts at 2026-11-28 12:00 UTC)."""
from tests.helpers import add_job, at, cv_and_letter, make_cv, put, section, today, write_letter


def leads(client) -> dict[int, dict]:
    return {l["id"]: l for l in client.get("/api/leads").json()["leads"]}


def in_progress(client) -> list[int]:
    """The ids of the Jobs in progress, newest work first — as the view lists them."""
    jobs = [l for l in leads(client).values() if l["in_progress"]]
    return [l["id"] for l in sorted(jobs, key=lambda l: l["last_work_at"], reverse=True)]


def test_a_job_with_no_documents_is_never_in_progress(client):
    job = add_job(client, "Lucerne Publishing")
    item = leads(client)[job["id"]]
    assert (item["in_progress"], item["has_letter"], item["cv_at"], item["last_work_at"], item["next_step"]) == \
        (False, False, None, None, None)
    client.patch(f"/api/leads/{job['id']}", json={"saved": True})
    assert leads(client)[job["id"]]["in_progress"] is False                  # saved is not work on it


def test_a_job_with_only_a_cv_is_in_progress_and_says_the_letter_is_next(client, clock):
    job = add_job(client, "Lucerne Publishing")
    at(clock, 2026, 12, 2)
    make_cv(client, job["id"])
    item = leads(client)[job["id"]]
    assert item["in_progress"] is True and item["has_cv"] is True and item["has_letter"] is False
    assert item["cv_at"] == item["last_work_at"] == "2026-12-02T12:00:00+00:00"
    assert item["next_step"] == "Write the cover letter"
    assert in_progress(client) == [job["id"]]


def test_with_a_cv_and_a_letter_the_next_step_is_to_send_and_the_letter_is_the_last_work(client, clock):
    job = add_job(client, "Lucerne Publishing")
    at(clock, 2026, 12, 2)
    make_cv(client, job["id"])
    at(clock, 2026, 12, 3)
    write_letter(client, job["id"])
    item = leads(client)[job["id"]]
    assert item["has_letter"] is True and item["cv_at"] == "2026-12-02T12:00:00+00:00"
    assert item["last_work_at"] == "2026-12-03T12:00:00+00:00"
    assert item["next_step"] == "Download and send, then Mark applied"


def test_marking_applied_or_archiving_takes_a_job_out_and_to_apply_keeps_it(client):
    applied, archived, waiting = (add_job(client, name) for name in ("Applied Ltd", "Archived Ltd", "Waiting Ltd"))
    for job in (applied, archived, waiting):
        make_cv(client, job["id"])
    assert set(in_progress(client)) == {applied["id"], archived["id"], waiting["id"]}
    put(client, applied, status="applied")
    put(client, waiting, status="to-apply")
    client.patch(f"/api/leads/{archived['id']}", json={"hidden": True, "archive_reason": "not_for_me"})
    assert in_progress(client) == [waiting["id"]]
    gone = client.get("/api/leads", params={"archived": "any"}).json()["leads"]
    assert next(l for l in gone if l["id"] == archived["id"])["in_progress"] is False


def test_newest_work_comes_first_and_the_sidebar_count_matches_the_list(client, clock):
    older, newer = add_job(client, "Older Ltd"), add_job(client, "Newer Ltd")
    at(clock, 2026, 12, 1)
    make_cv(client, older["id"])
    at(clock, 2026, 12, 2)
    make_cv(client, newer["id"])
    assert in_progress(client) == [newer["id"], older["id"]]
    at(clock, 2026, 12, 3)
    make_cv(client, older["id"])                                             # a new version is new work
    assert in_progress(client) == [older["id"], newer["id"]]
    assert leads(client)[older["id"]]["cv_versions"] == 2
    assert client.get("/api/meta").json()["counts"]["in_progress"] == len(in_progress(client))


def home_list(client) -> dict:
    """The In progress list Home shows under Today."""
    return today(client)["in_progress"]


def test_home_lists_the_five_newest_in_progress_and_counts_them_all(client, clock):
    jobs = []
    for n in range(6):
        at(clock, 2026, 12, 1 + n)
        jobs.append(add_job(client, f"Company {n}"))
        make_cv(client, jobs[-1]["id"])
    view = home_list(client)
    assert view["total"] == 6 == client.get("/api/meta").json()["counts"]["in_progress"]
    assert [i["lead_id"] for i in view["items"]] == [j["id"] for j in reversed(jobs)][:5]
    newest = jobs[-1]["id"]
    assert view["items"][0] == {
        "lead_id": newest, "company": "Company 5", "title": "Werkstudent Data", "category": "technical",
        "detail": "CV v1 · 2026-12-06 · no cover letter · no posting", "last_work_at": "2026-12-06T12:00:00+00:00",
        "action": {"label": "Write the cover letter", "href": f"#/lead/{newest}/letter"}}


def test_a_job_ready_to_send_shows_once_on_home_under_ready_to_send(client):
    sent, cv_only = add_job(client, "Ready Ltd"), add_job(client, "Cv Only Ltd")
    cv_and_letter(client, sent["id"])
    make_cv(client, cv_only["id"])
    assert [i["lead_id"] for i in section(client, "ready")] == [sent["id"]]          # Today's section as it was
    view = home_list(client)
    assert [i["lead_id"] for i in view["items"]] == [cv_only["id"]] and view["total"] == 2
    put(client, cv_only, status="applied")
    assert home_list(client) == {"items": [], "total": 1}

"""S3 — lead import, observed through Store methods. Expected values are hand-counted from the fixture."""
from datetime import date
from pathlib import Path

import pytest

from jobhunt.leads.importer import import_all
from tests.legacy import import_every_list
from jobhunt.store import Store

TODAY = date(2026, 11, 28)


@pytest.fixture
def store(tmp_path: Path) -> Store:
    return Store(tmp_path / "data" / "jobhunt.db")


def by_company(store: Store, company: str) -> dict:
    matches = [l for l in store.list_leads(include_gone=True) if l["company"] == company]
    assert len(matches) == 1, f"{company}: {len(matches)} leads"
    return matches[0]


def drop_row(repo: Path, list_file: str, needle: str) -> None:
    path = repo / "application_cvs" / list_file
    lines = path.read_text().splitlines(keepends=True)
    kept = [l for l in lines if needle not in l]
    assert len(kept) == len(lines) - 1
    path.write_text("".join(kept))


def test_fixture_lists_import_as_fifteen_unique_leads(cv_repo, store):
    stats = import_every_list(cv_repo, store, TODAY)
    assert len(store.list_leads()) == 16                      # 15 from the lists + 1 that is only in the tracker
    assert stats.lists["berlin"].rows == 7 and stats.lists["berlin"].new == 7 and stats.lists["berlin"].merged == 0
    assert stats.lists["remote"].rows == 6 and stats.lists["remote"].new == 4 and stats.lists["remote"].merged == 2
    assert stats.lists["alerts"].rows == 6 and stats.lists["alerts"].new == 4 and stats.lists["alerts"].merged == 2
    assert stats.new == 15
    assert stats.alerts_updated == "2026-11-28"


def test_job_in_three_lists_is_one_lead_with_three_origins_and_all_platform_links(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    lead = by_company(store, "Northwind AG")
    assert lead["origins"] == [{"list": "berlin", "num": 1}, {"list": "remote", "num": 1},
                               {"list": "alerts", "num": 3}]
    assert [p["name"] for p in lead["platforms"]] == ["LinkedIn", "JOIN", "Arbeitnow", "LinkedIn alert"]
    assert lead["title"] == "AI Platform Working Student (German speaking)"
    assert lead["category"] == "technical"
    assert lead["remote"] == "fully"
    # scalar fields follow the Berlin list (curated) over remote and alerts
    assert lead["label"] == "MLOps"
    assert lead["listing_status"] == "open"
    assert lead["location"] == "Berlin, hybrid; part-time"
    assert lead["fit"] == "high"


def test_same_company_and_title_merge_even_with_different_links_and_gender_suffix(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    lead = by_company(store, "Adatum SE")
    assert lead["origins"] == [{"list": "berlin", "num": 7}, {"list": "remote", "num": 6}]
    assert [p["name"] for p in lead["platforms"]] == ["StepStone", "Arbeitsagentur", "Company site"]
    assert lead["remote"] == "fully"
    assert lead["posted_date"] == "2026-11-05"


def test_alert_fit_never_overrides_a_curated_fit(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    lead = by_company(store, "Contoso Energy")
    assert lead["fit"] == "med-high"
    assert lead["origins"] == [{"list": "berlin", "num": 2}, {"list": "alerts", "num": 2}]


def test_approximate_and_missing_dates(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    contoso = by_company(store, "Contoso Energy")
    assert contoso["posted_date"] == "2026-11-20" and contoso["date_approx"] is True
    northwind = by_company(store, "Northwind AG")
    assert northwind["posted_date"] == "2026-11-27" and northwind["date_approx"] is False
    fabrikam = by_company(store, "Fabrikam")
    assert fabrikam["posted_date"] is None and fabrikam["date_approx"] is False


def test_bracket_heavy_title_and_link_are_parsed_whole(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    lead = by_company(store, "Fabrikam")
    assert lead["title"] == "Working Student [Backend] (Python/Go) [f/m/d]"
    assert lead["url"] == "https://fabrikam.example/careers/123"
    assert lead["platforms"] == [{"name": "Company site", "url": "https://fabrikam.example/careers/123"}]
    assert lead["listing_status"] == "unverified"


def test_remote_type_comes_from_the_remote_list_or_the_alert_marker(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    assert by_company(store, "Lakeshore Health")["remote"] == "remote-first"
    assert by_company(store, "Proseware")["remote"] == "fully"
    assert by_company(store, "Fourth Coffee")["remote"] == "remote-first"   # "🏠 remote" alert
    assert by_company(store, "Blue Yonder Labs")["remote"] == ""
    assert by_company(store, "Müller & Söhne GmbH")["remote"] == ""


def test_alert_only_lead_gets_the_alert_label_and_category_of_its_section(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    lead = by_company(store, "Coho Winery")
    assert lead["category"] == "hybrid"
    assert lead["label"] == "from alert"
    assert lead["origins"] == [{"list": "alerts", "num": 4}]


def test_importing_twice_changes_nothing(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    before = {l["id"]: (l["company"], l["title"], l["origins"], l["platforms"]) for l in store.list_leads()}
    stats = import_every_list(cv_repo, store, TODAY)
    after = {l["id"]: (l["company"], l["title"], l["origins"], l["platforms"]) for l in store.list_leads()}
    assert after == before
    assert stats.new == 0
    assert stats.lists["remote"].merged == 2 and stats.lists["alerts"].merged == 2
    assert sum(s.gone for s in stats.lists.values()) == 0


def test_user_state_survives_a_reimport(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    lead_id = by_company(store, "Fabrikam")["id"]
    store.set_lead_flags(lead_id, saved=True, hidden=True, notes="ask Sam", category="hybrid")
    import_every_list(cv_repo, store, TODAY)
    lead = store.get_lead(lead_id)
    assert (lead["saved"], lead["hidden"], lead["notes"], lead["category"]) == (True, True, "ask Sam", "hybrid")


def test_row_removed_from_its_list_marks_the_lead_gone(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    lead_id = by_company(store, "Tailspin Toys")["id"]
    drop_row(cv_repo, "job_leads.md", "Tailspin Toys")
    stats = import_every_list(cv_repo, store, TODAY)
    assert stats.lists["berlin"].gone == 1
    assert lead_id not in [l["id"] for l in store.list_leads()]
    assert len(store.list_leads()) == 15
    assert store.get_lead(lead_id)["gone"] is True        # nothing is deleted


def test_saved_lead_stays_listed_after_it_is_gone(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    lead_id = by_company(store, "Tailspin Toys")["id"]
    store.set_lead_flags(lead_id, saved=True)
    drop_row(cv_repo, "job_leads.md", "Tailspin Toys")
    import_every_list(cv_repo, store, TODAY)
    assert lead_id in [l["id"] for l in store.list_leads()]


def test_lead_still_in_another_list_is_not_gone_and_loses_only_that_origin(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    drop_row(cv_repo, "job_leads.md", "Northwind AG")
    import_every_list(cv_repo, store, TODAY)
    lead = by_company(store, "Northwind AG")
    assert lead["gone"] is False
    assert lead["origins"] == [{"list": "remote", "num": 1}, {"list": "alerts", "num": 3}]
    assert lead["label"] == "AI platform"      # the remote list is now the best source


def test_gone_lead_comes_back_with_the_same_id_when_the_row_returns(cv_repo, store):
    original = (cv_repo / "application_cvs" / "job_leads.md").read_text()
    import_every_list(cv_repo, store, TODAY)
    lead_id = by_company(store, "Tailspin Toys")["id"]
    drop_row(cv_repo, "job_leads.md", "Tailspin Toys")
    import_every_list(cv_repo, store, TODAY)
    (cv_repo / "application_cvs" / "job_leads.md").write_text(original)
    import_every_list(cv_repo, store, TODAY)
    assert by_company(store, "Tailspin Toys")["id"] == lead_id
    assert store.get_lead(lead_id)["gone"] is False


def test_missing_list_file_is_an_empty_list_not_an_error(cv_repo, store):
    (cv_repo / "application_cvs" / "job_leads_alerts.md").unlink()
    stats = import_every_list(cv_repo, store, TODAY)
    assert stats.lists["alerts"].rows == 0
    assert len(store.list_leads()) == 12


def test_last_import_is_recorded(cv_repo, store):
    assert store.last_import() is None
    import_every_list(cv_repo, store, TODAY)
    last = store.last_import()
    assert last["stats"]["lists"]["berlin"] == {"rows": 7, "new": 7, "merged": 0, "gone": 0}
    assert last["stats"]["new"] == 15


BERLIN_ROW = ("| {num} | 🟢 this week | 2026-11-27 | med | {company} | [{title}]({url}) | Data | Berlin | listed "
              "| [Indeed]({url}) |\n")


ALERT_ROW = ("| {num} | 🟢 this week | 2026-11-27 | med | 📍 Berlin | {company} | [{title}]({url}) | Berlin | listed "
             "| [LinkedIn alert]({url}) |\n")


def add_alert_rows(repo: Path, *rows: str) -> None:
    path = repo / "application_cvs" / "job_leads_alerts.md"
    text = path.read_text()
    marker = "\n## Hybrid"
    assert marker in text
    path.write_text(text.replace(marker, "".join(rows) + marker, 1))


def add_berlin_rows(repo: Path, *rows: str) -> None:
    path = repo / "application_cvs" / "job_leads.md"
    text = path.read_text()
    marker = "\n## Hybrid"
    assert marker in text
    path.write_text(text.replace(marker, "".join(rows) + marker, 1))


def test_link_shared_by_two_rows_of_one_list_does_not_merge_different_jobs(cv_repo, store):
    # a search-results page: same URL, two different jobs
    url = "https://jobs.example/q-werkstudent-ai-jobs.html"
    add_berlin_rows(cv_repo,
                    BERLIN_ROW.format(num=8, company="Alpine Ski House", title="Werkstudent Data", url=url),
                    BERLIN_ROW.format(num=9, company="Bellows College", title="Working Student BI", url=url))
    import_every_list(cv_repo, store, TODAY)
    assert len(store.list_leads()) == 18
    assert by_company(store, "Alpine Ski House")["id"] != by_company(store, "Bellows College")["id"]


def test_job_id_in_the_query_string_keeps_two_jobs_apart(cv_repo, store):
    add_berlin_rows(cv_repo, BERLIN_ROW.format(num=8, company="Alpine Ski House", title="Werkstudent Data",
                                               url="https://jobs.example/viewjob?jk=aaa111"))
    path = cv_repo / "application_cvs" / "job_leads_remote.md"
    path.write_text(path.read_text() + (
        "| 7 | 🟢 this week | 2026-11-27 | med | 🏠 fully | Bellows College | [Working Student BI]"
        "(https://jobs.example/viewjob?jk=bbb222) | BI | Germany | listed | [Indeed](https://jobs.example/viewjob?jk=bbb222) |\n"))
    import_every_list(cv_repo, store, TODAY)
    assert len(store.list_leads()) == 18


def test_tracking_parameters_do_not_split_one_job(cv_repo, store):
    add_berlin_rows(cv_repo, BERLIN_ROW.format(num=8, company="Alpine Ski House", title="Werkstudent Data",
                                               url="https://jobs.example/viewjob?jk=aaa111&utm_source=x"))
    path = cv_repo / "application_cvs" / "job_leads_remote.md"
    path.write_text(path.read_text() + (
        "| 7 | 🟢 this week | 2026-11-27 | med | 🏠 fully | Alpine Ski House GmbH | [Data Working Student]"
        "(https://jobs.example/viewjob?jk=aaa111) | BI | Germany | listed | [Indeed](https://jobs.example/viewjob?jk=aaa111) |\n"))
    import_every_list(cv_repo, store, TODAY)
    assert len(store.list_leads()) == 17
    assert by_company(store, "Alpine Ski House")["origins"] == [{"list": "berlin", "num": 8},
                                                                {"list": "remote", "num": 7}]


def test_generic_link_learned_earlier_is_forgotten_when_a_second_job_uses_it(cv_repo, store):
    url = "https://jobs.example/careers"
    add_berlin_rows(cv_repo, BERLIN_ROW.format(num=8, company="Alpine Ski House", title="Werkstudent Data", url=url))
    import_every_list(cv_repo, store, TODAY)
    add_berlin_rows(cv_repo, BERLIN_ROW.format(num=9, company="Alpine Ski House", title="Working Student BI", url=url))
    import_every_list(cv_repo, store, TODAY)
    titles = sorted(l["title"] for l in store.list_leads() if l["company"] == "Alpine Ski House")
    assert titles == ["Werkstudent Data", "Working Student BI"]


# ---- tracker ------------------------------------------------------------------------------------

def test_tracker_rows_become_applications_of_matching_or_new_leads(cv_repo, store):
    stats = import_every_list(cv_repo, store, TODAY)
    assert stats.tracker == {"rows": 2, "new_leads": 1}
    wingtip = by_company(store, "Wingtip Consulting")
    assert wingtip["application_status"] == "applied" and wingtip["origins"] == [{"list": "berlin", "num": 6}]
    app = store.get_application(wingtip["id"])
    assert (app["status"], app["applied_on"], app["next_step"], app["folder"]) == (
        "applied", "2026-11-20", "Follow up on 2026-11-27",
        "hybrid/2026-11_Wingtip-Consulting_Working-Student-Solutions-Engineering")
    humongous = by_company(store, "Humongous Insurance")
    assert (humongous["title"], humongous["category"], humongous["application_status"]) == (
        "Werkstudent Data Analytics", "business", "rejected")
    assert humongous["origins"] == [{"list": "tracker", "num": 2}]
    assert store.get_application(humongous["id"])["folder"] is None


def test_tracker_import_is_idempotent_and_export_reproduces_the_file(cv_repo, store):
    from jobhunt.leads.importer import export_tracker
    path = cv_repo / "application_cvs" / "tracker.md"
    original = path.read_text()
    import_every_list(cv_repo, store, TODAY)
    second = import_every_list(cv_repo, store, TODAY)
    assert second.tracker == {"rows": 2, "new_leads": 0}
    assert len(store.list_applications()) == 2 and len(store.list_leads()) == 16
    export_tracker(cv_repo, store)
    assert path.read_text() == original


def test_app_changes_win_until_the_file_is_edited_by_hand(cv_repo, store):
    from jobhunt.leads.importer import export_tracker
    path = cv_repo / "application_cvs" / "tracker.md"
    import_every_list(cv_repo, store, TODAY)
    wingtip = by_company(store, "Wingtip Consulting")["id"]
    store.upsert_application(wingtip, status="interview", now="2026-11-28T13:00:00+00:00", today="2026-11-28")
    import_every_list(cv_repo, store, TODAY)                          # the file still says "applied": the app's change stays
    assert store.get_application(wingtip)["status"] == "interview"
    export_tracker(cv_repo, store)
    assert "| interview | Follow up on 2026-11-27 |" in path.read_text()
    path.write_text(path.read_text().replace("| interview | Follow up on 2026-11-27 |", "| offer | Sign by Friday |"))
    import_every_list(cv_repo, store, TODAY)                          # a hand edit of the row wins
    app = store.get_application(wingtip)
    assert (app["status"], app["next_step"], app["applied_on"]) == ("offer", "Sign by Friday", "2026-11-20")


def test_tracker_only_lead_is_not_marked_gone_and_has_no_job_scope(cv_repo, store):
    from jobhunt.leads.view import scopes
    import_every_list(cv_repo, store, TODAY)
    import_every_list(cv_repo, store, TODAY)
    humongous = by_company(store, "Humongous Insurance")
    assert humongous["gone"] is False and scopes(humongous) == []


def test_missing_tracker_is_created_on_export_with_its_header(cv_repo, store):
    from jobhunt.leads.importer import export_tracker
    path = cv_repo / "application_cvs" / "tracker.md"
    import_every_list(cv_repo, store, TODAY)
    path.unlink()
    export_tracker(cv_repo, store)
    text = path.read_text()
    assert text.startswith("# Applications Tracker\n") and "| Date | Company | Role | Category | Folder | Status | Next step |" in text
    assert text.count("\n| 2026-") == 2


# ---- found in the review (docs/REVIEW.md SPEC-1, 2, 3, 6) -----------------------------------------

def tracker_rows(repo: Path) -> list[str]:
    text = (repo / "application_cvs" / "tracker.md").read_text()
    return [line for line in text.splitlines() if line.startswith("| 20")]


def add_tracker_row(repo: Path, row: str) -> None:
    path = repo / "application_cvs" / "tracker.md"
    path.write_text(path.read_text() + row + "\n")


def test_application_of_a_job_that_shares_company_and_title_with_another_is_not_duplicated_by_imports(cv_repo, store):
    # two different jobs with one company and title: their company+title key identifies neither
    from jobhunt.applications import set_status
    from tests.conftest import FixedClock
    add_berlin_rows(cv_repo,
                    BERLIN_ROW.format(num=91, company="Twin GmbH", title="Werkstudent (m/w/d)", url="https://twin.example/jobs/1"),
                    BERLIN_ROW.format(num=92, company="Twin GmbH", title="Werkstudent (m/w/d)", url="https://twin.example/jobs/2"))
    import_every_list(cv_repo, store, TODAY)
    twins = [l for l in store.list_leads() if l["company"] == "Twin GmbH"]
    assert len(twins) == 2
    set_status(twins[1]["id"], "applied", store=store, cv_repo=cv_repo, clock=FixedClock())
    for _ in range(3):
        stats = import_every_list(cv_repo, store, TODAY)
        assert stats.tracker["new_leads"] == 0
    assert len([l for l in store.list_leads(include_gone=True) if l["company"] == "Twin GmbH"]) == 2
    assert len(store.list_applications()) == 3                 # the fixture's two and this one
    assert store.get_application(twins[1]["id"])["status"] == "applied"
    assert store.get_application(twins[0]["id"]) is None
    assert len([r for r in tracker_rows(cv_repo) if "Twin GmbH" in r]) == 1


def test_tracker_row_in_the_wording_of_another_list_stays_one_row_when_the_status_changes(cv_repo, store):
    # the job is "Working Student Data" in the Berlin list and "Werkstudent Data" in the alerts; the
    # tracker row was written by hand in the alerts' wording
    from jobhunt.applications import set_status
    from tests.conftest import FixedClock
    url = "https://beta.example/jobs/7"
    add_berlin_rows(cv_repo, BERLIN_ROW.format(num=93, company="Beta AG", title="Working Student Data", url=url))
    alerts = cv_repo / "application_cvs" / "job_leads_alerts.md"
    text = alerts.read_text()
    marker = "\n## Hybrid"
    assert marker in text
    alerts.write_text(text.replace(marker, f"| 94 | 🟢 this week | 2026-11-27 | med | 📍 Berlin | Beta AG | [Werkstudent Data]({url}) "
                                           f"| Berlin | listed | [Indeed]({url}) |\n" + marker, 1))
    add_tracker_row(cv_repo, "| 2026-11-25 | Beta AG | Werkstudent Data | technical | | applied | |")
    import_every_list(cv_repo, store, TODAY)
    beta = by_company(store, "Beta AG")
    assert beta["title"] == "Working Student Data" and beta["application_status"] == "applied"
    set_status(beta["id"], "interview", store=store, cv_repo=cv_repo, clock=FixedClock())
    assert [r for r in tracker_rows(cv_repo) if "Beta AG" in r] == [
        "| 2026-11-25 | Beta AG | Working Student Data | technical | | interview | |"]
    import_every_list(cv_repo, store, TODAY)
    assert store.get_application(beta["id"])["status"] == "interview" and len(store.list_applications()) == 3


def test_impossible_date_in_the_tracker_is_not_stored_and_the_board_still_works(cv_repo, store):
    from jobhunt.applications import pipeline_view
    add_tracker_row(cv_repo, "| 2026-02-30 | Datefail GmbH | Werkstudent QA | technical | | applied | |")
    import_every_list(cv_repo, store, TODAY)
    app = store.get_application(by_company(store, "Datefail GmbH")["id"])
    assert (app["status"], app["applied_on"]) == ("applied", None)
    assert len(pipeline_view(store, TODAY)) == 3
    assert "| 2026-02-30 | Datefail GmbH |" in "\n".join(tracker_rows(cv_repo))      # the file is the user's: left as it is


def test_trailing_slash_in_the_tracker_folder_is_not_part_of_the_folder(cv_repo, store):
    add_tracker_row(cv_repo, "| 2026-11-26 | Slash GmbH | Werkstudent Ops | technical | technical/2026-11_Slash-GmbH_Werkstudent-Ops/ | applied | |")
    import_every_list(cv_repo, store, TODAY)
    assert store.get_application(by_company(store, "Slash GmbH")["id"])["folder"] == "technical/2026-11_Slash-GmbH_Werkstudent-Ops"


# ---- T202: job_leads.md and job_leads_remote.md are retired ---------------------------------------

def snapshot(store: Store) -> list[dict]:
    return [{k: v for k, v in lead.items() if k != "last_seen_at"} for lead in store.list_leads(include_gone=True)]


def test_the_import_reads_only_the_app_list_and_the_alerts_list(cv_repo, store):
    stats = import_all(cv_repo, store, TODAY)
    assert set(stats.lists) == {"alerts"} and stats.lists["alerts"].rows == 6 and stats.new == 6
    origins = {o["list"] for lead in store.list_leads() for o in lead["origins"]}
    assert origins == {"alerts", "tracker"}                   # tracker.md is read as before
    assert not [l for l in store.list_leads() if l["company"] == "Tailspin Toys"]      # only in job_leads.md


def test_leads_of_the_retired_lists_stay_exactly_as_they_are(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)                  # the store as it was before the lists were retired
    before = snapshot(store)
    stats = import_all(cv_repo, store, TODAY)
    assert snapshot(store) == before                          # origins, curated fit and label, links, dates: all kept
    assert stats.new == 0 and stats.lists["alerts"].gone == 0
    assert not any(lead["gone"] for lead in before) and len(store.list_leads()) == 16
    northwind = by_company(store, "Northwind AG")
    assert northwind["origins"] == [{"list": "berlin", "num": 1}, {"list": "remote", "num": 1}, {"list": "alerts", "num": 3}]
    assert (northwind["label"], northwind["fit"]) == ("MLOps", "high")       # not the alert's keyword fit
    assert store.lead_history(by_company(store, "Tailspin Toys")["id"]) == []


def test_changes_to_a_retired_list_are_ignored(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    drop_row(cv_repo, "job_leads.md", "Tailspin Toys")
    (cv_repo / "application_cvs" / "job_leads_remote.md").unlink()
    add_berlin_rows(cv_repo, BERLIN_ROW.format(num=8, company="Alpine Ski House", title="Werkstudent Data", url="https://jobs.example/1"))
    import_all(cv_repo, store, TODAY)
    assert by_company(store, "Tailspin Toys")["gone"] is False and by_company(store, "Trey Research")["gone"] is False
    assert not [l for l in store.list_leads(include_gone=True) if l["company"] == "Alpine Ski House"]


def test_a_lead_of_a_retired_list_is_not_gone_when_it_leaves_the_alerts(cv_repo, store):
    import_every_list(cv_repo, store, TODAY)
    drop_row(cv_repo, "job_leads_alerts.md", "Northwind AG")  # also in both retired lists
    drop_row(cv_repo, "job_leads_alerts.md", "Coho Winery")   # only an alert
    stats = import_all(cv_repo, store, TODAY)
    assert stats.lists["alerts"].gone == 1
    assert by_company(store, "Northwind AG")["gone"] is False and by_company(store, "Coho Winery")["gone"] is True


def test_a_job_added_in_the_app_that_a_retired_list_has_keeps_what_that_list_knew(cv_repo, store):
    from jobhunt.leads.importer import add_manual_lead
    import_every_list(cv_repo, store, TODAY)
    lead_id, created = add_manual_lead(cv_repo, store, today=TODAY, company="Fabrikam GmbH", title="Backend Working Student",
                                       url="https://fabrikam.example/careers/123", category="hybrid")
    import_all(cv_repo, store, TODAY)
    lead = store.get_lead(lead_id)
    assert created is False and lead["origins"] == [{"list": "app", "num": 1}, {"list": "berlin", "num": 3}]
    assert (lead["company"], lead["fit"], lead["label"]) == ("Fabrikam GmbH", "med", "Backend")

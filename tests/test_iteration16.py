"""Iteration 16, the verified findings beside the ticks: language requests (T137), this week's best five (T138),
one fact twice (T139)."""
import pytest

from jobhunt.language import asked_in_comment, language_ish, resolve, unclear_request
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of


# ---- T137: a language asked for in other words, and never silently ignored -------------------------------------------

@pytest.mark.parametrize("comment, language", [
    ("write in english even though the posting is german", "en"), ("make the CV english even if the job ad is in German", "en"),
    ("Write it in English although the company is German", "en"), ("Although the posting is German, write it in English", "en"),
    ("Schreib es auf Deutsch, obwohl die Anzeige englisch ist", "de"), ("German posting, but write English", "en"),
    ("dont do german", "en"), ("don't do German please", "en"), ("do not do it in German", "en"),
    ("EN please", "en"), ("en", "en"), ("DE bitte", "de"), ("in EN", "en"), ("in DE please", "de"), ("EN version", "en"), ("DE CV", "de"),
    ("write English", "en"), ("do German", "de"), ("shorter summary. EN please", "en"),
])
def test_a_language_asked_for_in_other_words(comment, language):
    assert asked_in_comment(comment) == language, comment
    assert unclear_request(comment) is None


@pytest.mark.parametrize("comment", [
    "I can write German", "I write English documentation every day", "we do German tax reports", "de facto standard tools",
    "en route to a data role", "Emphasize the dbt work en detail", "mention the de-duplication job",
    "even though the posting is German I have no German certificate",
])
def test_what_asks_for_no_language(comment):
    assert asked_in_comment(comment) is None, comment


@pytest.mark.parametrize("comment, language, mentions", [
    ("german is fine", "en", True), ("the posting is German", "en", True), ("change language", "en", True), ("other language please", "de", True),
    ("language should match the posting", "en", True), ("bitte übersetzen", "en", True), ("translate it", "de", True),
    ("german is fine", "de", False),                                     # the CV is in the language it mentions: nothing to say
    ("Emphasize my German skills", "en", False), ("I speak German C1", "en", False), ("add German to my languages", "en", False),
    ("the working language is English", "de", False), ("I know several programming languages", "en", False),
    ("shorter summary please", "en", False), ("write in english even though the posting is german", "en", False), ("", "en", False),
])
def test_a_comment_that_talks_about_the_language_without_a_request_the_app_reads(comment, language, mentions):
    assert bool(language_ish(comment, language)) is mentions, comment


def test_a_language_the_app_could_not_read_is_said_on_the_cv(client, deps):
    lead_id = lead_of(client, "Northwind AG")["id"]
    version = make_cv(client, lead_id, comment="shorter summary. german is fine", stated=[])
    assert version["language"] == "en"
    [undone] = [n for n in version["outcome"]["not_done"] if n["kind"] == "language"]
    assert undone["request"] == "german is fine" and "English" in undone["reason"] and "DE" in undone["how_to_fix"]
    # the button decides: nothing is left open
    chosen = make_cv(client, lead_id, comment="german is fine", language="de", stated=[])
    assert chosen["language"] == "de" and [n for n in chosen["outcome"]["not_done"] if n["kind"] == "language"] == []
    asked = make_cv(client, lead_id, comment="write in english even though the posting is german", stated=[])
    assert asked["language"] == "en" and asked["outcome"]["language"]["reason"] == "comment" and asked["outcome"]["not_done"] == []


def test_a_concession_about_the_posting_decides_nothing_by_itself():
    assert resolve("auto", comment="even though the posting is german", posting_language="de").reason == "posting"


# ---- T138: this week's best five — where the job is, what it is about, the bank's words in both languages ---------------

from tests.test_best_five import best, clear, names                # noqa: E402
from tests.test_today import add_job, section                    # noqa: E402


def test_the_jobs_the_owner_looks_for_rank_above_an_erp_support_job_somewhere_and_an_audit_internship(client):
    """The owner's real five, rebuilt: equal fit and freshness — the place and the subject decide."""
    clear(client)
    add_job(client, "Proalpha", fit="high", title="Werkstudent ERP Support m/w/d", location="Deutschland", category="business")
    add_job(client, "Deloitte", fit="med-high", title="Praktikant / Werkstudent Audit - Center of Competence Data Analytics (m/w/d)",
            label="Data analytics (Python/SQL/Power BI)", location="Berlin + 6 other cities")
    add_job(client, "IFA Berlin", fit="high", title="Werkstudent (m/w/d) AI & Automation – Customer Experience", label="AI Engineering",
            location="Berlin; up to 20 h/week", category="hybrid")
    add_job(client, "Siemens Energy", fit="high", title="Working Student (f/m/d) - AI agent development", location="Berlin")
    add_job(client, "contentbird GmbH", fit="high", title="Werkstudent*in Forward Deployment Content Agents (m/w/d)",
            label="Forward-Deployed Engineer", location="Berlin, hybrid; 16-20 h/week", category="hybrid")
    client.post("/api/today/seen", json={})
    ranked = names(client)
    assert set(ranked[:3]) == {"IFA Berlin", "Siemens Energy", "contentbird GmbH"}, ranked
    assert ranked[3:] == ["Deloitte", "Proalpha"], ranked
    siemens = next(i for i in best(client) if i["company"] == "Siemens Energy")
    assert "Berlin" in siemens["detail"] and "AI / ML" in siemens["detail"] and "your bank has: AI Agents" in siemens["detail"]


def test_a_german_title_counts_for_the_english_words_of_the_bank(client):
    clear(client)
    add_job(client, "Plain Ltd", fit="high", title="Werkstudent Vertrieb", location="Berlin")
    add_job(client, "KI Ltd", fit="high", title="Werkstudent (m/w/d) KI-Agenten und Datenanalyse", location="Berlin")
    client.post("/api/today/seen", json={})
    first = best(client)[0]
    assert first["company"] == "KI Ltd" and "AI / ML" in first["detail"]
    assert "AI Agents" in first["detail"] and "Data Analytics" in first["detail"]          # the bank's words, found in German


def test_berlin_and_remote_in_germany_count_and_another_city_does_not(client):
    clear(client)
    add_job(client, "Munich Ltd", fit="high", location="München")
    add_job(client, "Remote Ltd", fit="high", location="Remote (Germany)")
    add_job(client, "Berlin Ltd", fit="high", location="Berlin, hybrid")
    add_job(client, "Nowhere Ltd", fit="high")
    client.post("/api/today/seen", json={})
    assert names(client) == ["Berlin Ltd", "Remote Ltd", "Munich Ltd", "Nowhere Ltd"]


def test_equal_scores_are_ordered_by_the_closing_day_then_the_newest_posting(client, deps):
    clear(client)
    text = "Werkstudent, 20 h/Woche. Wir freuen uns auf dich."
    jobs = (("Old Ltd", "2026-11-23", ""), ("New Ltd", "2026-11-27", ""), ("Later Ltd", "2026-11-26", "20.12.2026"), ("Sooner Ltd", "2026-11-22", "10.12.2026"))
    ids = {}
    for company, _, closes in jobs:
        ids[company] = add_job(client, company, fit="high", location="Berlin")["id"]
        client.put(f"/api/leads/{ids[company]}/posting", json={"text": text + (f" Bewerbungsfrist: {closes}" if closes else "")})
    with deps.store._tx() as db:                               # the day a list gives for the posting (no route sets it)
        for company, posted, _ in jobs:
            db.execute("UPDATE leads SET posted_date=? WHERE id=?", (posted, ids[company]))
    client.post("/api/today/seen", json={})
    assert names(client) == ["Sooner Ltd", "Later Ltd", "New Ltd", "Old Ltd"], best(client)          # all four posted "this week": the same score


def test_the_best_five_are_there_on_the_first_day_beside_start_here(client):
    """A fresh install: "Start here" is not dismissed yet — the best five are offered all the same, each lead once."""
    start, five = section(client, "start"), best(client)
    assert five and start
    assert not {i["lead_id"] for i in start} & {i["lead_id"] for i in five}


# ---- T139: one fact twice — other content words are another fact; the same fact in German is the same fact ---------------

from jobhunt.projects import same_fact                          # noqa: E402


@pytest.mark.parametrize("one, other", [
    ("Built a churn dashboard for sales with Power BI.", "Built a churn dashboard for HR with Power BI."),
    ("Automated the weekly report for the pricing team.", "Automated the weekly report for the marketing team."),
    ("Built a forecasting model for the sales department in Python.", "Built a forecasting model for the finance department in Python."),
    ("Trained a model that classifies invoices.", "Trained a model that classifies contracts."),
])
def test_another_content_word_is_another_fact(one, other):
    assert not same_fact(one, other) and not same_fact(other, one)


@pytest.mark.parametrize("one, other", [
    ("Built a churn dashboard for sales with Power BI.", "Built a churn dashboard for the sales team with Power BI."),
    ("Built an end-to-end pipeline to test data cleaning on ML models.", "Built an end-to-end pipeline that tests data cleaning on machine learning models."),
    ("Automated the weekly report for the pricing team.", "Automated weekly reports for the pricing team."),
])
def test_the_same_fact_in_other_words_is_still_found(one, other):
    assert same_fact(one, other)


@pytest.mark.parametrize("german, english", [
    ("Automatisierung der Datenanalyse für den Vertrieb mit Python.", "Automated the data analysis for sales with Python."),
    ("Entwicklung von KI-Agenten zur Automatisierung von Arbeitsabläufen.", "Developed AI agents for the automation of workflows."),
    ("Ich habe ein Dashboard für Kennzahlen im Vertrieb mit Power BI gebaut.", "Built a dashboard for sales KPIs with Power BI."),
])
def test_a_german_comment_and_an_english_bank_bullet_are_one_fact(german, english):
    assert same_fact(german, english) and same_fact(english, german)


def test_a_german_fact_about_something_else_is_not_the_english_bullet():
    assert not same_fact("Automatisierung der Datenanalyse für den Vertrieb mit Python.", "Automated the data analysis for finance with Python.")
    assert not same_fact("Entwicklung von KI-Agenten zur Automatisierung von Arbeitsabläufen.", "Built a dashboard for sales KPIs with Power BI.")


# ---- T140: "Prepare all five" — the best five into the pack queue on one click; nothing is sent before it ---------------

from tests.test_api_projects import counted, used               # noqa: E402
from tests.test_pipeline_board import put                        # noqa: E402
from tests.test_today import today                                # noqa: E402


def five_jobs(client) -> list[int]:
    clear(client)
    ids = [add_job(client, f"Company {n}", fit="high", location="Berlin", title="Werkstudent AI Agents")["id"] for n in range(6)]
    client.post("/api/today/seen", json={})
    return ids


def test_prepare_all_five_says_what_it_costs_and_sends_nothing_before_the_click(client, deps):
    counted(deps)
    five_jobs(client)
    spent = used(deps)
    view = next(s for s in today(client)["sections"] if s["key"] == "best5")
    assert view["prepare"] == {"label": "Prepare all 5", "path": "/today/best5/prepare", "jobs": 5, "requests": 0, "requests_max": 15, "same_company": [],
                               "no_posting": 5, "left": deps.budget.usage()["left"]}        # T152: none of them has a posting yet
    assert used(deps) == spent and client.get("/api/pack-queue").json()["queue"]["status"] == "idle"


def test_prepare_all_five_queues_exactly_the_five_and_saves_them(client, deps):
    counted(deps)
    ids = five_jobs(client)
    for lead_id in ids:                                      # T152: a job is prepared from its posting, not from its title
        client.put(f"/api/leads/{lead_id}/posting", json={"text": "Werkstudent AI Agents (m/w/d) in Berlin, 20 hours per week. You build agents."})
    five = [i["lead_id"] for i in best(client)]
    r = client.post("/api/today/best5/prepare", json={})
    assert r.status_code == 202, r.text
    queue = client.get("/api/pack-queue").json()["queue"]
    assert [i["lead_id"] for i in queue["items"]] == five and {i["status"] for i in queue["items"]} == {"done"}
    leads = {l["id"]: l for l in client.get("/api/leads").json()["leads"]}
    assert all(leads[i]["saved"] and leads[i]["cv_versions"] == 1 for i in five)
    sixth = next(i for i in ids if i not in five)
    assert not leads[sixth]["saved"] and leads[sixth]["cv_versions"] == 0
    assert used(deps) >= 15


def test_prepare_all_five_is_refused_while_a_queue_runs_and_when_there_is_nothing(client, deps):
    counted(deps)
    clear(client)
    r = client.post("/api/today/best5/prepare", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_prepare"


# ---- T141: the week's goal -------------------------------------------------------------------------------------------

def test_today_counts_the_applications_sent_this_week_against_the_goal(client, clock):
    assert today(client)["week"] == {"sent": 0, "goal": 5, "from": "2026-11-23", "to": "2026-11-29"}       # 28 Nov 2026 is a Saturday
    first, second, third = (lead_of(client, name) for name in ("Northwind AG", "Contoso Energy", "Fabrikam"))
    put(client, first, status="applied")                                         # today
    put(client, second, status="applied", applied_on="2026-11-23")               # Monday of this week
    put(client, third, status="applied", applied_on="2026-11-22")                # Sunday before: last week
    assert today(client)["week"]["sent"] == 2
    put(client, first, status="rejected")                                        # an answer does not unsend it
    assert today(client)["week"]["sent"] == 2


def test_the_goal_is_a_setting(client):
    assert client.get("/api/settings").json()["weekly_goal"] == 5
    assert client.put("/api/settings", json={"weekly_goal": 3}).status_code == 200
    assert today(client)["week"]["goal"] == 3
    assert client.put("/api/settings", json={"weekly_goal": 0}).status_code == 200            # 0: no goal
    assert today(client)["week"]["goal"] == 0
    for bad in (-1, 51, "five", True, 2.5):
        assert client.put("/api/settings", json={"weekly_goal": bad}).status_code == 422, bad

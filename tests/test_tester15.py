"""Iteration 15 — the independent tester's findings on iteration 14, with the tester's own inputs (each red first).
1: a plan or a denial in "You said" states nothing; 2: "add <the posting's keywords>" is no fact; 3: true statements
that were refused."""
import pytest

from jobhunt.cv.commentfacts import refusal, stated
from jobhunt.profile import load_profile
from jobhunt.projects import added_words, own_text
from tests.test_profile import ACME

DBT = "Built a dbt pipeline with Great Expectations checks."
DASH = "Built a data quality dashboard."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


# ---- 1: "You said" — a plan, a denial and an instruction state nothing --------------------------------------------

@pytest.mark.parametrize("said", [
    "TODO: dbt pipeline with Great Expectations checks", "Idea: dbt pipeline with Great Expectations checks",
    "Want to build a dbt pipeline with Great Expectations checks", "Going to build a dbt pipeline with Great Expectations checks",
    "Would build a dbt pipeline with Great Expectations checks", "dbt pipeline with Great Expectations checks, planned for January",
    "dbt pipeline with Great Expectations checks (not started yet)", "dbt pipeline with Great Expectations checks, not done yet",
    "dbt pipeline with Great Expectations checks. Not built yet.", "Plan: dbt pipeline with Great Expectations checks",
    "dbt pipeline with Great Expectations checks - still to do", "Will build a dbt pipeline with Great Expectations checks",
    "dbt pipeline with Great Expectations checks. Not started.", "to do: a dbt pipeline with Great Expectations checks",
    "dbt pipeline with Great Expectations checks, noch nicht gebaut", "Geplant: dbt pipeline with Great Expectations checks",
    "dbt pipeline with Great Expectations checks; work in progress, nothing built so far",
    "Build quickly something small: a dbt pipeline with Great Expectations checks",
    "Build a dbt pipeline with Great Expectations checks", "Use dbt to build a pipeline with Great Expectations checks.",
    "Planning a dbt pipeline with Great Expectations checks", "next: dbt pipeline with Great Expectations checks",
])
def test_a_plan_or_a_denial_in_you_said_states_nothing(profile, said):
    assert stated([said], own_text=True) == [], said
    words = added_words(DBT, [said], profile)
    assert {"dbt", "pipeline", "Great", "Expectations"} <= set(words), (said, words)


def test_a_built_removed_does_not_make_a_plan_a_fact(profile):
    """The real CLI made "Built a dbt pipeline …" of "TODO: dbt pipeline"; with "Built" removed it was saved."""
    assert added_words("dbt pipeline with Great Expectations checks.", ["TODO: dbt pipeline with Great Expectations checks"], profile)


def test_an_instruction_of_an_idea_with_one_word_inserted_is_not_own_text():
    idea = "Build something small with Spark on public data and publish the repository."
    for pasted in ("Build quickly something small with Spark on public data and publish the repository.",
                   "Build something tiny with Spark on open data, then publish the repo."):
        assert stated([own_text(pasted, [idea])], own_text=True) == []
    assert own_text("I built something small with Spark on public data and published the repository.", [idea])


@pytest.mark.parametrize("said", [
    "a dbt pipeline with Great Expectations checks", "dbt pipeline with Great Expectations checks, built in my thesis",
    "I built a dbt pipeline with Great Expectations checks", "Built a dbt pipeline with Great Expectations checks. Tests are not done yet for Spark.",
])
def test_a_description_in_you_said_is_still_the_users(profile, said):
    assert added_words("dbt pipeline with Great Expectations checks.", [said], profile) == [], said


# ---- 2: "add <keywords>" is no fact ------------------------------------------------------------------------------

@pytest.mark.parametrize("comment", [
    "the posting asks for Spark, Airflow and dbt - add Spark, Airflow and dbt",
    "please add the missing skills: Spark, Airflow, dbt", "add Spark, Airflow and dbt", "add them.", "add them",
    "The posting asks for Spark, Airflow and dbt. add them.", "add Spark", "add the required tools: Spark, Airflow and dbt",
    "the job wants Spark, Airflow and dbt, add these", "add what the posting needs: Spark, Airflow and dbt",
    "I need to learn Spark, Airflow and dbt, add them", "füge Spark, Airflow und dbt hinzu", "include Spark, Airflow and dbt",
    "add Spark, Airflow and dbt to the skills", "add Spark and Airflow to my CarOnSale job",
])
def test_adding_keywords_states_nothing(profile, comment):
    assert stated([comment]) == [], comment
    assert stated([comment], own_text=True) == [], comment
    assert refusal("Worked with Spark, Airflow and dbt.", ACME, profile, [comment]) is not None
    assert {"Spark", "Airflow"} <= set(added_words("Worked with Spark, Airflow and dbt.", [comment], profile))


@pytest.mark.parametrize("comment, bullet", [
    ("add an end to end pipeline to test the data cleaning on machine learning models",
     "Built an end-to-end pipeline to test the data cleaning on machine learning models."),
    ("add that I have extended the rein benchmark with great expectations and built an end to end pipeline",
     "Extended the REIN benchmark with Great Expectations and built an end-to-end pipeline."),
    ("add a data quality dashboard built with Grafana", "Built a data quality dashboard with Grafana."),
    ("add that I used Spark and Airflow at CarOnSale", "Used Spark and Airflow at CarOnSale."),
    ("add my data quality dashboard", DASH),
    ("the posting asks for dashboards - add that I built a data quality dashboard", DASH),
])
def test_an_add_that_states_work_done_is_a_fact(profile, comment, bullet):
    assert stated([comment]), comment
    assert refusal(bullet, ACME, profile, [comment]) is None, comment


def test_a_neutral_verb_licenses_no_tool_and_no_other_action(profile):
    assert added_words("Worked with Spark.", ["I am a fan of Spark"], profile) == ["Worked"]
    assert added_words("Built with Spark.", ["I use Spark every day"], profile) == ["Built"]
    assert added_words("Worked with Spark.", ["I use Spark every day"], profile) == []
    assert added_words("Built the pipeline.", ["I maintain the pipeline"], profile) == ["Built"]
    assert added_words("Worked with Docker.", ["I have experience with Docker"], profile) == []


# ---- 3: true statements that were refused ---------------------------------------------------------------------------

@pytest.mark.parametrize("comment, bullet", [
    ("Ich habe Python, SQL und Docker verwendet.", "Python, SQL und Docker verwendet."),
    ("In meiner Bachelorarbeit habe ich Great Expectations, HoloClean und Raha verglichen.", "Great Expectations, HoloClean und Raha verglichen."),
    ("Bei CarOnSale habe ich mit Docker und Kubernetes gearbeitet.", "Mit Docker und Kubernetes gearbeitet."),
    ("I built a tool used by 50 people", "Built a tool used by 50 people."),
    ("I created a tableau dashboard for the sales team at flavity, could you add it?", "Created a Tableau dashboard for the sales team at Flavity."),
    ("I built a no-code data quality dashboard", "Built a no-code data quality dashboard."),
    ("I automated the report so no one had to build it by hand", "Automated the report."),
    ("I not only built a data quality dashboard but also automated the report", "Built a data quality dashboard and automated the report."),
    ("I built a queue that never loses data", "Built a queue that never loses data."),
    ("I reduced the error rate to almost zero with a data quality dashboard", "Reduced the error rate to almost zero with a data quality dashboard."),
    ("Thesis: extended REIN with Great Expectations", "Extended REIN with Great Expectations."),
    ("My thesis: benchmarked GE, HoloClean and Raha", "Benchmarked GE, HoloClean and Raha."),
    ("I have experience with Docker", "Experience with Docker."),
    ("I was the scrum master of a team of 5", "Scrum master of a team of 5."),
    ("I am a tutor for statistics", "Tutor for statistics."),
    ("I've build a data quality dashboard", DASH),
    ("I reduced the report runtime by 30%", "Reduced the report runtime by 30%."),
    ("I built a fast data quality dashboard", "Built a fast data quality dashboard."),
    ("I built a tool to remove duplicates and detect wrong values", "Built a tool to remove duplicates and detect wrong values."),
    ("Ich habe eine Analyse von Kundendaten gebaut", "Analyse von Kundendaten gebaut."),
])
def test_true_statements_the_tester_found_refused(profile, comment, bullet):
    assert stated([comment]), comment
    assert refusal(bullet, ACME, profile, [comment]) is None, comment


@pytest.mark.parametrize("comment", [
    "the dashboard was built by 50 people", "I use the data quality dashboard built by my teammate",
    "could you add a data quality dashboard?", "I have no experience with Docker", "I have little experience with Docker",
    "I am not a tutor for statistics", "Ich habe Python, SQL und Docker nicht verwendet.",
    "Mein Kollege hat Python, SQL und Docker verwendet.", "I never built a data quality dashboard",
    "I almost built a data quality dashboard", "Tom: built a data quality dashboard", "Wishlist: built a data quality dashboard",
])
def test_the_relaxations_do_not_open_what_states_nothing(profile, comment):
    assert stated([comment]) == [], comment


# ---- 1 over HTTP: a plan costs no request and is never written -------------------------------------------------------

from tests.test_api_projects import bank_bytes, counted, draft_of, northwind      # noqa: E402

T = {"target": "entry", "section": "AI Projects"}
PLANS = ["TODO: dbt pipeline with Great Expectations checks", "Want to build a dbt pipeline with Great Expectations checks",
         "dbt pipeline with Great Expectations checks (not started yet)", "dbt pipeline with Great Expectations checks. Not built yet.",
         "the posting asks for Spark, Airflow and dbt - add Spark, Airflow and dbt"]


@pytest.mark.parametrize("said", PLANS)
def test_a_plan_is_refused_before_a_request_is_spent(client, deps, cv_repo, said):
    counted(deps)
    lead_id = northwind(client)
    before, spent = bank_bytes(cv_repo), deps.budget.usage()["used"]
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": said})
    assert r.status_code == 422 and "what you did" in r.json()["error"]["message"], r.text
    assert deps.budget.usage()["used"] == spent and bank_bytes(cv_repo) == before
    assert client.get(f"/api/leads/{lead_id}/projects").json()["drafts"] == []


@pytest.mark.parametrize("said", PLANS)
def test_an_entry_whose_text_became_a_plan_is_never_written(client, deps, cv_repo, said):
    """What the real CLI did: "Built a dbt pipeline …" of a TODO. Whatever is then removed from the entry, it stays out."""
    counted(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said="I built a dbt pipeline with Great Expectations checks")
    before = bank_bytes(cv_repo)
    for entry in (draft["project"], {**draft["project"], "title": "dbt pipeline", "subtitle": "", "bullets": ["dbt pipeline with Great Expectations checks."]}):
        edited = client.put(f"/api/projects/drafts/{draft['id']}", json={**entry, "said": said}).json()["draft"]
        assert edited["added"], said
        for step in ("preview", "write"):
            assert client.post(f"/api/projects/drafts/{draft['id']}/{step}", json=T).status_code == 409
    assert bank_bytes(cv_repo) == before

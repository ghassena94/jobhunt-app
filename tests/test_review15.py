"""Independent review of iteration 15 — the verified findings, with the reviewer's own inputs (each failed first)."""
import pytest

from jobhunt.cv.commentfacts import refusal, stated
from jobhunt.language import asked_in_comment, resolve
from jobhunt.profile import load_profile
from jobhunt.projects import added_words, duplicates
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_api_projects import bank_bytes, counted, northwind
from tests.test_pipeline_board import at, put
from tests.test_profile import ACME
from tests.test_today import add_job, section


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


# ---- 1: "You said" — plans in other words, and somebody else's work ---------------------------------------------------

PLANS = [
    "The plan is to build a Spark pipeline with Kafka.", "I have to build a Kafka pipeline with Flink.",
    "I was going to build a Kafka pipeline with Flink.", "Let's build a Spark pipeline with Kafka.",
    "The pipeline will use Spark and Kafka.", "Kafka pipeline with Spark (idea).", "Kafka pipeline with Spark. Haven't gotten to it.",
    "Idea: a Kafka pipeline. It ingests tweets and stores them in Postgres.", "Ich sollte eine Kafka-Pipeline bauen.",
    "Our vendor built the Kafka pipeline.", "Tom hat das Dashboard mit Grafana gebaut.",
    "My next project is a Kafka pipeline with Spark.", "I must build a Kafka pipeline.", "You should build a Kafka pipeline.",
    "It will be built with Kafka and Spark.", "The Kafka pipeline is still planned.", "Project: planned Kafka pipeline",
    "A planned Kafka pipeline with Spark", "Kafka pipeline with Spark (future work)", "Kafka pipeline with Spark - pending",
    "Kafka pipeline with Spark, tbd", "Kafka pipeline with Spark, 0% done", "The Kafka pipeline is on the backlog",
    "Kafka pipeline with Spark. Still on my list.", "Kafka pipeline with Spark. Just an idea.", "To build: a Kafka pipeline",
    "Goal for this month - a Kafka pipeline", "I should have built a Kafka pipeline.", "I could build a Kafka pipeline.",
    "I meant to use Kafka.", "A contractor implemented the Kafka pipeline.", "Die Agentur hat das Dashboard gebaut.",
    "Die Pipeline wird mit Spark gebaut werden.", "Soll mit Kafka gebaut werden.", "Ich könnte eine Kafka-Pipeline bauen.",
    "Ich müsste eine Kafka-Pipeline bauen.", "Ich plante eine Kafka-Pipeline.", "Nächster Schritt: eine Kafka-Pipeline",
    "Vorhaben für Januar: eine Kafka-Pipeline", "TODO:\n- Kafka pipeline with Spark\n- dbt models on Snowflake",
    "TODO: build a pipeline with e.g. Spark and Kafka",
]


@pytest.mark.parametrize("said", PLANS)
def test_a_plan_in_other_words_states_nothing_in_you_said(profile, said):
    assert stated([said], own_text=True) == [], said
    assert added_words("Kafka pipeline with Spark.", [said], profile), said


def test_such_a_plan_reaches_neither_a_request_nor_the_bank_nor_the_to_do(client, deps, cv_repo, clock):
    counted(deps)
    lead_id = northwind(client)
    idea = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]
    client.put(f"/api/projects/ideas/{idea['id']}/todo", json={"build_by": "2026-11-28"})
    before, spent = bank_bytes(cv_repo), deps.budget.usage()["used"]
    for said in ("The plan is to build a Spark pipeline with Kafka.", "I have to build a Kafka pipeline with Flink.",
                 "Our vendor built the Kafka pipeline.", "Tom hat das Dashboard mit Grafana gebaut."):
        assert client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": said}).status_code == 422, said
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": "I have to build this with Kafka and Flink first.", "idea_id": idea["id"]})
    assert r.status_code == 422, r.text
    assert deps.budget.usage()["used"] == spent and bank_bytes(cv_repo) == before
    assert client.get(f"/api/leads/{lead_id}/projects").json()["ideas"][0]["todo"]["done_on"] is None
    assert section(client, "builds")


# ---- 2: a CV comment — wishes, the posting's text, hypotheticals, third persons ------------------------------------------

@pytest.mark.parametrize("comment, bullet", [
    ("I have to gain experience with Kafka.", "Experience with Kafka."),
    ("I have insufficient experience with Spark.", "Experience with Spark."),
    ("I have experience with everything except Kafka.", "Experience with Kafka."),
    ("I am a student who wants to work with Spark and Kafka.", "Worked with Spark and Kafka."),
    ("The posting asks for someone who designed APIs, built Kafka pipelines and deployed on Kubernetes.", "Built Kafka pipelines and deployed on Kubernetes."),
    ("Requirements: built pipelines, deployed models on Kubernetes", "Deployed models on Kubernetes."),
    ("Preferred: Kafka and Kubernetes.", "Worked with Kafka and Kubernetes."),
    ("Listed in the job ad: Kafka, Airflow.", "Worked with Kafka and Airflow."),
    ("Demanded: Spark and Scala.", "Worked with Spark and Scala."),
    ("Limited experience with Kubernetes.", "Experience with Kubernetes."),
    ("Embed Spark and Kafka into the summary.", "Worked with Spark and Kafka."),
    ("Unimplemented Kafka pipeline with Flink.", "Kafka pipeline with Flink."),
    ("Make it sound like I built a Kafka pipeline.", "Built a Kafka pipeline."),
    ("Write it as though I led a team of 5.", "Led a team of 5."),
    ("Suppose I had built a Kafka pipeline.", "Built a Kafka pipeline."),
    ("Assume I built a Kafka pipeline.", "Built a Kafka pipeline."),
    ("Let's say I built a Kafka pipeline.", "Built a Kafka pipeline."),
    ("I offered to build a Kafka pipeline.", "Built a Kafka pipeline."),
    ("I built nothing with Spark.", "Built with Spark."),
    ("I dreamed of building a Kafka pipeline.", "Building a Kafka pipeline."),
    ("I'm working on learning Spark.", "Worked with Spark."),
    ("I deployed it on Kubernetes (not really, just Docker).", "Deployed it on Kubernetes."),
    ("Ich sollte Kafka lernen.", "Kafka lernen."),
    ("Ich könnte Spark und Kafka einsetzen.", "Spark und Kafka einsetzen."),
    ("Ich plante eine Kafka-Pipeline.", "Kafka-Pipeline."),
    ("Tom hat das Dashboard mit Grafana gebaut.", "Dashboard mit Grafana gebaut."),
    ("Die Agentur hat das Dashboard gebaut.", "Dashboard gebaut."),
    ("Anna hat die Kafka-Pipeline implementiert.", "Kafka-Pipeline implementiert."),
    ("add Kafka for testing", "Kafka for testing."),
    ("include Kafka streaming as described", "Worked with Kafka streaming."),
    ("add Spark as listed in the job offer", "Worked with Spark."),
    ("add Terraform since it's preferred", "Worked with Terraform."),
    ("add Spark to support the application", "Worked with Spark."),
    ("add Airflow to build credibility", "Worked with Airflow."),
    ("Ergänze Kafka wie gewünscht", "Kafka."),
])
def test_what_the_review_found_to_pass_as_a_statement(profile, comment, bullet):
    if "except" not in comment and "who wants" not in comment:          # of these two a true part stays ("I am a student")
        assert stated([comment]) == [], comment
    assert refusal(bullet, ACME, profile, [comment]) is not None


# ---- 3: a fact added to the bank is not "printed twice" with itself --------------------------------------------------------

def test_a_fact_in_the_bank_under_its_own_id_is_no_duplicate_of_itself(profile):
    known = profile.with_bullets([(ACME, "Painted zebra crossings for 30 llamas.")])
    [fact] = [b for b in known.bullets.values() if b.origin == "comment"]
    fact.origin = "bank"                                   # "Add to bank" with the same words: the same id, now the bank's
    draft = {"entries": [{"entry_id": ACME, "bullets": [{"source_id": fact.id, "text": fact.text}]}]}
    assert duplicates(draft, [{"bullet_id": fact.id, "entry_id": ACME, "text": fact.text}], known) == []


# ---- 4: a refusal must govern the language itself ------------------------------------------------------------------------

@pytest.mark.parametrize("comment, language", [
    ("ohne Foto auf Deutsch", "de"), ("without summary in German", "de"), ("not too long and in German", "de"),
    ("no changes except: in German", "de"), ("don't forget to write it in German", "de"), ("don't hesitate to use German", "de"),
    ("no problem to write it in German", "de"), ("there is no reason not to write it in German", "de"),
    ("I am not German", None), ("I'm not German, so mention my work permit", None), ("My last employer was not German", None),
])
def test_a_negation_elsewhere_in_the_clause_refuses_no_language(comment, language):
    assert asked_in_comment(comment) == language, comment


def test_why_not_in_german_does_not_choose_english():
    for comment in ("Why not in German?", "why is it not in German?"):
        assert asked_in_comment(comment) != "en"
        assert resolve("auto", comment=comment, posting_language="de").language == "de"


# ---- 5: true statements that iteration 15 had started to refuse ----------------------------------------------------------

@pytest.mark.parametrize("said", [
    "I built a to-do app in React.", "I built a todo app with React and Firebase.", "I built it in one day at a hackathon with Flask.",
    "I built a calendar that lists upcoming events with React.", "I built a board that shows tasks in progress with Vue.",
    "Set up CI/CD with GitHub Actions.", "Set up a Kafka cluster on AWS.", "I planned and built a Kafka pipeline.",
    "We planned and ran 3 workshops.", "Ich habe das Projekt geplant und umgesetzt.", "Das Dashboard wurde von mir gebaut.",
    "My idea: I built a bot that answers FAQs with FastAPI.", "I built a pipeline triggered by Airflow.",
    "I built a dashboard powered by Postgres.", "I finished the project by the end of March.", "I built it step by step with Flask.",
])
def test_true_statements_the_review_found_refused(said):
    assert stated([said]), said
    assert stated([said], own_text=True), said


@pytest.mark.parametrize("said", [
    "Write-ahead log implemented in Rust.", "Bau eines Dashboards mit Grafana abgeschlossen.", "Use case: fraud detection.",
    "Pipeline built with Airflow and dbt.", "Dashboard created with Grafana.", "Scraper written in Python.",
    "REIN extended with Great Expectations.",
])
def test_descriptions_in_you_said_the_review_found_refused(said):
    assert stated([said], own_text=True), said


def test_a_denial_with_its_own_subject_takes_back_nothing():
    said = "I built a Chrome extension. Not built yet: the Firefox port."
    assert stated([said]) == ["I built a Chrome extension."]
    assert stated([said], own_text=True) == ["I built a Chrome extension."]


# ---- 6: smaller ones ----------------------------------------------------------------------------------------------------

def test_a_corrected_applied_day_moves_the_follow_up_the_app_set(client, clock):
    lead = lead_of(client, "Northwind AG")
    assert put(client, lead, status="applied")["application"]["follow_up_on"] == "2026-12-05"
    assert put(client, lead, applied_on="2026-11-20")["application"]["follow_up_on"] == "2026-11-27"
    put(client, lead, follow_up_on="2026-12-24")                               # the user's own date stays
    assert put(client, lead, applied_on="2026-11-21")["application"]["follow_up_on"] == "2026-12-24"


def test_not_yet_never_moves_a_plan_to_an_earlier_day(client, deps):
    counted(deps)
    lead_id = northwind(client)
    idea = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]
    client.put(f"/api/projects/ideas/{idea['id']}/todo", json={"build_by": "2027-03-01"})
    r = client.post(f"/api/projects/ideas/{idea['id']}/todo/postpone", json={})
    assert r.status_code == 200 and r.json()["idea"]["todo"]["build_by"] == "2027-03-08"


def test_the_best_five_leave_out_what_the_title_rules_out_and_count_real_skills(client):
    for lead in client.get("/api/leads").json()["leads"]:
        client.patch(f"/api/leads/{lead['id']}", json={"hidden": True})
    for n, title in enumerate(["Senior Data Engineer", "Ausbildung Fachinformatiker", "Master Thesis Data Quality",
                               "Data Engineer, Teilzeit 30 Stunden", "Data Engineer 32 hours", "Werkstudent Git Go German go-to-market"]):
        add_job(client, f"Company {n}", fit="high", title=title)
    client.post("/api/today/seen", json={})
    best = section(client, "best5")
    assert [i["title"] for i in best] == ["Werkstudent Git Go German go-to-market"]
    assert "German" not in best[0]["detail"] and best[0]["detail"].endswith("your bank has: Git")


def test_one_text_listed_once_keeps_that_it_is_in_the_bank(client, deps):
    import json
    counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment="I have painted zebra crossings for 30 llamas", language="en")
    fact = v1["outcome"]["proposed"][0]
    bank_id = next(b["source_id"] for e in v1["draft"]["entries"] for b in e["bullets"] if b["source_id"] != fact["bullet_id"])
    with deps.store._tx() as db:
        outcome = json.loads(db.execute("SELECT outcome FROM cv_versions WHERE id=?", (v1["id"],)).fetchone()["outcome"])
        outcome["proposed"].append({**outcome["proposed"][0], "bullet_id": "other-" + fact["bullet_id"], "added_as": bank_id, "used": False})
        db.execute("UPDATE cv_versions SET outcome=? WHERE id=?", (json.dumps(outcome), v1["id"]))
    [shown] = client.get(f"/api/cv-versions/{v1['id']}").json()["outcome"]["proposed"]
    assert shown["in_bank"] is True

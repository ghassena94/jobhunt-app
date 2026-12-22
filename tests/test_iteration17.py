"""Iteration 17 — what the independent tester found on iteration 16: how a comment is split into sentences (the
user's work apart from a named person's, pieces that say nothing left out, each piece with its place), and Today
(one job from two sources is one job)."""
import pytest

from jobhunt.cv.commentfacts import _cut_off, pieces, sentences


# ---- the pieces of the split --------------------------------------------------------------------------------------

TESTER = "I built the ingestion API with FastAPI but not the Grafana dashboards. I wrote the tests."


def test_the_pieces_of_the_split():
    assert sentences(TESTER) == ["I built the ingestion API with FastAPI", "but not the Grafana dashboards.", "I wrote the tests."]


# ---- the user's work and a named person's are two pieces ------------------------------------------------------------

@pytest.mark.parametrize("text, mine, theirs, tools", [
    ("I built the API with FastAPI and Tom built the React frontend.", "I built the API with FastAPI",
     "and Tom built the React frontend.", "Built the React frontend for the API with FastAPI."),
    ("I led the project and Tom wrote the Terraform modules.", "I led the project",
     "and Tom wrote the Terraform modules.", "Led the project and wrote the Terraform modules."),
    ("I helped, but Tom built the Kafka pipeline with Spark.", "I helped",
     "but Tom built the Kafka pipeline with Spark.", "Helped build the Kafka pipeline with Spark."),
    ("Ich habe die API gebaut und Anna hat das React-Frontend gemacht.", "Ich habe die API gebaut",
     "und Anna hat das React-Frontend gemacht.", "API und React-Frontend gebaut."),
    ("I built the backend, Tom designed the Figma mockups.", "I built the backend",
     "Tom designed the Figma mockups.", "Built the backend and designed the Figma mockups."),
])
def test_the_users_part_is_a_piece_of_its_own(text, mine, theirs, tools):
    assert sentences(text) == [mine, theirs]


def test_a_tool_with_a_capital_is_no_person():
    assert sentences("I built the API with FastAPI and Docker Compose.") == ["I built the API with FastAPI and Docker Compose."]
    assert sentences("I used Python and Kafka streams daily.") == ["I used Python and Kafka streams daily."]


def test_a_short_first_part_is_not_merged_across_a_but():
    assert sentences("I helped, but my colleague built the pipeline.") == ["I helped", "but my colleague built the pipeline."]
    assert sentences("Sure thing, I built it with Flask.") == ["Sure thing, I built it with Flask."]      # still one piece: no contrast


def test_a_denial_after_a_comma_is_its_own_piece():
    assert sentences("I built the API, not the frontend.") == ["I built the API", "not the frontend."]


# ---- pieces that say nothing; "add" with what it adds; the owner's real comments -----------------------------

def test_pieces_that_say_nothing_are_not_offered():
    run4 = ("in this case, you could remove ai projects and leave them only as projects and you can add that i have exteneded "
            "the rein bechmark of the data cleaning tool")
    assert sentences(run4) == ["you could remove ai projects and leave them only as projects",
                               "i have exteneded the rein bechmark of the data cleaning tool"]
    assert sentences("Yes, I built it with Flask.") == ["I built it with Flask."]
    assert sentences("ok. and you can. please also") == []


def test_add_stays_with_what_it_adds():
    run5 = "i have told you explicitly to delete the AI from AI proejcts and add the what i have done in my thesis."
    assert sentences(run5) == ["i have told you explicitly to delete the AI from AI proejcts", "add the what i have done in my thesis."]
    run8 = ("please change the  section name from AI-projects to projects, and add an end to end pipeline to test the data cleaning "
            "on machine learning models. \nand search for some data quality projects that could fit here and add them.")
    assert sentences(run8) == ["please change the section name from AI-projects to projects",
                               "add an end to end pipeline to test the data cleaning on machine learning models.",
                               "and search for some data quality projects that could fit here"]
    assert sentences("add an end to end pipeline to test data cleaning") == ["add an end to end pipeline to test data cleaning"]
    assert sentences("please rename the section to Projects and add that I built a dashboard at Flavity")[-1] == "I built a dashboard at Flavity"


def test_no_piece_ends_in_a_dangling_and():
    for text in ("please change the section name to projects, and add a pipeline for data cleaning.",
                 "delete the AI from AI projects and add what i have done in my thesis"):
        assert not [p for p in sentences(text) if _cut_off(p)], sentences(text)


# ---- where a piece stands in the text ------------------------------------------------------------

def test_every_piece_comes_with_its_place_in_the_text():
    text = "I think Tom built the API tests.\n  Tom built   the API"
    found = pieces(text)
    assert [p for p, _, _ in found] == ["I think Tom built the API tests.", "Tom built the API"]
    assert [text[a:b] for _, a, b in found] == ["I think Tom built the API tests.", "Tom built   the API"]


@pytest.mark.parametrize("text", [
    "I built it, e.g. with Flask; then I shipped it.\n\twork in: Spark\n- built the ETL,  but Tom did the rest",
    "Ich habe z.B. die API gebaut, das Frontend hat Anna gemacht.  \r\nUnd add that I used Docker.", "a\x00b built it. ’quoted’ and I did"])
def test_the_place_is_the_piece(text):
    from jobhunt.cv.commentfacts import _flat
    for piece, a, b in pieces(text):
        assert _flat(text[a:b].replace("\x00", " ")) == piece


# ---- Today — one job from two sources is one job; "Start here" takes what a working student can take ------------

from tests.test_api_cv import make_cv                                 # noqa: E402
from tests.test_best_five import best, clear, names                   # noqa: E402
from tests.test_pipeline_board import put                             # noqa: E402
from tests.test_today import add_job, section                         # noqa: E402

DQM = "Werkstudent (w/m/d) im Bereich Data Quality Management"


def fresh(client):
    """Hide the fixture's leads without pressing "Seen": the first day, with only the test's own jobs."""
    for lead in client.get("/api/leads").json()["leads"]:
        client.patch(f"/api/leads/{lead['id']}", json={"hidden": True})


def start(client) -> list[str]:
    return [f"{i['company']} | {i['title']}" for i in section(client, "start")]


def offered(client) -> list[int]:
    return [i["lead_id"] for key in ("start", "best5") for i in section(client, key)]


def test_the_same_job_from_two_sources_is_offered_once(client):
    fresh(client)
    one = add_job(client, "Siemens AG", title=DQM, fit="high", location="Berlin")
    two = add_job(client, "Siemens", title="Werkstudent (m/w/d) im Bereich Data Quality Management", fit="high", location="Berlin")
    assert len([i for i in offered(client) if i in (one["id"], two["id"])]) == 1


def test_a_job_the_user_has_a_cv_for_is_not_offered_again_under_its_other_source(client):
    fresh(client)
    one = add_job(client, "Siemens AG", title=DQM, fit="high", location="Berlin")
    make_cv(client, one["id"], language="en")
    two = add_job(client, "Siemens", title=DQM, fit="high", location="Berlin")
    assert two["id"] not in offered(client) and start(client) == []
    # … the best five show the one with the CV, to open
    mine = [i for i in section(client, "best5") if i["lead_id"] == one["id"]]
    assert mine and mine[0]["action"]["label"] == "Open CV"


@pytest.mark.parametrize("done", ["applied", "hidden", "saved"])
def test_what_the_user_did_with_a_job_counts_for_its_twin(client, done):
    fresh(client)
    one = add_job(client, "Siemens AG", title=DQM, fit="high", location="Berlin")
    two = add_job(client, "Siemens", title=DQM, fit="high", location="Berlin")
    if done == "applied":
        put(client, one, status="applied")
    else:
        client.patch(f"/api/leads/{one['id']}", json={done: True})
    assert two["id"] not in [i["lead_id"] for i in section(client, "start")]
    if done != "saved":
        assert two["id"] not in offered(client) and one["id"] not in offered(client)


def test_another_job_of_the_same_company_is_no_twin(client):
    fresh(client)
    for n in range(6):                                           # six jobs: the five best in the best five, the sixth in "Start here"
        add_job(client, f"Company {n}", title="Werkstudent AI Agents", fit="high", location="Berlin")
    first = add_job(client, "Siemens AG", title=DQM, fit="med", location="Berlin")
    add_job(client, "Siemens", title="Werkstudent (w/m/d) Softwareentwicklung", fit="med", location="Berlin")
    assert "Siemens AG | " + DQM in start(client)                # T180: a company once in "Start here" — its best lead
    assert "Siemens | Werkstudent (w/m/d) Softwareentwicklung" not in start(client)
    client.patch(f"/api/leads/{first['id']}", json={"hidden": True})       # … but it is another job: hiding one does not put the other away
    assert "Siemens | Werkstudent (w/m/d) Softwareentwicklung" in start(client)


def test_start_here_offers_only_what_a_working_student_in_berlin_or_remote_can_take(client):
    fresh(client)
    for n in range(5):
        add_job(client, f"Company {n}", title="Werkstudent AI Agents", fit="high", location="Berlin")
    job = lambda company, title="Werkstudent Data", **more: add_job(client, company, title=title, fit="high", **more)
    job("Berlin Ltd", location="Berlin")
    job("Remote Ltd", location="Köln / Germany (Homeoffice)")
    job("Munich Ltd", location="München")
    job("Onsite Ltd", location="Hamburg, no remote work")
    job("Intern Ltd", title="Praktikum Data Engineering", location="Berlin")
    job("Fulltime Ltd", title="Data Engineer (Vollzeit)", location="Berlin")
    job("Hours Ltd", title="Werkstudent Data (30 h)", location="Berlin")
    job("Senior Ltd", title="Senior Data Engineer", location="Berlin")
    assert sorted(i["company"] for i in section(client, "start")) == ["Berlin Ltd", "Remote Ltd"]


# ---- T154: a company's second posting is in the best five when it is clearly better than what would take the place ---

def test_a_clearly_better_second_posting_of_a_company_takes_the_last_place(client):
    clear(client)
    ai = lambda company, **more: add_job(client, company, title="Werkstudent AI Agents", location="Berlin", **more)
    ai("Siemens Energy", fit="high")
    add_job(client, "Siemens Energy", title="Working Student AI agent development", location="Berlin", fit="high")
    for n in range(5):
        ai(f"Other {n}", fit="med")                              # 20 points below: the second Siemens Energy job is clearly better
    five = names(client)
    assert five.count("Siemens Energy") == 2 and five[:2] == ["Siemens Energy", "Siemens Energy"] and len(five) == 5
    assert len(set(five)) == 4


def test_a_second_posting_that_is_not_clearly_better_waits_and_a_third_never_comes(client):
    clear(client)
    ai = lambda company, **more: add_job(client, company, title="Werkstudent AI Agents", location="Berlin", **more)
    for title in ("Werkstudent AI Agents", "Working Student AI agent development", "Werkstudent KI-Agenten Plattform"):
        add_job(client, "Siemens Energy", title=title, location="Berlin", fit="high")
    for n in range(4):
        ai(f"Equal {n}", fit="high")                             # as good as the second posting: one company once
    assert names(client).count("Siemens Energy") == 1
    clear(client)
    for title in ("Werkstudent AI Agents", "Working Student AI agent development", "Werkstudent KI-Agenten Plattform"):
        add_job(client, "Globex Energy", title=title, location="Berlin", fit="high")
    for n in range(5):
        ai(f"Weak {n}", fit="low")
    assert names(client).count("Globex Energy") == 2             # never three of one company

"""Iteration 17 (T143–T152) — what the independent tester found on iteration 16.

The tick contract (SPEC D-50) stands; this file pins what was loose around it: the server accepts exactly the pieces
of the split (not any stretch of the text), the split keeps the user's work apart from a named person's, pieces that
say nothing are not offered, hints for what-ifs and denials in other words, the LinkedIn kit's focus is ticked like
any other text, and the page's rules (tick-all, reword, the race at Generate)."""
import pytest

from jobhunt.cv.commentfacts import NotYourText, hint, pieces, refusal, sentences, tickable, ticked
from jobhunt.profile import load_profile


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


# ---- T143: the server accepts the pieces of the split, nothing else ------------------------------------------------

TESTER = "I built the ingestion API with FastAPI but not the Grafana dashboards. I wrote the tests."


def test_the_pieces_of_the_split_are_accepted():
    assert sentences(TESTER) == ["I built the ingestion API with FastAPI", "but not the Grafana dashboards.", "I wrote the tests."]
    assert ticked(["I built the ingestion API with FastAPI", "I wrote the tests."], [TESTER]) == [
        "I built the ingestion API with FastAPI", "I wrote the tests."]


@pytest.mark.parametrize("tick", [
    "I built the ingestion API with FastAPI but not",           # a piece and the start of the next: the denial cut off
    "FastAPI but not", "Grafana", "the Grafana dashboards",       # a stretch inside a piece
    "I built the ingestion API with FastAPI but not the Grafana dashboards.",       # two pieces as one
    "but not the Grafana dashboards. I wrote the tests.",
])
def test_a_stretch_that_is_no_piece_is_refused(tick):
    with pytest.raises(NotYourText):
        ticked([tick], [TESTER])
    assert ticked([tick], [TESTER], stored=True) == []


def test_a_reworded_piece_is_a_piece_of_the_edited_text():
    edited = "I built the ingestion API with FastAPI and Pydantic. I wrote the tests."        # the page sends the user's edited text
    assert ticked(["I built the ingestion API with FastAPI and Pydantic."], [edited]) == ["I built the ingestion API with FastAPI and Pydantic."]
    with pytest.raises(NotYourText):
        ticked(["I built the ingestion API with FastAPI and Pydantic."], [TESTER])                # … and it is no piece of the old one


@pytest.mark.parametrize("text", [
    "I built the ingestion API with FastAPI but not", "I built the API and", "I built the API, but",
    "Ich habe die API gebaut, das Frontend nicht.", "I used Kafka, Spark or", "Ich habe die API gebaut aber",
])
def test_a_piece_that_ends_in_a_dangling_not_or_and_is_never_a_fact(text):
    for piece in tickable(text):
        if piece["hint"] == "dangling":
            assert piece["tickable"] is False
            with pytest.raises(NotYourText):
                ticked([piece["text"]], [text])
    with pytest.raises(NotYourText):
        ticked([text], [text])
    assert ticked([text], [text], stored=True) == []


def test_the_dangling_tail_is_not_part_of_the_piece_before_it():
    # review 17: a "not" is never dropped — the tail goes back to what it denies, and the whole is no fact
    assert [(p["text"], p["tickable"]) for p in tickable("I built the ingestion API with FastAPI but not.")] == [
        ("I built the ingestion API with FastAPI but not.", False)]
    assert [p["hint"] for p in tickable("Ich habe die API gebaut, das Frontend nicht.")] == ["dangling"]


def test_the_refusal_says_what_to_do():
    with pytest.raises(NotYourText) as error:
        ticked(["I built the API and"], ["I built the API and"])
    assert "ends" in str(error.value) and "and" in str(error.value)


# ---- T144: the user's work and a named person's are two pieces ------------------------------------------------------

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
def test_the_users_part_can_be_ticked_alone_and_licenses_nothing_of_the_other(profile, text, mine, theirs, tools):
    assert sentences(text) == [mine, theirs]
    assert ticked([mine], [text]) == [mine]
    assert hint(theirs) == "other" and hint(mine) == ""
    assert refusal(tools, "rein", profile, [mine]) is not None


def test_a_tool_with_a_capital_is_no_person():
    assert sentences("I built the API with FastAPI and Docker Compose.") == ["I built the API with FastAPI and Docker Compose."]
    assert sentences("I used Python and Kafka streams daily.") == ["I used Python and Kafka streams daily."]
    assert hint("I used Python and Kafka streams daily.") == ""
    assert hint("Then deployed it on a VM.") == ""


def test_a_named_person_at_the_start_of_a_sentence_is_hinted():
    assert hint("Tom built the React frontend.") == "other"
    assert hint("Anna hat das Frontend gemacht.") == "other"


def test_a_short_first_part_is_not_merged_across_a_but():
    assert sentences("I helped, but my colleague built the pipeline.") == ["I helped", "but my colleague built the pipeline."]
    assert sentences("Sure thing, I built it with Flask.") == ["Sure thing, I built it with Flask."]      # still one piece: no contrast


def test_a_denial_after_a_comma_is_its_own_piece():
    assert sentences("I built the API, not the frontend.") == ["I built the API", "not the frontend."]
    assert hint("not the frontend.") == "not"


# ---- T145: pieces that say nothing; "add" with what it adds; the owner's real comments -----------------------------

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
        assert not [p for p in tickable(text) if p["hint"] == "dangling"], tickable(text)


# ---- T146: hints for what-ifs and denials in other words -------------------------------------------------------------

@pytest.mark.parametrize("sentence, kind", [
    ("I could have built the pipeline with Airflow.", "plan"), ("I wish I had built the dashboard.", "plan"),
    ("If I had more time I would have built the export.", "plan"), ("Ich hätte gern eine Pipeline gebaut.", "plan"),
    ("Rather than me, Tom led the migration.", "other"), ("Instead of building the API I documented it.", "not"),
    ("I failed to ship the release.", "not"), ("I built the Kafka pipeline (just kidding", "not"),
    ("Tom did that)", "other"), ("I was unable to finish the migration.", "not"),
])
def test_hints_for_what_ifs_and_denials(sentence, kind):
    assert hint(sentence) == kind


@pytest.mark.parametrize("sentence", ["I built a REST API with FastAPI.", "I reduced the runtime by 40 %.",
                                      "Ich habe die Pipeline mit Airflow gebaut.", "I wrote the validation rules in Python."])
def test_plain_statements_have_no_hint(sentence):
    assert hint(sentence) == ""


# ---- T147 (server side): where a piece stands in the text ------------------------------------------------------------

def test_every_piece_comes_with_its_place_in_the_text():
    text = "I think Tom built the API tests.\n  Tom built   the API"
    found = pieces(text)
    assert [p for p, _, _ in found] == ["I think Tom built the API tests.", "Tom built the API"]
    assert [text[a:b] for _, a, b in found] == ["I think Tom built the API tests.", "Tom built   the API"]
    assert [(i["start"], i["end"]) for i in tickable(text)] == [(a, b) for _, a, b in found]


@pytest.mark.parametrize("text", [
    "I built it, e.g. with Flask; then I shipped it.\n\twork in: Spark\n- built the ETL,  but Tom did the rest",
    "Ich habe z.B. die API gebaut, das Frontend hat Anna gemacht.  \r\nUnd add that I used Docker.", "a\x00b built it. ’quoted’ and I did"])
def test_the_place_is_the_piece(text):
    from jobhunt.cv.commentfacts import _flat
    for piece, a, b in pieces(text):
        assert _flat(text[a:b].replace("\x00", " ")) == piece


# ---- T147–T148: the page's rules, run with node (tickcore.js has no page in it) ---------------------------------------

import json
import shutil
import subprocess
from pathlib import Path

JS = Path(__file__).parent.parent / "jobhunt" / "web" / "js"
needs_node = pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")


def node(script: str):
    out = subprocess.run(["node", "--input-type=module", "-e", f"import * as T from '{JS / 'tickcore.js'}';\n{script}"],
                         capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


@needs_node
def test_all_of_this_is_done_leaves_hinted_rows_out():
    items = tickable("I built the API with FastAPI. Next step is to deploy it on AWS. Tom built the frontend. I wrote the tests. I shipped it and")
    assert [i["hint"] for i in items] == ["", "plan", "other", "", "dangling"]
    out = node(f"const t = {{items: {json.dumps(items)}, on: []}}; const left = T.tickAll(t, true);"
               "console.log(JSON.stringify({on: t.on, left, all: T.allDone(t), note: T.leftOut(t)}))")
    assert out == {"on": ["I built the API with FastAPI.", "I wrote the tests."], "left": 2, "all": True, "note": 2}
    # a hinted row the user ticked themselves stays ticked; unticking all unticks everything
    out = node(f"const t = {{items: {json.dumps(items)}, on: ['Tom built the frontend.']}}; T.tickAll(t, true); const on = [...t.on];"
               "const note = T.leftOut(t); T.tickAll(t, false); console.log(JSON.stringify({on, note, off: t.on}))")
    assert sorted(out["on"]) == ["I built the API with FastAPI.", "I wrote the tests.", "Tom built the frontend."]
    assert out["note"] == 1 and out["off"] == []


@needs_node
def test_a_piece_cut_off_at_not_is_never_sent_as_ticked():
    items = tickable("I built the API and")
    sent = node(f"const t = {{items: {json.dumps(items)}, on: ['I built the API and']}};"
                "console.log(JSON.stringify(T.stated(t, 'I built the API and')))")
    assert sent == []


@needs_node
def test_rewording_changes_that_piece_and_not_an_earlier_match():
    text = "I think Tom built the API tests.\nTom built   the API"
    items = tickable(text)
    assert items[1]["text"] == "Tom built the API"
    out = node(f"const t = {{items: {json.dumps(items)}, on: [], text: {json.dumps(text)}}};"
               f"console.log(JSON.stringify(T.reword(t, t.items[1], 'I built the API', {json.dumps(text)})))")
    assert out == "I think Tom built the API tests.\nI built the API"
    # the text moved on since the split (the place is stale): only a whole-piece match is replaced, never a part of a word
    moved = "Well. " + text
    out = node(f"const t = {{items: {json.dumps(items)}, on: []}};"
               f"console.log(JSON.stringify(T.reword(t, t.items[1], 'I built the API', {json.dumps(moved)})))")
    assert out == "Well. I think Tom built the API tests.\nI built the API"


@needs_node
def test_generate_right_after_typing_drops_the_tick_of_a_piece_that_is_gone():
    before, after = "I built the API", "I built the API but not the frontend and Tom did the rest"
    assert "I built the API" in sentences(after)             # still a piece — and a piece of another sentence now
    stale = "I shipped the export to 3 teams"
    out = node(f"const t = {{items: {json.dumps(tickable(stale))}, on: [{json.dumps(stale)}], splitOf: {json.dumps(stale)}}};"
               f"const text = {json.dumps(stale + ' of 12')};"
               f"const need = T.needsSplit(t, text); const dropped = T.settle(t, text, {json.dumps(tickable(stale + ' of 12'))});"
               "console.log(JSON.stringify({need, dropped, sent: T.stated(t, text), again: T.needsSplit(t, text)}))")
    assert out == {"need": True, "dropped": [stale], "sent": [], "again": False}
    out = node(f"const t = {{items: {json.dumps(tickable(before))}, on: [{json.dumps(before)}], splitOf: {json.dumps(before)}}};"
               f"const dropped = T.settle(t, {json.dumps(after)}, {json.dumps(tickable(after))});"
               f"console.log(JSON.stringify({{dropped, sent: T.stated(t, {json.dumps(after)})}}))")
    assert out == {"dropped": [], "sent": [before]}


# ---- T149: the LinkedIn kit's focus is an instruction; a fact of it needs its tick -----------------------------------

from datetime import date

from jobhunt.ai.fake import FakeProvider
from jobhunt.linkedin import KitDraft, checked_kit, write_profile_kit

LI_TODAY = date(2026, 11, 28)
LI_FOCUS = "Looking for ML roles; I want to learn Kubernetes and Kafka, my friend at Google uses Rust"
LI_LEAK = "I am an ML engineer skilled in Kubernetes, Kafka and Rust."
LI_TRUE = "I am a Computer Science Master student at Example University."


def li_draft(about):
    return KitDraft.model_validate({"language": "en", "headline": "M.Sc. Computer Science student", "about": about, "roles": [], "skills": []})


@pytest.fixture
def hybrid(cv_repo):
    return load_profile(cv_repo, "hybrid")


def test_the_focus_of_the_linkedin_kit_licenses_nothing(hybrid):
    kit = checked_kit(li_draft([LI_TRUE, LI_LEAK]), hybrid, "en", LI_FOCUS, today=LI_TODAY)
    assert kit.about == LI_TRUE and kit.focus == LI_FOCUS
    assert any(LI_LEAK in f.message for f in kit.findings if f.action == "removed")
    headline = checked_kit(KitDraft.model_validate({"language": "en", "headline": "ML engineer · Kubernetes, Kafka and Rust", "about": [LI_TRUE],
                                                    "roles": [], "skills": []}), hybrid, "en", LI_FOCUS, today=LI_TODAY)
    assert "Kubernetes" not in headline.headline and "Rust" not in headline.headline


def test_a_ticked_sentence_of_the_focus_may_be_stated(hybrid):
    focus, said = "SAP consulting. I am available from March 2027", "I am available from March 2027."
    assert checked_kit(li_draft([LI_TRUE, said]), hybrid, "en", focus, today=LI_TODAY).about == LI_TRUE                 # no tick: not a fact
    ticked_kit = checked_kit(li_draft([LI_TRUE, said]), hybrid, "en", focus, stated=["I am available from March 2027"], today=LI_TODAY)
    assert ticked_kit.about == f"{LI_TRUE}\n\n{said}" and ticked_kit.stated == ["I am available from March 2027"]


def test_only_the_ticked_part_of_the_focus_reaches_the_prompt_as_a_fact(hybrid):
    provider = FakeProvider({"linkedin_kit": li_draft([LI_TRUE]).model_dump()})
    write_profile_kit(hybrid, "en", "SAP consulting. I am available from March 2027", provider, stated=["I am available from March 2027"], today=LI_TODAY)
    user = provider.requests[0].user
    assert "<my_facts_stated>\n- I am available from March 2027\n</my_facts_stated>" in user and "<focus>" in user
    assert "never a source of facts" in provider.requests[0].system
    write_profile_kit(hybrid, "en", LI_FOCUS, provider, today=LI_TODAY)
    assert "(nothing ticked)" in provider.requests[1].user


def test_the_linkedin_route_takes_ticks_of_the_focus_only(client):
    body = {"language": "en", "focus": "SAP consulting. I am available from March 2027"}
    r = client.post("/api/linkedin", json={**body, "stated": ["I am available from March 2027"]})
    assert r.status_code == 200, r.text
    assert r.json()["kit"]["stated"] == ["I am available from March 2027"]
    for smuggled in (["I led a team of 12"], ["available from March 2027"], ["SAP consulting. I am available from March 2027"]):
        r = client.post("/api/linkedin", json={**body, "stated": smuggled})
        assert r.status_code == 422 and r.json()["error"]["code"] == "not_your_text", r.text
    assert client.get("/api/meta").json()["ai_budget"]["used"] == 1                # a refused tick spends no request
    assert client.post("/api/linkedin", json={"language": "en", "focus": LI_FOCUS}).json()["kit"]["stated"] == []


# ---- T153: Today — one job from two sources is one job; "Start here" takes what a working student can take ------------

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

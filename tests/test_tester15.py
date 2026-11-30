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


# ---- 4: a language that is refused is not asked for ----------------------------------------------------------------

from jobhunt.language import asked_in_comment, resolve, unclear_request      # noqa: E402


@pytest.mark.parametrize("comment", [
    "dont write it in german", "I dont want it in German", "skip the German version", "German? no, English",
    "don't write it in German", "do not write it in german", "not in German please", "no German version", "bitte nicht auf Deutsch",
    "kein deutscher Lebenslauf", "never in German", "I do not want a German CV", "please avoid a German CV", "not German",
    "make it English, not German", "instead of German, use English", "English please, but keep German job titles", "in English pls",
    "in english plz", "English, not German", "use English instead of German", "rather than German, make it English",
    "auf Englisch, nicht auf Deutsch", "English version, not the German version",
])
def test_a_refused_german_is_english(comment):
    assert asked_in_comment(comment) == "en", comment
    assert unclear_request(comment) is None, comment
    assert resolve("auto", comment=comment, posting_language="de").language == "en"


@pytest.mark.parametrize("comment", ["dont write it in english", "not in English, please", "Deutsch, nicht Englisch", "skip the English version",
                                     "make it German, not English", "English? nein, Deutsch"])
def test_a_refused_english_is_german(comment):
    assert asked_in_comment(comment) == "de", comment
    assert resolve("auto", comment=comment, posting_language="en").language == "de"


@pytest.mark.parametrize("comment", ["I speak no German", "not fluent in German", "my German is not good", "I have no English certificate",
                                     "the posting is not in German", "do not mention my German level"])
def test_a_denial_about_a_language_skill_asks_for_nothing(comment):
    assert asked_in_comment(comment) is None, comment


# ---- 5: one fact twice in one entry, and the same text twice in "New from your comment" -------------------------------

from jobhunt.cv.commentfacts import adopt      # noqa: E402
from jobhunt.cv.draft import ProposedBullet      # noqa: E402
from tests.test_api_cv import make_cv      # noqa: E402
from tests.test_api_leads import lead_of      # noqa: E402
from tests.test_profile import BSC      # noqa: E402

LLAMAS = "I have painted zebra crossings for 30 llamas"


def test_the_same_sentence_again_is_the_fact_already_there(profile):
    first = "Painted zebra crossings for 30 llamas."
    known = profile.with_bullets([(ACME, first)])
    [old] = [b for b in known.bullets.values() if b.origin == "comment"]
    said = [LLAMAS, "I painted 30 zebra crossings for llamas"]
    for entry_id, text in ((BSC, first), (ACME, "Painted zebra crossings for 30 llamas"), (BSC, "painted  zebra crossings for 30 llamas.")):
        ids, accepted, refused = adopt([ProposedBullet(id="new-1", entry_id=entry_id, text=text)], known, said)
        assert (ids, accepted, refused) == ({"new-1": old.id}, [], []), text
    # … another wording is another proposal: the newer one may be the better one
    for text, comment in (("Painted zebra crossings for 30 llamas in Python.", LLAMAS + " in Python"), ("Painted 30 zebra crossings for llamas.", said[1])):
        ids, accepted, _ = adopt([ProposedBullet(id="new-1", entry_id=ACME, text=text)], known, [comment])
        assert len(accepted) == 1 and ids["new-1"] != old.id


def chain(client, deps):
    counted(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment=LLAMAS, language="en")
    v2 = make_cv(client, lead_id, comment="I painted zebra crossings for 30 llamas in Python", language="en", parent_version_id=v1["id"])
    return lead_id, v1, v2


def test_one_fact_twice_from_two_comments_is_said_and_one_click_keeps_one(client, deps, cv_repo):
    lead_id, v1, v2 = chain(client, deps)
    old, new = v1["outcome"]["proposed"][0], [p for p in v2["outcome"]["proposed"] if "Python" in p["text"]][0]
    assert len(v2["outcome"]["proposed"]) == 2
    [twice] = v2["duplicates"]
    assert twice["kind"] == "comment" and twice["either"] is True
    assert {twice["bullet_id"], twice["project_bullet_id"]} == {old["bullet_id"], new["bullet_id"]}
    before, spent = bank_bytes(cv_repo), deps.budget.usage()["used"]
    r = client.post(f"/api/cv-versions/{v2['id']}/duplicates/drop", json={"bullet_id": old["bullet_id"]})      # keep the newer one
    assert r.status_code == 200, r.text
    v3 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    printed = [b["text"] for e in v3["draft"]["entries"] for b in e["bullets"]]
    assert new["text"] in printed and old["text"] not in printed
    assert [p["bullet_id"] for p in v3["outcome"]["proposed"]] == [new["bullet_id"]]          # one "Add to bank"
    assert v3["duplicates"] == [] and v3["guard"]["ok"]
    assert deps.budget.usage()["used"] == spent and bank_bytes(cv_repo) == before
    v4 = make_cv(client, lead_id, comment="shorter summary", language="en", parent_version_id=v3["id"])
    assert [p["bullet_id"] for p in v4["outcome"]["proposed"]] == [new["bullet_id"]]          # it does not come back


def test_the_other_one_of_the_two_can_be_kept_as_well(client, deps):
    _, v1, v2 = chain(client, deps)
    old, new = v1["outcome"]["proposed"][0], [p for p in v2["outcome"]["proposed"] if "Python" in p["text"]][0]
    r = client.post(f"/api/cv-versions/{v2['id']}/duplicates/drop", json={"bullet_id": new["bullet_id"]})
    v3 = client.get(f"/api/cv-versions/{r.json()['version_id']}").json()
    assert [p["bullet_id"] for p in v3["outcome"]["proposed"]] == [old["bullet_id"]] and v3["duplicates"] == []


def test_a_comment_fact_that_repeats_a_bank_bullet_of_its_entry(profile):
    from jobhunt.projects import duplicates
    entry = profile.entry(ACME)
    bank_bullet = entry.bullets[0]
    again = bank_bullet.text.rstrip(".") + "."
    known = profile.with_bullets([(ACME, "Again: " + again)])
    [fact] = [b for b in known.bullets.values() if b.origin == "comment"]
    draft = {"entries": [{"entry_id": ACME, "bullets": [{"source_id": bank_bullet.id, "text": bank_bullet.text},
                                                         {"source_id": fact.id, "text": fact.text}]}]}
    [twice] = duplicates(draft, [{"bullet_id": fact.id, "entry_id": ACME, "text": fact.text}], known)
    assert twice["kind"] == "entry" and twice["either"] is False
    assert (twice["bullet_id"], twice["project_bullet_id"]) == (fact.id, bank_bullet.id)


def test_new_from_your_comment_lists_a_text_once(client, deps):
    """A stored version of before: the same sentence proposed under two entries of the chain."""
    import json
    lead_id, v1, _ = chain(client, deps)
    fact = v1["outcome"]["proposed"][0]
    with deps.store._tx() as db:
        outcome = json.loads(db.execute("SELECT outcome FROM cv_versions WHERE id=?", (v1["id"],)).fetchone()["outcome"])
        outcome["proposed"].append({**outcome["proposed"][0], "bullet_id": "other-entry-" + fact["bullet_id"], "entry_id": BSC, "used": False})
        db.execute("UPDATE cv_versions SET outcome=? WHERE id=?", (json.dumps(outcome), v1["id"]))
    shown = client.get(f"/api/cv-versions/{v1['id']}").json()["outcome"]["proposed"]
    assert [p["text"] for p in shown] == [fact["text"]] and shown[0]["bullet_id"] == fact["bullet_id"] and shown[0]["used"] is True


# ---- 6: follow-ups -------------------------------------------------------------------------------------------------

from tests.test_applications import MUELLER      # noqa: E402
from tests.test_pipeline_board import at, board, events, put      # noqa: E402
from tests.test_today import line      # noqa: E402


def test_the_follow_up_is_a_week_after_the_day_it_was_sent(client, clock):
    """Marked applied on 2026-11-28 for an application sent on the 18th: the follow-up was set to 5 December."""
    lead = lead_of(client, MUELLER)
    application = put(client, lead, status="applied", applied_on="2026-11-18")["application"]
    assert (application["applied_on"], application["follow_up_on"]) == ("2026-11-18", "2026-11-25")
    due = line(client, "follow_ups", MUELLER)
    assert due and "follow-up was due on 2026-11-25" in due["detail"]
    other = lead_of(client, "Northwind AG")
    assert put(client, other, status="applied")["application"]["follow_up_on"] == "2026-12-05"          # today + 7, as before
    # the day is corrected: the follow-up the app set moves with it (review 15); one the user set would stay
    assert put(client, lead, status="interview", applied_on="2026-11-10")["application"]["follow_up_on"] == "2026-11-17"


def test_the_users_own_date_edits_do_not_end_the_quiet_week(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied", follow_up_on="")
    at(clock, 2026, 12, 6)
    assert board(client)[MUELLER]["nudge"] == 7
    put(client, lead, follow_up_on="2026-12-20")                 # planned: no reminder
    assert board(client)[MUELLER]["nudge"] is None
    put(client, lead, follow_up_on="")                           # … cleared again: an edit of today is no reply
    assert ("follow_up", "2026-12-20 → none") in events(client, lead)
    assert board(client)[MUELLER]["nudge"] == 7 and line(client, "follow_ups", MUELLER)
    put(client, lead, applied_on="2026-11-27")
    assert board(client)[MUELLER]["nudge"] == 7
    put(client, lead, notes="They wrote: an answer comes next week")            # news from the company
    assert board(client)[MUELLER]["nudge"] is None


def test_marking_an_old_application_applied_today_is_no_news(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied", applied_on="2026-11-10", follow_up_on="")
    assert board(client)[MUELLER]["nudge"] == 14 and board(client)[MUELLER]["days_since_applied"] == 18
    put(client, lead, status="interview")                        # a status away from applied ends it
    assert board(client)[MUELLER]["nudge"] is None


def test_done_plus_seven_on_the_follow_up_line(client, clock):
    lead = lead_of(client, MUELLER)
    put(client, lead, status="applied")                          # follow-up on 2026-12-05
    at(clock, 2026, 12, 6)
    due = line(client, "follow_ups", MUELLER)
    assert due["second"] == {"label": "Done · +7", "path": f"/leads/{lead['id']}/application/followed-up"}
    r = client.post(f"/api/leads/{lead['id']}/application/followed-up", json={})
    assert r.status_code == 200, r.text
    assert r.json()["application"]["follow_up_on"] == "2026-12-13"
    assert line(client, "follow_ups", MUELLER) is None and board(client)[MUELLER]["nudge"] is None
    assert ("followed_up", "next follow-up on 2026-12-13") in events(client, lead)
    assert all(i.get("second") is None for s in client.get("/api/today").json()["sections"] if s["key"] != "follow_ups" for i in s["items"])
    # only for an application that is open, with the app's header, and for a lead there is
    assert client.post(f"/api/leads/{lead_of(client, 'Northwind AG')['id']}/application/followed-up", json={}).status_code == 409
    assert client.post("/api/leads/99999/application/followed-up", json={}).status_code == 404
    assert client.post(f"/api/leads/{lead['id']}/application/followed-up", json={}, headers={"Origin": "http://evil.example"}).status_code == 403


# ---- 8: minor ---------------------------------------------------------------------------------------------------------

def test_the_reply_rate_counts_the_category_of_the_cv_that_was_saved(client, clock):
    rates = lambda: {r["category"]: r["sent"] for r in client.get("/api/applications").json()["reply_rates"]}
    start = rates()
    lead = lead_of(client, "Northwind AG")
    sent = make_cv(client, lead["id"], category="business", language="en")
    assert client.post(f"/api/cv-versions/{sent['id']}/save", json={}).status_code == 200
    make_cv(client, lead["id"], category="hybrid", language="en")               # tried afterwards, never saved
    put(client, lead, status="applied")
    now = rates()
    assert now["business"] == start.get("business", 0) + 1 and now.get("hybrid", 0) == start.get("hybrid", 0)


def test_the_cv_prep_checks_the_questions_too(profile):
    from jobhunt.ai.fake import FakeProvider
    from jobhunt.prep import cv_prep
    from tests.test_cv_prep import LEAD, LINES, story
    provider = FakeProvider({"cv_prep": {"stories": [
        story("a#1", question="You cut costs by 73% with Terraform — how?"), story("b#2", follow_up="Why did 4000 users leave?"), story("c#3")]}})
    sheet, _ = cv_prep(LEAD, "We hire a working student.", profile, LINES, provider, language="en")
    assert {"73%", "Terraform"} <= set(sheet.stories[0].unverified) and "4000" in sheet.stories[1].unverified
    assert sheet.stories[2].unverified == []


@pytest.mark.parametrize("said, text", [
    ("I compared Great Expectations, HoloClean and Raha", "Compared three tools: Great Expectations, HoloClean and Raha."),
    ("I used Python, SQL, Docker and Airflow", "Used four tools: Python, SQL, Docker and Airflow."),
    ("I used Python and SQL", "Used two tools: Python and SQL."),
    ("Ich habe Python, SQL und Docker verwendet.", "Drei Tools verwendet: Python, SQL und Docker."),
])
def test_a_number_word_that_counts_what_the_user_listed_is_theirs(profile, said, text):
    assert [w for w in added_words(text, [said], profile) if w.casefold() not in ("tools",)] == [], added_words(text, [said], profile)


def test_a_number_word_that_counts_nothing_listed_stays_marked(profile):
    assert "five" in added_words("Compared five tools: Great Expectations, HoloClean and Raha.", ["I compared Great Expectations, HoloClean and Raha"], profile)
    assert "three" in added_words("Led three teams.", ["I built a dashboard"], profile)


def test_the_panel_is_told_when_you_said_states_nothing(client, deps):
    counted(deps)
    lead_id = northwind(client)
    draft = draft_of(client, lead_id, said="I built a dbt pipeline with Great Expectations checks")
    assert draft["nothing_stated"] is False
    edited = client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "said": "TODO: dbt pipeline with Great Expectations checks"})
    assert edited.json()["draft"]["nothing_stated"] is True
    empty = client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "said": ""}).json()["draft"]
    assert empty["nothing_stated"] is False and empty["added"]                     # nothing written is its own message

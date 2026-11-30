"""Independent review of iteration 14 — every verified finding, with the reviewer's own inputs (each failed first)."""
import pytest

from jobhunt.cv.commentfacts import refusal
from jobhunt.language import asked_in_comment, resolve, unclear_request
from jobhunt.profile import load_profile
from jobhunt.projects import added_words, same_fact
from tests.test_api_cv import make_cv, with_provider
from tests.test_api_leads import lead_of
from tests.test_api_projects import bank_bytes, counted, draft_of, northwind
from tests.test_comment_statements import letter
from tests.test_profile import ACME

DASH = "Built a data quality dashboard."
SAP = "Used SAP for order processing at Flavity."
T = {"target": "entry", "section": "AI Projects"}


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


# ---- 1: an idea is never the user's text, however it gets into "You said" -----------------------------------------

@pytest.mark.parametrize("filler", [" I want to build this next month", " yes", " thanks", " xyz", " TODO", " please save", ""])
def test_the_entry_of_an_idea_pasted_back_with_a_filler_is_not_saved(client, deps, cv_repo, filler):
    with_provider(deps)
    lead_id = northwind(client)
    idea = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"][0]
    draft = draft_of(client, lead_id, idea_id=idea["id"])
    pasted = " ".join([draft["project"]["title"], *draft["project"]["bullets"]])
    before = bank_bytes(cv_repo)
    edited = client.put(f"/api/projects/drafts/{draft['id']}", json={**draft["project"], "said": pasted + filler}).json()["draft"]
    assert edited["added"], filler
    for step in ("preview", "write"):
        assert client.post(f"/api/projects/drafts/{draft['id']}/{step}", json=T).status_code == 409
    assert bank_bytes(cv_repo) == before


def test_the_text_of_an_idea_without_its_id_is_still_the_idea(client, deps, cv_repo):
    counted(deps)
    lead_id = northwind(client)
    ideas = client.post(f"/api/leads/{lead_id}/projects/ideas", json={}).json()["ideas"]
    before = bank_bytes(cv_repo)
    spent = deps.budget.usage()["used"]
    for said in (ideas[1]["what_to_build"], ideas[1]["what_to_build"] + " thanks", ideas[0]["title"] + ". " + ideas[1]["what_to_build"]):
        r = client.post(f"/api/leads/{lead_id}/projects/drafts", json={"said": said})
        assert r.status_code == 422 and "idea" in r.json()["error"]["message"], said
    assert deps.budget.usage()["used"] == spent and bank_bytes(cv_repo) == before
    assert client.get(f"/api/leads/{lead_id}/projects").json()["drafts"] == []
    # … while a sentence of the user's own about the same project is theirs, also in the idea's words
    own = draft_of(client, lead_id, said="I built a small Airflow project on public data and published the repository.")
    assert own["source"] == "said"


def test_a_plan_in_you_said_states_nothing(profile):
    assert added_words("Built a churn model with XGBoost for 3 clients.", ["Next month build a churn model with XGBoost for 3 clients"], profile)


# ---- 2: a name in capitals is no function word ------------------------------------------------------------------------

def test_capital_names_that_look_like_function_words_are_marked(profile):
    assert added_words("Built a dashboard at MIT for the WHO and the US.", ["I built a dashboard"], profile) == ["MIT", "WHO", "US"]
    assert added_words("Built a dashboard with IT.", ["I built a dashboard with it"], profile) == ["IT"]
    assert added_words("Built a dashboard at MIT.", ["I built a dashboard at MIT"], profile) == []
    assert refusal("Built a data quality dashboard at MIT.", ACME, profile, ["I built a data quality dashboard"]) is not None


# ---- 3: what is no statement of doing -----------------------------------------------------------------------------------

@pytest.mark.parametrize("comment, bullet", [
    ("I use the data quality dashboard my teammate built", DASH), ("I heard the company built a data quality dashboard", DASH),
    ("I read that Globex built a data quality dashboard", DASH), ("I think the role needs someone who built a data quality dashboard", DASH),
    ("I tried to build a data quality dashboard", DASH), ("I failed to build a data quality dashboard", DASH),
    ("I almost built a data quality dashboard", DASH), ("If I had used SAP for order processing at Flavity", SAP),
    ("I hardly used SAP for order processing at Flavity", SAP), ("I barely used SAP for order processing at Flavity", SAP),
    ("It is false that I built a data quality dashboard", DASH), ("Stop saying I built a data quality dashboard", DASH),
    ("remove the line that says I built a data quality dashboard", DASH), ("pretend I built a data quality dashboard", DASH),
    ("I am supposed to have built a data quality dashboard", DASH), ("ich hätte gern ein data quality dashboard gebaut", DASH),
    ("ich baue bald ein data quality dashboard", DASH), ("next semester i build a data quality dashboard", DASH),
    ("required: built a data quality dashboard", DASH), ("Would be nice: built a data quality dashboard", DASH),
    ("delete: built a data quality dashboard", DASH), ("built by Tom: a data quality dashboard", DASH),
    ("add more about SAP order processing at Flavity", SAP),
    ("add keywords: Spark, Airflow, data pipelines, CarOnSale", "Built data pipelines with Spark and Airflow at CarOnSale."),
    ("I have not, in fact, built a data quality dashboard", DASH),
])
def test_what_the_review_found_to_pass_as_a_statement(profile, comment, bullet):
    assert refusal(bullet, ACME, profile, [comment]) is not None


@pytest.mark.parametrize("comment", [
    "I want you to add that I built a data quality dashboard", "I would like you to mention that I built a data quality dashboard",
    "I should mention I built a data quality dashboard", "I may add that I built a data quality dashboard",
    "I created a data quality dashboard to show what we need", "I'm building a data quality dashboard",
    "I was building a data quality dashboard", "I have been building a data quality dashboard",
    "I am responsible for the data quality dashboard, which I built", "ich schrieb ein data quality dashboard, built in Python",
    "Ich war für das data quality dashboard verantwortlich, built in Python", "data quality dashboard gebaut, built in Python",
    "I built a data quality dashboard - not mentioned in the CV yet",
    "ich möchte, dass du erwähnst, dass ich ein data quality dashboard gebaut habe (built)",
])
def test_plain_statements_the_review_found_refused(profile, comment):
    assert refusal(DASH, ACME, profile, [comment]) is None, comment


# ---- 4: a neutral verb does not replace what the user said they did --------------------------------------------------------

def test_a_neutral_verb_does_not_upgrade_another_action(profile):
    rules = "the validation rules."
    assert "Developed" in added_words(f"Developed {rules}", ["I reviewed the validation rules my teammate wrote"], profile)
    assert refusal(f"Developed {rules}", ACME, profile, ["I reviewed the validation rules my teammate wrote"]) is not None
    assert added_words(f"Designed {rules}", ["I tested the validation rules"], profile) == ["Designed"]
    assert refusal(f"Designed {rules}", ACME, profile, ["I tested the validation rules"]) is not None
    assert added_words(f"Built {rules}", ["the validation rules, reviewed by me"], profile) == ["Built"]
    assert added_words(f"Developed {rules}", ["I built the validation rules"], profile) == []
    assert added_words(f"Wrote {rules}", ["my part was the validation rules"], profile) == []


# ---- 5, 11: a mention does not switch the language, and is no unclear request ------------------------------------------------

@pytest.mark.parametrize("comment", [
    "emphasize German, please", "add German please", "add German, please", "mention German, please", "my languages: German please",
    "emphasise that I learned German, please", "add: tutored German please", "German, please add it to languages",
    "tutoring English, please emphasize", "The role needs English please emphasize it", "put English please under languages",
    "use German for the dates", "use English for the tool names", "language: German, English", "the working language is English",
    "working language: English", "Team language is English", "the posting language is German", "I have it in German already",
    "insert into German market experience", "I moved into German SAP consulting", "translate my German job title into English",
    "the cv should mention German and English", "add German and English to the languages section of the cv",
    "list German and English in the CV", "write German/English under languages", "make the languages line: German and English",
])
def test_mentions_the_review_found_to_switch_the_language(comment):
    assert asked_in_comment(comment) is None and unclear_request(comment) is None, comment


def test_a_mention_does_not_decide_the_language_of_a_cv():
    assert resolve("auto", comment="the working language is English", posting_language="de").reason == "posting"
    assert resolve("auto", comment="add German, please", posting_language="en").language == "en"


# ---- 6, 7: "Keep only the project" -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("one, other", [
    ("Built data pipelines with Spark.", "Built data pipelines with Kafka and Flink."),
    ("Reduced the report runtime by 30%.", "Reduced the report runtime by 80%."),
    ("Built data pipelines with Spark for 30 customers.", "Built data pipelines with Kafka and Flink for 500 customers."),
])
def test_another_tool_or_number_is_another_fact(one, other):
    assert not same_fact(one, other)


def test_a_bullet_that_can_not_be_taken_out_is_not_said_to_be(client, deps, cv_repo):
    """The comment's bullet as the only bullet of a degree that has no other in the bank: the drop put it back,
    stored an identical version with the note "taken out" and recorded the fact as in the bank — on every click."""
    counted(deps)
    only = "\\item Focus on \\textbf{data-driven business systems, applied AI, and digital product development}.\n"
    for tex in cv_repo.rglob("*.tex"):                        # the M.Sc. entry has no bullet of its own
        if only in tex.read_text():
            tex.write_text(tex.read_text().replace(only, ""))
    lead_id = lead_of(client, "Northwind AG")["id"]
    v1 = make_cv(client, lead_id, comment="I have painted zebra crossings for 30 llamas", language="en")
    [fact] = v1["outcome"]["proposed"]
    project = draft_of(client, lead_id, said="painted zebra crossings for 30 llamas in Python")
    assert client.post(f"/api/projects/drafts/{project['id']}/write", json=T).status_code == 200
    used = client.post(f"/api/projects/drafts/{project['id']}/use", json={"version_id": v1["id"]})
    v2 = client.get(f"/api/cv-versions/{used.json()['version_id']}").json()
    assert [d["bullet_id"] for d in v2["duplicates"]] == [fact["bullet_id"]]
    assert [b["source_id"] for e in v2["draft"]["entries"] if e["entry_id"] == fact["entry_id"] for b in e["bullets"]] == [fact["bullet_id"]]
    versions = len(client.get(f"/api/leads/{lead_id}").json()["versions"])
    r = client.post(f"/api/cv-versions/{v2['id']}/duplicates/drop", json={"bullet_id": fact["bullet_id"]})
    assert r.status_code == 409 and "only one" in r.json()["error"]["message"], r.text
    assert len(client.get(f"/api/leads/{lead_id}").json()["versions"]) == versions          # no version that says "taken out"
    again = client.get(f"/api/cv-versions/{v2['id']}").json()
    assert again["outcome"]["proposed"][0]["in_bank"] is False


# ---- 8: a letter's comment may state a start date as a wish ------------------------------------------------------------------

@pytest.mark.parametrize("comment", [
    "I could start on 15 January 2027 and work 18 hours per week", "I would like to start on 15 January 2027 with 18 hours per week",
    "I want to work 18 hours per week from 15 January 2027", "I will be available from 15 January 2027 for 18 hours per week",
    "ich möchte ab 15 January 2027 18 hours per week arbeiten", "I'm planning to start on 15 January 2027, 18 hours per week",
    "not before 15 January 2027, 18 hours per week",
])
def test_a_start_date_said_as_a_wish_stays_in_the_letter(profile, comment):
    sentence = "I can start on 15 January 2027 and work 18 hours per week."
    assert sentence in letter(profile, sentence, comment).text


# ---- 10: somebody else's work in "You said" ---------------------------------------------------------------------------------

@pytest.mark.parametrize("said", [
    "Tom built a data quality dashboard with Grafana and Kafka for 12 teams",
    "The other team built a data quality dashboard with Grafana and Kafka for 12 teams",
    "A data quality dashboard with Grafana and Kafka for 12 teams was built by the platform team",
])
def test_somebody_elses_project_is_not_the_users(profile, said):
    assert added_words("Built a data quality dashboard with Grafana and Kafka for 12 teams.", [said], profile)

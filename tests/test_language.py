"""T63 — one language rule for CV, letter, answers, prep and follow-up. Pure cases at
`language.detect` / `language.resolve`; S2 for what the routes send to the AI and what they store."""
import sqlite3

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.language import describe, detect, resolve
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of

# real-looking: the German posting of the first real run, shortened; English words in a German text
GERMAN = """Werkstudent Data Quality Management (w/m/d)
Über die Aufgabe: Du unterstützt unser Team bei der Sicherstellung der Datenqualität in SAP und Power BI.
Du analysierst Stammdaten, erstellst Dashboards und Reports und arbeitest eng mit den Fachbereichen zusammen.
Dein Profil: Du bist eingeschriebener Student der Wirtschaftsinformatik oder eines vergleichbaren Studiengangs.
Sehr gute Deutsch- und Englischkenntnisse sind für diese Stelle erforderlich. Wir bieten flexible Arbeitszeiten
und die Möglichkeit, mobil zu arbeiten. Wir freuen uns auf deine Bewerbung."""
ENGLISH = """Working Student AI Automation (m/f/d)
About the role: You will support our team in building AI agents for support teams with Python.
You analyse workflows, build dashboards and work closely with our product managers.
Your profile: You are enrolled at a university in computer science or a similar field.
Very good English skills are required for this position. We offer flexible working hours
and the option to work remotely. We are looking forward to your application."""


# ---- detect -------------------------------------------------------------------------------------

def test_a_german_posting_with_english_tool_names_is_german():
    assert detect(GERMAN) == "de"


def test_an_english_posting_with_a_german_job_title_is_english():
    assert detect("Werkstudent (m/w/d) Data Engineering\n" + ENGLISH) == "en"


def test_too_little_text_or_another_language_is_not_guessed():
    assert detect("") is None and detect("Python, SQL, Docker") is None
    assert detect("Nous cherchons un étudiant pour notre équipe à Berlin. Vous travaillez avec les données "
                  "et vous aidez nos clients dans leurs projets.") is None


def test_the_same_text_gives_the_same_answer():
    assert [detect(GERMAN) for _ in range(3)] == ["de"] * 3


# ---- resolve: one order of rules -----------------------------------------------------------------

def test_auto_is_the_language_of_the_posting():
    r = resolve("auto", posting_language="de")
    assert (r.language, r.reason) == ("de", "posting")
    assert describe(r) == "German — the posting is German"
    assert describe(resolve("auto", posting_language="en")) == "English — the posting is English"


def test_the_button_wins_over_everything():
    r = resolve("en", comment="auf Deutsch bitte", default="de", posting_language="de", title="Werkstudent (m/w/d)")
    assert (r.language, r.reason) == ("en", "chosen")
    assert describe(r) == "English — you chose it"


def test_a_comment_that_asks_for_a_language_wins_over_settings_and_posting():
    for comment in ("German CV please", "Bitte auf Deutsch", "write it in German", "deutscher Lebenslauf"):
        r = resolve("auto", comment=comment, default="en", posting_language="en")
        assert (r.language, r.reason) == ("de", "comment"), comment
    r = resolve("auto", comment="English CV, emphasise Odoo", posting_language="de")
    assert (r.language, r.reason) == ("en", "comment")
    assert describe(r) == "English — your comment asks for it"


def test_a_comment_that_only_mentions_a_language_does_not_choose_it():
    for comment in ("mention my German level C1", "emphasise that I speak English and German", "German market experience"):
        assert resolve("auto", comment=comment, posting_language="en").reason == "posting", comment


def test_the_default_of_settings_wins_over_the_posting():
    r = resolve("auto", default="en", posting_language="de")
    assert (r.language, r.reason) == ("en", "default")
    assert describe(r) == "English — your default in Settings"
    assert resolve("auto", default="auto", posting_language="de").language == "de"


def test_without_a_posting_a_german_job_title_decides_else_english():
    r = resolve("auto", title="Werkstudent (m/w/d) Datenqualität")
    assert (r.language, r.reason) == ("de", "title")
    assert describe(r) == "German — the job title is German (no posting text, or too little to tell)"
    r = resolve("auto", title="Working Student AI Automation")
    assert (r.language, r.reason) == ("en", "fallback")
    assert describe(r) == "English — no posting text yet"


def test_a_posting_whose_language_is_not_clear_leaves_it_to_the_title_and_says_so():
    """Found by reading answers.png: a two-line English posting was called "neither German nor English"."""
    r = resolve("auto", posting_language=None, has_posting=True, title="Working Student AI")
    assert (r.language, r.reason) == ("en", "unknown")
    assert describe(r) == "English — the posting's language is not clear (too little text, or neither German nor English)"
    r = resolve("auto", posting_language=None, has_posting=True, title="Werkstudent (m/w/d) KI")
    assert (r.language, r.reason) == ("de", "title")
    assert describe(r) == "German — the job title is German (no posting text, or too little to tell)"


# ---- the routes: everything of one application in one language -------------------------------------

@pytest.fixture
def wired(paths, clock):
    deps = make_deps(paths, clock)
    provider = FakeProvider()
    deps.provider_factory = lambda: provider
    return make_client(deps), deps, provider


def paste(client, lead_id, text):
    r = client.put(f"/api/leads/{lead_id}/posting", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()["posting"]


def asked_languages(provider) -> dict:
    """task → the <language> every request of that task carried."""
    out: dict = {}
    for req in provider.requests:
        if "<language>" in req.user:
            out.setdefault(req.task, set()).add(req.user.split("<language>")[1].split("</language>")[0])
    return out


def everything(client, lead_id) -> dict:
    """One application made with every button on Auto; → kind → the language of what was stored."""
    version = make_cv(client, lead_id)
    letter = client.post(f"/api/leads/{lead_id}/cover-letter", json={}).json()["cover_letter"]
    answers = client.post(f"/api/leads/{lead_id}/form-answers", json={}).json()["form_answers"]
    client.post(f"/api/cv-versions/{version['id']}/save", json={})
    assert client.put(f"/api/leads/{lead_id}/application", json={"status": "applied"}).status_code == 200
    mail = client.post(f"/api/leads/{lead_id}/follow-up", json={}).json()["follow_up"]
    prep = client.post(f"/api/leads/{lead_id}/interview-prep").json()["interview_prep"]
    return {"cv": version["language"], "letter": letter["language"], "answers": answers["language"],
            "follow_up": mail["language"], "prep": prep["language"]}


def test_german_posting_on_auto_makes_every_document_german(wired):
    client, _, provider = wired
    lead_id = lead_of(client, "Northwind AG")["id"]
    assert paste(client, lead_id, GERMAN)["language"] == "de"
    assert everything(client, lead_id) == {"cv": "de", "letter": "de", "answers": "de", "follow_up": "de", "prep": "de"}
    asked = asked_languages(provider)
    assert {task: asked[task] for task in ("cv_draft", "cover_letter", "form_answers", "follow_up", "interview_prep")} == {
        "cv_draft": {"de"}, "cover_letter": {"de"}, "form_answers": {"de"}, "follow_up": {"de"}, "interview_prep": {"de"}}
    assert all(langs <= {"en", "de"} for langs in asked.values())          # "auto" never reaches the AI


def test_english_posting_on_auto_makes_every_document_english(wired):
    client, _, provider = wired
    lead_id = lead_of(client, "Northwind AG")["id"]
    assert paste(client, lead_id, ENGLISH)["language"] == "en"
    assert set(everything(client, lead_id).values()) == {"en"}
    assert all(langs == {"en"} for langs in asked_languages(provider).values())


def test_default_language_of_settings_overrules_the_german_posting(wired):
    client, _, provider = wired
    assert client.put("/api/settings", json={"default_language": "en"}).json()["default_language"] == "en"
    lead_id = lead_of(client, "Northwind AG")["id"]
    paste(client, lead_id, GERMAN)
    assert set(everything(client, lead_id).values()) == {"en"}
    assert client.put("/api/settings", json={"default_language": "fr"}).status_code == 422


def test_the_button_overrules_posting_and_settings(wired):
    client, _, _ = wired
    client.put("/api/settings", json={"default_language": "en"})
    lead_id = lead_of(client, "Northwind AG")["id"]
    paste(client, lead_id, ENGLISH)
    assert make_cv(client, lead_id, language="de")["language"] == "de"
    assert client.post(f"/api/leads/{lead_id}/cover-letter", json={"language": "de"}).json()["cover_letter"]["language"] == "de"


def test_apply_pack_makes_cv_letter_and_answers_in_the_same_language(wired):
    client, _, provider = wired
    lead_id = lead_of(client, "Northwind AG")["id"]
    paste(client, lead_id, GERMAN)
    run_id = client.post(f"/api/leads/{lead_id}/apply-pack", json={}).json()["run_id"]
    assert client.get(f"/api/cv-runs/{run_id}").json()["status"] == "done"
    detail = client.get(f"/api/leads/{lead_id}").json()
    assert detail["versions"][-1]["language"] == "de"
    assert detail["docs"]["cover_letter"]["language"] == "de" and detail["docs"]["form_answers"]["language"] == "de"
    assert all(langs == {"de"} for langs in asked_languages(provider).values())


def test_the_lead_says_which_language_each_button_gives_before_anything_is_generated(wired):
    client, _, provider = wired
    lead = lead_of(client, "Northwind AG")
    shown = client.get(f"/api/leads/{lead['id']}").json()["language"]
    assert shown["posting"] is None and shown["default"] == "auto"
    assert shown["choices"]["en"] == {"language": "en", "reason": "chosen", "text": "English — you chose it"}
    assert shown["choices"]["auto"]["reason"] in ("title", "fallback")
    paste(client, lead["id"], GERMAN)
    shown = client.get(f"/api/leads/{lead['id']}").json()["language"]
    assert shown["posting"] == "de"
    assert shown["choices"]["auto"] == {"language": "de", "reason": "posting", "text": "German — the posting is German"}
    assert provider.requests == [] or all(r.task == "analysis" for r in provider.requests)     # asking costs nothing


def test_the_language_of_a_comment_can_be_asked_before_generating(wired):
    client, _, _ = wired
    lead_id = lead_of(client, "Northwind AG")["id"]
    paste(client, lead_id, ENGLISH)
    r = client.get(f"/api/leads/{lead_id}/language", params={"asked": "auto", "comment": "German CV please"})
    assert r.json() == {"language": "de", "reason": "comment", "text": "German — your comment asks for it"}
    assert make_cv(client, lead_id, comment="German CV please")["language"] == "de"
    assert client.get("/api/leads/999999/language").status_code == 404
    assert client.get(f"/api/leads/{lead_id}/language", params={"asked": "fr"}).status_code == 422


def test_a_posting_pasted_later_changes_the_stored_language(wired):
    client, deps, _ = wired
    lead_id = lead_of(client, "Northwind AG")["id"]
    assert paste(client, lead_id, ENGLISH)["language"] == "en"
    assert paste(client, lead_id, GERMAN)["language"] == "de"
    assert deps.store.get_posting(lead_id)["language"] == "de"


def test_postings_stored_before_the_language_column_get_their_language_at_start(paths, clock):
    deps = make_deps(paths, clock)
    client = make_client(deps)
    lead_id = lead_of(client, "Northwind AG")["id"]
    paste(client, lead_id, GERMAN)
    with sqlite3.connect(paths.db_path) as db:
        db.execute("UPDATE postings SET language = NULL")
    again = make_client(make_deps(paths, clock))
    assert again.get(f"/api/leads/{lead_id}").json()["posting"]["language"] == "de"


def test_a_regenerate_stays_in_the_language_of_the_version_unless_the_feedback_asks_otherwise(wired):
    client, _, _ = wired
    lead_id = lead_of(client, "Northwind AG")["id"]
    paste(client, lead_id, ENGLISH)
    german = make_cv(client, lead_id, language="de")
    again = make_cv(client, lead_id, comment="shorter summary", parent_version_id=german["id"])
    assert again["language"] == "de"                                   # Auto: like the version it revises, not the posting
    english = make_cv(client, lead_id, comment="write it in English", parent_version_id=again["id"])
    assert english["language"] == "en"
    assert resolve("auto", previous="de", posting_language="en").reason == "previous"


def test_the_prep_sheet_is_asked_for_in_the_resolved_language_and_keeps_it(wired):
    client, _, provider = wired
    lead_id = lead_of(client, "Northwind AG")["id"]
    paste(client, lead_id, GERMAN)
    sheet = client.post(f"/api/leads/{lead_id}/interview-prep", json={"language": "en"}).json()["interview_prep"]
    assert sheet["language"] == "en"
    request = next(r for r in provider.requests if r.task == "interview_prep")
    assert "<language>en</language>" in request.user and "<language>" in request.system
    assert client.get(f"/api/leads/{lead_id}").json()["docs"]["interview_prep"]["language"] == "en"

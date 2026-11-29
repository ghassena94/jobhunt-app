"""T73 — a removed sentence comes back with one click (IDEAS #75). Pure for `letters.put_back`, S1 at
`write_cover_letter` for what a finding carries, S2 for the route."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import NothingToPutBack, put_back, write_cover_letter
from jobhunt.profile import load_profile
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import MUELLER
from tests.test_letters import AGENTS, LEAD, MOTIVE, ODOO, OPENING, POSTING, letter

INVENTED = "In total I saved the company 120000 euros."
RUST = "I also wrote a Rust service for 300 customers."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def written(profile, *paragraphs) -> dict:
    result, _ = write_cover_letter(LEAD, POSTING, profile, "", "en", FakeProvider({"cover_letter": letter(*paragraphs)}))
    return {**result.model_dump(), "edited": False, "saved_path": None}


# ---- what a removed finding carries ----------------------------------------------------------------

def test_a_removed_sentence_is_kept_with_its_neighbours(profile):
    doc = written(profile, OPENING, f"{AGENTS} {INVENTED} {ODOO}", MOTIVE)
    (finding,) = doc["findings"]
    assert finding["action"] == "removed" and finding["sentence"] == INVENTED
    assert finding["after"] == AGENTS and finding["before"] == ODOO
    assert INVENTED not in doc["text"]


def test_findings_of_kept_sentences_carry_no_sentence(profile):
    doc = written(profile, OPENING, AGENTS, "I am a quick learner and bring experience in this area. " + MOTIVE)
    assert all(not f.get("sentence") for f in doc["findings"])


# ---- put_back ---------------------------------------------------------------------------------------

def test_the_sentence_returns_between_its_neighbours(profile):
    doc = written(profile, OPENING, f"{AGENTS} {INVENTED} {ODOO}", MOTIVE)
    back = put_back(doc, 0)
    assert f"{AGENTS} {INVENTED} {ODOO}" in back["text"]
    assert back["text"].count(INVENTED) == 1 and back["text"].count("\n\n") == doc["text"].count("\n\n")
    (finding,) = back["findings"]
    assert (finding["action"], finding["severity"], finding["sentence"]) == ("flagged", "warning", "")
    assert finding["message"].startswith("You put this sentence back") and "120000" in finding["message"]
    assert back["edited"] is True and back["saved_path"] is None and back["pdf"] is None
    assert doc["text"].count(INVENTED) == 0                              # the stored doc is not changed in place


def test_first_and_last_sentence_of_a_paragraph_return_to_their_ends(profile):
    doc = written(profile, OPENING, f"{INVENTED} {AGENTS} {ODOO} {RUST}", MOTIVE)
    assert {f["sentence"] for f in doc["findings"]} == {INVENTED, RUST}
    first = next(i for i, f in enumerate(doc["findings"]) if f["sentence"] == INVENTED)
    back = put_back(doc, first)
    assert f"\n\n{INVENTED} {AGENTS} {ODOO}\n\n" in back["text"]
    last = next(i for i, f in enumerate(back["findings"]) if f["sentence"] == RUST)
    back = put_back(back, last)
    assert f"\n\n{INVENTED} {AGENTS} {ODOO} {RUST}\n\n" in back["text"]


def test_a_sentence_with_two_findings_comes_back_once_and_both_are_marked(profile):
    doc = written(profile, OPENING, f"{AGENTS} {RUST}", MOTIVE)
    assert len(doc["findings"]) >= 2 and {f["sentence"] for f in doc["findings"]} == {RUST}
    back = put_back(doc, 1)
    assert back["text"].count(RUST) == 1
    assert all(f["action"] == "flagged" and f["severity"] == "warning" and not f["sentence"] for f in back["findings"])


def test_a_paragraph_that_was_removed_whole_returns_as_a_paragraph_at_its_place(profile):
    doc = written(profile, OPENING, INVENTED, MOTIVE)
    assert doc["text"].count("\n\n") == 3                               # greeting, two paragraphs, closing
    back = put_back(doc, 0)
    assert f"{OPENING}\n\n{INVENTED}\n\n{MOTIVE}" in back["text"]


def test_two_sentences_of_a_removed_paragraph_meet_again(profile):
    doc = written(profile, OPENING, f"{INVENTED} {RUST}", MOTIVE)
    back = put_back(doc, next(i for i, f in enumerate(doc["findings"]) if f["sentence"] == INVENTED))
    back = put_back(back, next(i for i, f in enumerate(back["findings"]) if f["sentence"] == RUST))
    assert f"{OPENING}\n\n{INVENTED} {RUST}\n\n{MOTIVE}" in back["text"]


def test_in_a_rewritten_letter_the_sentence_becomes_a_paragraph_before_the_closing(profile):
    doc = written(profile, OPENING, f"{AGENTS} {INVENTED} {ODOO}", MOTIVE)
    doc["text"] = "Dear team,\n\nI wrote something else entirely.\n\nBest,\nAlex Example"
    back = put_back(doc, 0)
    assert back["text"] == f"Dear team,\n\nI wrote something else entirely.\n\n{INVENTED}\n\nBest,\nAlex Example"


def test_nothing_to_put_back_twice_or_for_another_kind_of_finding(profile):
    doc = written(profile, OPENING, f"{AGENTS} {INVENTED} {ODOO}", MOTIVE)
    back = put_back(doc, 0)
    for bad in (0, 5, -1):
        with pytest.raises(NothingToPutBack):
            put_back(back, bad)
    replaced = written(profile, OPENING, AGENTS, MOTIVE)
    replaced["findings"] = [{"rule": "contact", "severity": "error", "where": "greeting", "excerpt": "Weber", "message": "x",
                             "action": "removed"}]                      # a replaced greeting: no sentence to return
    with pytest.raises(NothingToPutBack):
        put_back(replaced, 0)


# ---- the route --------------------------------------------------------------------------------------

@pytest.fixture
def wired(paths, clock):
    deps = make_deps(paths, clock)
    provider = FakeProvider()
    deps.provider_factory = lambda: provider
    client = make_client(deps)
    lead = lead_of(client, MUELLER)
    return client, deps, provider, lead["id"]


def test_put_back_over_http_changes_the_letter_and_spends_no_request(wired):
    from jobhunt.ai.fake import INVENTED as FAKE_INVENTED
    client, deps, provider, lead_id = wired
    made = client.post(f"/api/leads/{lead_id}/cover-letter", json={"comment": "[fake:invent]", "language": "en"}).json()["cover_letter"]
    assert FAKE_INVENTED not in made["text"]
    index = next(i for i, f in enumerate(made["findings"]) if f.get("sentence"))
    asked = len(provider.requests)
    r = client.post(f"/api/leads/{lead_id}/cover-letter/put-back", json={"finding": index})
    assert r.status_code == 200, r.text
    doc = r.json()["cover_letter"]
    assert FAKE_INVENTED in doc["text"] and doc["edited"] is True and len(provider.requests) == asked
    assert all(f["action"] == "flagged" for f in doc["findings"])
    assert client.get(f"/api/leads/{lead_id}").json()["docs"]["cover_letter"]["text"] == doc["text"]      # stored
    again = client.post(f"/api/leads/{lead_id}/cover-letter/put-back", json={"finding": index})
    assert again.status_code == 409 and again.json()["error"]["code"] == "nothing_to_put_back"
    assert client.get(f"/api/leads/{lead_id}").json()["docs"]["cover_letter"]["text"] == doc["text"]


def test_the_pdf_made_afterwards_has_the_sentence(wired):
    from jobhunt.ai.fake import INVENTED as FAKE_INVENTED
    from jobhunt.cv.ats import extract_text
    client, _, _, lead_id = wired
    made = client.post(f"/api/leads/{lead_id}/cover-letter", json={"comment": "[fake:invent]", "language": "en"}).json()["cover_letter"]
    assert FAKE_INVENTED not in extract_text(client.get(f"/api/leads/{lead_id}/cover-letter/pdf").content)
    index = next(i for i, f in enumerate(made["findings"]) if f.get("sentence"))
    client.post(f"/api/leads/{lead_id}/cover-letter/put-back", json={"finding": index})
    assert FAKE_INVENTED in extract_text(client.get(f"/api/leads/{lead_id}/cover-letter/pdf").content)


def test_put_back_errors_are_clear(wired):
    client, _, _, lead_id = wired
    assert client.post(f"/api/leads/{lead_id}/cover-letter/put-back", json={"finding": 0}).status_code == 409      # no letter
    assert client.post("/api/leads/99999/cover-letter/put-back", json={"finding": 0}).status_code == 404
    client.post(f"/api/leads/{lead_id}/cover-letter", json={"language": "en"})
    assert client.post(f"/api/leads/{lead_id}/cover-letter/put-back", json={"finding": 0}).status_code == 409      # nothing removed
    assert client.post(f"/api/leads/{lead_id}/cover-letter/put-back", json={"finding": "x"}).status_code == 422

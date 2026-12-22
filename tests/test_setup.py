"""T49 — S2: the first-run setup card (`GET /api/meta` → `setup`): connect an AI → check the CV repo →
make your first CV. Shown until an AI is connected and one CV has been made in the app."""
import dataclasses
import sys

from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of


KEY = "sk-ant-api03-TESTKEY0123456789abcdefa1b2"


def setup(client) -> dict:
    return client.get("/api/meta").json()["setup"]


def steps(client) -> dict:
    return {s["key"]: s for s in setup(client)["steps"]}


def fresh(paths, clock, **kw):
    """A first start: nothing in ~/.jobhunt, no AI. `tectonic` is any program that exists, so the test
    does not depend on the real one being installed."""
    if paths.tectonic_bin == "tectonic":
        paths = dataclasses.replace(paths, tectonic_bin=sys.executable)
    return make_client(make_deps(paths, clock, provider_override=None, **kw))


def test_a_first_start_shows_three_steps_in_order_and_only_the_repo_is_done(paths, clock):
    client = fresh(paths, clock)
    view = setup(client)
    assert view["needed"] is True and view["done"] == 1
    assert [(s["key"], s["title"], s["done"]) for s in view["steps"]] == [
        ("ai", "Connect an AI", False), ("cv_repo", "Check your CV repo", True), ("first_cv", "Make your first CV", False)]
    ai, repo, first = view["steps"]
    assert ai["action"] == {"label": "Connect AI", "href": "#/settings"}
    assert ai["detail"] == "Use your Claude subscription (no key needed) or paste an Anthropic API key — then press Test connection."
    assert repo["detail"] == f"Found at {paths.cv_repo} · 23 bullets in your bank · 3 base CVs read · tectonic ready"
    assert repo["action"] is None
    assert first["detail"] == "After step 1: pick a job, paste its posting, press Generate — about a minute."
    assert first["action"]["label"] == "Make your first CV"


def test_connecting_an_ai_finishes_step_one_and_step_three_points_at_the_best_fresh_job(paths, clock):
    client = fresh(paths, clock)
    assert client.put("/api/settings", json={"provider": "anthropic", "anthropic_api_key": KEY}).status_code == 200
    done = steps(client)
    assert done["ai"]["done"] is True and done["ai"]["action"] is None
    assert done["ai"]["detail"] == "Connected: Anthropic API key · claude-fable-5-2"
    best = lead_of(client, "Northwind AG")                         # posted this week, the first of the list
    assert done["first_cv"]["action"] == {"label": "Make your first CV", "href": f"#/lead/{best['id']}/make"}
    assert done["first_cv"]["detail"] == "Start with Northwind AG — AI Platform Working Student (German speaking): paste its posting, press Generate — about a minute."
    assert setup(client)["needed"] is True and setup(client)["done"] == 2


def test_after_the_first_cv_the_card_is_gone(client):
    assert setup(client)["needed"] is True                         # the fake AI is connected, nothing made yet
    assert [s["done"] for s in setup(client)["steps"]][::2] == [True, False]
    make_cv(client, lead_of(client, "Northwind AG")["id"])
    assert setup(client) == {"needed": False, "done": 3, "steps": []}


def test_a_cv_repo_that_is_not_there_names_the_path(paths, clock, tmp_path):
    missing = tmp_path / "nowhere"
    client = fresh(dataclasses.replace(paths, cv_repo=missing, data_dir=tmp_path / "new-data"), clock)   # an empty store
    repo = steps(client)["cv_repo"]
    assert repo["done"] is False
    assert repo["title"] == "Connect your CV" and "Overleaf project" in repo["detail"]            # iteration 11: the wizard
    assert repo["action"] == {"label": "Connect your CV", "href": "#/connect"}
    assert steps(client)["first_cv"]["action"] == {"label": "Make your first CV", "href": "#/jobs/all"}   # no leads yet


def test_a_bank_that_does_not_parse_and_a_missing_tectonic_are_said(paths, clock, cv_repo):
    client = fresh(dataclasses.replace(paths, tectonic_bin="no-such-tectonic-binary"), clock)
    assert steps(client)["cv_repo"]["detail"] == "tectonic not found — install it with: brew install tectonic"
    assert steps(client)["cv_repo"]["done"] is False
    bank = cv_repo / "master_cv.tex"
    bank.write_text(bank.read_text(encoding="utf-8").replace(r"\begin{document}", r"\begin{dokument}"), encoding="utf-8")
    detail = steps(client)["cv_repo"]["detail"]
    assert detail.startswith("Your bullet bank could not be read: ") and "master_cv.tex" in detail


def test_the_card_never_carries_a_key(paths, clock):
    client = fresh(paths, clock)
    client.put("/api/settings", json={"provider": "anthropic", "anthropic_api_key": KEY})
    assert steps(client)["ai"]["done"] is True
    assert "TESTKEY" not in client.get("/api/meta").text


def test_a_connected_cv_without_a_bullet_bank_is_one_import_away(paths, clock, tmp_path):
    folder = tmp_path / "my-overleaf-project"
    folder.mkdir()
    (folder / "main.tex").write_text("\\documentclass{moderncv}")
    client = fresh(dataclasses.replace(paths, cv_repo=folder), clock)
    repo = steps(client)["cv_repo"]
    assert (repo["title"], repo["done"]) == ("Import your CV", False)
    assert repo["action"] == {"label": "Import your CV", "href": "#/connect/import"}
    meta = client.get("/api/meta").json()
    assert meta["workspace"] == {"kind": "local", "state": "needs_import", "configured": False, "remote": None}

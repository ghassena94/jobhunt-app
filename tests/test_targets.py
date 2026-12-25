"""Targets: sorting by keywords, what stays where it was put, which starting CV is used, and an install from before them."""
import sqlite3

import pytest
from pydantic import ValidationError

from jobhunt.app import Deps
from jobhunt.config import ConfigStore
from jobhunt.leads.jobs import add_job_by_hand
from jobhunt.leads.view import present
from jobhunt.profile import load_profile
from jobhunt.store import MIGRATIONS, Store
from jobhunt.targets import FORMER_CATEGORIES, OTHER, Target, Targets, Theme, name_of, sort_title, starting_cv, theme_of
from tests.conftest import make_client, make_deps

TAX = Target(key="tax-audit", name="Tax & audit", color=0, keywords=["Steuer", "tax", "audit", "Wirtschaftsprüfung"],
             themes=[Theme(key="tax", name="Tax", keywords=["steuer", "tax"]), Theme(key="audit", name="Audit", keywords=["prüfung", "audit"])])
DESIGN = Target(key="ux-design", name="UX design", color=1, keywords=["ux", "ui", "design", "Produkt-Design"])
MINE = (TAX, DESIGN)


@pytest.mark.parametrize("title, key", [
    ("Werkstudent (m/w/d) Steuerberatung", "tax-audit"),        # a longer keyword is found inside a German compound
    ("Working Student UX/UI", "ux-design"),                     # a short one between other signs
    ("Werkstudent Taxonomie", OTHER), ("Aushilfe Taxi", OTHER),  # but not inside another word
    ("WERKSTUDENT WIRTSCHAFTSPRÜFUNG", "tax-audit"),
    ("Werkstudent Produkt–Design", "ux-design"),                # a dash is a space
    ("Working Student Design in Tax", "tax-audit"),             # both match: the first Target wins
    ("Werkstudent Lager", OTHER),
])
def test_a_job_is_sorted_by_its_title(title, key):
    assert sort_title(title, MINE) == key
    assert sort_title(title, ()) == OTHER


def test_the_theme_is_one_of_the_targets_own():
    assert [theme_of(t, TAX) for t in ("Werkstudent Steuern", "Prüfungsassistenz", "Audit und Tax", "Werkstudent")] == ["tax", "audit", "tax", OTHER]
    assert theme_of("Werkstudent Steuern", None) == OTHER


def test_names_of_the_groups():
    assert (name_of(MINE, "tax-audit"), name_of(MINE, OTHER), name_of((), OTHER), name_of(MINE, "gone")) == ("Tax & audit", "Other jobs", "All jobs", "")


@pytest.mark.parametrize("bad", [
    {"key": "other", "name": "x"}, {"key": "../x", "name": "x"}, {"key": "Tax", "name": "x"}, {"key": "a" * 41, "name": "x"},
    {"key": "x", "name": "  "}, {"key": "x", "name": "n" * 41}, {"key": "x", "name": "x", "color": 5},
    {"key": "x", "name": "x", "keywords": "tax"}, {"key": "x", "name": "x", "keywords": ["k" * 41]},
    {"key": "x", "name": "x", "themes": [{"key": "a", "name": "A"}, {"key": "a", "name": "B"}]},
])
def test_a_target_that_makes_no_sense_is_refused(bad):
    with pytest.raises(ValidationError):
        Target.model_validate(bad)


def test_at_most_five_targets_each_with_its_own_key_and_colour():
    five = [Target(key=f"t{i}", name=f"T{i}", color=i) for i in range(5)]
    assert len(Targets(items=five).items) == 5
    for items in ([*five, Target(key="t5", name="T5", color=4)], [five[0], five[0]], [five[0], Target(key="b", name="B", color=0)]):
        with pytest.raises(ValidationError):
            Targets(items=items)
    assert Target(key="x", name=" UX   design ", keywords=["UX", "ux", " ", "User-Research"]).keywords == ("UX", "User-Research")


# ---- what the app does with them --------------------------------------------------------------------------------------

@pytest.fixture
def mine(paths, clock):
    deps = make_deps(paths, clock)
    deps.config.update(targets=[t.model_dump() for t in MINE])
    return deps, make_client(deps)


def add(client, title, **more):
    return client.post("/api/leads", json={"company": f"Contoso {title}", "title": title, **more})


def test_a_new_install_has_no_targets_and_every_job_is_under_all_jobs(paths):
    deps = Deps.for_paths(paths)
    assert deps.targets() == () and make_client(deps).get("/api/meta").json()["targets"] == []
    assert {lead["category"] for lead in make_client(deps).get("/api/leads").json()["leads"]} == {OTHER}


def test_a_job_added_by_hand_is_sorted_or_put_where_the_candidate_says(mine):
    _, client = mine
    sorted_ = add(client, "Werkstudent Steuern").json()["lead"]
    assert (sorted_["category"], sorted_["theme"], sorted_["by_hand"]) == ("tax-audit", "tax", False)
    chosen = add(client, "Werkstudent Audit", category="ux-design").json()["lead"]
    assert (chosen["category"], chosen["by_hand"]) == ("ux-design", True)
    assert add(client, "Werkstudent", category="technical").status_code == 422


def test_a_job_can_be_moved_by_hand_to_a_target_or_out_of_all(mine):
    _, client = mine
    lead = add(client, "Werkstudent Lager").json()["lead"]
    assert lead["category"] == OTHER
    for key in ("ux-design", OTHER):
        moved = client.patch(f"/api/leads/{lead['id']}", json={"category": key}).json()["lead"]
        assert (moved["category"], moved["by_hand"]) == (key, True)
    assert client.patch(f"/api/leads/{lead['id']}", json={"category": "hybrid"}).status_code == 422


def test_a_job_of_a_target_that_is_gone_stands_with_the_other_jobs(store_with_tax):
    store, lead_id, today = store_with_tax
    assert present(store.get_lead(lead_id), today, targets=MINE)["category"] == "tax-audit"
    assert present(store.get_lead(lead_id), today, targets=(DESIGN,))["category"] == OTHER


@pytest.fixture
def store_with_tax(tmp_path):
    from datetime import date
    store, today = Store(tmp_path / "x.db"), date(2026, 12, 1)
    lead_id, _ = add_job_by_hand(store, company="Contoso", title="Werkstudent Steuern", targets=MINE, today=today, now="2026-12-01T08:00:00+00:00")
    return store, lead_id, today


def test_a_target_without_its_own_starting_cv_uses_the_general_one(cv_repo):
    general, own = cv_repo / "application_cvs" / "base_cv.tex", cv_repo / "application_cvs" / "tax-audit" / "base_cv.tex"
    assert starting_cv(cv_repo, "tax-audit") == "application_cvs/hybrid/base_cv.tex"         # a CV repo from before the general one
    general.write_text((cv_repo / "application_cvs" / "technical" / "base_cv.tex").read_text())
    assert starting_cv(cv_repo, "tax-audit") == "application_cvs/base_cv.tex"
    assert load_profile(cv_repo, "tax-audit").base_draft == load_profile(cv_repo, "technical").base_draft
    own.parent.mkdir()
    own.write_text(general.read_text())
    assert starting_cv(cv_repo, "tax-audit") == "application_cvs/tax-audit/base_cv.tex"


def test_a_cv_is_made_for_a_target_and_keeps_its_name_when_the_target_is_deleted(mine):
    from tests.helpers import make_cv, put
    deps, client = mine
    lead = add(client, "Werkstudent Steuern").json()["lead"]
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent Steuern, 20 Stunden pro Woche in Berlin. " * 20})
    assert client.post(f"/api/leads/{lead['id']}/cv-runs", json={"category": "technical"}).status_code == 422
    make_cv(client, lead["id"])
    put(client, lead, status="applied")
    deps.config.update(targets=[DESIGN.model_dump()])
    detail = client.get(f"/api/leads/{lead['id']}").json()
    assert detail["versions"][0]["target_name"] == "Tax & audit" and detail["lead"]["category"] == OTHER
    [row] = [r for r in client.get("/api/applications").json()["reply_rates"] if r["category"] == "tax-audit"]
    assert row["name"] == "Tax & audit" and row["sent"] == 1
    # and it can still be revised
    body = {"comment": "shorter", "category": "tax-audit", "parent_version_id": detail["versions"][0]["id"]}
    assert client.post(f"/api/leads/{lead['id']}/cv-runs", json=body).status_code == 202


# ---- an install from before Targets -----------------------------------------------------------------------------------

BEFORE = next(i for i, sql in enumerate(MIGRATIONS) if "target_name" in sql)


@pytest.fixture
def old_install(paths):
    for file in paths.data_dir.glob("jobhunt.db*"):
        file.unlink()
    db = sqlite3.connect(paths.db_path)
    for sql in MIGRATIONS[:BEFORE]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {BEFORE}")
    db.executemany("INSERT INTO leads(id, company, title, category, category_override, came_in, first_seen_at, last_seen_at) VALUES (?,?,?,?,?,?,'x','x')", [
        (1, "A", "Werkstudent Lager", "hybrid", None, "alert"), (2, "B", "Werkstudent Software", "technical", "business", "alert"),
        (3, "C", "Werkstudent SAP", "technical", None, "hand")])
    db.execute("INSERT INTO cv_versions(lead_id, n, category, language, draft, tex, pdf_path, guard, changes, created_at) "
               "VALUES (2, 1, 'business', 'en', '{}', '', '', '{}', '{}', 'x')")
    db.commit()
    db.close()
    return paths


def test_an_existing_install_keeps_its_three_categories_as_targets_and_no_job_moves(old_install):
    deps = Deps.for_paths(old_install)
    assert deps.targets() == FORMER_CATEGORIES
    leads = {lead["id"]: lead for lead in deps.store.list_leads()}
    assert {i: (l["category"], l["by_hand"]) for i, l in leads.items()} == {1: ("hybrid", False), 2: ("business", True), 3: ("technical", True)}
    assert deps.store.list_versions(2)[0]["target_name"] == "Business / IS"


def test_the_former_categories_come_once_and_not_again_after_they_were_deleted(old_install):
    deps = Deps.for_paths(old_install)
    deps.config.update(targets=[])
    assert Deps.for_paths(old_install).targets() == ()
    assert ConfigStore(old_install.home).load().targets == ()


def test_a_suggested_target_the_candidate_does_not_have_is_dropped(mine):
    from jobhunt.ai.fake import FakeProvider
    deps, client = mine
    lead = add(client, "Werkstudent Lager").json()["lead"]
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Werkstudent Lager, 20 Stunden pro Woche in Berlin. " * 20})
    for answer, kept in (("technical", ""), ("tax-audit", "tax-audit")):
        def scripted(request, answer=answer):
            return {**FakeProvider()._default(request), "category_suggestion": answer}
        deps.provider_factory = lambda: FakeProvider(scripted)
        assert client.post(f"/api/leads/{lead['id']}/analysis").json()["analysis"]["category_suggestion"] == kept


def test_a_cv_for_a_job_outside_the_targets_carries_no_target_name(mine):
    from tests.helpers import make_cv, put
    deps, client = mine
    lead = add(client, "Werkstudent Lager").json()["lead"]
    assert make_cv(client, lead["id"])["target_name"] == ""
    put(client, lead, status="applied")
    assert ("other", "Other jobs") in [(r["category"], r["name"]) for r in client.get("/api/applications").json()["reply_rates"]]


def test_the_ai_can_only_suggest_a_target_the_candidate_has():
    from jobhunt.analysis import _which_target
    from jobhunt.analysis import SYSTEM
    assert "<targets>" in SYSTEM and '"tax-audit" (Tax & audit: Steuer, tax, audit, Wirtschaftsprüfung)' in _which_target(MINE)
    assert _which_target(()) == '"" (always).'

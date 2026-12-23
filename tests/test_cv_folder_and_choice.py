"""One CV chosen per application; which folders can be the CV repo and which are pulled; what an older install
leaves behind (config keys, the Keychain item of the git token, the folder of an application)."""
import dataclasses
import json
import os
import sqlite3
from pathlib import Path

import pytest

from jobhunt.config import ConfigStore
from jobhunt.gitrepo import FakeGitRepo
from jobhunt.store import MIGRATIONS, Store
from jobhunt.workspace import MAX_TEX_LISTED, tex_files
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of

MUELLER = "Müller & Söhne GmbH"
FAKE_SECURITY = str(Path(__file__).parent / "fake_bin" / "security")


# ---- one chosen CV ---------------------------------------------------------------------------------------------

def test_choosing_v2_after_v3_leaves_only_v2_chosen_and_the_upload_is_v2(client):
    lead = lead_of(client, MUELLER)
    versions = [make_cv(client, lead["id"], category="hybrid", comment=c) for c in ("one", "two [fake:long]", "three")]
    v2, v3 = versions[1], versions[2]
    client.post(f"/api/cv-versions/{v3['id']}/save", json={})
    client.post(f"/api/cv-versions/{v2['id']}/save", json={})
    client.post(f"/api/cv-versions/{v2['id']}/save", json={})                 # the same choice again: no new event
    detail = client.get(f"/api/leads/{lead['id']}").json()
    assert {v["n"]: v["saved"] for v in detail["versions"]} == {1: False, 2: True, 3: False}
    assert [(e["kind"], e["detail"]) for e in detail["events"]] == [("cv_saved", "v3"), ("cv_saved", "v2")]
    assert detail["checklist"]["steps"][0]["detail"] == "v2"
    upload = client.get(f"/api/leads/{lead['id']}/upload/cv.pdf")
    assert upload.status_code == 200 and upload.content == client.get(f"/api/cv-versions/{v2['id']}/pdf").content
    chosen = client.get("/api/cvs").json()["chosen"]
    assert [(c["company"], c["n"], c["pdf_url"]) for c in chosen] == [(MUELLER, 2, f"/api/cv-versions/{v2['id']}/pdf")]


def test_the_cvs_page_lists_the_cv_chosen_for_each_application(client):
    assert client.get("/api/cvs").json()["chosen"] == []
    for company in (MUELLER, "Fabrikam"):
        version = make_cv(client, lead_of(client, company)["id"])
        client.post(f"/api/cv-versions/{version['id']}/save", json={})
    chosen = client.get("/api/cvs").json()["chosen"]
    assert sorted(c["company"] for c in chosen) == ["Fabrikam", MUELLER]
    assert all(set(c) >= {"lead_id", "title", "status", "n", "created_at", "pdf_url"} for c in chosen)
    assert all(client.get(c["pdf_url"]).status_code == 200 for c in chosen)


# ---- which folder can be the CV repo ---------------------------------------------------------------------------

@pytest.mark.parametrize("make, ok", [
    (lambda f: (f / "master_cv.tex").write_text("x"), True),
    (lambda f: (f / "application_cvs").mkdir(), True),
    (lambda f: (f / "main.tex").write_text("x"), True),                       # a CV still to import
    (lambda f: None, False),
    (lambda f: ((f / "deep").mkdir(), (f / "deep" / "cv.tex").write_text("x")), False),   # no .tex at its top
])
def test_settings_take_only_a_folder_that_holds_a_cv(client, tmp_path, make, ok):
    folder = tmp_path / "chosen"
    folder.mkdir()
    make(folder)
    r = client.put("/api/settings", json={"cv_repo": str(folder)})
    assert r.status_code == (200 if ok else 422)
    if not ok:
        assert "holds no CV" in r.json()["error"]["message"]


def test_the_root_folder_and_the_home_folder_are_refused(client):
    for path in ("/", str(Path.home())):
        if not any(e.name.endswith(".tex") for e in os.scandir(path)):
            assert client.put("/api/settings", json={"cv_repo": path}).status_code == 422, path


def test_tex_files_go_three_folders_deep_and_stop_at_the_cap(tmp_path):
    (tmp_path / "a" / "b" / "c").mkdir(parents=True)
    for rel in ("main.tex", "a/x.tex", "a/b/y.tex", "a/b/c/too-deep.tex"):
        (tmp_path / rel).write_text("x")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "hidden.tex").write_text("x")
    assert tex_files(tmp_path) == ["main.tex", "a/x.tex", "a/b/y.tex"]
    many = tmp_path / "many"
    many.mkdir()
    for i in range(MAX_TEX_LISTED + 20):
        (many / f"f{i:03}.tex").write_text("x")
    assert len(tex_files(many)) == MAX_TEX_LISTED


def test_a_folder_without_a_bank_is_found_and_needs_an_import(paths, clock, tmp_path):
    folder = tmp_path / "my-cv"
    folder.mkdir()
    (folder / "main.tex").write_text("\\documentclass{moderncv}")
    client = make_client(make_deps(dataclasses.replace(paths, cv_repo=folder), clock))
    meta = client.get("/api/meta").json()
    assert meta["workspace"]["state"] == "needs_import"
    assert meta["cv_repo"]["ok"] is False and meta["cv_repo"]["error"] is None          # not "not found"
    missing = make_client(make_deps(dataclasses.replace(paths, cv_repo=tmp_path / "nowhere", data_dir=tmp_path / "d2"), clock))
    meta = missing.get("/api/meta").json()
    assert meta["workspace"]["state"] == "not_found" and "not found" in meta["cv_repo"]["error"]


def test_only_a_cv_repo_is_pulled(paths, clock, tmp_path):
    folder = tmp_path / "my-cv"                        # a git repository, but no CV of the app's in it yet
    folder.mkdir()
    (folder / "main.tex").write_text("x")
    git = FakeGitRepo()
    deps = make_deps(dataclasses.replace(paths, cv_repo=folder), clock, git=git)
    client = make_client(deps)
    assert git.calls == []                            # not pulled on start
    assert client.post("/api/cv-repo/pull").status_code == 409
    pulled = FakeGitRepo()
    make_client(make_deps(paths, clock, git=pulled))  # the fixture CV repo: a bank and application_cvs/
    assert any("pull" in str(c) for c in pulled.calls)


# ---- what an older install leaves behind -----------------------------------------------------------------------

def test_an_old_config_is_written_once_without_its_removed_keys(tmp_path):
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    path = home / "config.json"
    path.write_text(json.dumps({"cv_repo": "/x/jobHunt", "git_token": "olp_OldTokenOldTokenOldToken1234",
                                "workspace": {"kind": "overleaf", "url": "https://git.overleaf.com/1"},
                                "fact_check": True, "strict_names": False}))
    store = ConfigStore(home)
    assert store.load().cv_repo == "/x/jobHunt"
    data = json.loads(path.read_text())
    assert data["cv_repo"] == "/x/jobHunt" and not {"git_token", "workspace", "fact_check", "strict_names"} & set(data)
    assert path.stat().st_mode & 0o777 == 0o600
    before = path.stat().st_mtime_ns
    store.load()
    assert path.stat().st_mtime_ns == before                                    # written once


def test_the_keychain_item_of_the_old_git_token_is_deleted_once(paths, clock, tmp_path, monkeypatch):
    keychain = tmp_path / "keychain"
    monkeypatch.setenv("FAKE_KEYCHAIN_DIR", str(keychain))
    keychain.mkdir()
    (keychain / "JobHunt__cv-workspace-git-token").write_text("olp_OldTokenOldTokenOldToken1234")
    (keychain / "JobHunt__gmail-app-password").write_text("abcdEFGHijklMNOP")
    with_keychain = dataclasses.replace(paths, keychain=True, security_bin=FAKE_SECURITY)
    make_deps(with_keychain, clock)
    assert not (keychain / "JobHunt__cv-workspace-git-token").exists()
    assert (keychain / "JobHunt__gmail-app-password").exists()                   # the mailbox password stays
    deletes = lambda: (keychain / "argv.log").read_text().count("delete-generic-password")
    assert deletes() == 1
    make_deps(with_keychain, clock)
    assert deletes() == 1                                                       # once, not at every start


def test_the_folder_of_an_old_application_is_kept_as_a_note(tmp_path):
    db_only = next(i for i, sql in enumerate(MIGRATIONS) if "DROP COLUMN tracker_row" in sql)
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    for sql in MIGRATIONS[:db_only]:
        db.executescript(sql)
    db.execute(f"PRAGMA user_version = {db_only}")
    for company in ("A", "B"):
        db.execute("INSERT INTO leads(company, title, category, first_seen_at, last_seen_at) VALUES (?, 'W', 'technical', 'x', 'x')", (company,))
    db.execute("INSERT INTO applications(lead_id, status, folder, updated_at) VALUES (1, 'applied', 'hybrid/2026-11_A_W', '2026-11-20T10:00:00+00:00')")
    db.execute("INSERT INTO applications(lead_id, status, folder, updated_at) VALUES (2, 'applied', NULL, 'x')")
    for n in (1, 2):                                                            # two versions saved to folders: the newer stays chosen
        db.execute("INSERT INTO cv_versions(lead_id, n, category, language, draft, tex, pdf_path, guard, changes, created_at, "
                   "saved_folder) VALUES (1, ?, 'technical', 'en', '{}', '', '', '{}', '{}', 'x', 'hybrid/2026-11_A_W')", (n,))
    db.commit()
    db.close()
    store = Store(path)
    assert [(e["kind"], e["detail"], e["at"]) for e in store.list_events(1)] == [
        ("note", "Folder in the CV repo: hybrid/2026-11_A_W", "2026-11-20T10:00:00+00:00")]
    assert store.list_events(2) == []
    assert [v["saved"] for v in store.list_versions(1)] == [False, True]

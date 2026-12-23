"""One CV chosen per application; the CV repo folder in data/; what an older install leaves behind (config keys, the
folder of an application)."""
import dataclasses
import json
import os
import sqlite3
from pathlib import Path

import pytest

from jobhunt.config import ConfigStore
from jobhunt.store import MIGRATIONS, Store
from jobhunt.workspace import MAX_TEX_LISTED, tex_files
from tests.conftest import make_client, make_deps
from tests.helpers import lead_of, make_cv

MUELLER = "Müller & Söhne GmbH"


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

def test_the_cv_repo_is_no_setting_any_more(client, tmp_path):
    """The CV repo is data/cv_repo: Settings take no folder path."""
    r = client.put("/api/settings", json={"cv_repo": str(tmp_path)})
    assert r.status_code == 422 and "cv_repo" not in client.get("/api/settings").json()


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


# ---- what an older install leaves behind -----------------------------------------------------------------------

def test_an_old_config_is_written_once_without_its_removed_keys(tmp_path):
    home = tmp_path / "home"
    home.mkdir(mode=0o700)
    path = home / "config.json"
    path.write_text(json.dumps({"cv_repo": "/x/jobHunt", "git_token": "olp_OldTokenOldTokenOldToken1234",
                                "workspace": {"kind": "overleaf", "url": "https://git.overleaf.com/1"},
                                "fact_check": True, "strict_names": False, "pull_on_start": True, "weekly_goal": 3}))
    store = ConfigStore(home)
    assert store.load().weekly_goal == 3
    data = json.loads(path.read_text())
    assert data["weekly_goal"] == 3 and not {"cv_repo", "pull_on_start", "git_token", "workspace", "fact_check", "strict_names"} & set(data)
    assert path.stat().st_mode & 0o777 == 0o600
    before = path.stat().st_mtime_ns
    store.load()
    assert path.stat().st_mtime_ns == before                                    # written once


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

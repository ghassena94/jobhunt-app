"""The whole path through the routes: choose a folder on this Mac that holds a CV in another class → read →
propose → review → write; then the rest of the app on that folder: a CV run and choosing it for the application.
Nothing is committed or pushed."""
import pytest

from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_import_source import FIXTURES, docx_of

BANK = ["application_cvs/business/base_cv.tex", "application_cvs/hybrid/base_cv.tex", "application_cvs/technical/base_cv.tex",
        "master_cv.tex", "resume.cls"]


@pytest.fixture
def connected(paths, clock, tmp_path):
    """A new install whose CV folder holds a moderncv CV in main.tex, chosen in Settings."""
    import dataclasses
    deps = make_deps(dataclasses.replace(paths, cv_repo=tmp_path / "no-such-folder"), clock)
    client = make_client(deps)
    folder = tmp_path / "my-cv"
    (folder / "notes").mkdir(parents=True)
    (folder / "main.tex").write_text((FIXTURES / "moderncv.tex").read_text())
    (folder / "notes" / "todo.tex").write_text("x")
    assert client.get("/api/workspace").json()["state"] == "not_found"
    r = client.put("/api/settings", json={"cv_repo": str(folder)})
    assert r.status_code == 200, r.text
    assert client.get("/api/workspace").json()["state"] == "needs_import"
    return deps, client, folder


def read_main(client) -> dict:
    r = client.post("/api/workspace/import/read", json={"file": "main.tex"})
    assert r.status_code == 200, r.text
    return r.json()


def test_read_propose_write(connected):
    deps, client, folder = connected
    source = read_main(client)
    assert (source["kind"], source["described"], source["has_outline"]) == ("tex", "LaTeX · moderncv", True)
    assert "Northwind Retail GmbH" in source["text"]

    proposed = client.post("/api/workspace/import/propose", json={"source_id": source["source_id"]}).json()
    assert proposed["how"] == "outline" and proposed["findings"] == [] and proposed["problems"] == [] and proposed["left_out"] == []
    assert proposed["proposal"]["name"] == "Jane Doe"
    assert client.get("/api/meta").json()["ai_budget"]["used"] == 0             # no request was spent

    wrote = client.post("/api/workspace/import/write", json={"source_id": source["source_id"], "proposal": proposed["proposal"]})
    assert wrote.status_code == 200, wrote.text
    assert sorted(wrote.json()["written"]) == BANK and wrote.json()["workspace"]["state"] == "ready"
    assert deps.cv_repo() == folder
    assert (folder / "main.tex").read_text() == (FIXTURES / "moderncv.tex").read_text()       # the user's file is untouched
    health = client.get("/api/settings/health").json()
    assert health["cv_repo"]["ok"] and [p["ok"] for p in health["profiles"]] == [True, True, True]
    assert health["profiles"][0]["bullets"] == 6
    assert not (folder / "application_cvs" / "tracker.md").exists()                       # no tracker any more
    assert client.post("/api/workspace/import/publish").status_code in (404, 405)          # and nothing to push with


def test_added_words_block_the_write_until_the_user_states_them(connected):
    deps, client, _ = connected
    source = read_main(client)
    proposal = client.post("/api/workspace/import/propose", json={"source_id": source["source_id"]}).json()["proposal"]
    proposal["sections"][0]["entries"][0]["bullets"].append("Led a team of 40 engineers in Rust.")
    checked = client.post("/api/workspace/import/check", json={"source_id": source["source_id"], "proposal": proposal}).json()
    assert checked["blocking"] == 1 and checked["findings"][0]["words"] == ["Led", "team", "40", "Rust"]
    refused = client.post("/api/workspace/import/write", json={"source_id": source["source_id"], "proposal": proposal})
    assert refused.status_code == 409 and refused.json()["error"]["code"] == "import_refused"
    assert "Rust" in refused.json()["error"]["message"] and not (deps.cv_repo() / "master_cv.tex").exists()
    stated = client.post("/api/workspace/import/write", json={"source_id": source["source_id"], "proposal": proposal, "allow_added": True})
    assert stated.status_code == 200 and "Led a team of 40 engineers in Rust." in (deps.cv_repo() / "master_cv.tex").read_text()


def test_an_uploaded_docx_goes_through_the_ai_once_and_what_it_adds_is_found(connected):
    _, client, _ = connected
    data = docx_of([("Lena Fischer", False), ("lena@fischer.example", False), ("## Experience", False),
                    ("Marketing Manager|2020 – 2024|Proseware GmbH|Berlin", False), ("Grew newsletter subscribers from 4,000 to 19,000.", True),
                    ("## Skills", False), ("Tools: SEO, Google Analytics, HubSpot", False), ("[fake:invent]", False)])
    read = client.post("/api/workspace/import/read?name=Lebenslauf.docx", content=data, headers={"Content-Type": "application/octet-stream"})
    assert read.status_code == 200 and read.json()["kind"] == "docx" and read.json()["has_outline"] is False
    proposed = client.post("/api/workspace/import/propose", json={"source_id": read.json()["source_id"]}).json()
    assert proposed["how"] == "ai" and client.get("/api/meta").json()["ai_budget"]["used"] == 1
    assert proposed["proposal"]["sections"][0]["entries"][0]["subtitle"] == "Proseware GmbH"
    assert {w for f in proposed["findings"] if f["kind"] == "added" for w in f["words"]} >= {"Rust", "300"}
    assert any("summary is empty" in p for p in proposed["problems"])


def test_without_an_ai_a_file_without_structure_says_what_to_do(paths, clock, tmp_path, cv_repo):
    deps = make_deps(paths, clock, provider_override=None)
    client = make_client(deps)
    read = client.post("/api/workspace/import/read?name=cv.txt", content=b"Jane Doe\nEngineer at Acme since 2020.\n" * 5,
                       headers={"Content-Type": "text/plain"})
    r = client.post("/api/workspace/import/propose", json={"source_id": read.json()["source_id"]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "import_needs_ai"


def test_only_files_of_the_workspace_are_read(connected, tmp_path):
    _, client, _ = connected
    (tmp_path / "secret.tex").write_text("\\documentclass{article}\\begin{document}" + "secret " * 40 + "\\end{document}")
    for name in ("../secret.tex", str(tmp_path / "secret.tex"), "../../secret.tex", ".git/config", "nothing.tex"):
        r = client.post("/api/workspace/import/read", json={"file": name})
        assert r.status_code == 422 and "secret secret" not in r.text, name


def test_an_input_can_not_reach_outside_the_workspace(connected, tmp_path):
    deps, client, _ = connected
    (tmp_path / "outside.tex").write_text("TOP SECRET OUTSIDE")
    body = "Jane Doe, engineer at Acme since 2020, builds data pipelines in Python and SQL for retail analytics teams. "
    (deps.cv_repo() / "evil.tex").write_text("\\documentclass{article}\\begin{document}" + body + "\\input{../../../outside.tex}"
                                             "\\input{" + str(tmp_path / "outside.tex") + "}\\end{document}")
    r = client.post("/api/workspace/import/read", json={"file": "evil.tex"})
    assert r.status_code == 200 and "TOP SECRET" not in r.text


def test_a_restart_forgets_what_was_read_and_says_so(connected):
    _, client, _ = connected
    r = client.post("/api/workspace/import/propose", json={"source_id": "0123456789ab"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "import_source_gone"


def test_unreadable_and_oversized_uploads(connected):
    _, client, _ = connected
    r = client.post("/api/workspace/import/read?name=cv.pages", content=b"x" * 300, headers={"Content-Type": "application/octet-stream"})
    assert r.status_code == 422 and "Upload your CV as" in r.json()["error"]["message"]
    big = client.post("/api/workspace/import/read?name=cv.pdf", content=b"x" * (10 * 1024 * 1024 + 1), headers={"Content-Type": "application/pdf"})
    assert big.status_code == 422 and "larger than 10 MB" in big.json()["error"]["message"]


def test_the_owners_bank_is_never_overwritten_by_an_import(client, cv_repo):
    before = (cv_repo / "master_cv.tex").read_text()
    source = client.post("/api/workspace/import/read", json={"file": "main.tex"}).json()
    proposed = client.post("/api/workspace/import/propose", json={"source_id": source["source_id"]}).json()
    assert proposed["how"] == "exact" and proposed["blocking"] == 0
    r = client.post("/api/workspace/import/write", json={"source_id": source["source_id"], "proposal": proposed["proposal"]})
    assert r.status_code == 409 and "never overwrites" in r.json()["error"]["message"]
    assert (cv_repo / "master_cv.tex").read_text() == before


# ---- everything else on an imported folder ---------------------------------------------------------------

def test_make_cv_and_choose_it_on_an_imported_folder(connected):
    deps, client, folder = connected
    source = read_main(client)
    proposal = client.post("/api/workspace/import/propose", json={"source_id": source["source_id"]}).json()["proposal"]
    assert client.post("/api/workspace/import/write", json={"source_id": source["source_id"], "proposal": proposal}).status_code == 200
    files = sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file())

    added = client.post("/api/leads", json={"company": "Fabrikam", "title": "Data Engineer", "category": "technical"})
    assert added.status_code == 201, added.text
    lead_id = added.json()["lead"]["id"]
    version = make_cv(client, lead_id, category="technical")
    tex = client.get(f"/api/cv-versions/{version['id']}/tex").text
    assert "Senior Data Engineer" in tex and "Jane Doe" in tex and "B.Sc. Mathematics" in tex
    saved = client.post(f"/api/cv-versions/{version['id']}/save", json={})
    assert saved.status_code == 200, saved.text
    assert saved.json()["application"]["status"] == "to-apply"
    assert sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()) == files   # no Application folder

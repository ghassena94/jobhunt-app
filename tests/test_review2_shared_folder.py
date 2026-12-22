"""Independent review 2 — the folder of an application is read from tracker.md. A row that names
the folder of another application (a row copied by hand and not finished) made the next "Save to
applications" of that job write its cv.tex, cv.pdf and job.md over the other application's. S9."""
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import FOLDER, MUELLER


def test_saving_never_writes_into_the_folder_of_another_application(client, deps, cv_repo):
    first = lead_of(client, MUELLER)
    version = make_cv(client, first["id"], category="hybrid")
    assert client.post(f"/api/cv-versions/{version['id']}/save", json={}).json()["folder"] == FOLDER
    folder = cv_repo / "application_cvs" / FOLDER
    before = {name: (folder / name).read_bytes() for name in ("cv.tex", "cv.pdf", "job.md")}

    # the user copies the row in tracker.md for another job and leaves the folder as it was
    tracker = cv_repo / "application_cvs" / "tracker.md"
    tracker.write_text(tracker.read_text(encoding="utf-8")
                       + f"| 2026-11-28 | Northwind AG | AI Platform Working Student (German speaking) | technical | {FOLDER} | to-apply | |\n",
                       encoding="utf-8")
    from jobhunt.cvrepo import read_cv_repo
    assert read_cv_repo(deps) is None                                     # as at the next start or pull
    second = lead_of(client, "Northwind AG")
    assert second["application_status"] == "to-apply"

    other = make_cv(client, second["id"], comment="emphasize Odoo")
    saved = client.post(f"/api/cv-versions/{other['id']}/save", json={})
    assert saved.status_code == 200
    own = saved.json()["folder"]
    assert own == "technical/2026-11_Northwind-AG_AI-Platform-Working-Student-German"
    assert {name: (folder / name).read_bytes() for name in before} == before
    assert "Northwind AG" in (cv_repo / "application_cvs" / own / "job.md").read_text(encoding="utf-8")
    rows = [line for line in tracker.read_text(encoding="utf-8").splitlines() if FOLDER in line]
    assert len(rows) == 1 and MUELLER in rows[0]

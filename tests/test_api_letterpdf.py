"""T69 — ready-to-upload files over HTTP (S2) and in the application folder (S9): the letter PDF, the
recruiter's file names, Save, the downloads."""
import io
import os

import pypdf
import pytest

from jobhunt.applications import PathNotAllowed, save_cover_letter
from jobhunt.cv.ats import extract_text
from jobhunt.cv.compile import FakeCompiler
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import FOLDER, MUELLER

CV_NAME = "Example_Alex_CV_Mueller_Soehne.pdf"
LETTER_EN = "Example_Alex_Cover_Letter_Mueller_Soehne.pdf"
LETTER_DE = "Example_Alex_Anschreiben_Mueller_Soehne.pdf"
POSTING = "We build AI agents for support teams.\nMüller & Söhne GmbH\nHauptstr. 12, 10115 Berlin"


@pytest.fixture
def mueller(client):
    lead = lead_of(client, MUELLER)
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": POSTING})
    return lead


def write_letter(client, lead_id, language="en", comment=""):
    r = client.post(f"/api/leads/{lead_id}/cover-letter", json={"language": language, "comment": comment})
    assert r.status_code == 200, r.text
    return r.json()["cover_letter"]


def saved_cv(client, lead_id, **body):
    version = make_cv(client, lead_id, category="hybrid", **body)
    r = client.post(f"/api/cv-versions/{version['id']}/save")
    assert r.status_code == 200, r.text
    return version, r.json()


def folder_of(deps):
    return deps.paths.cv_repo / "application_cvs" / FOLDER


# ---- the letter PDF ------------------------------------------------------------------------------

def test_make_pdf_compiles_the_letter_and_says_what_came_out(client, deps, mueller):
    write_letter(client, mueller["id"], "de")
    r = client.post(f"/api/leads/{mueller['id']}/cover-letter/pdf")
    assert r.status_code == 200, r.text
    pdf = r.json()["cover_letter"]["pdf"]
    assert pdf["pages"] == 1 and pdf["one_page"] is True and pdf["layout"] == "11 pt"
    assert pdf["filename"] == LETTER_DE and pdf["made_on"] == "2026-11-28"
    assert pdf["ats"]["ok"] is True and pdf["ats"]["lines_found"] == pdf["ats"]["lines_total"]
    assert pdf["recipient"] == ["Müller & Söhne GmbH", "Hauptstr. 12", "10115 Berlin"]      # the posting states the address
    got = client.get(f"/api/leads/{mueller['id']}/cover-letter/pdf")
    assert got.status_code == 200 and got.headers["content-type"] == "application/pdf"
    assert got.headers["content-disposition"] == f'inline; filename="{LETTER_DE}"'
    text = extract_text(got.content)
    assert "Berlin, 28. November 2026" in text and "Bewerbung als Werkstudent KI/Agenten" in text
    assert "Hauptstr. 12" in text and "Mit freundlichen Grüßen" in text and "Alex Example" in text
    down = client.get(f"/api/leads/{mueller['id']}/cover-letter/pdf?download=1")
    assert down.headers["content-disposition"] == f'attachment; filename="{LETTER_DE}"' and down.content == got.content


def test_the_pdf_is_compiled_once_and_again_when_the_letter_the_recipient_or_the_day_changes(client, deps, clock, mueller):
    from datetime import datetime, timezone
    compiler = deps.compiler
    lead_id = mueller["id"]
    letter = write_letter(client, lead_id)
    assert client.get(f"/api/leads/{lead_id}/cover-letter/pdf").status_code == 200           # made on demand
    client.get(f"/api/leads/{lead_id}/cover-letter/pdf")
    assert len(compiler.calls) == 1
    client.put(f"/api/leads/{lead_id}/cover-letter", json={"text": letter["text"].replace("Dear Hiring Team,", "Dear Ms Weber,")})
    assert "Dear Ms Weber," in extract_text(client.get(f"/api/leads/{lead_id}/cover-letter/pdf").content)
    assert len(compiler.calls) == 2
    r = client.put(f"/api/leads/{lead_id}/cover-letter/recipient", json={"text": "Müller & Söhne GmbH\nz. Hd. Frau Weber\nPostfach 1\n10115 Berlin"})
    assert r.status_code == 200 and r.json()["cover_letter"]["recipient"] == "Müller & Söhne GmbH\nz. Hd. Frau Weber\nPostfach 1\n10115 Berlin"
    text = extract_text(client.get(f"/api/leads/{lead_id}/cover-letter/pdf").content)
    assert "z. Hd. Frau Weber" in text and "Hauptstr. 12" not in text and len(compiler.calls) == 3
    clock.now = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
    assert "Berlin, 1 December 2026" in extract_text(client.get(f"/api/leads/{lead_id}/cover-letter/pdf").content)
    assert len(compiler.calls) == 4
    assert client.post(f"/api/leads/{lead_id}/cover-letter/pdf").status_code == 200           # the button always compiles
    assert len(compiler.calls) == 5
    r = client.put(f"/api/leads/{lead_id}/cover-letter/recipient", json={"text": "  "})      # empty: back to the default
    assert r.json()["cover_letter"]["recipient"] is None
    assert "Hauptstr. 12" in extract_text(client.get(f"/api/leads/{lead_id}/cover-letter/pdf").content)


def test_letter_pdf_errors_are_clear(client, paths, clock, mueller):
    lead_id = mueller["id"]
    for call in (client.post, client.get):
        r = call(f"/api/leads/{lead_id}/cover-letter/pdf")
        assert r.status_code == 409 and r.json()["error"]["code"] == "no_cover_letter"
    assert client.get("/api/leads/99999/cover-letter/pdf").status_code == 404
    assert client.put(f"/api/leads/{lead_id}/cover-letter/recipient", json={"text": "x"}).status_code == 409
    assert client.put(f"/api/leads/{lead_id}/cover-letter/recipient", json={"text": "x" * 601}).status_code == 422
    write_letter(client, lead_id)
    broken = make_client(make_deps(paths, clock, compiler=FakeCompiler(fail_with="! LaTeX Error: File `resume.cls' not found.")))
    r = broken.post(f"/api/leads/{lead_id}/cover-letter/pdf")
    assert r.status_code == 409 and r.json()["error"]["code"] == "compile_failed"
    assert "resume.cls" in r.json()["error"]["message"]


def test_a_two_page_letter_is_served_and_says_so(client, paths, clock, mueller):
    tight = make_client(make_deps(paths, clock, compiler=FakeCompiler(letter_chars_per_page=150)))
    write_letter(tight, mueller["id"])
    pdf = tight.post(f"/api/leads/{mueller['id']}/cover-letter/pdf").json()["cover_letter"]["pdf"]
    assert pdf["one_page"] is False and pdf["pages"] > 1 and pdf["layout"] == "10 pt"
    assert len(pypdf.PdfReader(io.BytesIO(tight.get(f"/api/leads/{mueller['id']}/cover-letter/pdf").content)).pages) == pdf["pages"]


# ---- the lead detail says what the files will be called ----------------------------------------------

def test_lead_detail_carries_the_upload_names(client, mueller):
    upload = client.get(f"/api/leads/{mueller['id']}").json()["upload"]
    assert upload == {"cv": CV_NAME, "letter": LETTER_DE, "cv_version_id": None,           # no letter yet: what Auto would give
                      "recipient": ["Müller & Söhne GmbH", "Hauptstr. 12", "10115 Berlin"]}  # (a German job title)
    write_letter(client, mueller["id"], "en")
    version = make_cv(client, mueller["id"], category="hybrid")
    upload = client.get(f"/api/leads/{mueller['id']}").json()["upload"]
    assert upload["letter"] == LETTER_EN and upload["cv_version_id"] == version["id"]      # the letter there is decides
    client.put(f"/api/leads/{mueller['id']}/cover-letter/recipient", json={"text": "Müller & Söhne GmbH\nPostfach 7"})
    assert client.get(f"/api/leads/{mueller['id']}").json()["upload"]["recipient"] == ["Müller & Söhne GmbH", "Postfach 7"]


# ---- downloads -----------------------------------------------------------------------------------

def test_cv_download_has_the_recruiters_name_and_prefers_the_saved_version(client, mueller):
    lead_id = mueller["id"]
    assert client.get(f"/api/leads/{lead_id}/upload/cv.pdf").status_code == 404
    v1, _ = saved_cv(client, lead_id)
    v2 = make_cv(client, lead_id, category="hybrid", comment="[fake:long]")                 # newer, not saved
    r = client.get(f"/api/leads/{lead_id}/upload/cv.pdf")
    assert r.status_code == 200 and r.headers["content-disposition"] == f'attachment; filename="{CV_NAME}"'
    assert r.content == client.get(f"/api/cv-versions/{v1['id']}/pdf").content
    assert client.get(f"/api/leads/{lead_id}/upload/cv.pdf?version_id={v2['id']}").content == \
        client.get(f"/api/cv-versions/{v2['id']}/pdf").content
    other = lead_of(client, "Northwind AG")
    assert client.get(f"/api/leads/{other['id']}/upload/cv.pdf?version_id={v2['id']}").status_code == 404


# ---- Save ----------------------------------------------------------------------------------------

def test_saving_the_cv_also_writes_it_under_the_recruiters_name(client, deps, mueller):
    version, _ = saved_cv(client, mueller["id"])
    folder = folder_of(deps)
    assert sorted(p.name for p in folder.iterdir()) == [CV_NAME, "cv.pdf", "cv.tex", "job.md"]
    assert (folder / CV_NAME).read_bytes() == (folder / "cv.pdf").read_bytes()


def test_saving_the_letter_writes_text_tex_and_the_named_pdf(client, deps, mueller):
    lead_id = mueller["id"]
    write_letter(client, lead_id, "de")
    saved_cv(client, lead_id)
    r = client.post(f"/api/leads/{lead_id}/cover-letter/save")
    assert r.status_code == 200, r.text
    doc = r.json()["cover_letter"]
    assert doc["saved_path"] == f"{FOLDER}/cover_letter.md" and doc["saved_pdf"] == f"{FOLDER}/{LETTER_DE}"
    assert r.json()["pdf_error"] is None
    folder = folder_of(deps)
    assert sorted(p.name for p in folder.iterdir()) == [LETTER_DE, CV_NAME, "cover_letter.md", "cover_letter.tex", "cv.pdf", "cv.tex", "job.md"]
    assert (folder / LETTER_DE).read_bytes() == client.get(f"/api/leads/{lead_id}/cover-letter/pdf").content
    tex = (folder / "cover_letter.tex").read_text(encoding="utf-8")
    assert "% jobhunt: cover letter" in tex and "Bewerbung als Werkstudent KI/Agenten" in tex
    assert [e["kind"] for e in deps.store.list_events(lead_id)][-1] == "letter_saved"


def test_one_save_of_the_cv_takes_the_letter_along(client, deps, mueller):
    lead_id = mueller["id"]
    write_letter(client, lead_id)
    _, answer = saved_cv(client, lead_id)
    assert answer["letter"] == {"saved_path": f"{FOLDER}/cover_letter.md", "saved_pdf": f"{FOLDER}/{LETTER_EN}", "pdf_error": None}
    assert {LETTER_EN, CV_NAME, "cover_letter.md"} <= {p.name for p in folder_of(deps).iterdir()}
    assert client.get(f"/api/leads/{lead_id}").json()["docs"]["cover_letter"]["saved_pdf"] == f"{FOLDER}/{LETTER_EN}"
    other = lead_of(client, "Northwind AG")                                # a job without a letter: nothing about one
    version = make_cv(client, other["id"])
    assert client.post(f"/api/cv-versions/{version['id']}/save").json()["letter"] is None


def test_a_letter_in_the_other_language_replaces_the_file_of_the_first(client, deps, mueller):
    lead_id = mueller["id"]
    write_letter(client, lead_id, "en")
    saved_cv(client, lead_id)
    client.post(f"/api/leads/{lead_id}/cover-letter/save")
    mine = folder_of(deps) / "Zeugnis_Anschreiben.txt"
    mine.write_text("my own file")
    write_letter(client, lead_id, "de")
    client.post(f"/api/leads/{lead_id}/cover-letter/save")
    names = {p.name for p in folder_of(deps).iterdir()}
    assert LETTER_DE in names and LETTER_EN not in names and mine.name in names and CV_NAME in names


def test_a_letter_that_does_not_compile_is_still_saved_as_text(client, paths, clock, deps, mueller):
    lead_id = mueller["id"]
    write_letter(client, lead_id)
    saved_cv(client, lead_id)
    broken = make_client(make_deps(paths, clock, compiler=FakeCompiler(fail_with="! Emergency stop.")))
    broken.put(f"/api/leads/{lead_id}/cover-letter", json={"text": "Dear team,\n\nA new text.\n\nBest,\nAlex Example"})
    r = broken.post(f"/api/leads/{lead_id}/cover-letter/save")
    assert r.status_code == 200 and r.json()["cover_letter"]["saved_path"] == f"{FOLDER}/cover_letter.md"
    assert r.json()["cover_letter"]["saved_pdf"] is None and "Emergency stop" in r.json()["pdf_error"]
    assert (folder_of(deps) / "cover_letter.md").read_text(encoding="utf-8").startswith("Dear team,\n\nA new text.")


def test_named_files_never_follow_a_link_out_of_the_folder(client, deps, tmp_path, mueller):
    lead_id = mueller["id"]
    saved_cv(client, lead_id)
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"mine")
    folder = folder_of(deps)
    os.symlink(outside, folder / LETTER_EN)
    with pytest.raises(PathNotAllowed):
        save_cover_letter(lead_id, "Dear team,\n\nHello.", store=deps.store, cv_repo=deps.paths.cv_repo, clock=deps.clock,
                          files={LETTER_EN: b"%PDF-1.4 new"})
    assert outside.read_bytes() == b"mine" and not (folder / "cover_letter.md").exists()      # checked before anything is written
    (folder / LETTER_EN).unlink()
    (folder / CV_NAME).unlink()
    os.symlink(outside, folder / CV_NAME)
    version = make_cv(client, lead_id, category="hybrid")
    assert client.post(f"/api/cv-versions/{version['id']}/save").status_code == 400
    assert outside.read_bytes() == b"mine"


def test_file_names_in_save_are_only_names(client, deps, mueller):
    saved_cv(client, mueller["id"])
    for name in ("../x.pdf", "a/b.pdf", ".hidden.pdf", "", "cv.tex", "job.md", "x.sh"):
        with pytest.raises(PathNotAllowed):
            save_cover_letter(mueller["id"], "Dear team,\n\nHello.", store=deps.store, cv_repo=deps.paths.cv_repo, clock=deps.clock,
                              files={name: b"x"})


def test_publish_takes_the_named_files_with_the_application_folder(client, deps, mueller):
    from jobhunt.applications import _own_paths
    saved_cv(client, mueller["id"])
    assert f"application_cvs/{FOLDER}" in _own_paths(deps.store, deps.paths.cv_repo)       # the folder as a whole: every file in it


# ---- T76: the margin (REVIEW I3-11) ---------------------------------------------------------------

def test_the_pdf_of_a_letter_with_an_unbreakable_word_says_so(paths, clock, mueller):
    deps = make_deps(paths, clock, compiler=FakeCompiler(max_word=60))
    client = make_client(deps)
    text = "Dear Hiring Team,\n\nMy project " + "Supercalifragilistic" * 5 + " taught me a lot.\n\nKind regards,\nAlex Example"
    assert client.put(f"/api/leads/{mueller['id']}/cover-letter", json={"text": text}).status_code == 200
    pdf = client.post(f"/api/leads/{mueller['id']}/cover-letter/pdf").json()["cover_letter"]["pdf"]
    assert [f["rule"] for f in pdf["margin"]] == ["margin"] and pdf["margin"][0]["excerpt"].startswith("Supercalifragilistic")
    assert pdf["one_page"] is True                      # still a PDF: the finding is a warning, not a refusal

"""The CVs view: the routes; one `@tectonic` compile of the real bank."""
import io
import os

import pypdf
import pytest

from jobhunt.cv.compile import TectonicCompiler
from tests.conftest import TECTONIC, make_client, make_deps

BASE_NAMES = ["general", "bank", "base-technical", "base-business", "base-hybrid"]


def cvs(client) -> list[dict]:
    r = client.get("/api/cvs")
    assert r.status_code == 200, r.text
    return r.json()["cvs"]


def touch_later(path) -> None:
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))


# ---- GET /api/cvs -------------------------------------------------------------------------------

def test_the_documents_are_listed_with_the_starting_cv_of_every_target(client):
    listed = cvs(client)
    assert [c["name"] for c in listed] == BASE_NAMES
    assert [(c["kind"], c["title"], c["path"]) for c in listed] == [
        ("general", "General CV", "main.tex"), ("bank", "Bullet bank", "master_cv.tex"),
        ("base", "Technical base", "application_cvs/technical/base_cv.tex"),
        ("base", "Business / IS base", "application_cvs/business/base_cv.tex"),
        ("base", "Hybrid base", "application_cvs/hybrid/base_cv.tex")]
    assert [c["category"] for c in listed] == [None, None, "technical", "business", "hybrid"]
    assert all(c["pdf_url"] == f"/api/cvs/{c['name']}/pdf" for c in listed)


def test_document_that_does_not_exist_is_not_listed(client, cv_repo):
    (cv_repo / "main.tex").unlink()
    assert [c["name"] for c in cvs(client)] == BASE_NAMES[1:]
    assert client.get("/api/cvs/general/pdf").status_code == 404


# ---- GET /api/cvs/{name}/pdf --------------------------------------------------------------------

def test_base_document_is_compiled_on_demand_and_cached(client, deps):
    r = client.get("/api/cvs/base-technical/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert len(pypdf.PdfReader(io.BytesIO(r.content)).pages) == 1
    assert "inline" in r.headers["content-disposition"]
    assert len(deps.compiler.calls) == 1 and "\\begin{rSection}{Work Experience}" in deps.compiler.calls[0]
    assert client.get("/api/cvs/base-technical/pdf").content == r.content
    assert len(deps.compiler.calls) == 1                                       # served from data/cv/base
    assert len(list((deps.paths.data_dir / "cv" / "base").glob("base-technical-*.pdf"))) == 1


def test_changed_tex_is_recompiled_on_the_next_request(client, deps, cv_repo):
    client.get("/api/cvs/bank/pdf")
    touch_later(cv_repo / "master_cv.tex")
    client.get("/api/cvs/bank/pdf")
    assert len(deps.compiler.calls) == 2
    assert len(list((deps.paths.data_dir / "cv" / "base").glob("bank-*.pdf"))) == 1    # the old one is gone
    touch_later(cv_repo / "resume.cls")                                         # the class changes every CV
    client.get("/api/cvs/bank/pdf")
    assert len(deps.compiler.calls) == 3


# ---- GET /api/cvs/starting/{target}/pdf: the CV tab of a job without a CV of its own -------------------------------

def test_the_starting_cv_of_a_target_is_its_own(client):
    r = client.get("/api/cvs/starting/business/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content == client.get("/api/cvs/base-business/pdf").content


def test_a_job_outside_every_target_shows_the_starting_cv_generate_would_use(client):
    # this CV repo has no general starting CV: one of the old categories stands in for it, as when a CV is made
    other = client.get("/api/cvs/starting/other/pdf")
    assert other.status_code == 200
    assert other.content == client.get("/api/cvs/base-hybrid/pdf").content
    assert client.get("/api/cvs/starting/no-such-target/pdf").content == other.content
    assert client.get("/api/cvs/starting/..%2F..%2Fx/pdf").status_code == 404


def test_unknown_names_and_paths_are_404(client):
    for name in ("nope", "base-", "tailored-hybrid-..", "..%2F..%2Fetc%2Fpasswd", "base-technical%2F..%2F..%2Fx"):
        r = client.get(f"/api/cvs/{name}/pdf")
        assert r.status_code == 404, name


def test_document_that_does_not_compile_is_a_clear_error(paths, clock):
    from jobhunt.cv.compile import FakeCompiler
    client = make_client(make_deps(paths, clock, compiler=FakeCompiler(fail_with="! Undefined control sequence.\nl.12 \\foo")))
    r = client.get("/api/cvs/general/pdf")
    assert r.status_code == 502 and r.json()["error"]["code"] == "compile_failed"
    assert "Undefined control sequence" in r.json()["error"]["message"]


@pytest.mark.tectonic
def test_bullet_bank_compiles_with_real_tectonic(paths, clock):
    compiler = TectonicCompiler(TECTONIC or "tectonic", paths.data_dir / "build")
    client = make_client(make_deps(paths, clock, compiler=compiler))
    r = client.get("/api/cvs/bank/pdf")
    assert r.status_code == 200, r.text
    text = pypdf.PdfReader(io.BytesIO(r.content)).pages[0].extract_text()
    assert "ALEX EXAMPLE" in text and "Acme Motors" in text

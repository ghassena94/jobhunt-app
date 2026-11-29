"""T23 — CVs and Research views. S2: the routes; one `@tectonic` compile of the real bank."""
import io
import os

import pypdf
import pytest

from jobhunt.cv.compile import TectonicCompiler
from tests.conftest import TECTONIC, make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import FOLDER, MUELLER

BASE_NAMES = ["general", "bank", "base-technical", "base-hybrid", "base-business"]
REPORT = """# Aim for AI deployment roles

Some **bold** text and a [link](https://example.org/a?b=1&c=2).

<script>window.__pwned = 1</script>

[click me](javascript:alert(1))

| Role | Fit |
|---|---|
| AI Engineer | **Strong** |
"""


def cvs(client) -> list[dict]:
    r = client.get("/api/cvs")
    assert r.status_code == 200, r.text
    return r.json()["cvs"]


def touch_later(path) -> None:
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))


def saved_cv(client) -> dict:
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"], category="hybrid")
    assert client.post(f"/api/cv-versions/{version['id']}/save").status_code == 200
    return lead


# ---- GET /api/cvs -------------------------------------------------------------------------------

def test_the_five_base_documents_are_listed_in_a_fixed_order(client):
    listed = cvs(client)
    assert [c["name"] for c in listed] == BASE_NAMES
    assert [(c["kind"], c["title"], c["path"]) for c in listed] == [
        ("general", "General CV", "main.tex"), ("bank", "Bullet bank", "master_cv.tex"),
        ("base", "Technical base", "application_cvs/technical/base_cv.tex"),
        ("base", "Hybrid base", "application_cvs/hybrid/base_cv.tex"),
        ("base", "Business base", "application_cvs/business/base_cv.tex")]
    assert [c["category"] for c in listed] == [None, None, "technical", "hybrid", "business"]
    assert all(c["pdf_url"] == f"/api/cvs/{c['name']}/pdf" and c["lead_id"] is None for c in listed)


def test_saved_tailored_cv_is_listed_with_its_lead(client):
    lead = saved_cv(client)
    tailored = [c for c in cvs(client) if c["kind"] == "tailored"]
    assert [(c["title"], c["category"], c["lead_id"], c["path"]) for c in tailored] == [
        ("Müller & Söhne GmbH — Werkstudent (m/w/d) KI/Agenten", "hybrid", lead["id"], f"application_cvs/{FOLDER}/cv.tex")]
    assert tailored[0]["name"] == "tailored-hybrid-2026-11_Mueller-Soehne-GmbH_Werkstudent-KI-Agenten"


def test_document_that_does_not_exist_is_not_listed(client, cv_repo):
    (cv_repo / "main.tex").unlink()
    assert [c["name"] for c in cvs(client)] == BASE_NAMES[1:]
    assert client.get("/api/cvs/general/pdf").status_code == 404


def test_template_and_folders_without_a_cv_are_not_tailored_cvs(client, cv_repo):
    (cv_repo / "application_cvs" / "hybrid" / "2026-11_Empty_Folder").mkdir()
    (cv_repo / "application_cvs" / "hybrid" / "_draft").mkdir()
    (cv_repo / "application_cvs" / "hybrid" / "_draft" / "cv.tex").write_text("x")
    assert [c["name"] for c in cvs(client)] == BASE_NAMES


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


def test_tailored_cv_is_served_from_its_folder_without_compiling(client, deps, cv_repo):
    saved_cv(client)
    before = len(deps.compiler.calls)
    name = [c for c in cvs(client) if c["kind"] == "tailored"][0]["name"]
    r = client.get(f"/api/cvs/{name}/pdf")
    assert r.status_code == 200 and r.content == (cv_repo / "application_cvs" / FOLDER / "cv.pdf").read_bytes()
    assert len(deps.compiler.calls) == before
    touch_later(cv_repo / "application_cvs" / FOLDER / "cv.tex")               # edited by hand / in Overleaf
    assert client.get(f"/api/cvs/{name}/pdf").status_code == 200
    assert len(deps.compiler.calls) == before + 1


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


# ---- reports ------------------------------------------------------------------------------------

@pytest.fixture
def reports(paths):
    paths.reports_dir.mkdir()
    (paths.reports_dir / "Berlin target roles.md").write_text(REPORT, encoding="utf-8")
    (paths.reports_dir / "notes.md").write_text("no heading here\n", encoding="utf-8")
    (paths.reports_dir / "secret.txt").write_text("not a report", encoding="utf-8")
    return paths.reports_dir


def test_reports_are_listed_with_their_titles(client, reports):
    listed = client.get("/api/reports").json()["reports"]
    assert [(r["name"], r["title"]) for r in listed] == [
        ("Berlin target roles.md", "Aim for AI deployment roles"), ("notes.md", "notes")]


def test_missing_reports_folder_is_an_empty_list(client):
    assert client.get("/api/reports").json() == {"reports": []}


def test_report_is_returned_as_plain_markdown_data(client, reports):
    r = client.get("/api/reports/Berlin%20target%20roles.md")
    assert r.status_code == 200 and r.headers["content-type"] == "application/json"
    assert r.json() == {"name": "Berlin target roles.md", "title": "Aim for AI deployment roles", "markdown": REPORT}
    # the page that shows it may not run inline scripts, whatever the markdown says
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp and "script-src" not in csp and r.headers["x-content-type-options"] == "nosniff"


def test_only_listed_reports_can_be_read(client, reports, paths):
    (paths.reports_dir.parent / "outside.md").write_text("# outside")
    for name in ("secret.txt", "..%2Foutside.md", "nope.md", "%2Fetc%2Fpasswd"):
        assert client.get(f"/api/reports/{name}").status_code == 404, name

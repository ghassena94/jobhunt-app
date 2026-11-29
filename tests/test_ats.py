"""T40 — the ATS readability check: a CV PDF is read back the way a machine reads it.

Pure tests give `read_back` the literal text an extractor returned; a few go through a real PDF
(`text_pdf` → pypdf); the `tectonic` tests compile the fixture CVs and a German CV for real and fail
loudly when a font or class change garbles the text.
"""
from __future__ import annotations

import pytest

from jobhunt.cv.ats import ats_check, extract_text, read_back
from jobhunt.cv.compile import FakeCompiler, TectonicCompiler, text_pdf

from .conftest import TECTONIC

TEX = r"""\documentclass{resume}
\usepackage[T1]{fontenc}
\name{\Large ALEX EXAMPLE}
\address{+49 30 0000000 \ \href{mailto:alex@example.com}{alex@example.com}}

\begin{document}

%----------------------------------------------------------------------
\begin{rSection}{Kurzprofil}
Masterstudent mit Erfahrung in \textbf{Python} und Qualitätssicherung.
\end{rSection}

\begin{rSection}{Berufserfahrung}

\begin{rSubsection}{Werkstudent}{Nov 2024 -- heute}{Acme Motors}{Berlin}
\item Prüfte die Größe der Datensätze für das ,,Händlerportal`` und automatisierte \textbf{Workflows} um 50\%.
\item Baute CI/CD-Pipelines und eine \textquotedbl{}saubere\textquotedbl{} Stra\ss{}enkarte.
\end{rSubsection}

\end{rSection}

\begin{rSection}{Kenntnisse}
\textbf{Programmierung:} Python, SQL \\
\textbf{Sprachen:} Deutsch (C1)
\end{rSection}

\end{document}
"""

# What a healthy PDF of that CV reads as: titles in capitals, a word broken at the line end, the
# dash and the quotes as the font prints them.
CLEAN = """ALEX EXAMPLE
+49 30 0000000 alex@example.com
KURZPROFIL
Masterstudent mit Erfahrung in Python und Qualitäts-
sicherung.
BERUFSERFAHRUNG
Werkstudent Nov 2024 – heute
Acme Motors Berlin
· Prüfte die Größe der Datensätze für das „Händlerportal“ und automatisierte Workflows um 50%.
· Baute CI/CD-Pipelines und eine "saubere" Straßenkarte.
KENNTNISSE
Programmierung: Python, SQL
Sprachen: Deutsch (C1)
"""


def rules(report) -> list[tuple[str, str]]:
    return [(f.rule, f.severity) for f in report.findings]


def test_a_healthy_pdf_text_is_ok_and_every_line_is_found():
    report = read_back(CLEAN, TEX)
    assert report.ok
    assert report.findings == []
    assert (report.lines_found, report.lines_total) == (12, 12)     # 3 titles, 4 header fields, summary, 2 bullets, 2 skill lines
    assert report.text == CLEAN.strip()


def test_umlauts_printed_as_letter_plus_accent_are_named():
    report = read_back(CLEAN.replace("ä", "a¨").replace("ö", "o¨").replace("ü", "u¨"), TEX)
    assert not report.ok
    found = [f for f in report.findings if f.rule == "characters"]
    assert found and all(f.severity == "error" for f in found)
    named = " ".join(f.excerpt for f in found)
    assert "Qualitätssicherung" in named and "Größe" in named and "Händlerportal" in named


def test_sharp_s_printed_as_double_s_is_named():
    report = read_back(CLEAN.replace("ß", "SS"), TEX)
    assert not report.ok
    named = " ".join(f.excerpt for f in report.findings if f.rule == "characters")
    assert "Größe" in named and "Straßenkarte" in named
    assert "Qualitätssicherung" not in named


def test_quotes_that_vanished_are_named():
    report = read_back(CLEAN.replace("„", "").replace("“", "").replace('"', ""), TEX)
    assert not report.ok
    named = " ".join(f.excerpt for f in report.findings if f.rule == "characters")
    assert "Händlerportal" in named and "saubere" in named


def test_a_replacement_sign_is_an_error_even_where_no_line_is_expected():
    report = read_back(CLEAN.replace("+49 30 0000000", "+49 30 000�000"), TEX)
    assert ("characters", "error") in rules(report)
    assert not report.ok


def test_a_pdf_without_text_is_an_error_and_nothing_else_is_reported():
    report = read_back("  \n ", TEX)
    assert not report.ok
    assert rules(report) == [("text", "error")]
    assert report.lines_found == 0


def test_sections_in_another_order_are_reported():
    lines = CLEAN.splitlines()
    skills, rest = lines[10:], lines[:10]
    moved = "\n".join(rest[:2] + skills + rest[2:])            # a two-column layout read column by column
    report = read_back(moved, TEX)
    assert not report.ok
    assert ("order", "error") in rules(report)
    assert report.lines_found == report.lines_total            # every line is there — only the order is wrong


def test_a_missing_line_is_reported_with_its_first_words():
    report = read_back(CLEAN.replace("· Baute CI/CD-Pipelines und eine \"saubere\" Straßenkarte.\n", ""), TEX)
    assert not report.ok
    missing = [f for f in report.findings if f.rule == "content"]
    assert len(missing) == 1 and missing[0].excerpt.startswith("Baute CI/CD-Pipelines")
    assert report.lines_found == 11


def test_the_name_must_be_on_top():
    lines = CLEAN.splitlines()
    report = read_back("\n".join(lines[2:] + lines[:2]), TEX)
    assert ("order", "warning") in rules(report) or ("order", "error") in rules(report)
    assert any("name" in f.message.lower() for f in report.findings)


def test_an_email_address_that_is_not_plain_text_is_reported():
    report = read_back(CLEAN.replace("alex@example.com", "alex (at) example.com"), TEX)
    assert not report.ok
    assert [f.excerpt for f in report.findings if f.rule == "contact"] == ["alex@example.com"]


def test_ligature_signs_are_a_warning_and_the_report_stays_ok():
    report = read_back(CLEAN.replace("Workflows", "Workﬂows"), TEX)
    assert report.ok
    warning = [f for f in report.findings if f.rule == "ligature"]
    assert len(warning) == 1 and warning[0].severity == "warning" and "Workﬂows" in warning[0].excerpt


def test_keywords_found_behind_a_ligature_unreadable_and_not_in_the_cv():
    text = CLEAN.replace("Workflows", "Workﬂows").replace("Python, SQL", "Python, S Q L")
    report = read_back(text, TEX, keywords=["Python", "workflow", "SQL", "Kubernetes", "CI/CD"])
    assert {k.keyword: k.status for k in report.keywords} == {
        "Python": "found", "workflow": "ligature", "SQL": "unreadable", "Kubernetes": "not_in_cv", "CI/CD": "found"}
    assert not report.ok                                       # SQL is in the CV and a machine can not find it
    assert any(f.rule == "keywords" and f.excerpt == "SQL" for f in report.findings)


def test_a_keyword_broken_at_a_line_end_is_found():
    report = read_back(CLEAN, TEX, keywords=["Qualitätssicherung"])
    assert [k.status for k in report.keywords] == ["found"]


def test_a_tex_outside_the_dialect_is_still_checked_for_text_and_signs():
    report = read_back("Some text that is long enough to be a page of a document, really.", r"\documentclass{article}\begin{document}\section{X}\end{document}")
    assert report.ok and report.lines_total == 0
    assert not read_back("Some text with a broken sign � that is long enough to count as text.", "no tex at all").ok


# ---- through a real PDF --------------------------------------------------------------------------

def test_text_pdf_round_trips_umlauts_quotes_and_dashes_through_pypdf():
    pdf = text_pdf([CLEAN.splitlines()])
    text = extract_text(pdf)
    assert "Prüfte die Größe der Datensätze für das „Händlerportal“" in text
    assert "Nov 2024 – heute" in text and '"saubere" Straßenkarte' in text
    assert ats_check(pdf, TEX).ok


def test_bytes_that_are_no_pdf_are_reported_not_raised():
    report = ats_check(b"this is not a pdf", TEX)
    assert not report.ok and rules(report) == [("text", "error")]


def test_the_fake_compiler_prints_what_the_tex_says_and_can_garble_it():
    clean = FakeCompiler().compile(TEX, None)
    assert ats_check(clean.pdf, TEX).ok
    broken = FakeCompiler(garble=lambda line: line.replace("ö", "o¨")).compile(TEX, None)
    report = ats_check(broken.pdf, TEX)
    assert not report.ok and "Größe" in " ".join(f.excerpt for f in report.findings)


# ---- the real compiler: this is the test that fails when the PDF turns to garbage -------------------

GERMAN_BULLET = 'Prüfte die Größe von 12 Datensätzen für das „Händlerportal“ – "sauber", ohne Übergänge & Ärger…'


@pytest.mark.tectonic
@pytest.mark.parametrize("relative", ["application_cvs/technical/base_cv.tex", "application_cvs/hybrid/base_cv.tex",
                                      "application_cvs/business/base_cv.tex", "master_cv.tex"])
def test_every_fixture_cv_reads_back_clean_from_the_real_pdf(cv_repo, tmp_path, relative):
    tex = (cv_repo / relative).read_text(encoding="utf-8")
    result = TectonicCompiler(TECTONIC, tmp_path / "build").compile(tex, cv_repo)
    assert result.ok, result.log
    report = ats_check(result.pdf, tex, keywords=["Python", "Docker"])
    assert [f for f in report.findings if f.severity == "error"] == []
    assert report.ok and report.lines_found == report.lines_total and report.lines_total > 20
    assert report.text.startswith("ALEX EXAMPLE")
    assert {k.status for k in report.keywords} <= {"found", "not_in_cv"}


@pytest.mark.tectonic
def test_a_german_cv_keeps_umlauts_sharp_s_quotes_and_dashes_in_the_real_pdf(cv_repo, tmp_path):
    from jobhunt.cv.render import render_cv
    from jobhunt.profile import load_profile
    profile = load_profile(cv_repo, "technical")
    draft = profile.base_draft.model_copy(deep=True, update={"language": "de"})
    draft.summary = "Masterstudent mit **Qualitätsanspruch**: Größe, Maß und Übersicht – „gründlich“."
    draft.entries[-1].bullets[0].text = GERMAN_BULLET
    tex = render_cv(profile, draft)
    result = TectonicCompiler(TECTONIC, tmp_path / "build").compile(tex, cv_repo)
    assert result.ok, result.log
    report = ats_check(result.pdf, tex, keywords=["Größe", "Händlerportal"])
    assert [f for f in report.findings if f.severity == "error"] == []
    for literal in ("Qualitätsanspruch", "Größe, Maß und Übersicht", "Händlerportal", "Datensätzen", "Übergänge & Ärger",
                    "BERUFSERFAHRUNG", "AUSBILDUNG"):
        assert literal in report.text
    assert "GröSSe" not in report.text and "¨" not in report.text
    assert [k.status for k in report.keywords] == ["found", "found"]


# ---- S1: every CV the pipeline makes is read back -----------------------------------------------------

def _generate(cv_repo, compiler, **request):
    from jobhunt.ai.fake import FakeProvider
    from jobhunt.cv.pipeline import CvRequest, LeadInfo, generate_cv
    from jobhunt.profile import load_profile
    lead = LeadInfo(company="Northwind AG", title="AI Platform Working Student", label="MLOps", location="Berlin")
    return generate_cv(CvRequest(lead=lead, **request), profile=load_profile(cv_repo, "technical"),
                       provider=FakeProvider(), compiler=compiler)


def test_a_run_carries_the_report_of_its_final_pdf(cv_repo):
    result = _generate(cv_repo, FakeCompiler(), keywords=["Docker", "Kubernetes", "Rust"])
    assert result.ats.ok and result.ats.findings == []
    assert result.ats.lines_found == result.ats.lines_total > 20
    assert {k.keyword: k.status for k in result.ats.keywords} == {"Docker": "found", "Kubernetes": "not_in_cv", "Rust": "not_in_cv"}


def test_a_garbling_compiler_does_not_fail_the_run_but_the_report_names_the_word(cv_repo):
    broken = FakeCompiler(garble=lambda line: line.replace("ff", "f¨"))         # a font that builds a sign from two
    result = _generate(cv_repo, broken)
    assert result.pages == 1 and result.guard.ok             # the CV is made …
    assert not result.ats.ok                                  # … and it says that a machine can not read it
    assert any(f.rule == "characters" and "ef¨ort" in f.excerpt for f in result.ats.findings)


def test_the_report_is_of_the_pdf_after_fitting_not_of_the_first_compile(cv_repo):
    result = _generate(cv_repo, FakeCompiler(lines_per_page=12), comment="[fake:long]")
    assert result.dropped_for_fit
    assert result.ats.ok and result.ats.lines_found == result.ats.lines_total


# ---- S2: stored with the version, shown for every document ----------------------------------------------

def test_a_version_returns_its_ats_report(client):
    from tests.test_api_cv import make_cv
    from tests.test_api_leads import lead_of
    version = make_cv(client, lead_of(client, "Northwind AG")["id"])
    ats = version["ats"]
    assert ats["ok"] is True and ats["findings"] == [] and ats["lines_found"] == ats["lines_total"]
    assert ats["text"].startswith("ALEX EXAMPLE")


def test_a_version_stored_before_the_check_existed_gets_it_when_read(client, deps):
    import sqlite3
    from tests.test_api_cv import make_cv
    from tests.test_api_leads import lead_of
    version = make_cv(client, lead_of(client, "Northwind AG")["id"])
    with sqlite3.connect(deps.paths.db_path) as db:            # the state of a database written before T40
        db.execute("UPDATE cv_versions SET ats = NULL")
    again = client.get(f"/api/cv-versions/{version['id']}").json()
    assert again["ats"]["ok"] is True and again["ats"]["lines_total"] == version["ats"]["lines_total"]


def test_a_garbled_version_is_stored_and_says_so(paths, clock):
    from tests.conftest import make_client, make_deps
    from tests.test_api_cv import make_cv
    from tests.test_api_leads import lead_of
    client = make_client(make_deps(paths, clock, compiler=FakeCompiler(garble=lambda line: line.replace("Docker", "Do¨cker"))))
    version = make_cv(client, lead_of(client, "Northwind AG")["id"])
    assert version["ats"]["ok"] is False
    assert [f["rule"] for f in version["ats"]["findings"]][0] == "characters"


def test_the_documents_of_the_cvs_view_can_be_checked(client):
    r = client.get("/api/cvs/base-technical/ats")
    assert r.status_code == 200, r.text
    assert r.json()["ats"]["ok"] is True and r.json()["ats"]["lines_total"] > 20
    assert client.get("/api/cvs/nope/ats").status_code == 404


# ---- tailored CVs are written without f-ligatures ---------------------------------------------------------

def test_a_rendered_cv_switches_the_f_ligatures_off_once_before_the_document(cv_repo):
    from jobhunt.cv.render import NO_LIGATURES, render_cv
    from jobhunt.profile import load_profile
    profile = load_profile(cv_repo, "technical")
    tex = render_cv(profile, profile.base_draft)
    assert tex.count(NO_LIGATURES) == 1
    assert tex.index(NO_LIGATURES) < tex.index(r"\begin{document}")
    assert NO_LIGATURES.startswith(r"\ifdefined\XeTeXinterchartoks") and NO_LIGATURES.rstrip().endswith(r"\fi")   # pdfLaTeX (Overleaf) skips it
    assert NO_LIGATURES not in (cv_repo / "application_cvs/technical/base_cv.tex").read_text(encoding="utf-8")
    again = render_cv(load_profile(cv_repo, "technical"), profile.base_draft)
    assert again == tex


@pytest.mark.tectonic
def test_a_tailored_cv_has_workflows_and_effort_as_plain_letters_in_the_real_pdf(cv_repo, tmp_path):
    from jobhunt.cv.render import render_cv
    from jobhunt.profile import load_profile
    profile = load_profile(cv_repo, "technical")
    tex = render_cv(profile, profile.base_draft)
    result = TectonicCompiler(TECTONIC, tmp_path / "build").compile(tex, cv_repo)
    assert result.ok and result.pages == 1, result.log
    report = ats_check(result.pdf, tex, keywords=["workflows", "effort"])
    assert report.findings == []                                  # the Base CV itself has a ligature warning
    assert "workflows" in report.text and "effort" in report.text
    assert [k.status for k in report.keywords] == ["found", "found"]


@pytest.mark.tectonic
def test_switching_ligatures_off_does_not_push_a_line_over_the_margin(cv_repo, tmp_path):
    """Found by reading the PDF of a real German run: with a kern after every f, TeX could no longer
    hyphenate "Produktfunktionalität" and two lines stuck out of the right margin."""
    import re
    from jobhunt.cv.render import NO_LIGATURES, render_cv
    from jobhunt.profile import load_profile
    profile = load_profile(cv_repo, "technical")
    draft = profile.base_draft.model_copy(deep=True, update={"language": "de"})
    work = next(e for e in draft.entries if e.entry_id.startswith("work-"))
    work.bullets[0].text = ("Entwicklung von Features und Plugins für interne und operative Prozesse mit direktem Beitrag zur "
                            "Produktfunktionalität und zur Softwarequalifizierung der Auftragsabwicklungsoberfläche.")
    work.bullets[1].text = "KI-Agenten entwickelt, die wiederkehrende Support-Workflows effizient automatisieren; manueller Aufwand um 50 % reduziert."
    tex = render_cv(profile, draft)
    compiler = TectonicCompiler(TECTONIC, tmp_path / "build")
    overfull = lambda source: sorted(re.findall(r"Overfull \\hbox \(([\d.]+)pt too wide\)", compiler.compile(source, cv_repo).log))
    assert overfull(tex) == overfull(tex.replace(NO_LIGATURES, ""))
    report = ats_check(compiler.compile(tex, cv_repo).pdf, tex, keywords=["Workflows", "effizient"])
    assert [f for f in report.findings if f.rule == "ligature"] == [] and [k.status for k in report.keywords] == ["found", "found"]

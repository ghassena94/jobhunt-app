"""LaTeX rendering: CV draft → cv.tex → PDF. Tests marked `tectonic` run the real binary."""
import io

import pypdf
import pytest

from jobhunt.cv.compile import CompileError, FakeCompiler, TectonicCompiler
from jobhunt.cv.draft import BulletDraft
from jobhunt.cv.render import render_cv
from jobhunt.profile import load_profile, parse_cv_tex
from tests.conftest import FIXTURE_REPO, TECTONIC
from tests.helpers import ACME, HABIT, HOSTILE, TRIAGE


def with_all_alternatives(profile):
    draft = profile.base_draft.model_copy(deep=True)
    used = {b.source_id for e in draft.entries for b in e.bullets}
    for entry in draft.entries:
        for bullet in profile.entry(entry.entry_id).bullets:
            if bullet.id not in used:
                entry.bullets.append(BulletDraft(source_id=bullet.id, text=bullet.text, priority=5))
    return draft


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def tectonic(tmp_path):
    return TectonicCompiler(TECTONIC or "tectonic", tmp_path / "build")


# ---- render ---------------------------------------------------------------------------------

def test_rendered_base_draft_starts_with_the_base_preamble_verbatim(profile, cv_repo):
    tex = render_cv(profile, profile.base_draft)
    base = (cv_repo / "application_cvs" / "technical" / "base_cv.tex").read_text()
    preamble = base[: base.index("\\begin{document}")]
    assert tex.startswith(preamble)
    added = tex[len(preamble): tex.index("\\begin{document}")].splitlines()       # the one thing the app adds (for the ATS check)
    assert len(added) == 2 and added[0].startswith("% ATS:") and added[1].startswith("\\ifdefined\\XeTeXinterchartoks")
    assert tex.rstrip().endswith("\\end{document}")


def test_rendered_base_draft_has_every_base_bullet_exactly_once(profile):
    tex = render_cv(profile, profile.base_draft)
    assert tex.count("\\item ") == 15
    assert tex.count("\\item Built AI agents with \\textbf{Claude Code} to automate repetitive support "
                     "workflows, reducing manual effort by \\textbf{50\\%}.\n") == 1
    assert tex.count("\\item Supported the migration from \\textbf{Odoo 16 to Odoo 18}, standardizing ERP "
                     "processes across departments.\n") == 1
    assert "improving efficiency by 60" not in tex          # a Bank alternative that is not in the base


def test_sections_come_in_the_fixed_order(profile):
    tex = render_cv(profile, profile.base_draft)
    titles = ["Professional Summary", "Education", "Work Experience", "AI Projects", "Technical Skills"]
    positions = [tex.index("\\begin{rSection}{%s}" % t) for t in titles]
    assert positions == sorted(positions)
    assert tex.count("\\begin{rSection}") == 5 and tex.count("\\end{rSection}") == 5


def test_entry_headers_and_skill_lines_are_rendered_from_the_profile(profile):
    tex = render_cv(profile, profile.base_draft)
    assert ("\\begin{rSubsection}{Working Student Engineering Support}{Nov 2024 -- Present}{Acme Motors}"
            "{Berlin / Hybrid}\n") in tex
    assert "\\begin{rSubsection}{Helpdesk Triage Agent}{Applied AI / Operations Automation}{}{}\n" in tex
    assert "\\textbf{Backend / Web:} Node.js, React, REST APIs, WebSockets \\\\\n" in tex
    assert "\\textbf{Languages:} English (C1), German (C1), Spanish (Native)\n\\end{rSection}" in tex


@pytest.mark.parametrize("category", ["technical", "hybrid", "business"])
def test_rendered_base_draft_parses_back_to_the_base_cv(cv_repo, category):
    profile = load_profile(cv_repo, category)
    rendered = parse_cv_tex(render_cv(profile, profile.base_draft))
    base = parse_cv_tex((cv_repo / "application_cvs" / category / "base_cv.tex").read_text())
    assert [(s.kind, s.title) for s in rendered.sections] == [(s.kind, s.title) for s in base.sections]
    assert [(e.id, e.title, e.right, e.line2_left, e.line2_right, [b.text for b in e.bullets])
            for e in rendered.entries] == \
           [(e.id, e.title, e.right, e.line2_left, e.line2_right, [b.text for b in e.bullets])
            for e in base.entries]
    assert rendered.section("summary").text == base.section("summary").text
    assert [(g.label, g.items) for g in rendered.section("skills").skill_groups] == \
           [(g.label, g.items) for g in base.section("skills").skill_groups]


def test_draft_text_is_used_for_bullets_and_summary_but_headers_stay(profile):
    draft = profile.base_draft.model_copy(deep=True)
    draft.summary = "A **short** summary."
    acme = next(e for e in draft.entries if e.entry_id == ACME)
    acme.bullets = [BulletDraft(source_id=acme.bullets[0].source_id, text="Automated support with **agents**.", priority=1)]
    tex = render_cv(profile, draft)
    assert "\\begin{rSection}{Professional Summary}\nA \\textbf{short} summary.\n\\end{rSection}" in tex
    assert "{Acme Motors}{Berlin / Hybrid}\n\\item Automated support with \\textbf{agents}.\n\\end{rSubsection}" in tex


def test_project_section_disappears_when_the_draft_has_no_project_entry(profile):
    draft = profile.base_draft.model_copy(deep=True)
    draft.entries = [e for e in draft.entries if e.entry_id not in (TRIAGE, HABIT)]
    tex = render_cv(profile, draft)
    assert "AI Projects" not in tex
    assert tex.count("\\begin{rSection}") == 4


def test_hostile_draft_text_cannot_inject_tex(profile):
    draft = profile.base_draft.model_copy(deep=True)
    draft.summary = r"\input{/etc/passwd} \end{document} $$ %"
    draft.entries[2].bullets[0].text = r"\write18{rm -rf /} & # _ { } ~ ^ **bold"
    tex = render_cv(profile, draft)
    body = tex[len(profile.preamble):]
    assert "\\input" not in body and "\\write18" not in body
    assert body.count("\\end{document}") == 1
    assert r"\textbackslash{}input\{/etc/passwd\} \textbackslash{}end\{document\} \$\$ \%" in body


def test_german_draft_swaps_the_babel_language(profile):
    draft = profile.base_draft.model_copy(update={"language": "de"})
    tex = render_cv(profile, draft)
    assert "\\usepackage[ngerman]{babel}" in tex and "[english]{babel}" not in tex


GERMAN_AGENTS = ("KI-Agenten mit **Claude Code** entwickelt, die wiederkehrende Support-Abläufe automatisieren und den "
                 "manuellen Aufwand um **50%** senken, für größere Übersicht im täglichen Betrieb.")


def german(profile):
    draft = profile.base_draft.model_copy(deep=True, update={"language": "de"})
    draft.summary = "Masterstudent mit Erfahrung in **KI-Agenten** und Prozessautomatisierung: zuverlässig, gründlich, präzise."
    draft.entries[2].bullets[0].text = GERMAN_AGENTS
    return draft


def test_german_draft_has_german_section_titles_skill_labels_and_dates(profile):
    tex = render_cv(profile, german(profile))
    sections = [line.split("{rSection}{")[1].rstrip("}") for line in tex.splitlines() if line.startswith("\\begin{rSection}")]
    assert sections == ["Kurzprofil", "Ausbildung", "Berufserfahrung", "KI-Projekte", "Technische Kenntnisse"]
    assert "{Example University}{Okt 2025 -- heute}{M.Sc. Computer Science}{Berlin}" in tex
    assert "{Example University}{Okt 2021 -- Sep 2025}{B.Sc. Computer Science}{Berlin}" in tex
    assert "\\textbf{Programmierung:} Python" in tex and "\\textbf{Daten / Cloud:}" in tex
    assert "\\textbf{Sprachen:} Englisch (C1), Deutsch (C1), Spanisch (Muttersprache)" in tex
    assert "Oct 20" not in tex and "Present" not in tex and "Work Experience" not in tex


def test_german_draft_keeps_entry_titles_employers_and_project_types(profile):
    tex = render_cv(profile, german(profile))
    assert "{Working Student Engineering Support}{Nov 2024 -- heute}{Acme Motors}{Berlin / Hybrid}" in tex
    assert "{Helpdesk Triage Agent}{Applied AI / Operations Automation}{}{}" in tex
    assert ("\\item KI-Agenten mit \\textbf{Claude Code} entwickelt, die wiederkehrende Support-Abläufe automatisieren "
            "und den manuellen Aufwand um \\textbf{50 \\%} senken, für grö\\ss{}ere Übersicht im täglichen Betrieb.\n") in tex


def test_german_cv_names_languages_and_levels_in_german_but_no_other_skill(profile):
    # real run: the German CV said "Sprachen: Arabic (Native), German (C1), English (C1), French (C1)"
    draft = german(profile)
    languages = next(g for g in draft.skills if g.group_id == "languages")
    languages.items = ["Arabic (Native)", "German (C1)", "English (fluent)", "French (basic knowledge)", "Klingon (B2)"]
    tex = render_cv(profile, draft)
    assert ("\\textbf{Sprachen:} Arabisch (Muttersprache), Deutsch (C1), Englisch (flie\\ss{}end), "
            "Französisch (Grundkenntnisse), Klingon (B2)") in tex
    assert "\\textbf{Programmierung:} Python" in tex and "English" not in tex.split("Sprachen:")[0].split("Kenntnisse}")[-1]
    assert languages.items[0] == "Arabic (Native)"                               # the draft keeps the Bank's items


def test_english_draft_is_not_translated(profile):
    tex = render_cv(profile, profile.base_draft)
    assert "{Oct 2025 -- Present}" in tex and "heute" not in tex and "Kurzprofil" not in tex


@pytest.mark.tectonic
def test_german_cv_with_umlauts_compiles_to_one_page(profile, cv_repo, tectonic):
    result = tectonic.compile(render_cv(profile, german(profile)), cv_repo)
    assert result.ok, result.log[-800:]
    text = pypdf.PdfReader(io.BytesIO(result.pdf)).pages[0].extract_text()
    assert result.pages == 1
    assert "BERUFSERFAHRUNG" in text and "AUSBILDUNG" in text and "Okt 2021" in text      # the class sets titles in capitals
    assert "größere Übersicht im täglichen Betrieb" in text and "gründlich, präzise" in text


@pytest.mark.tectonic
def test_quoted_words_in_a_german_cv_keep_their_letters(profile, cv_repo, tectonic):
    # found in review: "Agenten" printed as Ägenten", "sauber" as ßauber" (babel's "a / "s shorthands)
    draft = german(profile)
    draft.summary = 'Baut "Agenten" und "obere" Systeme, "sauber" und "Tools".'
    result = tectonic.compile(render_cv(profile, draft), cv_repo)
    assert result.ok, result.log[-800:]
    text = pypdf.PdfReader(io.BytesIO(result.pdf)).pages[0].extract_text()
    assert 'Baut "Agenten" und "obere" Systeme, "sauber" und "Tools".' in text


# ---- fake compiler --------------------------------------------------------------------------

def test_fake_compiler_reports_one_page_up_to_its_threshold_and_two_above(profile, cv_repo):
    fake = FakeCompiler(lines_per_page=18)
    one = fake.compile(render_cv(profile, profile.base_draft), cv_repo)             # 15 bullets
    two = fake.compile(render_cv(profile, with_all_alternatives(profile)), cv_repo)  # 23 bullets
    assert (one.ok, one.pages) == (True, 1)
    assert (two.ok, two.pages) == (True, 2)
    assert len(pypdf.PdfReader(io.BytesIO(one.pdf)).pages) == 1
    assert len(pypdf.PdfReader(io.BytesIO(two.pdf)).pages) == 2


def test_fake_compiler_can_fail_like_a_tex_error(cv_repo):
    result = FakeCompiler(fail_with="! Undefined control sequence.").compile("x", cv_repo)
    assert result.ok is False and result.pdf is None
    assert "Undefined control sequence" in result.log


# ---- tectonic -------------------------------------------------------------------------------

def test_missing_tectonic_binary_is_a_compile_error(tmp_path, cv_repo):
    compiler = TectonicCompiler(str(tmp_path / "no-such-tectonic"), tmp_path / "build")
    with pytest.raises(CompileError) as err:
        compiler.compile("x", cv_repo)
    assert "tectonic not found" in str(err.value)


@pytest.mark.tectonic
@pytest.mark.parametrize("category", ["technical", "hybrid", "business"])
def test_base_cv_compiles_to_one_page(cv_repo, tmp_path, tectonic, category):
    profile = load_profile(cv_repo, category)
    result = tectonic.compile(render_cv(profile, profile.base_draft), cv_repo)
    assert result.ok, result.log
    assert result.pages == 1
    reader = pypdf.PdfReader(io.BytesIO(result.pdf))
    assert len(reader.pages) == 1
    assert list((tmp_path / "build").iterdir()) == []       # nothing is left behind


@pytest.mark.tectonic
def test_hostile_strings_in_summary_and_bullets_still_compile(profile, cv_repo, tectonic):
    draft = profile.base_draft.model_copy(deep=True)
    draft.summary = " ".join(HOSTILE)[:600]
    bullets = [b for e in draft.entries for b in e.bullets]
    for bullet, hostile in zip(bullets, HOSTILE):
        bullet.text = hostile
    result = tectonic.compile(render_cv(profile, draft), cv_repo)
    assert result.ok, result.log
    assert result.pages >= 1 and result.pdf[:5] == b"%PDF-"


@pytest.mark.tectonic
def test_draft_with_all_bank_alternatives_is_two_pages(profile, cv_repo, tectonic):
    result = tectonic.compile(render_cv(profile, with_all_alternatives(profile)), cv_repo)
    assert result.ok, result.log
    assert result.pages == 2


@pytest.mark.tectonic
def test_tex_error_returns_not_ok_with_a_log_tail(cv_repo, tmp_path, tectonic):
    broken = "\\documentclass{resume}\n\\begin{document}\n\\thiscommanddoesnotexist\n\\end{document}\n"
    result = tectonic.compile(broken, cv_repo)
    assert result.ok is False and result.pdf is None and result.pages == 0
    assert "thiscommanddoesnotexist" in result.log or "Undefined control sequence" in result.log
    assert list((tmp_path / "build").iterdir()) == []


# ---- the class comes from the workspace, else from the app --------------------------------------------

@pytest.mark.tectonic
def test_a_workspace_without_a_class_is_typeset_with_the_bundled_one(tmp_path):
    import shutil as sh

    from jobhunt.cv.compile import BUNDLED, TectonicCompiler
    from jobhunt.cv.render import render_cv
    from jobhunt.profile import load_profile
    repo = tmp_path / "repo"
    sh.copytree(FIXTURE_REPO, repo)
    profile = load_profile(repo, "technical")
    tex = render_cv(profile, profile.base_draft)
    compiler = TectonicCompiler(sh.which("tectonic"), tmp_path / "build")
    with_own = compiler.compile(tex, repo)
    (repo / "resume.cls").unlink()
    assert (BUNDLED / "resume.cls").is_file()
    with_bundled = compiler.compile(tex, repo)
    assert with_own.ok and with_bundled.ok, with_bundled.log
    assert with_own.pages == with_bundled.pages == 1
    assert TectonicCompiler(sh.which("tectonic"), tmp_path / "build", fallback=None).compile(tex, repo).ok is False


@pytest.mark.tectonic
def test_the_workspaces_own_class_wins_over_the_bundled_one(tmp_path):
    import io
    import shutil as sh

    import pypdf

    from jobhunt.cv.compile import TectonicCompiler
    (tmp_path / "resume.cls").write_text("\\NeedsTeXFormat{LaTeX2e}\\ProvidesClass{resume}\\LoadClass{article}\n"
                                         "\\AtBeginDocument{WORKSPACE CLASS IN USE}\n")
    result = TectonicCompiler(sh.which("tectonic"), tmp_path / "build").compile(
        "\\documentclass{resume}\\begin{document} body \\end{document}\n", tmp_path)
    assert result.ok, result.log
    assert "WORKSPACE CLASS IN USE" in pypdf.PdfReader(io.BytesIO(result.pdf)).pages[0].extract_text()


# ---- page breaks: short sections and each entry stay on one page ------------------------------------------

def test_page_break_rules_are_loaded_on_the_begin_document_line():
    from jobhunt.cv.compile import with_page_breaks
    tex = "\\documentclass{resume}\n% not here: \\begin{document}\n\\begin{document}\nx\n\\end{document}\n"
    out = with_page_breaks(tex)
    assert out.splitlines()[2] == "\\usepackage{jobhunt-pages}\\begin{document}"
    assert len(out.splitlines()) == len(tex.splitlines())                # Overfull line numbers still match
    assert with_page_breaks("no document here") == "no document here"


def _cv(pad_pt: int) -> str:
    def entry(n):
        return (f"\\begin{{rSubsection}}{{Job {n}}}{{2020}}{{Company}}{{Berlin}}\n"
                + "".join(f"\\item Entry {n} bullet {b} with enough words to fill a line of the page.\n" for b in range(5))
                + "\\end{rSubsection}\n")
    return ("\\documentclass{resume}\n\\name{Test}\n\\begin{document}\n"
            f"\\vspace{{{pad_pt}pt}}\n"
            "\\begin{rSection}{Experience}\n" + "".join(entry(n) for n in range(6)) + "\\end{rSection}\n"
            "\\begin{rSection}{Technical Skills}\n"
            + "".join(f"\\textbf{{Skill {n}:}} first, second, third\\\\\n" for n in range(5))
            + "\\textbf{Skill end:} last line\n\\end{rSection}\n\\end{document}\n")


@pytest.mark.tectonic
def test_a_short_section_and_each_entry_stay_on_one_page(tmp_path):
    compiler = TectonicCompiler(TECTONIC, tmp_path / "build")
    for pad in range(0, 400, 50):
        result = compiler.compile(_cv(pad), tmp_path)                  # no resume.cls here: the bundled one
        assert result.ok, result.log
        pages = [p.extract_text() for p in pypdf.PdfReader(io.BytesIO(result.pdf)).pages]
        on = lambda text: [i for i, page in enumerate(pages) if text in page]
        assert on("TECHNICAL SKILLS") == on("Skill end:"), f"pad {pad}: the skills section split"
        for n in range(6):
            assert on(f"Entry {n} bullet 0") == on(f"Entry {n} bullet 4"), f"pad {pad}: job {n} split"
        assert on("EXPERIENCE") == on("Job 0"), f"pad {pad}: heading left alone"

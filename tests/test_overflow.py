"""T52 — lines that stick out of the right margin. Pure: `compile.overfull_lines`, `cv.overflow`;
S1: `generate_cv` with the fake compiler; `@tectonic`: the two real cases (a word no spacing can save,
and a line that only needs looser spacing)."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.compile import FakeCompiler, Overfull, TectonicCompiler, overfull_lines
from jobhunt.cv.overflow import LOOSE, body_overfull, loosen, margin_findings
from jobhunt.cv.pipeline import generate_cv, CvRequest
from jobhunt.cv.render import render_cv
from jobhunt.profile import load_profile
from tests.conftest import TECTONIC
from tests.test_guard_normalise import entry_of
from tests.test_pipeline import LEAD, run, scripted
from tests.test_profile import ACME

LOG = """\
note: Running TeX ...
warning: cv.tex:25: Overfull \\hbox (30.0pt too wide) in paragraph at lines 25--25
warning: cv.tex:51: Overfull \\hbox (86.0129pt too wide) in paragraph at lines 50--51
warning: cv.tex:60: Underfull \\hbox (badness 10000) in paragraph at lines 59--60
note: Rerunning TeX because "cv.aux" changed ...
warning: cv.tex:25: Overfull \\hbox (30.0pt too wide) in paragraph at lines 25--25
warning: cv.tex:51: Overfull \\hbox (86.0129pt too wide) in paragraph at lines 50--51
warning: cv.tex:70: Overfull \\hbox (0.4pt too wide) detected at line 70
"""
LONG = "x" * 130                                   # no hyphenation pattern, no space: nothing can break it
TIGHT = "y" * 45                                   # too wide for the fake's normal line, fits a loosened one


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def test_overfull_warnings_are_read_from_the_log_each_once_with_their_lines():
    assert overfull_lines(LOG) == [Overfull(30.0, 25, 25), Overfull(86.0129, 50, 51), Overfull(0.4, 70, 70)]
    assert overfull_lines("") == [] and overfull_lines("error: something else") == []


def test_only_lines_of_the_body_that_a_reader_can_see_sticking_out_count(profile):
    tex = render_cv(profile, profile.base_draft)
    first_section = tex.splitlines().index(next(l for l in tex.splitlines() if l.startswith("\\begin{rSection}"))) + 1
    header, tiny = Overfull(30.0, first_section - 1, first_section - 1), Overfull(0.4, first_section + 5, first_section + 5)
    real = Overfull(12.5, first_section + 5, first_section + 6)
    assert body_overfull(tex, [header, tiny, real]) == [real]       # the header block is the owner's own class


def test_loosen_adds_one_line_before_the_document_once(profile):
    tex = render_cv(profile, profile.base_draft)
    loose = loosen(tex)
    assert loose.count(LOOSE) == 1 and loose.index(LOOSE) < loose.index("\\begin{document}")
    assert loose.replace(LOOSE, "") == tex and loosen(loose) == loose


def test_a_finding_names_the_bullet_behind_the_line(profile):
    tex = render_cv(profile, profile.base_draft)
    lines = tex.splitlines()
    at = next(n for n, line in enumerate(lines, start=1) if line.startswith("\\item"))
    [finding] = margin_findings(tex, [Overfull(86.0129, at, at + 1)], where_of=lambda line: "bullet-7" if line == lines[at - 1] else "?")
    assert (finding.rule, finding.severity, finding.action, finding.where) == ("margin", "warning", "flagged", "bullet-7")
    assert "86 pt" in finding.message and "right margin" in finding.message
    assert finding.excerpt and finding.excerpt in lines[at - 1].replace("\\textbf{", "").replace("}", "")


# ---- generate_cv ------------------------------------------------------------------------------------------

def with_word(profile, word):
    def mutate(draft):
        bullet = entry_of(draft, ACME).bullets[0]
        bullet.text = f"{bullet.text.rstrip('.')} {word}."
        mutate.where = bullet.source_id
    return mutate


def test_a_cv_without_a_wide_line_is_exactly_what_it_was(profile):
    result, _ = run(profile, compiler=FakeCompiler(max_word=40))
    assert result.tex == render_cv(profile, profile.base_draft) and result.guard.findings == []


def test_a_line_that_only_needs_looser_spacing_is_repaired_and_said_so(profile):
    mutate = with_word(profile, TIGHT)
    compiler = FakeCompiler(max_word=40)
    result, _ = run(profile, FakeProvider({"cv_draft": scripted(profile, mutate)}), compiler)
    assert LOOSE in result.tex and result.pages == 1
    assert compiler.compile(result.tex, profile.cv_repo).overfull == []
    [finding] = [f for f in result.guard.findings if f.rule == "margin"]
    assert (finding.action, finding.severity, finding.where) == ("repaired", "warning", mutate.where)
    assert "loosened" in finding.message and result.guard.ok is True


def test_a_word_no_spacing_can_save_is_flagged_on_its_bullet_and_the_cv_is_still_made(profile):
    mutate = with_word(profile, LONG)
    result, _ = run(profile, FakeProvider({"cv_draft": scripted(profile, mutate)}), FakeCompiler(max_word=40))
    [finding] = [f for f in result.guard.findings if f.rule == "margin"]
    assert (finding.action, finding.severity, finding.where) == ("flagged", "warning", mutate.where)
    assert "pt out of the right margin" in finding.message and LONG[:40] in finding.excerpt
    assert LOOSE not in result.tex                      # the loosened version was no better: the plain one is kept
    assert result.pages == 1 and result.guard.ok is True and result.pdf


def test_the_next_regenerate_tells_the_ai_which_bullet_is_too_wide(profile):
    from jobhunt.cv.pipeline import Previous
    mutate = with_word(profile, LONG)
    first, _ = run(profile, FakeProvider({"cv_draft": scripted(profile, mutate)}), FakeCompiler(max_word=40))
    _, provider = run(profile, compiler=FakeCompiler(max_word=40),
                      previous=Previous(draft=first.draft, feedback=["shorter"], findings=first.guard.findings))
    assert f"[margin] at {mutate.where}" in provider.requests[0].user


# ---- the real compiler --------------------------------------------------------------------------------

@pytest.mark.tectonic
def test_tectonic_reports_the_unbreakable_word_and_the_version_names_its_bullet(profile, cv_repo, tmp_path):
    mutate = with_word(profile, LONG)
    compiler = TectonicCompiler(TECTONIC, tmp_path / "build")
    result = generate_cv(CvRequest(lead=LEAD), profile=profile, provider=FakeProvider({"cv_draft": scripted(profile, mutate)}),
                         compiler=compiler)
    assert result.pages == 1
    [finding] = [f for f in result.guard.findings if f.rule == "margin"]
    assert (finding.action, finding.where) == ("flagged", mutate.where) and LONG[:40] in finding.excerpt
    wide = body_overfull(result.tex, compiler.compile(result.tex, cv_repo).overfull)
    assert len(wide) == 1 and wide[0].points > 20


@pytest.mark.tectonic
def test_tectonic_the_base_cv_has_no_wide_line_in_its_body(profile, cv_repo, tmp_path):
    tex = render_cv(profile, profile.base_draft)
    compiled = TectonicCompiler(TECTONIC, tmp_path / "build").compile(tex, cv_repo)
    assert compiled.ok and body_overfull(tex, compiled.overfull) == []
    assert compiled.overfull == [Overfull(30.0, 25, 25)]          # the fixture's address line — the owner's class, not reported


@pytest.mark.tectonic
def test_tectonic_three_long_words_in_a_row_fit_once_the_spacing_is_loosened(profile, cv_repo, tmp_path):
    """Without the repair TeX keeps two of the words on one line, 120 pt past the margin."""
    text = (f"Built AI agents that automate repetitive support workflows in {'x' * 30} and {'y' * 35} and {'z' * 42} daily.")

    def mutate(draft):
        entry_of(draft, ACME).bullets[0].text = text
        mutate.where = entry_of(draft, ACME).bullets[0].source_id
    compiler = TectonicCompiler(TECTONIC, tmp_path / "build")
    result = generate_cv(CvRequest(lead=LEAD), profile=profile, provider=FakeProvider({"cv_draft": scripted(profile, mutate)}),
                         compiler=compiler)
    assert [(f.action, f.where) for f in result.guard.findings if f.rule == "margin"] == [("repaired", mutate.where)]
    assert LOOSE in result.tex and result.pages == 1
    assert body_overfull(result.tex, compiler.compile(result.tex, cv_repo).overfull) == []
    plain = result.tex.replace(LOOSE, "")
    assert [round(o.points) for o in body_overfull(plain, compiler.compile(plain, cv_repo).overfull)] == [120]

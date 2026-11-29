"""Independent review 2 — text the AI writes is escaped, but a bullet that starts with "[" was still
read by LaTeX as the optional argument of \\item: "[Claude Code] Built …" lost its bullet sign and
its brackets ("Claude Code Built …"). S4, one test with the real compiler."""
import io

import pypdf
import pytest

from jobhunt.cv.ats import expected_text
from jobhunt.cv.compile import FakeCompiler, TectonicCompiler
from jobhunt.cv.pipeline import CvRequest, LeadInfo, generate_cv
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.render import render_cv
from jobhunt.profile import load_profile
from tests.conftest import TECTONIC
from tests.test_guard_normalise import entry_of
from tests.test_profile import ACME

TAGGED = "[Claude Code] Built AI agents to automate repetitive support workflows, reducing manual effort by **50%**."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def tagged(profile):
    draft = profile.base_draft.model_copy(deep=True)
    entry_of(draft, ACME).bullets[0].text = TAGGED
    return draft


def test_a_bullet_that_starts_with_a_bracket_is_not_an_argument_of_item(profile):
    tex = render_cv(profile, tagged(profile))
    assert "\\item [" not in tex
    assert "\\item \\,[Claude Code] Built AI agents" in tex
    # what reads the tex back (the ATS check) still finds the bullet as it was written
    assert ("bullet", "[Claude Code] Built AI agents to automate repetitive support workflows, reducing manual effort "
            "by 50%.") in expected_text(tex).lines


def test_a_wide_line_of_such_a_bullet_is_still_reported_on_that_bullet(profile):
    draft = tagged(profile)
    entry_of(draft, ACME).bullets[0].text = "[Claude Code] Built " + "x" * 60 + " agents, reducing manual effort by **50%**."
    result = generate_cv(CvRequest(lead=LeadInfo(company="Northwind AG", title="Working Student")), profile=profile,
                         provider=FakeProvider({"cv_draft": draft.model_dump()}), compiler=FakeCompiler(max_word=40))
    margin = [f.where for f in result.guard.findings if f.rule == "margin"]
    assert margin == [entry_of(draft, ACME).bullets[0].source_id]


@pytest.mark.tectonic
def test_the_brackets_are_in_the_pdf(profile, cv_repo, tmp_path):
    result = TectonicCompiler(TECTONIC or "tectonic", tmp_path / "build").compile(render_cv(profile, tagged(profile)), cv_repo)
    assert result.ok, result.log
    text = pypdf.PdfReader(io.BytesIO(result.pdf)).pages[0].extract_text()
    assert "[Claude Code] Built AI agents" in " ".join(text.split())

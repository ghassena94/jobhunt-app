"""Independent review 2 — signs the AI likes to write came out wrong in the PDF although the guard
had passed the text: a non-breaking space between a number and its "%" printed as "ă" ("50ă%"),
"×" as "Œ", "²" as "š", "·" as "ů" (the CV's T1 font has other signs in those places), and "→", "≥",
"•", "−" or a non-breaking hyphen were not printed at all. S4, one test with the real compiler."""
import io

import pypdf
import pytest

from jobhunt.cv.compile import TectonicCompiler
from jobhunt.cv.render import render_cv
from jobhunt.profile import load_profile
from jobhunt.richtext import rich_to_tex, tex_to_rich
from tests.conftest import TECTONIC
from tests.test_guard_normalise import entry_of
from tests.test_profile import ACME


@pytest.mark.parametrize("rich, tex", [
    ("by 50 %", r"by 50~\%"),                                  # non-breaking space
    ("by 50 % of 3 000", r"by 50 \% of 3 000"),            # narrow and thin spaces
    ("work​flows soft­ware ﻿x", "workflows software x"),      # zero-width space, soft hyphen, byte-order mark
    ("3× faster, 10 ÷ 2", "3x faster, 10 / 2"),
    ("Python · SQL • Git", r"Python \textperiodcentered{} SQL \textperiodcentered{} Git"),
    ("A → B ⇒ C ← D", "A -> B => C <- D"),
    ("≥ 5 teams, ≤ 2 days, ≈ 3, ± 1, ≠ 0", r">= 5 teams, <= 2 days, \textasciitilde{} 3, +/- 1, != 0"),
    ("state‑of‑the‑art, −5, co‐owner", "state-of-the-art, -5, co-owner"),
    ("m², ½ day, ¾", "m2, 1/2 day, 3/4"),
    ("«quote» ‹x›", "<<quote>> <x>"),
    ("£5 ©Acme® Tool™ §3", r"GBP5 (c)Acme(R) Tool(TM) \S{}3"),
])
def test_signs_the_font_does_not_have_in_their_place_are_written_so_that_they_print(rich, tex):
    assert rich_to_tex(rich) == tex


def test_what_is_written_for_a_sign_is_read_back_as_text():
    assert tex_to_rich(r"Python \textperiodcentered{} SQL, \S{}3, 50~\%") == "Python · SQL, §3, 50 %"


@pytest.mark.tectonic
def test_the_pdf_says_what_the_bullet_says(cv_repo, tmp_path):
    profile = load_profile(cv_repo, "technical")
    draft = profile.base_draft.model_copy(deep=True)
    entry_of(draft, ACME).bullets[0].text = ("Built AI agents → reducing manual effort by **50 %**, 3× faster · for ≥ 5 teams, "
                                             "state‑of‑the‑art work​flows.")
    result = TectonicCompiler(TECTONIC or "tectonic", tmp_path / "build").compile(render_cv(profile, draft), cv_repo)
    assert result.ok, result.log
    text = " ".join(pypdf.PdfReader(io.BytesIO(result.pdf)).pages[0].extract_text().split())
    # T162: an English CV writes "50%" — the space before the sign is the German way
    assert "Built AI agents -> reducing manual effort by 50%, 3x faster · for >= 5 teams, state-of-the-art workflows." in text
    assert "Missing character" not in result.log

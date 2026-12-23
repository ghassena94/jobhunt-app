"""The cover letter as a PDF in the CV's design. Pure for the tex, S1-style with the fake compiler,
`tectonic` for the real page."""
import re
from datetime import date

import pytest

from jobhunt.cv.ats import extract_text
from jobhunt.cv.compile import CompileError, FakeCompiler, TectonicCompiler
from jobhunt.letterpdf import LAYOUTS, compile_letter, default_recipient, header_town, letter_date, letter_expected, posting_address, render_letter, subject_line, subject_title
from jobhunt.profile import load_profile
from tests.conftest import TECTONIC

DAY = date(2026, 11, 29)
GERMAN = ("Sehr geehrte Damen und Herren,\n\n"
          "ich bewerbe mich auf die Stelle Werkstudent Data Quality Management bei der Siemens AG. Die Verbindung aus "
          "Datenqualität und Automatisierung entspricht dem, woran ich bei Initech GmbH gearbeitet habe.\n\n"
          "Dort habe ich ein Odoo-Modul entwickelt, das die manuelle Dateneingabe um 90% gesenkt hat – „Qualität“ war "
          "dabei kein Schlagwort, sondern das Maß der Arbeit. Über ein Gespräch in Ihrem Büro an der Straße freue ich mich.\n\n"
          "Mit freundlichen Grüßen\nAlex Example")
ENGLISH = ("Dear Hiring Team,\n\nI am applying for the Working Student position at Acme Motors. I built AI agents that "
           "reduced manual effort by 50%.\n\nI would like to bring this experience to your team.\n\nKind regards,\nAlex Example")
# every command the app itself writes into a letter (the preamble is the user's own file)
OWN = {"fontsize", "selectfont", "setlength", "parskip", "raggedright", "vspace", "hrule", "begin", "end", "textbf",
       "newline", "ss", "textquotedbl", "textbackslash", "textasciitilde", "textasciicircum", "textperiodcentered", "S"}


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def render(profile, text=GERMAN, **kw):
    kw.setdefault("language", "de")
    kw.setdefault("title", "Werkstudent (m/w/d) Data Quality Management")
    kw.setdefault("recipient", ["Siemens AG"])
    return render_letter(text, preamble=profile.preamble, today=DAY, **kw)


def body(tex: str) -> str:
    return tex[tex.index("\\begin{document}") + len("\\begin{document}"):]


# ---- the pieces ----------------------------------------------------------------------------------

def test_date_is_written_in_the_letters_language():
    assert letter_date(DAY, "de") == "29. November 2026"
    assert letter_date(DAY, "en") == "29 November 2026"
    assert letter_date(date(2027, 3, 1), "de", "Berlin") == "Berlin, 1. März 2027"
    assert letter_date(date(2027, 3, 1), "en", "Berlin") == "Berlin, 1 March 2027"


def test_town_of_the_date_line_is_the_one_of_the_cv_header(profile):
    assert header_town(profile.preamble) == "Berlin"
    assert header_town(r"\address{Am Ring 3, 60311 Frankfurt am Main}") == "Frankfurt am Main"
    assert header_town(r"\address{+49 30 1234567}") == "" and header_town("") == ""


def test_subject_line_names_the_job_without_the_gender_suffix():
    assert subject_line("Werkstudent (m/w/d) Data Quality Management", "de") == "Bewerbung als Werkstudent Data Quality Management"
    assert subject_line("Working Student (f/m/d) Data Engineering", "en") == "Application for Working Student Data Engineering"
    assert subject_line("", "de") == "" and subject_line("  ", "en") == ""


def test_address_of_the_company_only_when_the_posting_states_exactly_one():
    assert posting_address("Siemens AG\nWerner-von-Siemens-Straße 1, 80333 München\nWir suchen …") == \
        ["Werner-von-Siemens-Straße 1", "80333 München"]
    assert posting_address("Besuchen Sie uns: Musterstr. 12a\n10115 Berlin") == ["Musterstr. 12a", "10115 Berlin"]
    assert posting_address("Standort Frankfurt Potsdamer Platz 5 · 60311 Frankfurt am Main, Deutschland") == \
        ["Potsdamer Platz 5", "60311 Frankfurt am Main"]                # no word of the sentence before the street
    assert posting_address("Hauptstr. 1, 10115 Berlin … Nebenweg 2, 80333 München") == []      # two sites: which one?
    assert posting_address("Hauptstr. 1, 10115 Berlin. Anfahrt: Hauptstr. 1, 10115 Berlin") == ["Hauptstr. 1", "10115 Berlin"]
    assert posting_address("We pay 12345 euros and sit in Berlin") == [] and posting_address(None) == []
    assert default_recipient("Siemens AG", "Werner-von-Siemens-Straße 1, 80333 München") == \
        ["Siemens AG", "Werner-von-Siemens-Straße 1", "80333 München"]
    assert default_recipient("Siemens AG") == ["Siemens AG"] and default_recipient("", "Hauptstr. 1, 10115 Berlin") == []


# ---- the tex -------------------------------------------------------------------------------------

def test_letter_starts_with_the_cv_preamble_and_its_header(profile):
    tex = render(profile)
    base = profile.preamble[: profile.preamble.index("\\begin{document}")]
    assert tex.startswith(base.replace("[english]{babel}", "[ngerman]{babel}"))
    assert "\\name{\\Large ALEX EXAMPLE}" in tex and "mailto:alex@example.com" in tex
    assert tex.rstrip().endswith("\\end{document}") and tex.count("\\begin{document}") == 1
    assert "[english]{babel}" in render(profile, ENGLISH, language="en")
    assert "\\geometry{left=1in,right=1in," in tex.split("\\begin{document}")[0]          # letter margins, not the CV's


def test_recipient_date_subject_text_and_closing_in_order(profile):
    tex = render(profile, recipient=["Siemens AG", "Werner-von-Siemens-Straße 1", "80333 München"])
    b = body(tex)
    order = ["Siemens AG\\newline", "Werner-von-Siemens-Stra\\ss{}e 1\\newline", "80333 München",
             "Berlin, 29. November 2026", "\\textbf{Bewerbung als Werkstudent Data Quality Management}",
             "Sehr geehrte Damen und Herren,", "ich bewerbe mich", "Mit freundlichen Grü\\ss{}en", "\\vspace{1.2em}", "Alex Example"]
    at = [b.index(piece) for piece in order]
    assert at == sorted(at), at
    assert "(m/w/d)" not in tex


def test_english_letter_has_the_english_date_and_subject_and_no_recipient_block_without_a_company(profile):
    tex = render(profile, ENGLISH, language="en", title="Working Student AI", recipient=[])
    b = body(tex)
    assert "Berlin, 29 November 2026" in b and "\\textbf{Application for Working Student AI}" in b
    assert b.index("\\hrule") < b.index("\\begin{flushright}") < b.index("Dear Hiring Team,")
    assert "Kind regards,\n\n\\vspace{1.2em}\n\nAlex Example" in b
    assert "50\\%" in b


def test_no_subject_line_without_a_job_title(profile):
    assert "\\textbf" not in body(render(profile, title=""))


HOSTILE = [r"\input{/etc/passwd}", r"\write18{rm -rf ~}", "$$ x^2_1 $$", "100% & more # tags_here", "{\\catcode`\\%=12}",
           "~home ^up", 'Er sagte "also" und "s"', "[2em] at the start", "* starred", "a\\\\[5cm]b", "%comment",
           "\\end{document}", "\u200b\u2028 odd\u2029spaces\x0b\x85", "tab\there", "\\begin{rSection}{X}"]


@pytest.mark.parametrize("hostile", HOSTILE)
def test_no_text_can_write_a_tex_command(profile, hostile):
    letter = f"Dear team,\n\n{hostile}\n{hostile} in a paragraph that is long enough to be one paragraph of text and not a block of short lines.\n\n{hostile}\nAlex Example"
    tex = render_letter(letter, preamble=profile.preamble, language="de", title=hostile, recipient=[hostile, hostile], today=DAY)
    b = body(tex)
    assert set(re.findall(r"\\([A-Za-z]+)", b)) <= OWN, sorted(set(re.findall(r"\\([A-Za-z]+)", b)) - OWN)
    assert b.count("\\begin{") == 1 and b.count("\\end{") == 2      # flushright, and the end of the document
    assert b.rstrip().endswith("\\end{document}") and b.count("\\end{document}") == 1
    for line in b.splitlines():                                        # nothing unescaped, no comment that eats a line
        plain = re.sub(r"\\[A-Za-z]+|\\[&%$#_{}]", "", line)
        if not line.startswith(("\\fontsize", "\\setlength", "\\vspace", "\\begin", "\\end", "\\textbf")):
            assert not re.search(r"[\\$%&#_^~{}]", plain.replace("{}", "")), line
    assert '"' not in b                                                # ngerman: "a would print ä


def test_a_non_breaking_space_stays_one(profile):
    assert "50~\\%" in body(render(profile, "Dear team,\n\nI cut it by 50\u00a0%.\n\nBest,\nAlex Example"))


def test_a_line_that_starts_with_a_bracket_or_a_star_follows_a_break_that_takes_no_argument(profile):
    b = body(render(profile, "Dear team,\n\nLine one\n[2em] line two\n* line three\n\nBest,\nAlex Example"))
    assert "Line one\\newline\n[2em] line two\\newline\n* line three\n" in b
    assert "\\\\" not in b


def test_hard_wrapped_paragraphs_stay_paragraphs_and_short_blocks_keep_their_lines(profile):
    wrapped = ("Dear team,\n\nI am applying for the position and this first line is quite long, longer than sixty characters,\n"
               "and it goes on here.\n\nBest,\nAlex Example")
    b = body(render(profile, wrapped, language="en"))
    assert "longer than sixty characters, and it goes on here.\n" in b
    assert "Best,\n\n\\vspace{1.2em}\n\nAlex Example" in b


def test_expected_lines_are_what_the_page_shows(profile):
    expected = letter_expected(render(profile, recipient=["Siemens AG", "80333 München"]))
    assert expected.name == "ALEX EXAMPLE" and expected.emails == ["alex@example.com"]
    lines = [text for _, text in expected.lines]
    assert lines[:4] == ["Siemens AG", "80333 München", "Berlin, 29. November 2026",
                         "Bewerbung als Werkstudent Data Quality Management"]
    assert lines[4] == "Sehr geehrte Damen und Herren," and lines[-2:] == ["Mit freundlichen Grüßen", "Alex Example"]
    assert any("„Qualität“" in line.replace(",,", "„").replace("``", "“") and "Maß" in line and "90%" in line for line in lines)


# ---- compile (fake) ------------------------------------------------------------------------------

def compiled(profile, text=GERMAN, compiler=None, **kw):
    kw.setdefault("language", "de")
    return compile_letter(text, preamble=profile.preamble, search_path=profile.cv_repo, title="Werkstudent Data Quality",
                          recipient=["Siemens AG"], today=DAY, compiler=compiler or FakeCompiler(), **kw)


def test_a_usual_letter_is_one_page_in_the_first_layout_and_reads_back(profile):
    compiler = FakeCompiler()
    made = compiled(profile, compiler=compiler)
    assert made.pages == 1 and made.one_page and made.layout == LAYOUTS[0] and len(compiler.calls) == 1
    assert made.ats.ok and made.ats.lines_found == made.ats.lines_total > 5
    assert made.summary()["layout"] == "11 pt" and made.summary()["ats"]["ok"] and len(made.digest) == 16
    assert "Grüßen" in extract_text(made.pdf)


def test_a_long_letter_is_tried_smaller_until_it_fits(profile):
    compiler = FakeCompiler(letter_chars_per_page=1000)
    long = "Dear team,\n\n" + "I built agents for support teams. " * 26 + "\n\nBest,\nAlex Example"      # a little over 1000 characters
    made = compiled(profile, long, compiler, language="en")
    assert made.one_page and made.layout == LAYOUTS[1] and len(compiler.calls) == 2
    assert "\\fontsize{10.5pt}" in made.tex and "left=0.9in" in made.tex


def test_a_letter_that_is_too_long_for_every_layout_says_so(profile):
    compiler = FakeCompiler(letter_chars_per_page=1000)
    made = compiled(profile, "Dear team,\n\n" + "I built agents for support teams. " * 150 + "\n\nBest,\nAlex Example", compiler)
    assert made.pages > 1 and not made.one_page and made.layout == LAYOUTS[-1] and len(compiler.calls) == len(LAYOUTS)
    assert made.summary()["one_page"] is False


def test_a_letter_that_does_not_compile_raises(profile):
    with pytest.raises(CompileError) as failed:
        compiled(profile, compiler=FakeCompiler(fail_with="! Undefined control sequence."))
    assert "Undefined control sequence" in failed.value.log_tail


def test_a_garbled_pdf_is_reported_like_a_cv(profile):
    made = compiled(profile, compiler=FakeCompiler(garble=lambda line: line.replace("ß", "SS").replace("ü", "u¨")))
    assert not made.ats.ok
    assert {f.rule for f in made.ats.findings} & {"characters", "content"}


# ---- the real page -------------------------------------------------------------------------------

@pytest.fixture
def tectonic(tmp_path):
    return TectonicCompiler(TECTONIC or "tectonic", tmp_path / "build")


@pytest.mark.tectonic
def test_real_german_letter_is_one_page_and_a_machine_reads_every_line(profile, tectonic):
    made = compile_letter(GERMAN, preamble=profile.preamble, search_path=profile.cv_repo, language="de",
                          title="Werkstudent (m/w/d) Data Quality Management",
                          recipient=["Siemens AG", "Werner-von-Siemens-Straße 1", "80333 München"], today=DAY, compiler=tectonic)
    assert made.pages == 1 and made.layout == LAYOUTS[0]
    text = extract_text(made.pdf)
    for piece in ("ALEX EXAMPLE", "alex@example.com", "Werner-von-Siemens-Straße 1", "80333 München", "Berlin, 29. November 2026",
                  "Bewerbung als Werkstudent Data Quality Management", "Datenqualität", "Maß", "Büro", "90%",
                  "Mit freundlichen Grüßen", "Alex Example"):
        assert piece in text, piece
    assert "SS" not in text.replace("ALEX", "") and "StraSSe" not in text
    assert made.ats.ok, made.ats.findings
    assert made.ats.lines_found == made.ats.lines_total
    assert text.strip().startswith("ALEX EXAMPLE")                     # the letterhead is the CV's header


@pytest.mark.tectonic
def test_real_hostile_letter_compiles_and_prints_its_signs(profile, tectonic):
    hostile = "Dear team,\n\n" + " ".join(HOSTILE[:11]) + "\n\n[2em] first\n* second\n\nBest,\nAlex Example"
    made = compile_letter(hostile, preamble=profile.preamble, search_path=profile.cv_repo, language="de", title="A & B_C #1 100%",
                          recipient=["Müller & Söhne GmbH", "[c/o] *Team*"], today=DAY, compiler=tectonic)
    text = extract_text(made.pdf)
    assert made.pages == 1
    for piece in ("\\input{/etc/passwd}", "100% & more # tags_here", "[2em] first", "* second", "Müller & Söhne GmbH", "[c/o] *Team*",
                  "A & B_C #1 100%"):
        assert piece in text, piece
    assert "root:" not in text


@pytest.mark.tectonic
def test_real_long_letter_gets_a_smaller_layout_or_says_two_pages(profile, tectonic):
    paragraph = ("At Acme Motors I built AI agents with Claude Code that automate repetitive support workflows and reduced "
                 "manual effort by 50%. ")
    words_520 = "Dear Hiring Team,\n\n" + "\n\n".join([paragraph * 5] * 6) + "\n\nKind regards,\nAlex Example"
    made = compile_letter(words_520, preamble=profile.preamble, search_path=profile.cv_repo, language="en", title="Working Student",
                          recipient=["Acme Motors"], today=DAY, compiler=tectonic)
    assert made.layout != LAYOUTS[0]
    assert made.one_page or made.layout == LAYOUTS[-1]


# ---- a line that runs out of the margin is reported -------------------------------------------------

# TeX hyphenates a long word of letters by itself (checked with real tectonic: a German compound of 136 letters
# stays inside the margin); what it can not break is a link or an id.
LONG_WORD = "https://example.com/" + "a1b2c3d4e5" * 14


def with_long_word(text=ENGLISH):
    return text.replace("I would like", f"My project {LONG_WORD} taught me a lot. I would like")


def test_a_usual_letter_has_no_margin_finding(profile):
    made = compile_letter(ENGLISH, preamble=profile.preamble, search_path=profile.cv_repo, language="en", title="Working Student",
                          recipient=["Acme Motors"], today=DAY, compiler=FakeCompiler(max_word=60))
    assert made.margin == [] and made.summary()["margin"] == []


def test_a_word_too_long_to_break_is_reported_with_the_word(profile):
    made = compile_letter(with_long_word(), preamble=profile.preamble, search_path=profile.cv_repo, language="en",
                          title="Working Student", recipient=["Acme Motors"], today=DAY, compiler=FakeCompiler(max_word=60))
    assert [(f.rule, f.severity, f.where) for f in made.margin] == [("margin", "warning", "letter")]
    assert made.margin[0].excerpt.startswith("https://example.com/a1b2") and "out of the right margin" in made.margin[0].message
    assert made.summary()["margin"][0]["rule"] == "margin"


def test_the_headers_own_lines_are_not_the_letters(profile):
    """What the CV's header does is the owner's class and preamble (as for a CV)."""
    from jobhunt.cv.compile import Overfull
    from jobhunt.letterpdf import letter_margin
    tex = render(profile)
    rule = next(n for n, line in enumerate(tex.splitlines(), start=1) if line.strip() == "\\hrule")
    assert letter_margin(tex, [Overfull(30.0, 3, 4), Overfull(0.4, rule + 5, rule + 6)]) == []
    assert len(letter_margin(tex, [Overfull(30.0, rule + 5, rule + 6)])) == 1


@pytest.mark.tectonic
def test_real_long_word_is_reported_and_a_real_usual_letter_is_not(profile, tectonic):
    usual = compile_letter(GERMAN, preamble=profile.preamble, search_path=profile.cv_repo, language="de", title="Werkstudent",
                           recipient=["Siemens AG"], today=DAY, compiler=tectonic)
    assert usual.margin == []
    made = compile_letter(with_long_word(), preamble=profile.preamble, search_path=profile.cv_repo, language="en",
                          title="Working Student", recipient=["Acme Motors"], today=DAY, compiler=tectonic)
    assert len(made.margin) == 1 and made.margin[0].excerpt.startswith("https://example.com/a1b2")


# ---- the job title in the subject line -----------------------------------------------------------------------------

@pytest.mark.parametrize("title, said", [
    ("Plug/in Developer", "Plug/in Developer"), ("Dev/in-house", "Dev/in-house"), ("Sign_in Flow Engineer", "Sign_in Flow Engineer"),
    ("Check:in", "Check:in"), ("Opt*in Manager", "Opt*in Manager"), ("Stand/in Teacher", "Stand/in Teacher"),
    ("Praktikant/-in Marketing", "Praktikant Marketing"), ("Berater:in Data", "Berater Data"), ("Entwickler*innen KI", "Entwickler KI"),
])
def test_only_a_gender_ending_is_cut_from_a_title(title, said):
    assert subject_title(title) == said

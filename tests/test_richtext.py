"""S4 — rich text ⇄ TeX. The escaping is the LaTeX-injection barrier, so the cases are literal."""
import re

import pytest

from jobhunt.richtext import rich_to_tex, tex_escape, tex_to_rich

WHITELIST = (r"\textbf{", r"\&", r"\%", r"\$", r"\#", r"\_", r"\{", r"\}", r"\textbackslash{}",
             r"\textasciitilde{}", r"\textasciicircum{}", r"\textquotedbl{}", r"\ss{}")
HOSTILE = [
    r"\input{/etc/passwd}",
    r"\write18{rm -rf ~}",
    "$$ x^2_1 $$",
    "100% & more # tags_here",
    "**a",
    "a ** b ** c **",
    "{}",
    "~^",
    "line one\nline two\ttabbed",
    "bell\x07 and escape\x1b[0m and null\x00",
    r"\\ \newpage \end{document}",
    r"**\textbf{nested}** and \href{http://x}{y}",
    "%% comment that would eat the line",
    "}{ \\def\\x{y} ^^M",
    "Müller & Söhne – „Qualität“ 50–90%",
    'the "Agenten" and "obere" systems, "sauber" — straße',
]


def only_whitelisted_backslashes(tex: str) -> bool:
    rest = tex
    for seq in sorted(WHITELIST, key=len, reverse=True):
        rest = rest.replace(seq, "")
    return "\\" not in rest


def test_tex_to_rich_converts_bold_and_escapes():
    assert tex_to_rich(r"\textbf{50\%} of A \& B") == "**50%** of A & B"


def test_tex_to_rich_handles_the_supported_dialect():
    assert tex_to_rich(r"Oct 2025 -- Present") == "Oct 2025 – Present"
    assert tex_to_rich(r"\href{https://example.com/a_b}{example.com}") == "example.com"
    assert tex_to_rich(r"a~b \_ \# \$ \{x\}") == "a b _ # $ {x}"
    assert tex_to_rich(r"\textbf{Odoo 16 to Odoo 18}, standardizing") == "**Odoo 16 to Odoo 18**, standardizing"
    assert tex_to_rich(r"  two   spaces  ") == "two spaces"


@pytest.mark.parametrize("tex", [r"\emph{x}", r"\vspace{1em}", r"a $x$ b", r"50% of", r"{\bf x}", r"x^2"])
def test_tex_to_rich_refuses_what_it_does_not_understand(tex):
    with pytest.raises(ValueError):
        tex_to_rich(tex)


def test_rich_to_tex_turns_bold_into_textbf_and_escapes_the_rest():
    assert rich_to_tex("**50%** of A & B") == r"\textbf{50\%} of A \& B"
    assert rich_to_tex("Oct 2025 – Present") == "Oct 2025 -- Present"
    assert rich_to_tex("C# and snake_case") == r"C\# and snake\_case"


def test_unbalanced_bold_markers_are_dropped_not_rendered():
    assert rich_to_tex("**a") == "a"
    assert rich_to_tex("a ** b ** c **") == "a  b  c "


def test_tex_escape_neutralises_every_special_character():
    assert tex_escape("\\ { } $ & # _ % ~ ^") == (r"\textbackslash{} \{ \} \$ \& \# \_ \% "
                                                 r"\textasciitilde{} \textasciicircum{}")
    assert tex_escape("a\nb\tc\x00d\x1be") == "a b cde"


@pytest.mark.parametrize("hostile", HOSTILE)
def test_hostile_input_produces_only_whitelisted_tex(hostile):
    tex = rich_to_tex(hostile)
    assert only_whitelisted_backslashes(tex), tex
    assert "\n" not in tex and "\r" not in tex
    without_escapes = re.sub(r"\\textbf\{|\\[&%$#_{}]|\\text(backslash|asciitilde|asciicircum|quotedbl)\{\}|\\ss\{\}", "", tex)
    # after removing the whitelisted sequences only the closing braces of \textbf may remain
    assert not re.search(r"[\\$&#_%~^{]", without_escapes), tex
    assert without_escapes.count("}") == tex.count(r"\textbf{")


def test_escaped_text_reads_back_unchanged():
    for text in ["**50%** of A & B", "C# / C++ on node_modules", "a {b} ~ ^ \\ c", "Oct 2025 – Present"]:
        assert tex_to_rich(rich_to_tex(text)) == text


def test_characters_the_cv_font_does_not_have_at_their_own_slot_are_spelled_out():
    # found by reading a compiled German CV: "größere Straße" came out as "gröSSere StraSSe"
    assert rich_to_tex("größere Straße") == r"grö\ss{}ere Stra\ss{}e"
    assert rich_to_tex("„Zitat“ — 5 € … it’s") == ",,Zitat`` --- 5 EUR ... it's"
    assert tex_to_rich(r"Stra\ss{}e") == "Straße"


def test_straight_double_quote_is_spelled_out_so_german_babel_cannot_read_it_as_an_umlaut_shorthand():
    # review finding: with [ngerman]{babel} the pair "A prints Ä — a quoted word changed its spelling in the PDF
    assert tex_escape('"Agenten"') == r"\textquotedbl{}Agenten\textquotedbl{}"
    assert rich_to_tex('**"a"**') == r"\textbf{\textquotedbl{}a\textquotedbl{}}"
    assert tex_to_rich(r"\textquotedbl{}Agenten\textquotedbl{}") == '"Agenten"'

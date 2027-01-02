"""Layout edits the app applies itself: the text of a header link and the title of a section."""
import pytest

from jobhunt.cv.layout import Layout, LayoutRequest, apply_links, links, resolve, section_titles, view
from jobhunt.cv.render import printed_text, render_cv
from jobhunt.profile import load_profile

LINKEDIN = "\\href{https://www.linkedin.com/in/alex-example}"
GITHUB = "\\href{https://github.com/alex-example}"


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def request(kind, target, label):
    return LayoutRequest(kind=kind, target=target, label=label)


# ---- what there is to change ----------------------------------------------------------------------

def test_the_links_of_the_header_are_found_without_the_mail_address(profile):
    assert [(l.target, l.url, l.text) for l in links(profile.preamble)] == [
        ("linkedin", "https://www.linkedin.com/in/alex-example", "linkedin.com/in/alex-example"),
        ("github", "https://github.com/alex-example", "github.com/alex-example")]


def test_the_section_titles_of_a_cv_are_the_ones_it_prints(profile):
    assert section_titles(profile) == ["Professional Summary", "Education", "Work Experience", "AI Projects", "Technical Skills"]


# ---- link labels ----------------------------------------------------------------------------------

def test_a_link_label_changes_the_text_and_leaves_the_address(profile):
    tex = render_cv(profile, profile.base_draft, Layout(link_labels={"linkedin": "LinkedIn", "github": "GitHub"}))
    assert LINKEDIN + "{LinkedIn}" in tex and GITHUB + "{GitHub}" in tex
    assert "{linkedin.com/in/alex-example}" not in tex
    assert "\\href{mailto:alex@example.com}{alex@example.com}" in tex          # the mail address stays readable


def test_without_a_layout_the_cv_is_rendered_as_before(profile):
    assert render_cv(profile, profile.base_draft, Layout()) == render_cv(profile, profile.base_draft)


def test_a_label_can_never_become_latex(profile):
    layout, rejected = resolve([request("link_label", "linkedin", "\\input{/etc/passwd}"),
                                request("link_label", "github", "Git{Hub}$")], profile)
    assert layout == Layout() and len(rejected) == 2
    assert apply_links(profile.preamble, {"linkedin": "a & b_c"}).count("{a \\& b\\_c}") == 1    # and what passes is escaped


def test_a_label_may_only_say_what_the_link_is(profile):
    layout, rejected = resolve([request("link_label", "linkedin", "Senior Engineer at Google"),
                                request("link_label", "LinkedIn", "LinkedIn profile"),
                                request("link_label", "github", "GitHub")], profile)
    assert layout.link_labels == {"linkedin": "LinkedIn profile", "github": "GitHub"}
    assert [r.request.label for r in rejected] == ["Senior Engineer at Google"]
    assert "linkedin" in rejected[0].reason.lower()


def test_a_link_the_header_does_not_have_and_the_mail_address_are_refused(profile):
    layout, rejected = resolve([request("link_label", "xing", "Xing"), request("link_label", "email", "E-mail")], profile)
    assert layout == Layout()
    assert "no link" in rejected[0].reason and "LinkedIn, GitHub" in rejected[0].reason
    assert "e-mail address" in rejected[1].reason


# ---- section titles -------------------------------------------------------------------------------

def test_a_section_is_renamed_and_keeps_its_entries(profile):
    plain = render_cv(profile, profile.base_draft)
    tex = render_cv(profile, profile.base_draft, Layout(section_titles={"AI Projects": "Projects"}))
    assert "\\begin{rSection}{Projects}" in tex and "\\begin{rSection}{AI Projects}" not in tex
    assert tex.count("\\begin{rSubsection}") == plain.count("\\begin{rSubsection}")
    assert tex.count("\\item ") == plain.count("\\item ")
    assert "Projects" in printed_text(profile, profile.base_draft, Layout(section_titles={"AI Projects": "Projects"}))


def test_a_renamed_section_is_still_translated_in_a_german_cv(profile):
    german = profile.base_draft.model_copy(update={"language": "de"})
    assert "\\begin{rSection}{KI-Projekte}" in render_cv(profile, german)
    tex = render_cv(profile, german, Layout(section_titles={"AI Projects": "Projects", "Work Experience": "Experience"}))
    assert "\\begin{rSection}{Projekte}" in tex and "KI-Projekte" not in tex
    assert "\\begin{rSection}{Erfahrung}" in tex and "Berufserfahrung" not in tex


def test_a_fixed_section_and_the_skills_title_can_be_renamed_without_touching_a_skill_group(profile):
    tex = render_cv(profile, profile.base_draft, Layout(section_titles={"Work Experience": "Experience",
                                                                       "Technical Skills": "Skills"}))
    assert "\\begin{rSection}{Experience}" in tex and "\\begin{rSection}{Skills}" in tex
    assert "\\textbf{Programming:}" in tex


def test_a_rename_names_a_section_of_the_cv_and_a_plain_title(profile):
    layout, rejected = resolve([request("section_title", "ai projects", "Projects"),
                                request("section_title", "Hobbies", "Interests"),
                                request("section_title", "Education", "Education \\& {PhD}"),
                                request("section_title", "Work Experience", "10 Years of Experience")], profile)
    assert layout.section_titles == {"AI Projects": "Projects"}
    assert [r.request.target for r in rejected] == ["Hobbies", "Education", "Work Experience"]
    assert "AI Projects" in rejected[0].reason


def test_a_rename_to_the_title_it_has_is_nothing(profile):
    layout, rejected = resolve([request("section_title", "AI Projects", "AI Projects")], profile)
    assert layout == Layout() and rejected == []


# ---- defaults and what one CV changes --------------------------------------------------------------

def test_what_one_cv_sets_wins_over_the_default(profile):
    default = Layout(link_labels={"linkedin": "LinkedIn", "github": "GitHub"}, section_titles={"AI Projects": "Projects"})
    own = Layout(link_labels={"github": "Code on GitHub"})
    merged = default.merged(own)
    assert merged.link_labels == {"linkedin": "LinkedIn", "github": "Code on GitHub"}
    assert merged.section_titles == {"AI Projects": "Projects"}


def test_a_stored_layout_with_latex_in_it_is_refused():
    with pytest.raises(ValueError):
        Layout(link_labels={"linkedin": "\\textbf{x}"})
    with pytest.raises(ValueError):
        Layout(section_titles={"AI Projects": "Proj{ects"})


def test_the_view_says_what_is_printed_and_where_it_comes_from(profile):
    shown = view(profile, Layout(link_labels={"linkedin": "LinkedIn"}), Layout(section_titles={"AI Projects": "Projects"}))
    assert shown["links"] == [
        {"target": "linkedin", "name": "LinkedIn", "url": "https://www.linkedin.com/in/alex-example",
         "original": "linkedin.com/in/alex-example", "label": "LinkedIn", "inherited": "LinkedIn", "source": "default"},
        {"target": "github", "name": "GitHub", "url": "https://github.com/alex-example",
         "original": "github.com/alex-example", "label": "github.com/alex-example", "inherited": "github.com/alex-example",
         "source": "cv_file"}]
    assert {"title": "AI Projects", "printed": "Projects", "inherited": "AI Projects", "source": "this_cv"} in shown["sections"]
    assert {"title": "Education", "printed": "Education", "inherited": "Education", "source": "cv_file"} in shown["sections"]


def test_a_link_in_a_comment_line_of_the_header_is_not_a_link_of_the_cv(profile):
    preamble = profile.preamble.replace("\\address{\\href{https://www.linkedin", "% \\href{https://linkedin.com/in/old}{old}\n\\address{\\href{https://www.linkedin")
    assert [l.target for l in links(preamble)] == ["linkedin", "github"]
    out = apply_links(preamble, {"linkedin": "LinkedIn"})
    assert LINKEDIN + "{LinkedIn}" in out and "% \\href{https://linkedin.com/in/old}{old}" in out


# ---- postal address and phone number ----------------------------------------------------------------

from jobhunt.cv.layout import apply_contact, contact  # noqa: E402

HYBRID = ("\\name{Alex}\n\\address{Dankelmannstr. 47, 14059 Berlin}\n"
          "\\address{+49 176 93162261 \\ \\href{mailto:a@b.de}{a@b.de}}\n"
          "% \\address{Old Street 1}\n\\address{\\href{https://github.com/a}{github.com/a}}\n")


def test_the_address_and_phone_of_the_header_are_found(profile):
    assert contact(profile.preamble) == {"name": "ALEX EXAMPLE", "address": "Musterstr. 1, 10115 Berlin", "phone": "+49 30 0000000",
                                         "email": "alex@example.com"}
    assert contact(HYBRID) == {"name": "Alex", "address": "Dankelmannstr. 47, 14059 Berlin", "phone": "+49 176 93162261", "email": "a@b.de"}


def test_address_and_phone_are_replaced_and_the_rest_stays(profile):
    tex = render_cv(profile, profile.base_draft, Layout(contact={"address": "Neue Str. 5, 10117 Berlin", "phone": "+49 151 1234567"}))
    assert "\\address{Neue Str. 5, 10117 Berlin}" in tex
    assert "\\address{+49 151 1234567 \\ \\href{mailto:alex@example.com}{alex@example.com}}" in tex
    assert "Musterstr." not in tex and "+49 30 0000000" not in tex
    assert LINKEDIN + "{linkedin.com/in/alex-example}" in tex


def test_one_field_alone_and_a_comment_is_not_touched():
    out = apply_contact(HYBRID, {"phone": "0176 1234567"})
    assert "\\address{0176 1234567 \\ \\href{mailto:a@b.de}{a@b.de}}" in out
    assert "Dankelmannstr. 47" in out and "% \\address{Old Street 1}" in out


def test_a_header_without_them_is_left_as_it_is():
    bare = "\\name{Alex}\n\\address{\\href{mailto:a@b.de}{a@b.de}}\n"
    assert contact(bare) == {"name": "Alex", "email": "a@b.de"} and apply_contact(bare, {"address": "X 1", "phone": "+49 30 1234567"}) == bare


def test_address_and_phone_are_plain_text():
    assert apply_contact(HYBRID, {"address": "Str. 1 & Co_2"}).count("\\address{Str. 1 \\& Co\\_2}") == 1
    for bad in ({"address": "\\input{/etc/passwd}"}, {"phone": "call me"}, {"phone": "12345"}, {"street": "x"}):
        with pytest.raises(ValueError):
            Layout.parse({"contact": bad})
    assert Layout.parse({"contact": {"address": "  ", "phone": ""}}) == Layout()


def test_contact_of_settings_and_a_cv_merge():
    assert Layout(contact={"phone": "+49 30 1234567"}).merged(Layout(link_labels={"github": "GitHub"})).contact == {"phone": "+49 30 1234567"}


# ---- name and e-mail (issue #108) -----------------------------------------------------------------------

@pytest.mark.parametrize("header, name", [
    ("\\name{\\Large ALEX EXAMPLE}", "ALEX EXAMPLE"), ("\\name{Alex Example}", "Alex Example"),
    ("\\name{{\\Large \\textbf{Alex Example}}}", "Alex Example"), ("\\name{\\Large\\bfseries Jürgen O'Neil}", "Jürgen O'Neil")])
def test_the_name_is_replaced_and_its_font_stays(header, name):
    assert contact(header + "\n")["name"] == name
    assert apply_contact(header + "\n", {"name": "Sam & Co"}) == header.replace(name, "Sam \\& Co") + "\n"


def test_the_email_is_replaced_in_its_text_and_in_its_link():
    out = apply_contact(HYBRID, {"email": "new_me@uni.example.org"})
    assert "\\href{mailto:new_me@uni.example.org}{new\\_me@uni.example.org}" in out and "a@b.de" not in out
    assert "+49 176 93162261" in out
    plain = "\\name{Alex}\n\\address{a@b.de}\n"                        # an address in plain text is the e-mail, not the postal address
    assert contact(plain) == {"name": "Alex", "email": "a@b.de"}
    assert apply_contact(plain, {"email": "x@y.de"}) == plain.replace("a@b.de", "x@y.de")


def test_an_email_that_can_not_be_read_as_one_is_refused():
    for bad in ("E-Mail", "alex@", "alex@example", "a b@c.de", "x}@y.de", "a@b.de, c@d.de"):
        with pytest.raises(ValueError):
            Layout.parse({"contact": {"email": bad}})
    with pytest.raises(ValueError):
        Layout.parse({"contact": {"name": "123"}})

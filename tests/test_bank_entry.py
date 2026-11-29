"""T108 — a new project entry in the bullet bank (closes IDEA #123): `bank.preview_entry` / `add_entry` write one
`rSubsection` into a project section of master_cv.tex, `preview_bullets` / `add_bullets` several bullets into an
entry it has. Same safeguards as "Add to bank": the new file must parse with exactly that more and nothing else
changed, line ends and a link are kept, nothing typed becomes a TeX command."""
import pytest

from jobhunt import bank
from jobhunt.profile import bullet_id, load_profile, parse_cv_tex
from tests.test_profile import BSC, HABIT, TRIAGE

TITLE = "End-to-End Data Cleaning Pipeline"
TYPE = "Data Quality / Machine Learning"
BULLETS = ["Built an end-to-end pipeline that tests the impact of data cleaning on ML models downstream.",
           "Extended the REIN benchmark with Python and scikit-learn."]
NEW = "projects-end-to-end-data-cleaning-pipeline"


def read(cv_repo) -> str:
    return (cv_repo / "master_cv.tex").read_text()


def test_the_preview_of_a_new_entry_is_a_diff_and_writes_nothing(cv_repo):
    before = read(cv_repo)
    planned = bank.preview_entry(cv_repo, section="AI Projects", title=TITLE, subtitle=TYPE, bullets=BULLETS)
    assert read(cv_repo) == before
    assert (planned.entry_id, planned.created, planned.section) == (NEW, True, "AI Projects")
    assert planned.bullet_ids == [bullet_id(NEW, text) for text in BULLETS]
    added = [line[1:] for line in planned.diff.splitlines() if line.startswith("+") and not line.startswith("+++")]
    assert [line for line in added if line.strip()] == [
        "\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}{Data Quality / Machine Learning}{}{}",
        "\\item " + BULLETS[0], "\\item " + BULLETS[1], "\\end{rSubsection}"]
    assert not [line for line in planned.diff.splitlines() if line.startswith("-") and not line.startswith("---")]


def test_the_click_writes_the_entry_after_the_last_one_of_its_section_and_nothing_else(cv_repo):
    old = parse_cv_tex(read(cv_repo))
    done = bank.add_entry(cv_repo, section="AI Projects", title=TITLE, subtitle=TYPE, bullets=BULLETS)
    new = parse_cv_tex(read(cv_repo))
    assert [e.id for e in new.entries] == [e.id for e in old.entries] + [NEW]
    assert [e.id for e in new.entries if e.section_title == "AI Projects"] == [TRIAGE, HABIT, NEW]
    entry = new.entries[-1]
    assert (entry.title, entry.right, entry.line2_left, entry.line2_right) == (TITLE, TYPE, "", "")
    assert [(b.text, b.alternative) for b in entry.bullets] == [(text, False) for text in BULLETS]
    assert new.preamble == old.preamble and [s.title for s in new.sections] == [s.title for s in old.sections]
    assert done.entry == TITLE
    profile = load_profile(cv_repo, "technical")                # the next CV has it like any entry of the bank
    assert profile.entry(NEW).section == "projects" and done.bullet_ids[0] in profile.bullets


def test_a_link_is_the_second_line_of_the_entry_as_plain_text(cv_repo):
    bank.add_entry(cv_repo, section="AI Projects", title=TITLE, subtitle=TYPE, bullets=BULLETS[:1],
                   link="github.com/alex-example/rein_pipeline")
    assert "{github.com/alex-example/rein\\_pipeline}{}" in read(cv_repo)
    entry = parse_cv_tex(read(cv_repo)).entries[-1]
    assert entry.line2_left == "github.com/alex-example/rein_pipeline"


def test_latex_typed_into_a_title_or_a_bullet_is_text(cv_repo):
    bank.add_entry(cv_repo, section="AI Projects", title="Pipeline \\input{/etc/passwd}", subtitle="50% & more",
                   bullets=["Ran \\write18{rm -rf} on $HOME."])
    text = read(cv_repo)
    assert "\\input{/etc" not in text and "\\write18{" not in text
    entry = parse_cv_tex(text).entries[-1]
    assert entry.title == "Pipeline \\input{/etc/passwd}" and entry.right == "50% & more"
    assert entry.bullets[0].text == "Ran \\write18{rm -rf} on $HOME."


@pytest.mark.parametrize("change, error", [
    ({"title": ""}, bank.InvalidBullet),
    ({"title": "x" * 81}, bank.InvalidBullet),
    ({"title": "Two\nlines"}, bank.InvalidBullet),
    ({"bullets": []}, bank.InvalidBullet),
    ({"bullets": ["a", "b", "c", "d"]}, bank.InvalidBullet),
    ({"bullets": ["x" * 301]}, bank.InvalidBullet),
    ({"bullets": [BULLETS[0], BULLETS[0]]}, bank.InvalidBullet),
    ({"link": "not a link"}, bank.InvalidBullet),
    ({"section": "Education"}, bank.UnknownEntry),
    ({"section": "No Such Section"}, bank.UnknownEntry),
    ({"title": "Helpdesk Triage Agent"}, bank.AlreadyInBank),
])
def test_what_cannot_be_added_is_refused_and_the_file_is_untouched(cv_repo, change, error):
    before = (cv_repo / "master_cv.tex").read_bytes()
    with pytest.raises(error):
        bank.add_entry(cv_repo, **{"section": "AI Projects", "title": TITLE, "subtitle": TYPE, "bullets": BULLETS, **change})
    assert (cv_repo / "master_cv.tex").read_bytes() == before


def test_a_bank_without_a_project_section_gets_one_before_the_skills(cv_repo):
    path = cv_repo / "master_cv.tex"
    text = path.read_text()
    start, end = text.index("\\begin{rSection}{AI Projects}"), text.index("\\end{rSection}", text.index("\\begin{rSection}{AI Projects}"))
    path.write_text(text[:start] + text[end + len("\\end{rSection}\n"):])
    assert not [e for e in parse_cv_tex(path.read_text()).entries if e.section == "projects"]
    with pytest.raises(bank.UnknownEntry):
        bank.add_entry(cv_repo, section="AI Projects", title=TITLE, subtitle=TYPE, bullets=BULLETS)
    done = bank.add_entry(cv_repo, section="Projects", title=TITLE, subtitle=TYPE, bullets=BULLETS)
    new = parse_cv_tex(path.read_text())
    assert done.new_section is True
    assert [s.title for s in new.sections][-2:] == ["Projects", "Technical Skills"]
    assert [e.id for e in new.section("projects").entries] == [NEW]


def test_windows_line_ends_and_a_linked_file_are_kept(cv_repo, tmp_path):
    real = tmp_path / "elsewhere.tex"
    real.write_bytes((cv_repo / "master_cv.tex").read_bytes().replace(b"\n", b"\r\n"))
    (cv_repo / "master_cv.tex").unlink()
    (cv_repo / "master_cv.tex").symlink_to(real)
    bank.add_entry(cv_repo, section="AI Projects", title=TITLE, subtitle=TYPE, bullets=BULLETS)
    assert (cv_repo / "master_cv.tex").is_symlink()
    data = real.read_bytes()
    assert b"\\begin{rSubsection}{End-to-End Data Cleaning Pipeline}" in data
    assert data.count(b"\n") == data.count(b"\r\n")                  # every line end is still the file's own


def test_several_bullets_go_into_an_entry_the_bank_has_in_one_write(cv_repo):
    old = load_profile(cv_repo, "technical")
    planned = bank.preview_bullets(cv_repo, BSC, BULLETS)
    assert "end-to-end pipeline" not in read(cv_repo)
    assert (planned.entry_id, planned.created) == (BSC, False)
    done = bank.add_bullets(cv_repo, BSC, BULLETS)
    new = load_profile(cv_repo, "technical")
    assert done.bullet_ids == [bullet_id(BSC, text) for text in BULLETS]
    assert [new.bullets[i].text for i in done.bullet_ids] == BULLETS
    assert not any(new.bullets[i].alternative for i in done.bullet_ids)
    assert len(new.bullets) == len(old.bullets) + 2 and [e.id for e in new.entries] == [e.id for e in old.entries]
    with pytest.raises(bank.AlreadyInBank):
        bank.add_bullets(cv_repo, BSC, BULLETS[:1])


@pytest.mark.parametrize("title", ["!!!", "日本語プロジェクト", "— —"])
def test_a_title_without_a_letter_or_digit_the_id_can_carry_is_refused(cv_repo, title):
    """Found by the review: every such title got the entry id "projects-"."""
    before = (cv_repo / "master_cv.tex").read_bytes()
    with pytest.raises(bank.InvalidBullet):
        bank.add_entry(cv_repo, section="AI Projects", title=title, bullets=BULLETS[:1])
    assert (cv_repo / "master_cv.tex").read_bytes() == before

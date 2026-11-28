"""S5 — the fixture bank and base CVs as a Profile. Expected values are read off the .tex files by hand."""
from pathlib import Path

import pytest

from jobhunt.profile import ProfileError, load_profile, parse_cv_tex
from jobhunt.richtext import rich_to_tex, tex_to_rich

ACME = "work-working-student-engineering-support-acme-motors"
INITECH = "work-working-student-technical-project-manager-initech-gmbh"
PM = "work-project-manager-example-university"
MSC = "education-example-university-m-sc-computer-science"
BSC = "education-example-university-b-sc-computer-science"
TRIAGE = "projects-helpdesk-triage-agent"
HABIT = "projects-habit-learning-assistant-plugin"


def bank_text(repo: Path) -> str:
    return (repo / "master_cv.tex").read_text()


def entries_of(parsed) -> dict:
    return {e.id: e for s in parsed.sections for e in s.entries}


def test_bank_has_the_seven_entries_in_file_order(cv_repo):
    parsed = parse_cv_tex(bank_text(cv_repo))
    assert [(s.kind, s.title) for s in parsed.sections] == [
        ("summary", "Professional Summary"), ("education", "Education"), ("work", "Work Experience"),
        ("projects", "AI Projects"), ("skills", "Technical Skills")]
    assert list(entries_of(parsed)) == [MSC, BSC, ACME, INITECH, PM, TRIAGE, HABIT]


def test_entry_header_facts_are_exact(cv_repo):
    e = entries_of(parse_cv_tex(bank_text(cv_repo)))
    acme = e[ACME]
    assert (acme.title, acme.right, acme.line2_left, acme.line2_right) == (
        "Working Student Engineering Support", "Nov 2024 – Present", "Acme Motors", "Berlin / Hybrid")
    assert (e[INITECH].title, e[INITECH].right, e[INITECH].line2_left, e[INITECH].line2_right) == (
        "Working Student: Technical Project Manager", "Jun 2023 – Sep 2024", "Initech GmbH", "Berlin")
    assert (e[BSC].title, e[BSC].right, e[BSC].line2_left) == (
        "Example University", "Oct 2021 – Sep 2025", "B.Sc. Computer Science")
    assert (e[TRIAGE].title, e[TRIAGE].right, e[TRIAGE].line2_left, e[TRIAGE].line2_right) == (
        "Helpdesk Triage Agent", "Applied AI / Operations Automation", "", "")
    assert e[ACME].section == "work" and e[BSC].section == "education" and e[TRIAGE].section == "projects"


def test_bullets_are_split_into_primary_and_alternative(cv_repo):
    e = entries_of(parse_cv_tex(bank_text(cv_repo)))
    counts = {i: (sum(not b.alternative for b in x.bullets), sum(b.alternative for b in x.bullets))
              for i, x in e.items()}
    assert counts == {MSC: (1, 0), BSC: (2, 2), ACME: (4, 2), INITECH: (4, 3), PM: (2, 1),
                      TRIAGE: (1, 0), HABIT: (1, 0)}
    assert e[ACME].bullets[0].text == ("Built AI agents with **Claude Code** to automate repetitive support "
                                       "workflows, reducing manual effort by **50%**.")
    assert e[ACME].bullets[0].alternative is False
    assert e[INITECH].bullets[4].text == ("Developed and maintained **Odoo ERP modules**, automating workflows "
                                          "and improving efficiency by 60%.")
    assert e[INITECH].bullets[4].alternative is True
    assert all(b.entry_id == ACME for b in e[ACME].bullets)


def test_six_skill_groups_with_ordered_items(cv_repo):
    parsed = parse_cv_tex(bank_text(cv_repo))
    groups = parsed.sections[-1].skill_groups
    assert [(g.id, g.label) for g in groups] == [
        ("programming", "Programming"), ("ai-ml", "AI / ML"), ("backend-web", "Backend / Web"),
        ("data-cloud", "Data / Cloud"), ("tools", "Tools"), ("languages", "Languages")]
    assert groups[0].items == ["Python", "JavaScript/TypeScript", "SQL", "Java"]
    assert groups[4].items == ["Claude Code", "Odoo", "Git", "GitHub/GitLab", "Google Apps Script"]
    assert groups[5].items == ["English (C1)", "German (C1)", "Spanish (Native)"]


def test_summary_and_alternative_summaries(cv_repo):
    parsed = parse_cv_tex(bank_text(cv_repo))
    assert parsed.sections[0].text.startswith("**Computer Science Master student** at Example University")
    assert parsed.sections[0].text.endswith("for real business use cases.")
    # the "..." stub and the old interests line are skipped
    assert [s.label for s in parsed.alternative_summaries] == ["Backend/cloud"]
    assert parsed.alternative_summaries[0].text.startswith("Motivated Computer Science Master student")


def test_preamble_is_the_raw_text_up_to_begin_document(cv_repo):
    parsed = parse_cv_tex(bank_text(cv_repo))
    assert parsed.preamble.startswith("% ====")
    assert parsed.preamble.endswith("\\begin{document}\n")
    assert r"\name{\Large ALEX EXAMPLE}" in parsed.preamble
    assert "rSection" not in parsed.preamble


def test_ids_do_not_depend_on_the_order_of_entries_or_bullets(cv_repo):
    text = bank_text(cv_repo)
    original = entries_of(parse_cv_tex(text))
    a = text.index(r"\begin{rSubsection}{Working Student Engineering Support}")
    b = text.index(r"\begin{rSubsection}{Working Student: Technical Project Manager}")
    c = text.index(r"\begin{rSubsection}{Project Manager}")
    swapped = text[:a] + text[b:c] + text[a:b] + text[c:]          # Initech before Acme
    first = "\\item Built AI agents with"
    second = "\\item Developed \\textbf{features and plugins}"
    i, j = swapped.index(first), swapped.index(second)
    k = swapped.index("\\item Fixed product and system bugs")
    swapped = swapped[:i] + swapped[j:k] + swapped[i:j] + swapped[k:]   # two Acme bullets swapped
    moved = entries_of(parse_cv_tex(swapped))
    assert list(moved)[2:4] == [INITECH, ACME]
    assert set(moved) == set(original)
    assert {b.id for e in moved.values() for b in e.bullets} == {b.id for e in original.values() for b in e.bullets}
    assert moved[ACME].bullets[0].text.startswith("Developed **features and plugins**")


def test_bullet_id_changes_when_its_text_changes(cv_repo):
    text = bank_text(cv_repo)
    before = entries_of(parse_cv_tex(text))[ACME].bullets[0].id
    after = entries_of(parse_cv_tex(text.replace("reducing manual effort by \\textbf{50\\%}",
                                                 "reducing manual effort by \\textbf{55\\%}")))[ACME].bullets[0].id
    assert before.startswith(ACME + "#") and len(before) == len(ACME) + 7
    assert after.startswith(ACME + "#") and after != before


def test_unknown_macro_fails_loudly_with_file_and_line(cv_repo):
    path = cv_repo / "master_cv.tex"
    lines = path.read_text().splitlines()
    n = next(i for i, l in enumerate(lines) if l.startswith(r"\item Built AI agents"))
    lines[n] = r"\item Built \emph{amazing} agents."
    path.write_text("\n".join(lines) + "\n")
    with pytest.raises(ProfileError) as err:
        load_profile(cv_repo, "technical")
    assert err.value.file.endswith("master_cv.tex")
    assert err.value.line == n + 1
    assert "emph" in err.value.reason


def test_missing_base_cv_is_a_profile_error(cv_repo):
    (cv_repo / "application_cvs" / "hybrid" / "base_cv.tex").unlink()
    with pytest.raises(ProfileError) as err:
        load_profile(cv_repo, "hybrid")
    assert err.value.file.endswith("hybrid/base_cv.tex")


def test_unknown_category_is_rejected(cv_repo):
    with pytest.raises(ProfileError):
        load_profile(cv_repo, "../../etc")


@pytest.mark.parametrize("category", ["technical", "hybrid", "business"])
def test_base_draft_references_only_existing_profile_bullets(cv_repo, category):
    profile = load_profile(cv_repo, category)
    assert [e.entry_id for e in profile.base_draft.entries] == [MSC, BSC, ACME, INITECH, PM, TRIAGE, HABIT]
    for entry in profile.base_draft.entries:
        for bullet in entry.bullets:
            assert profile.bullets[bullet.source_id].entry_id == entry.entry_id
            assert profile.bullets[bullet.source_id].text == bullet.text
    assert profile.base_draft.language == "en"


def test_technical_base_draft_is_the_primary_selection(cv_repo):
    profile = load_profile(cv_repo, "technical")
    assert [len(e.bullets) for e in profile.base_draft.entries] == [1, 2, 4, 4, 2, 1, 1]
    assert all(not profile.bullets[b.source_id].alternative
               for e in profile.base_draft.entries for b in e.bullets)
    assert all(b.origin == "bank" for b in profile.bullets.values())
    assert len(profile.bullets) == 23
    assert profile.base_draft.summary.startswith("**Computer Science Master student** at Example University with a "
                                                 "B.Sc. in Computer Science and hands-on engineering experience")
    assert [g.group_id for g in profile.base_draft.skills] == ["programming", "ai-ml", "backend-web",
                                                               "data-cloud", "tools", "languages"]


def test_hybrid_base_uses_one_bank_alternative(cv_repo):
    profile = load_profile(cv_repo, "hybrid")
    initech = next(e for e in profile.base_draft.entries if e.entry_id == INITECH)
    alternative = [profile.bullets[b.source_id].alternative for b in initech.bullets]
    assert alternative == [False, True, False, False]
    assert initech.bullets[1].text == "Migrated and standardized ERP systems, enabling seamless integration across departments."
    assert len(profile.bullets) == 23


def test_base_bullet_missing_from_the_bank_is_added_with_origin_base(cv_repo):
    profile = load_profile(cv_repo, "business")
    extra = [b for b in profile.bullets.values() if b.origin == "base"]
    assert [b.text for b in extra] == ["Presented the ERP roadmap to department heads every quarter."]
    assert extra[0].entry_id == INITECH
    assert len(profile.bullets) == 24
    initech = next(e for e in profile.base_draft.entries if e.entry_id == INITECH)
    assert initech.bullets[-1].source_id == extra[0].id


def test_skill_groups_are_the_union_in_bank_order(cv_repo):
    profile = load_profile(cv_repo, "business")
    assert [g.id for g in profile.skill_groups] == ["programming", "ai-ml", "backend-web", "data-cloud", "tools",
                                                    "languages", "business-product", "ai-automation",
                                                    "technical", "data"]
    assert [g.group_id for g in profile.base_draft.skills] == ["business-product", "ai-automation", "technical",
                                                               "data", "languages"]
    assert profile.skills_title == "Skills"
    assert load_profile(cv_repo, "technical").skills_title == "Technical Skills"


def test_summaries_are_bank_alternatives_and_base(cv_repo):
    profile = load_profile(cv_repo, "business")
    assert [s.label for s in profile.summaries] == ["bank", "Backend/cloud", "base"]
    assert "**50–90%**" in profile.summaries[2].text


def test_preamble_comes_from_the_base_cv(cv_repo):
    profile = load_profile(cv_repo, "hybrid")
    assert profile.preamble.splitlines()[1].startswith("% HYBRID base CV")
    assert profile.preamble.endswith("\\begin{document}\n")


def test_vocabulary_holds_lowercased_tokens_of_all_facts(cv_repo):
    vocab = load_profile(cv_repo, "technical").vocabulary
    for token in ["odoo", "node.js", "javascript/typescript", "typescript", "acme", "initech", "c1", "b.sc",
                  "50", "2024", "postgresql", "claude", "data-driven", "driven"]:
        assert token in vocab, token
    for token in ["kubernetes", "terraform", "rust", "globex", "300"]:
        assert token not in vocab, token


def test_every_fixture_bullet_round_trips_through_tex(cv_repo):
    profile = load_profile(cv_repo, "business")
    assert len(profile.bullets) == 24
    for bullet in profile.bullets.values():
        assert tex_to_rich(rich_to_tex(bullet.text)) == bullet.text
    for entry in profile.entries:
        for value in (entry.title, entry.right, entry.line2_left, entry.line2_right):
            assert tex_to_rich(rich_to_tex(value)) == value
    for summary in profile.summaries:
        assert tex_to_rich(rich_to_tex(summary.text)) == summary.text

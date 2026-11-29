"""S6 — `cv.draft.normalise` and `cv.guard.check`: pure, each rule with literal fixture cases."""
import pytest

from jobhunt.cv.draft import BulletDraft, EntryDraft, SkillGroupDraft, normalise
from jobhunt.cv.guard import check
from jobhunt.profile import load_profile
from tests.test_profile import ACME, BSC, HABIT, INITECH, MSC, PM, TRIAGE

AGENTS = "Built AI agents with **Claude Code** to automate repetitive support workflows, reducing manual effort by **50%**."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def draft(profile):
    return profile.base_draft.model_copy(deep=True)


def entry_of(draft, entry_id) -> EntryDraft:
    return next(e for e in draft.entries if e.entry_id == entry_id)


def bank_id(profile, entry_id, starts_with) -> str:
    return next(b.id for b in profile.entry(entry_id).bullets if b.text.startswith(starts_with))


def rules(report, where=None, severity=None) -> list[str]:
    return sorted(f.rule for f in report.findings
                  if (where is None or f.where == where) and (severity is None or f.severity == severity))


def reword(draft, entry_id, index, text) -> str:
    bullet = entry_of(draft, entry_id).bullets[index]
    bullet.text = text
    return bullet.source_id


# ---- guard ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("category", ["technical", "hybrid", "business"])
def test_base_cv_passes_the_guard_without_any_finding(cv_repo, category):
    profile = load_profile(cv_repo, category)
    report = check(profile.base_draft, profile)
    assert report.findings == []
    assert report.ok is True


def test_changed_number_in_a_bullet_is_an_error(profile, draft):
    assert entry_of(draft, ACME).bullets[0].text == AGENTS
    where = reword(draft, ACME, 0, AGENTS.replace("**50%**", "**70%**"))
    report = check(draft, profile)
    assert rules(report) == ["number"]
    finding = report.findings[0]
    assert (finding.severity, finding.where, finding.excerpt, finding.action) == ("error", where, "70%", "flagged")
    assert report.ok is False


def test_same_number_as_the_source_in_other_words_is_clean(profile, draft):
    reword(draft, ACME, 0, "Automated repetitive support workflows with AI agents built in **Claude Code**, "
                           "reducing manual effort by 50%.")
    assert check(draft, profile).findings == []


def test_number_from_another_bullet_is_still_an_error(profile, draft):
    # 90% is true for the Odoo module at Initech, not for the support agents at Acme
    reword(draft, ACME, 0, AGENTS.replace("**50%**", "**90%**"))
    assert rules(check(draft, profile), severity="error") == ["number"]


def test_summary_number_must_exist_somewhere_in_the_bank(profile, draft):
    draft.summary = "Computer Science Master student who cut manual data entry by **90%** with an Odoo module."
    assert check(draft, profile).findings == []
    draft.summary = "Computer Science Master student who cut manual data entry by **75%** with an Odoo module."
    report = check(draft, profile)
    assert rules(report) == ["number"]
    assert (report.findings[0].where, report.findings[0].excerpt) == ("summary", "75%")


def test_tool_that_is_not_in_the_bank_is_a_term_error(profile, draft):
    where = reword(draft, ACME, 1, "Developed **features and plugins** on Kubernetes for internal and "
                                   "operational processes, contributing directly to product functionality.")
    report = check(draft, profile)
    assert rules(report, severity="error") == ["term"]
    assert (report.findings[0].where, report.findings[0].excerpt) == (where, "Kubernetes")


def test_lower_case_posting_keyword_missing_from_the_bank_is_a_term_error(profile, draft):
    text = ("Developed **features and plugins** with terraform and lakehouse tooling for internal and "
            "operational processes, contributing directly to product functionality.")
    reword(draft, ACME, 1, text)
    # "lakehouse" is a plain lower-case word; "terraform" is a well-known technology in any case (review 2)
    assert [(f.rule, f.excerpt) for f in check(draft, profile).findings if f.severity == "error"] == [("term", "terraform")]
    report = check(draft, profile, posting_keywords={"terraform", "lakehouse", "python"})
    assert [(f.rule, f.excerpt) for f in report.findings if f.severity == "error"] == [
        ("term", "terraform"), ("term", "lakehouse")]


def test_tech_term_that_is_in_the_bank_is_clean(profile, draft):
    reword(draft, ACME, 1, "Developed **features and plugins** in Python and SQL for internal and operational "
                           "processes, contributing directly to product functionality.")
    report = check(draft, profile, posting_keywords={"python", "sql"})
    assert rules(report, severity="error") == [] and report.ok is True
    # since T35: Python is in another Acme bullet; SQL is only a skill word, so it is a warning to read
    assert [(f.rule, f.severity, f.excerpt) for f in report.findings] == [("experience", "warning", "SQL")]


@pytest.mark.parametrize("term", ["GraphQL", "C++", "K8s", "KPI", "Next.js", "CI/CD"])
def test_tech_shaped_tokens_not_in_the_bank_are_term_errors(profile, draft, term):
    reword(draft, ACME, 1, f"Developed **features and plugins** using {term} for internal and operational "
                           "processes, contributing directly to product functionality.")
    assert "term" in rules(check(draft, profile), severity="error")


def test_employer_of_another_entry_inside_a_bullet_is_an_attribution_error(profile, draft):
    where = reword(draft, ACME, 0, AGENTS.replace("support workflows", "support workflows at Initech"))
    report = check(draft, profile)
    assert rules(report, severity="error") == ["attribution"]
    assert (report.findings[0].where, report.findings[0].excerpt) == (where, "Initech")


def test_own_employer_and_skills_named_in_a_bullet_are_not_attribution_errors(profile, draft):
    reword(draft, ACME, 0, AGENTS.replace("support workflows", "support workflows at Acme with Python"))
    assert rules(check(draft, profile), severity="error") == []


def test_inflated_seniority_and_years_in_the_summary_are_errors(profile, draft):
    draft.summary = "Senior engineer with 5 years of experience in backend development and applied AI."
    report = check(draft, profile)
    assert rules(report, where="summary", severity="error") == ["number", "seniority", "seniority"]
    assert sorted(f.excerpt for f in report.findings if f.rule == "seniority") == ["5 years", "Senior"]
    assert report.ok is False


def test_degree_and_title_words_that_are_in_the_bank_are_fine(profile, draft):
    draft.summary = "Computer Science Master student at Example University with a B.Sc. in Computer Science."
    assert check(draft, profile).findings == []
    draft.summary = "PhD-level expert in applied AI and backend development."
    assert rules(check(draft, profile), severity="error") == ["seniority", "seniority", "term"]


def test_lead_as_a_title_is_flagged_but_led_is_not(profile, draft):
    reword(draft, ACME, 3, "Worked as lead close to production systems, translating operational needs into "
                           "technical improvements.")
    assert rules(check(draft, profile), severity="error") == ["seniority"]
    reword(draft, ACME, 3, "Led work close to production systems, translating operational needs into "
                           "technical improvements.")
    assert rules(check(draft, profile), severity="error") == []


def test_heavy_rewording_is_only_a_drift_warning(profile, draft):
    where = reword(draft, ACME, 3, "Helped colleagues whenever something urgent came up during the day.")
    report = check(draft, profile)
    assert [(f.rule, f.severity, f.where) for f in report.findings] == [("drift", "warning", where)]
    assert report.ok is True


def test_long_bullet_and_long_summary_are_length_warnings(profile, draft):
    where = reword(draft, ACME, 3, "Worked close to production systems, translating operational needs into technical "
                                   "improvements, " + "translating operational needs into technical improvements, " * 2
                                   + "every day.")
    draft.summary = " ".join(["Computer Science Master student at Example University."] * 11)
    report = check(draft, profile)
    assert sorted((f.rule, f.severity, f.where) for f in report.findings) == [
        ("length", "warning", "summary"), ("length", "warning", where)]
    assert report.ok is True


def test_new_capitalised_word_mid_sentence_is_a_warning_in_english_only(profile, draft):
    where = reword(draft, ACME, 3, "Worked close to production systems for the Zephyr team, translating "
                                   "operational needs into technical improvements.")
    report = check(draft, profile)
    assert [(f.rule, f.severity, f.where, f.excerpt) for f in report.findings] == [
        ("new-capitalised", "warning", where, "Zephyr")]
    draft.language = "de"
    assert check(draft, profile).findings == []


def test_drift_is_not_checked_for_german(profile, draft):
    draft.language = "de"
    reword(draft, ACME, 3, "Kollegen im Tagesgeschäft bei dringenden Anfragen unterstützt.")
    assert check(draft, profile).findings == []


def test_german_bullet_with_a_changed_number_is_still_an_error(profile, draft):
    draft.language = "de"
    reword(draft, ACME, 0, "KI-Agenten mit **Claude Code** entwickelt und den manuellen Aufwand um **70 %** gesenkt.")
    assert rules(check(draft, profile), severity="error") == ["number"]
    reword(draft, ACME, 0, "KI-Agenten mit **Claude Code** entwickelt und den manuellen Aufwand um **50 %** gesenkt.")
    assert rules(check(draft, profile), severity="error") == []


def test_invented_bullet_of_the_fake_provider_trips_number_and_term(profile, draft):
    alternative = bank_id(profile, ACME, "Wrote **Python** scripts")
    entry_of(draft, ACME).bullets.append(
        BulletDraft(source_id=alternative, text="Increased revenue by 300% using Rust at Globex", priority=2))
    report = check(draft, profile)
    assert [(f.rule, f.excerpt) for f in report.findings if f.severity == "error" and f.where == alternative] == [
        ("number", "300%"), ("term", "Rust")]
    assert report.ok is False


def test_check_is_pure(profile, draft):
    reword(draft, ACME, 0, AGENTS.replace("**50%**", "**70%**") + " Kubernetes at Initech.")
    before = draft.model_dump()
    first = check(draft, profile, posting_keywords={"kubernetes"})
    second = check(draft, profile, posting_keywords={"kubernetes"})
    assert first == second and first.model_dump() == second.model_dump()
    assert draft.model_dump() == before
    assert len(first.findings) >= 3


# ---- normalise -----------------------------------------------------------------------------------

def structure(findings) -> list[tuple[str, str]]:
    assert all(f.rule == "structure" for f in findings)
    return [(f.where, f.action) for f in findings]


def test_base_draft_is_already_normal(profile, draft):
    fixed, findings = normalise(draft, profile)
    assert findings == []
    assert fixed == profile.base_draft


def test_normalise_does_not_modify_its_input(profile, draft):
    entry_of(draft, ACME).bullets.append(BulletDraft(source_id="nope#000000", text="x", priority=9))
    before = draft.model_dump()
    normalise(draft, profile)
    assert draft.model_dump() == before


def test_unknown_source_id_is_dropped(profile, draft):
    entry_of(draft, ACME).bullets.append(BulletDraft(source_id="invented#000000", text="Made it up.", priority=2))
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft
    assert structure(findings) == [("invented#000000", "removed")]


def test_bullet_under_the_wrong_entry_is_dropped(profile, draft):
    odoo = bank_id(profile, INITECH, "Developed and maintained **Odoo ERP modules**")
    entry_of(draft, ACME).bullets.append(BulletDraft(source_id=odoo, text="Developed Odoo modules.", priority=2))
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft
    assert structure(findings) == [(odoo, "removed")]


def test_duplicate_source_id_keeps_the_first(profile, draft):
    first = entry_of(draft, ACME).bullets[0]
    entry_of(draft, ACME).bullets.append(BulletDraft(source_id=first.source_id, text="Again, agents.", priority=3))
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft
    assert structure(findings) == [(first.source_id, "removed")]


# Two bullets of one entry that make the same point (a Bank bullet next to its alternative, or two
# near-identical wordings) — found in a real run: "Initiated and led a multidisciplinary student team
# building …" and "Managed a multidisciplinary student team across planning, …" under one entry.

FIXED_BUGS_LONG = ("Fixed product and system bugs in the **Acme dealer platform**, improving platform reliability "
                   "and daily engineering support workflows.")


def test_alternative_next_to_the_bullet_it_is_a_variant_of_is_removed(profile, draft):
    variant = bank_id(profile, ACME, "Fixed product and system bugs in the **Acme dealer platform**, improving platform reliability and")
    entry_of(draft, ACME).bullets.append(BulletDraft(source_id=variant, text=FIXED_BUGS_LONG, priority=5))
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft
    assert structure(findings) == [(variant, "removed")]
    assert "same" in findings[0].message


def test_of_two_variants_the_better_ranked_one_stays_in_its_place(profile, draft):
    variant = bank_id(profile, ACME, "Fixed product and system bugs in the **Acme dealer platform**, improving platform reliability and")
    acme = entry_of(draft, ACME)
    short = acme.bullets[2]
    assert short.text == "Fixed product and system bugs in the **Acme dealer platform**, improving platform reliability."
    short.priority = 4
    acme.bullets.append(BulletDraft(source_id=variant, text=FIXED_BUGS_LONG, priority=2))
    before = [b.source_id for b in acme.bullets]
    fixed, findings = normalise(draft, profile)
    assert [b.source_id for b in entry_of(fixed, ACME).bullets] == [before[0], before[1], before[3], variant]
    assert structure(findings) == [(short.source_id, "removed")]


def test_equal_rank_keeps_the_earlier_variant(profile, draft):
    variant = bank_id(profile, ACME, "Fixed product and system bugs in the **Acme dealer platform**, improving platform reliability and")
    acme = entry_of(draft, ACME)
    acme.bullets.append(BulletDraft(source_id=variant, text=FIXED_BUGS_LONG, priority=acme.bullets[2].priority))
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft and structure(findings) == [(variant, "removed")]


def test_two_bullets_reworded_into_the_same_point_keep_only_one(profile, draft):
    pm = entry_of(draft, PM)
    assert pm.bullets[0].text.startswith("Initiated and led a multidisciplinary student team building")
    pm.bullets[0].priority, pm.bullets[1].priority = 1, 2
    pm.bullets[1].text = ("Managed a multidisciplinary student team across planning, system design, implementation, "
                          "and milestone tracking.")
    fixed, findings = normalise(draft, profile)
    assert [b.source_id for b in entry_of(fixed, PM).bullets] == [pm.bullets[0].source_id]
    assert structure(findings) == [(pm.bullets[1].source_id, "removed")]


def test_variant_wording_does_not_hide_that_two_bank_bullets_are_variants(profile, draft):
    # the AI reworded the alternative beyond recognition: its Bank source still makes the same point
    variant = bank_id(profile, ACME, "Fixed product and system bugs in the **Acme dealer platform**, improving platform reliability and")
    entry_of(draft, ACME).bullets.append(BulletDraft(source_id=variant, text="Kept daily support running.", priority=5))
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft and structure(findings) == [(variant, "removed")]


def test_different_points_of_one_entry_are_all_kept(profile, draft):
    python = bank_id(profile, ACME, "Wrote **Python** scripts")
    odoo = bank_id(profile, INITECH, "Developed and maintained **Odoo ERP modules**")
    entry_of(draft, ACME).bullets.append(BulletDraft(
        source_id=python, priority=5,
        text="Wrote **Python** scripts that validate nightly data exports and alert the team when a check fails."))
    entry_of(draft, INITECH).bullets.append(BulletDraft(
        source_id=odoo, priority=5,
        text="Developed and maintained **Odoo ERP modules**, automating workflows and improving efficiency by 60%."))
    fixed, findings = normalise(draft, profile)
    assert findings == []
    assert len(entry_of(fixed, ACME).bullets) == 5 and len(entry_of(fixed, INITECH).bullets) == 5


def test_the_same_point_in_two_different_entries_is_left_alone(profile, draft):
    # only bullets of one entry compete; what another employer's entry says is the user's call
    entry_of(draft, PM).bullets[1].text = entry_of(draft, ACME).bullets[3].text
    fixed, findings = normalise(draft, profile)
    assert findings == [] and len(entry_of(fixed, PM).bullets) == 2


# Which of two wordings of one point stays — found in a real run (casavi "AI Enablement"): the AI used
# the alternative "Managed a multidisciplinary student team across planning, …" alone and left out
# "Initiated and led a multidisciplinary student team building a project management web app (React-based
# UIX framework, Node.js, PostgreSQL)", the wording that names what was built and with what.

COURSEWORK = ("Coursework: **Distributed Systems, Cloud Computing, Data Science, Machine Learning**; projects with "
              "**Docker, AWS, REST and WebSockets**.")
COURSEWORK_ALT = "Advanced coursework in **Distributed Systems, Cloud Computing, Functional Programming, Data Science**."


def use_weaker_coursework(profile, draft) -> tuple[str, str]:
    """The draft uses the alternative alone, in the place of the Base CV's coursework bullet."""
    weaker = bank_id(profile, BSC, "Advanced coursework")
    bullet = entry_of(draft, BSC).bullets[1]
    assert bullet.text == COURSEWORK
    stronger, bullet.source_id, bullet.text = bullet.source_id, weaker, COURSEWORK_ALT
    return weaker, stronger


def test_weaker_variant_used_alone_gives_way_to_the_more_informative_wording(profile, draft):
    weaker, stronger = use_weaker_coursework(profile, draft)
    entry_of(draft, BSC).bullets[1].priority = 2
    fixed, findings = normalise(draft, profile)
    bullets = entry_of(fixed, BSC).bullets
    assert [(b.source_id, b.text, b.priority) for b in bullets][1] == (stronger, COURSEWORK, 2)
    assert len(bullets) == 2
    assert structure(findings) == [(weaker, "repaired")]
    assert "more informative" in findings[0].message and "Docker" in findings[0].message


def test_variant_that_covers_the_posting_better_is_the_ai_s_to_choose(profile, draft):
    weaker, _ = use_weaker_coursework(profile, draft)
    fixed, findings = normalise(draft, profile, posting="We expect advanced courses in functional programming.")
    assert findings == []
    assert entry_of(fixed, BSC).bullets[1].source_id == weaker


def test_of_two_variants_in_the_draft_the_ai_s_ranking_decides_before_informativeness(profile, draft):
    weaker = bank_id(profile, BSC, "Advanced coursework")
    bsc = entry_of(draft, BSC)
    bsc.bullets[1].priority = 4
    bsc.bullets.append(BulletDraft(source_id=weaker, text=COURSEWORK_ALT, priority=2))
    fixed, findings = normalise(draft, profile)
    assert [b.source_id for b in entry_of(fixed, BSC).bullets][1:] == [weaker]
    assert structure(findings) == [(bsc.bullets[1].source_id, "removed")]


def test_of_two_equally_ranked_variants_the_more_informative_one_stays(profile, draft):
    weaker = bank_id(profile, BSC, "Advanced coursework")
    bsc = entry_of(draft, BSC)
    stronger = bsc.bullets[1].source_id
    bsc.bullets[1] = BulletDraft(source_id=weaker, text=COURSEWORK_ALT, priority=3)      # the weaker one first
    bsc.bullets.append(BulletDraft(source_id=stronger, text=COURSEWORK, priority=3))
    fixed, findings = normalise(draft, profile)
    assert [b.source_id for b in entry_of(fixed, BSC).bullets][1:] == [stronger]
    assert structure(findings) == [(weaker, "removed")]


COURSEWORK_ALT_DE = "Vertiefende Kurse in **Distributed Systems, Cloud Computing, Functional Programming, Data Science**."


def test_german_draft_keeps_its_wording_and_names_the_more_informative_bank_bullet(profile, draft):
    # real run: the German CV kept "Multidisziplinäres Studierendenteam … geleitet" although the bank has the
    # wording that names what was built. The Bank is English, so nothing is swapped in here — the finding
    # names the better bullet (scored on the English Bank wording the German bullet comes from).
    weaker, stronger = use_weaker_coursework(profile, draft)
    draft.language = "de"
    entry_of(draft, BSC).bullets[1].text = COURSEWORK_ALT_DE
    fixed, findings = normalise(draft, profile)
    assert entry_of(fixed, BSC).bullets[1].text == COURSEWORK_ALT_DE and entry_of(fixed, BSC).bullets[1].source_id == weaker
    assert [(f.rule, f.severity, f.where, f.action, f.better) for f in findings] == [
        ("variant", "warning", weaker, "flagged", stronger)]
    assert "Docker" in findings[0].message


def test_german_wording_of_a_base_cv_bullet_is_not_questioned(profile, draft):
    draft.language = "de"
    entry_of(draft, BSC).bullets[1].text = "Kurse: **Distributed Systems, Cloud Computing**."
    assert normalise(draft, profile)[1] == []


def test_missing_work_and_education_entries_are_readded_from_the_base(profile, draft):
    draft.entries = [e for e in draft.entries if e.entry_id not in (INITECH, MSC)]
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft
    assert sorted(structure(findings)) == [(MSC, "repaired"), (INITECH, "repaired")]


def test_missing_project_entry_stays_out(profile, draft):
    draft.entries = [e for e in draft.entries if e.entry_id != HABIT]
    fixed, findings = normalise(draft, profile)
    assert [e.entry_id for e in fixed.entries] == [MSC, BSC, ACME, INITECH, PM, TRIAGE]
    assert findings == []


def test_entry_order_is_restored_to_profile_order(profile, draft):
    draft.entries = list(reversed(draft.entries))
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft
    assert structure(findings) == [("entries", "repaired")]


def test_work_entry_left_without_bullets_gets_its_base_bullets_back(profile, draft):
    entry_of(draft, PM).bullets = []
    fixed, findings = normalise(draft, profile)
    assert fixed == profile.base_draft
    assert structure(findings) == [(PM, "repaired")]


def test_project_entry_without_bullets_and_unknown_entries_are_removed(profile, draft):
    entry_of(draft, TRIAGE).bullets = []
    draft.entries.append(EntryDraft(entry_id="work-globex", bullets=[
        BulletDraft(source_id="work-globex#123456", text="Ran Globex.", priority=1)]))
    fixed, findings = normalise(draft, profile)
    assert [e.entry_id for e in fixed.entries] == [MSC, BSC, ACME, INITECH, PM, HABIT]
    assert sorted(structure(findings)) == [(TRIAGE, "removed"), ("work-globex", "removed")]


def test_skill_items_not_in_the_bank_group_are_removed(profile, draft):
    draft.skills[0].items = ["Python", "Rust", "SQL", "python"]
    draft.skills.append(SkillGroupDraft(group_id="certifications", items=["AWS Solutions Architect"]))
    fixed, findings = normalise(draft, profile)
    assert fixed.skills[0].items == ["Python", "SQL"]
    assert [g.group_id for g in fixed.skills] == ["programming", "ai-ml", "backend-web", "data-cloud", "tools",
                                                  "languages"]
    assert sorted(structure(findings)) == [("skills:certifications", "removed"), ("skills:programming", "removed"),
                                           ("skills:programming", "removed")]


def test_languages_group_is_always_present_and_complete(profile, draft):
    draft.skills = [g for g in draft.skills if g.group_id != "languages"]
    fixed, findings = normalise(draft, profile)
    assert fixed.skills[-1].group_id == "languages"
    assert fixed.skills[-1].items == ["English (C1)", "German (C1)", "Spanish (Native)"]
    assert structure(findings) == [("skills:languages", "repaired")]


def test_priority_is_clamped_to_one_to_five(profile, draft):
    entry_of(draft, ACME).bullets[0].priority = 0
    entry_of(draft, ACME).bullets[1].priority = 17
    fixed, findings = normalise(draft, profile)
    assert [b.priority for b in entry_of(fixed, ACME).bullets[:2]] == [1, 5]
    assert len(findings) == 2


def test_empty_or_oversized_summary_falls_back_to_the_base_summary(profile, draft):
    for summary in ("", "   ", "x" * 701):
        draft.summary = summary
        fixed, findings = normalise(draft, profile)
        assert fixed.summary == profile.base_summary
        assert structure(findings) == [("summary", "reverted")]


def test_oversized_or_empty_bullet_text_falls_back_to_the_source_text(profile, draft):
    source = entry_of(draft, ACME).bullets[0].source_id
    for text in ("y" * 301, " "):
        entry_of(draft, ACME).bullets[0].text = text
        fixed, findings = normalise(draft, profile)
        assert entry_of(fixed, ACME).bullets[0].text == AGENTS
        assert structure(findings) == [(source, "reverted")]

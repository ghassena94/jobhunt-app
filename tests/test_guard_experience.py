"""T35 — S6: the `experience` rule (a course or skill word is not project or work experience) and the
whole-word `seniority` rule; S1-style at `write_form_answers` for what happens to a flagged sentence."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.guard import check, check_text, misattributed
from jobhunt.pack import write_form_answers
from jobhunt.profile import load_profile
from tests.test_guard_normalise import AGENTS, reword, rules
from tests.test_letters import ODOO
from tests.test_pack import LEAD, POSTING, WHY
from tests.test_profile import ACME


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def draft(profile):
    return profile.base_draft.model_copy(deep=True)


def flagged(profile, text, language="en", allowed=()):
    return [(f.rule, f.severity, f.excerpt, f.action) for f in check_text(text, profile, "answer 1", language=language,
                                                                          allowed=allowed)]


# The fixture Bank: TensorFlow is only in the skills list, AWS only in a coursework bullet and the
# skills list, Docker in a bullet of a job.

@pytest.mark.parametrize("sentence, term", [
    ("I used TensorFlow in several projects.", "TensorFlow"),
    ("I have hands-on experience with TensorFlow.", "TensorFlow"),
    ("TensorFlow habe ich in Projekten eingesetzt.", "TensorFlow"),
    ("At Acme Motors I trained models with TensorFlow.", "TensorFlow"),
    ("At work I deployed services on AWS.", "AWS"),
    ("Als Werkstudent habe ich AWS genutzt.", "AWS"),
    ("I built several services with AWS.", "AWS"),
])
def test_course_or_skill_word_claimed_as_experience_is_flagged_and_nothing_else(profile, sentence, term):
    assert flagged(profile, sentence, "de" if "habe" in sentence else "en") == [("experience", "warning", term, "flagged")]


@pytest.mark.parametrize("sentence", [
    "TensorFlow is on my skills list.",
    "I have not used TensorFlow at work.",
    "Mit TensorFlow habe ich bisher nicht gearbeitet.",
    "I used AWS in my coursework projects.",
    "Im Studium habe ich AWS in Projekten eingesetzt.",
    "I used Docker to automate workflows at work.",
    "At Initech GmbH I automated workflows with Docker and Google Apps Script.",
    "My closest experience is the coursework on Cloud Computing.",
    # real run (VERIFICATION §6): an honest summary sentence was flagged because "Studienprojekten" was no word of studying
    "Meine AWS-Erfahrung stammt also aus Studienprojekten, meine Docker-Erfahrung habe ich zusätzlich aus der Praxis.",
    "In Projekten zu den Lehrveranstaltungen Distributed Systems und Cloud Computing habe ich mit Docker und AWS gearbeitet.",
])
def test_true_or_careful_sentences_are_not_flagged(profile, sentence):
    assert flagged(profile, sentence, "de" if "habe" in sentence else "en") == []


def test_university_that_is_also_an_employer_does_not_turn_coursework_into_work(cv_repo):
    # found in a real run (VERIFICATION §6): the university is an employer in the Bank under a shorter name, and the
    # honest "im Bachelor an der TU Berlin … in den Modulen … Projekte mit Docker, Kubernetes und AWS" was flagged
    for tex in [cv_repo / "master_cv.tex", *cv_repo.glob("application_cvs/*/base_cv.tex")]:
        tex.write_text(tex.read_text(encoding="utf-8").replace("{Apr 2023 -- Aug 2023}{Example University}",
                                                               "{Apr 2023 -- Aug 2023}{Example Uni}"), encoding="utf-8")
    profile = load_profile(cv_repo, "technical")
    assert flagged(profile, "In my Bachelor at Example Uni I did projects with Docker and AWS in the modules "
                            "Distributed Systems and Cloud Computing.") == []
    assert flagged(profile, "Im Bachelor an der Example Uni habe ich in den Modulen Distributed Systems und Cloud "
                            "Computing Projekte mit Docker und AWS umgesetzt.", "de") == []
    assert flagged(profile, "At Acme Motors I ran our services on AWS.") == [("experience", "warning", "AWS", "flagged")]


def test_one_sentence_is_one_finding_that_names_all_its_terms(profile):
    assert flagged(profile, "At work I deployed services on AWS with TensorFlow.") == [
        ("experience", "warning", "AWS, TensorFlow", "flagged")]


def test_what_the_user_states_himself_is_not_questioned(profile):
    assert flagged(profile, "I used TensorFlow in a side project.", allowed=("I used TensorFlow in a side project",)) == []


def test_flagged_sentence_stays_in_the_answer_and_is_reported_as_flagged(profile):
    claim = "I used TensorFlow in several projects."
    provider = FakeProvider({"form_answers": {"language": "en", "answers": [WHY, f"{ODOO} {claim}", ODOO]}})
    result, _ = write_form_answers(LEAD, POSTING, profile, [], "", "en", provider)
    assert result.answers[1].answer == f"{ODOO} {claim}"
    assert [(f.rule, f.severity, f.where, f.excerpt, f.action) for f in result.findings] == [
        ("experience", "warning", "answer 2", "TensorFlow", "flagged")]
    assert claim in result.findings[0].message and "skills list" in result.findings[0].message


def test_cv_bullet_that_gains_a_skill_word_gets_a_warning_and_stays(profile, draft):
    where = reword(draft, ACME, 0, AGENTS.replace("**Claude Code**", "**Claude Code** and **TensorFlow**"))
    report = check(draft, profile)
    assert [(f.rule, f.severity, f.where, f.excerpt, f.action) for f in report.findings] == [
        ("experience", "warning", where, "TensorFlow", "flagged")]
    assert report.ok is True


def test_cv_bullet_may_name_a_tool_of_its_own_entry(profile, draft):
    reword(draft, ACME, 0, AGENTS.replace("**Claude Code**", "**Claude Code** and **Python**"))   # another Acme bullet has Python
    assert check(draft, profile).findings == []


# ---- seniority: whole words -----------------------------------------------------------------------

@pytest.fixture
def leading(cv_repo):
    bank = cv_repo / "master_cv.tex"
    bank.write_text(bank.read_text(encoding="utf-8").replace("Interested in \\textbf{LLM", "Leading small teams; interested in \\textbf{LLM"),
                    encoding="utf-8")
    return load_profile(cv_repo, "technical")


def test_lead_does_not_pass_because_the_bank_says_leading(leading):
    draft = leading.base_draft.model_copy(deep=True)
    draft.summary = "Computer Science Master student and lead of small teams."
    report = check(draft, leading)
    assert [(f.rule, f.excerpt) for f in report.findings if f.severity == "error"] == [("seniority", "lead")]
    draft.summary = "Computer Science Master student, leading small teams."
    assert rules(check(draft, leading), severity="error") == []


def test_degree_words_of_the_bank_still_pass_as_whole_words(profile, draft):
    draft.summary = "Master student with a B.Sc. in Computer Science."
    assert rules(check(draft, profile), severity="error") == []
    draft.summary = "Master student with a B.Sc. in Computer Science and an MBA."
    assert rules(check(draft, profile), severity="error") == ["seniority", "term"]


def test_misattributed_knows_the_entry(cv_repo):
    """A text about one entry of the Bank may name only that entry's numbers and tools."""
    from datetime import date
    hybrid = load_profile(cv_repo, "hybrid")
    acme, initech = "work-working-student-engineering-support-acme-motors", "work-working-student-technical-project-manager-initech-gmbh"
    assert misattributed("I reduced manual effort by 50%.", hybrid, acme) == []
    assert [e for e, _ in misattributed("I reduced manual effort by 50%.", hybrid, initech)] == ["50%"]
    assert misattributed("In two years I learned a lot about Docker.", hybrid, initech, today=date(2026, 11, 28)) == []
    assert [e for e, _ in misattributed("Ich habe KI-Agenten gebaut.", hybrid, initech, language="de")] == ["KI"]
    assert misattributed("Ich habe KI-Agenten gebaut.", hybrid, acme, language="de") == []
    assert misattributed("anything", hybrid, "no-such-entry") == []

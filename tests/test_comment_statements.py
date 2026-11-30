"""T117–T119 — a fact of a comment needs a statement of doing. Only what the candidate says they did, built, used,
led or achieved (first person, an "add that I …", a past-tense line) is theirs to state; a request to emphasise, a
question, a wish, somebody else's work and a denial state nothing. The independent tester's examples of iterations
12–13, through `commentfacts.refusal` (the gate of a comment fact), `projects.added_words` and the cover letter."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.commentfacts import refusal, stated
from jobhunt.letters import write_cover_letter
from jobhunt.profile import load_profile
from jobhunt.projects import added_words
from jobhunt.prompts import LeadInfo
from tests.test_profile import ACME

SAP = "Used SAP for order processing at Flavity."
SPARK = "Built data pipelines with Spark and Airflow at CarOnSale."
DASHBOARD = "Built a data quality dashboard."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


# ---- what states nothing -------------------------------------------------------------------------------------

@pytest.mark.parametrize("comment, bullet", [
    ("emphasize SAP at Flavity, order processing", SAP),                              # a request to emphasise
    ("Emphasise my SAP order processing at Flavity more.", SAP),
    ("highlight SAP and order processing at Flavity", SAP),
    ("please focus on SAP order processing (Flavity)", SAP),
    ("is it ok to mention SAP for order processing at Flavity?", SAP),               # a question
    ("Can I say that I used SAP for order processing at Flavity?", SAP),
    ("should i add SAP order processing at Flavity", SAP),
    ("I want to learn Spark and Airflow at CarOnSale to build data pipelines", SPARK),   # a wish
    ("I would like to build data pipelines with Spark and Airflow at CarOnSale", SPARK),
    ("I'm planning to use Spark and Airflow for data pipelines at CarOnSale", SPARK),
    ("I will build data pipelines with Spark and Airflow at CarOnSale next year", SPARK),
    ("ich möchte bei CarOnSale Spark und Airflow lernen und data pipelines bauen", SPARK),
    ("my teammate built a data quality dashboard", DASHBOARD),                         # somebody else's work
    ("add that my colleague built a data quality dashboard", DASHBOARD),
    ("the data quality dashboard was built by my team lead", DASHBOARD),
    ("mein Kollege hat ein data quality dashboard gebaut", DASHBOARD),
    ("I did not build a data quality dashboard", DASHBOARD),                           # a denial
    ("data quality dashboard", DASHBOARD),                                             # words, no statement
    ("the posting wants a data quality dashboard", DASHBOARD),
])
def test_what_states_nothing_makes_no_fact(profile, comment, bullet):
    assert stated([comment]) == []
    reason = refusal(bullet, ACME, profile, [comment])
    assert reason is not None and "something you did" in reason


@pytest.mark.parametrize("comment, bullet", [
    ("add that I used SAP for order processing at Flavity", SAP),
    ("I have used SAP for order processing at Flavity.", SAP),
    ("emphasize that I used SAP for order processing at Flavity", SAP),               # the statement inside the request
    ("At Flavity we used SAP for order processing", SAP),
    ("used SAP for order processing at Flavity", SAP),                                # a past-tense line
    ("bitte hinzufügen, dass ich bei Flavity SAP für order processing genutzt habe", SAP),
    ("ich habe bei Flavity SAP für order processing verwendet", SAP),
    ("add that I built data pipelines with Spark and Airflow at CarOnSale", SPARK),
    ("My teammate left, and I built a data quality dashboard", DASHBOARD),
    ("add a data quality dashboard i built", DASHBOARD),
])
def test_a_statement_of_doing_is_a_fact_of_the_comment(profile, comment, bullet):
    assert stated([comment])
    assert refusal(bullet, ACME, profile, [comment]) is None


def test_only_the_stating_part_of_a_comment_counts(profile):
    comment = "I built a data quality dashboard, and I want to learn Spark and Airflow at CarOnSale"
    assert refusal(DASHBOARD, ACME, profile, [comment]) is None
    assert refusal("Built a data quality dashboard with Spark and Airflow.", ACME, profile, [comment]) is not None
    comment = "my teammate built the Grafana alerts and I built a data quality dashboard"
    assert refusal(DASHBOARD, ACME, profile, [comment]) is None
    assert refusal("Built a data quality dashboard and Grafana alerts.", ACME, profile, [comment]) is not None


# ---- T118: a sign at the end of the comment is not part of its last word --------------------------------------

@pytest.mark.parametrize("end", ["", ".", ",", "!", " .", "…", ".)"])
def test_the_last_word_of_a_comment_counts_with_any_sign_after_it(profile, end):
    """"…on ML." kept the full stop in the token ("ml."), so a tool the bank has at another entry was refused."""
    comment = f"add that I built a time tracking export in Odoo{end}"
    assert refusal("Built a time tracking export in Odoo.", ACME, profile, [comment]) is None           # Odoo: a tool of Initech


def test_a_question_mark_makes_it_a_question(profile):
    assert refusal("Built a time tracking export in Odoo.", ACME, profile, ["add that I built a time tracking export in Odoo?"]) is not None


# ---- T119: a neutral CV verb for work the user says they did ---------------------------------------------------

def test_a_neutral_verb_is_no_added_fact_when_the_user_states_the_work(profile):
    said = ["my part was the validation rules"]
    assert added_words("Wrote the validation rules.", said, profile) == []
    assert added_words("Designed and implemented the validation rules.", said, profile) == []
    assert added_words("Developed the validation rules.", ["I built the validation rules"], profile) == []
    # … never a noun, a tool, a number or a rank
    assert added_words("Wrote 12 validation rules in Spark as lead developer.", said, profile) == ["Spark", "lead", "developer", "12"]
    # … and never when their text states no work of theirs
    assert added_words("Wrote the validation rules.", ["the validation rules"], profile) == ["Wrote"]
    assert added_words("Wrote the validation rules.", ["my teammate wrote something; the validation rules"], profile) == ["Wrote"]
    # other verbs say what was done: they stay marked
    assert added_words("Led the validation rules.", said, profile) == ["Led"]
    assert added_words("Automated the validation rules.", said, profile) == ["Automated"]


def test_a_neutral_verb_in_a_comment_fact(profile):
    assert refusal("Wrote the validation rules of the checkout service.", ACME, profile,
                   ["my part was the validation rules of the checkout service"]) is None


# ---- the Projects panel: somebody else's work is not the user's --------------------------------------------------

def test_a_project_text_about_somebody_else_states_nothing(profile):
    assert added_words("Built a data quality dashboard.", ["my teammate built a data quality dashboard"], profile) \
        == ["Built", "data", "quality", "dashboard"]
    assert added_words("Built a data quality dashboard.", ["I want to build a data quality dashboard"], profile) != []
    assert added_words("Built a data quality dashboard.", ["Should I say I built a data quality dashboard?"], profile) != []
    # in "You said" a plain description is the user's statement, as before
    assert added_words("Data quality dashboard with Grafana.", ["a data quality dashboard, Grafana"], profile) == []
    assert added_words("Built a data quality dashboard.", ["built a data quality dashboard; my teammate did the Grafana part"], profile) == []
    assert "Grafana" in added_words("Built a data quality dashboard with Grafana.",
                                    ["built a data quality dashboard; my teammate did the Grafana part"], profile)


# ---- the cover letter: the comment is allowed text only where it states something -----------------------------------

LEAD = LeadInfo(company="Globex", title="Working Student Data", label="Data", location="Berlin")
OPENING = "I am applying for the working student position at Globex."


def letter(profile, sentence, comment):
    answer = {"language": "en", "greeting": "Dear Globex team,", "paragraphs": [OPENING, sentence], "closing": "Kind regards,\nAlex Example"}
    result, _ = write_cover_letter(LEAD, "We are hiring a working student.", profile, comment, "en", FakeProvider({"cover_letter": answer}))
    return result


@pytest.mark.parametrize("comment", ["emphasize SAP", "is it ok to mention SAP?", "I want to learn SAP", "my teammate used SAP"])
def test_a_letter_does_not_take_a_tool_from_a_comment_that_states_nothing(profile, comment):
    sentence = "In my work I used SAP every day."
    assert sentence in letter(profile, sentence, "I used SAP in my work every day").text
    result = letter(profile, sentence, comment)
    assert sentence not in result.text and result.findings


def test_a_letter_still_takes_a_start_date_and_hours_from_the_comment(profile):
    sentence = "I can start on 15 January 2027 and work 18 hours per week."
    assert sentence in letter(profile, sentence, "start 15 January 2027, 18 hours per week").text

"""What a comment says the user did: how it is split into pieces (`commentfacts.sentences` / `pieces`), which
statements are taken as bullets (`refusal`), which verbs a neutral statement lends (`neutral_verb`) and which words a
bullet adds to what the user said (`projects.added_words`). Pure."""
import pytest

from jobhunt.cv.commentfacts import _cut_off, neutral_verb, pieces, refusal, sentences
from jobhunt.profile import load_profile
from jobhunt.projects import added_words
from tests.helpers import ACME

# ---- which words a bullet adds to what the user said ---------------------------------------------------------------

@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


DASH = "Built a data quality dashboard."


def test_capital_names_that_look_like_function_words_are_marked(profile):
    assert added_words("Built a dashboard at MIT for the WHO and the US.", ["I built a dashboard"], profile) == ["MIT", "WHO", "US"]
    assert added_words("Built a dashboard with IT.", ["I built a dashboard with it"], profile) == ["IT"]
    assert added_words("Built a dashboard at MIT.", ["I built a dashboard at MIT"], profile) == []


def test_a_neutral_verb_does_not_upgrade_another_action(profile):
    rules = "the validation rules."
    assert "Developed" in added_words(f"Developed {rules}", ["I reviewed the validation rules my teammate wrote"], profile)
    assert added_words(f"Designed {rules}", ["I tested the validation rules"], profile) == ["Designed"]
    assert added_words(f"Built {rules}", ["the validation rules, reviewed by me"], profile) == ["Built"]
    assert added_words(f"Developed {rules}", ["I built the validation rules"], profile) == []
    assert added_words(f"Wrote {rules}", ["my part was the validation rules"], profile) == []


@pytest.mark.parametrize("said", [
    "a dbt pipeline with Great Expectations checks", "dbt pipeline with Great Expectations checks, built in my thesis",
    "I built a dbt pipeline with Great Expectations checks", "Built a dbt pipeline with Great Expectations checks. Tests are not done yet for Spark.",
])
def test_a_description_in_you_said_is_still_the_users(profile, said):
    assert added_words("dbt pipeline with Great Expectations checks.", [said], profile) == [], said


def test_a_neutral_verb_licenses_no_tool_and_no_other_action(profile):
    assert added_words("Built with Spark.", ["I use Spark every day"], profile) == ["Built"]
    assert added_words("Worked with Spark.", ["I use Spark every day"], profile) == []
    assert added_words("Built the pipeline.", ["I maintain the pipeline"], profile) == ["Built"]
    assert added_words("Worked with Docker.", ["I have experience with Docker"], profile) == []


@pytest.mark.parametrize("said, text", [
    ("I compared Great Expectations, PixelSort and Lumo", "Compared three tools: Great Expectations, PixelSort and Lumo."),
    ("I used Python, SQL, Docker and Airflow", "Used four tools: Python, SQL, Docker and Airflow."),
    ("I used Python and SQL", "Used two tools: Python and SQL."),
    ("Ich habe Python, SQL und Docker verwendet.", "Drei Tools verwendet: Python, SQL und Docker."),
])
def test_a_number_word_that_counts_what_the_user_listed_is_theirs(profile, said, text):
    assert [w for w in added_words(text, [said], profile) if w.casefold() not in ("tools",)] == [], added_words(text, [said], profile)


def test_a_number_word_that_counts_nothing_listed_stays_marked(profile):
    assert "five" in added_words("Compared five tools: Great Expectations, PixelSort and Lumo.", ["I compared Great Expectations, PixelSort and Lumo"], profile)
    assert "three" in added_words("Led three teams.", ["I built a dashboard"], profile)


# ---- which verbs a neutral statement lends -------------------------------------------------------------------------

@pytest.mark.parametrize("said", [
    "I'm maintaining the ETL pipeline for the pricing team", "I've been testing the ETL pipeline for the pricing team",
    "We're using the ETL pipeline of the pricing team", "I worked on the ETL pipeline for the pricing team",
    "Shadowing the ETL pipeline team for pricing", "Reviewing pull requests for the ETL pipeline",
    "Mitarbeit an der ETL Pipeline für das Pricing", "I maintain the ETL pipeline", "I reviewed the ETL pipeline",
])
def test_a_weaker_action_lends_no_verb_of_making(profile, said):
    for verb in ("Designed", "Built", "Implemented", "entwickelt"):
        assert not neutral_verb(verb, [said]), (verb, said)


@pytest.mark.parametrize("said, verb", [
    ("my part was the validation rules", "Wrote"), ("I built the validation rules", "Developed"),
    ("an end to end pipeline to test the image sorting on machine learning models", "Built"),
    ("a data quality dashboard, Grafana", "Built"), ("Ich habe die Regeln gebaut", "entwickelt"),
    ("I use SAP every day", "worked"), ("I worked on the ETL pipeline", "worked"),
])
def test_what_says_the_thing_was_made_still_lends_one(said, verb):
    assert neutral_verb(verb, [said]), (verb, said)


# ---- a statement of work done is taken as a bullet -----------------------------------------------------------------

@pytest.mark.parametrize("comment", [
    "I want you to add that I built a data quality dashboard", "I would like you to mention that I built a data quality dashboard",
    "I should mention I built a data quality dashboard", "I may add that I built a data quality dashboard",
    "I created a data quality dashboard to show what we need", "I'm building a data quality dashboard",
    "I was building a data quality dashboard", "I have been building a data quality dashboard",
    "I am responsible for the data quality dashboard, which I built", "ich schrieb ein data quality dashboard, built in Python",
    "Ich war für das data quality dashboard verantwortlich, built in Python", "data quality dashboard gebaut, built in Python",
    "I built a data quality dashboard - not mentioned in the CV yet",
    "ich möchte, dass du erwähnst, dass ich ein data quality dashboard gebaut habe (built)",
])
def test_plain_statements_are_taken(profile, comment):
    assert refusal(DASH, ACME, profile) is None, comment


@pytest.mark.parametrize("comment, bullet", [
    ("add an end to end pipeline to test the image sorting on machine learning models",
     "Built an end-to-end pipeline to test the image sorting on machine learning models."),
    ("add that I have extended the orbit benchmark with great expectations and built an end to end pipeline",
     "Extended the ORBIT benchmark with Great Expectations and built an end-to-end pipeline."),
    ("add a data quality dashboard built with Grafana", "Built a data quality dashboard with Grafana."),
    ("add that I used Spark and Airflow at WheelTrade", "Used Spark and Airflow at WheelTrade."),
    ("add my data quality dashboard", DASH),
    ("the posting asks for dashboards - add that I built a data quality dashboard", DASH),
])
def test_an_add_that_states_work_done_is_a_fact(profile, comment, bullet):
    assert refusal(bullet, ACME, profile) is None, comment


@pytest.mark.parametrize("comment, bullet", [
    ("Ich habe Python, SQL und Docker verwendet.", "Python, SQL und Docker verwendet."),
    ("In meiner Bachelorarbeit habe ich Great Expectations, PixelSort und Lumo verglichen.", "Great Expectations, PixelSort und Lumo verglichen."),
    ("Bei WheelTrade habe ich mit Docker und Kubernetes gearbeitet.", "Mit Docker und Kubernetes gearbeitet."),
    ("I built a tool used by 50 people", "Built a tool used by 50 people."),
    ("I created a tableau dashboard for the sales team at tastora, could you add it?", "Created a Tableau dashboard for the sales team at Tastora."),
    ("I built a no-code data quality dashboard", "Built a no-code data quality dashboard."),
    ("I automated the report so no one had to build it by hand", "Automated the report."),
    ("I not only built a data quality dashboard but also automated the report", "Built a data quality dashboard and automated the report."),
    ("I built a queue that never loses data", "Built a queue that never loses data."),
    ("I reduced the error rate to almost zero with a data quality dashboard", "Reduced the error rate to almost zero with a data quality dashboard."),
    ("Thesis: extended ORBIT with Great Expectations", "Extended ORBIT with Great Expectations."),
    ("My thesis: benchmarked GE, PixelSort and Lumo", "Benchmarked GE, PixelSort and Lumo."),
    ("I have experience with Docker", "Experience with Docker."),
    ("I was the scrum master of a team of 5", "Scrum master of a team of 5."),
    ("I am a tutor for statistics", "Tutor for statistics."),
    ("I've build a data quality dashboard", DASH),
    ("I reduced the report runtime by 30%", "Reduced the report runtime by 30%."),
    ("I built a fast data quality dashboard", "Built a fast data quality dashboard."),
    ("I built a tool to remove duplicates and detect wrong values", "Built a tool to remove duplicates and detect wrong values."),
    ("Ich habe eine Analyse von Kundendaten gebaut", "Analyse von Kundendaten gebaut."),
])
def test_true_statements_are_taken(profile, comment, bullet):
    assert refusal(bullet, ACME, profile) is None, comment


# ---- how a comment is split into pieces ----------------------------------------------------------------------------

MINE_AND_NOT = "I built the ingestion API with FastAPI but not the Grafana dashboards. I wrote the tests."


def test_the_pieces_of_the_split():
    assert sentences(MINE_AND_NOT) == ["I built the ingestion API with FastAPI", "but not the Grafana dashboards.", "I wrote the tests."]


@pytest.mark.parametrize("text, mine, theirs, tools", [
    ("I built the API with FastAPI and Tom built the React frontend.", "I built the API with FastAPI",
     "and Tom built the React frontend.", "Built the React frontend for the API with FastAPI."),
    ("I led the project and Tom wrote the Terraform modules.", "I led the project",
     "and Tom wrote the Terraform modules.", "Led the project and wrote the Terraform modules."),
    ("I helped, but Tom built the Kafka pipeline with Spark.", "I helped",
     "but Tom built the Kafka pipeline with Spark.", "Helped build the Kafka pipeline with Spark."),
    ("Ich habe die API gebaut und Anna hat das React-Frontend gemacht.", "Ich habe die API gebaut",
     "und Anna hat das React-Frontend gemacht.", "API und React-Frontend gebaut."),
    ("I built the backend, Tom designed the Figma mockups.", "I built the backend",
     "Tom designed the Figma mockups.", "Built the backend and designed the Figma mockups."),
])
def test_the_users_part_is_a_piece_of_its_own(text, mine, theirs, tools):
    assert sentences(text) == [mine, theirs]


def test_a_tool_with_a_capital_is_no_person():
    assert sentences("I built the API with FastAPI and Docker Compose.") == ["I built the API with FastAPI and Docker Compose."]
    assert sentences("I used Python and Kafka streams daily.") == ["I used Python and Kafka streams daily."]


def test_a_short_first_part_is_not_merged_across_a_but():
    assert sentences("I helped, but my colleague built the pipeline.") == ["I helped", "but my colleague built the pipeline."]
    assert sentences("Sure thing, I built it with Flask.") == ["Sure thing, I built it with Flask."]      # still one piece: no contrast


def test_a_denial_after_a_comma_is_its_own_piece():
    assert sentences("I built the API, not the frontend.") == ["I built the API", "not the frontend."]


@pytest.mark.parametrize("text", [
    "It is not true that I built the Kafka pipeline with Spark.", "I never said that I built the Kafka pipeline.",
    "I can't say that I built the Kafka pipeline.", "It is false that we used Kafka.",
    "Es stimmt nicht, dass ich die Kafka Pipeline gebaut habe.", "The plan is that I build a Kafka pipeline.",
    "Der Plan ist, dass ich Kafka lerne.", "The posting requires that I know Kubernetes and Terraform.",
])
def test_a_that_clause_stays_with_the_clause_that_denies_or_plans_it(text):
    assert len(sentences(text)) == 1


def test_add_that_still_hands_the_statement_over():
    assert sentences("please add that I built a dashboard at Tastora") == ["I built a dashboard at Tastora"]
    assert sentences("erwähne, dass ich ein Dashboard gebaut habe") == ["ich ein Dashboard gebaut habe"]


def test_pieces_that_say_nothing_are_not_offered():
    run4 = ("in this case, you could remove ai projects and leave them only as projects and you can add that i have exteneded "
            "the orbit bechmark of the image sorting tool")
    assert sentences(run4) == ["you could remove ai projects and leave them only as projects",
                               "i have exteneded the orbit bechmark of the image sorting tool"]
    assert sentences("Yes, I built it with Flask.") == ["I built it with Flask."]
    assert sentences("ok. and you can. please also") == []


def test_add_stays_with_what_it_adds():
    run5 = "i have told you explicitly to delete the AI from AI proejcts and add the what i have done in my thesis."
    assert sentences(run5) == ["i have told you explicitly to delete the AI from AI proejcts", "add the what i have done in my thesis."]
    run8 = ("please change the  section name from AI-projects to projects, and add an end to end pipeline to test the image sorting "
            "on machine learning models. \nand search for some data quality projects that could fit here and add them.")
    assert sentences(run8) == ["please change the section name from AI-projects to projects",
                               "add an end to end pipeline to test the image sorting on machine learning models.",
                               "and search for some data quality projects that could fit here"]
    assert sentences("add an end to end pipeline to test image sorting") == ["add an end to end pipeline to test image sorting"]
    assert sentences("please rename the section to Projects and add that I built a dashboard at Tastora")[-1] == "I built a dashboard at Tastora"


def test_no_piece_ends_in_a_dangling_and():
    for text in ("please change the section name to projects, and add a pipeline for image sorting.",
                 "delete the AI from AI projects and add what i have done in my thesis"):
        assert not [p for p in sentences(text) if _cut_off(p)], sentences(text)


# ---- where a piece stands in the text ------------------------------------------------------------------------------

def test_every_piece_comes_with_its_place_in_the_text():
    text = "I think Tom built the API tests.\n  Tom built   the API"
    found = pieces(text)
    assert [p for p, _, _ in found] == ["I think Tom built the API tests.", "Tom built the API"]
    assert [text[a:b] for _, a, b in found] == ["I think Tom built the API tests.", "Tom built   the API"]


@pytest.mark.parametrize("text", [
    "I built it, e.g. with Flask; then I shipped it.\n\twork in: Spark\n- built the ETL,  but Tom did the rest",
    "Ich habe z.B. die API gebaut, das Frontend hat Anna gemacht.  \r\nUnd add that I used Docker.", "a\x00b built it. ’quoted’ and I did"])
def test_the_place_is_the_piece(text):
    from jobhunt.cv.commentfacts import _flat
    for piece, a, b in pieces(text):
        assert _flat(text[a:b].replace("\x00", " ")) == piece


@pytest.mark.parametrize("text", ["I did not\nbuild the Kafka pipeline.", "I have never\nbuilt a Kafka pipeline.", "Ich habe nie\nmit Kafka gearbeitet."])
def test_a_line_that_ends_in_not_goes_on_in_the_next_line(text):
    (piece, start, end), = pieces(text)
    assert " ".join(text[start:end].split()) == piece

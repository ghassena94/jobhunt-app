""""Projects for this job", the domain: project ideas for the posting's gaps (things to DO), and the
user's own project reformulated into an entry, with every word the AI added to their text found by the app."""
import json

import pytest

from jobhunt.ai import AIRequest, strict_schema
from jobhunt.ai.anthropic_api import AnthropicProvider
from jobhunt.ai.claude_cli import ClaudeCliProvider
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.commentfacts import sentences
from jobhunt.profile import load_profile
from jobhunt.projects import AskedProject, NothingStated, Project, about_projects, added_words, check_project, reformulate
from jobhunt.prompts import LeadInfo
from tests.helpers import SUPPORTED, UNSUPPORTED, _schemas

LEAD = LeadInfo(company="Siemens", title="Working Student Data Quality Management")
POSTING = "We look for a working student for data quality management: profiling, Great Expectations, dbt, Airflow, SQL."
SAID = ("built an end-to-end pipeline that tests image sorting impact on ML models downstream, extending ORBIT, "
        "Python, scikit-learn")
@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


# ---- the schemas every adapter sends ------------------------------------------------------------------





@pytest.mark.parametrize("model", [AskedProject])
def test_the_schema_is_valid_for_anthropic_structured_output_and_for_the_cli(model):
    """What Anthropic's structured output accepts: closed objects with every property required, no $ref, no length
    or range keyword, only plain types — and both adapters send the schema as it is."""
    schema = strict_schema(model)
    assert schema["type"] == "object"
    for node in _schemas(schema):
        assert not set(node) & UNSUPPORTED and set(node) <= SUPPORTED, node
        assert node["type"] in ("object", "array", "string", "integer")
        if node["type"] == "object":
            assert node["additionalProperties"] is False and node["required"] == list(node["properties"])
        if node["type"] == "array":
            assert isinstance(node["items"], dict)
    json.dumps(schema)
    # the SDK's own rewrite of a schema for structured output (it moves what the API does not accept into the
    # descriptions) finds nothing to change — an independent source for "valid", no request is made
    from anthropic import transform_schema
    assert transform_schema(schema) == schema
    req = AIRequest(task="t", system="s", user="u", schema=schema)
    sent = AnthropicProvider("sk-ant-x", "claude-fable-5-2").request_kwargs(req)["output_config"]["format"]
    assert sent == {"type": "json_schema", "schema": schema}
    argv = ClaudeCliProvider("claude", "fable").argv(req)
    assert json.loads(argv[argv.index("--json-schema") + 1]) == schema


def test_a_project_has_exactly_these_fields():
    assert list(strict_schema(AskedProject)["properties"]) == ["title", "subtitle", "bullets", "link"]


def test_the_users_text_becomes_an_entry_in_their_own_words(profile):
    provider = FakeProvider()
    project, _ = reformulate(SAID, profile, provider, lead=LEAD, posting_text=POSTING)
    [req] = provider.requests
    assert req.task == "project_entry" and f"<said>\n{SAID}\n</said>" in req.user and "<idea>" not in req.user
    assert project.title and 1 <= len(project.bullets) <= 3
    assert "end-to-end pipeline" in project.bullets[0] and project.bullets[0][0].isupper()
    assert check_project(project, SAID, profile) == []                 # nothing the user did not write


def test_what_the_ai_added_is_found_word_by_word(profile):
    answer = {"title": "Award-Winning Image Sorting Pipeline", "subtitle": "Data Quality / MLOps",
              "bullets": ["Built an end-to-end pipeline on Kubernetes that tests image sorting impact on 40 ML models downstream.",
                          "Extended ORBIT with Python and scikit-learn as senior researcher, improving accuracy by 12%."],
              "link": "github.com/someone/else"}
    project, _ = reformulate(SAID, profile, FakeProvider({"project_entry": answer}))
    found = {f["field"]: f["words"] for f in check_project(project, SAID, profile)}
    assert found["title"] == ["Award", "Winning"]
    assert found["subtitle"] == ["Data", "Quality", "MLOps"]
    assert found["bullets.0"] == ["Kubernetes", "40"]
    assert found["bullets.1"] == ["senior", "researcher", "improving", "accuracy", "12%"]
    assert found["link"] == ["github.com/someone/else"]


def test_a_tool_of_the_bank_is_not_the_users_statement_about_this_project(profile):
    assert "Docker" in " ".join(profile.vocabulary) or "docker" in profile.vocabulary
    assert added_words("Built the pipeline with Docker.", ["built the pipeline"], profile) == ["Docker"]


def test_spelling_and_case_may_be_corrected_and_short_tool_names_count(profile):
    said = ["i exteneded the orbit benchmark with an ml pipeline in c++, see github.com/alex-example/orbit"]
    assert added_words("Extended the ORBIT benchmark with an ML pipeline in C++.", said, profile) == []
    assert added_words("Extended the ORBIT benchmark with an AI pipeline in C#.", said, profile) == ["AI", "C#"]
    assert added_words("Built three pipelines.", ["built pipelines"], profile) == ["three"]


def test_a_denial_is_a_sentence_of_its_own(profile):
    assert sentences("I did not lead the team. I built the pipeline.")[1] == "I built the pipeline."
    assert added_words("Led the team.", ["I built the pipeline."], profile) == ["Led", "team"]


def test_the_user_confirms_a_word_by_writing_it(profile):
    project = Project(title="Image Sorting Pipeline", bullets=["Built a image sorting pipeline on Kubernetes."])
    assert [f["words"] for f in check_project(project, "built a image sorting pipeline", profile)] == [["Kubernetes"]]
    assert check_project(project, "built a image sorting pipeline, deployed on kubernetes", profile) == []


def test_an_answer_is_cleaned_to_what_an_entry_can_hold(profile):
    answer = {"title": " Image  sorting\npipeline ", "subtitle": "**ML**", "link": "",
              "bullets": ["- Built a pipeline.", "", "Built a pipeline.", "b" * 400, "Tested models.", "Extended ORBIT.", "One more."]}
    project, _ = reformulate(SAID, profile, FakeProvider({"project_entry": answer}))
    assert (project.title, project.subtitle) == ("Image sorting pipeline", "ML")
    assert project.bullets == ["Built a pipeline.", "Tested models.", "Extended ORBIT."]


def test_without_a_text_there_is_nothing_to_write(profile):
    provider = FakeProvider()
    with pytest.raises(NothingStated):
        reformulate("   ", profile, provider)
    assert provider.requests == []                                     # and no request is spent


@pytest.mark.parametrize("text, about", [
    ("search for some data quality projects that could fit here and add them", True),
    ("Search for data quality projects that fit and add them", True),          # the real `not_done` request of run v7
    ("feel free to search and put the best suitable project for the position", True),
    ("Projekte zur Datenqualität suchen und hinzufügen", True),
    ("add a project about image sorting", True),
    ("shorter summary", False), ("worked as project manager", False), ("", False)])
def test_a_request_about_finding_or_adding_projects_is_recognised(text, about):
    assert about_projects(text) is about


# ---- found in a real run (three requests through the Claude CLI) -----------------------------------------

REAL_SAID = ("i have exteneded the orbit bechmark of the image sorting tool and built and end to end pipeline of data quality and "
             "manegement tool to test the image sorting on machine learning algorithms downstream")


def test_an_abbreviation_written_out_is_the_same_word(profile):
    """The model wrote "Image Sorting / Machine Learning" for the user's "ML" — and "Machine" was marked as added."""
    assert added_words("Image Sorting / Machine Learning", [SAID], profile) == []
    assert added_words("Tested ML models.", ["tested machine learning models"], profile) == []
    assert added_words("Built an AI agent.", ["built an artificial intelligence agent"], profile) == []
    assert added_words("Image Sorting / Deep Learning", [SAID], profile) == ["Deep"]              # another thing is another thing
    assert added_words("Tested NLP models.", ["tested machine learning models"], profile) == ["NLP"]


def test_the_noun_of_a_verb_the_user_wrote_is_the_same_statement(profile):
    """The model's title "ORBIT Image Sorting Benchmark Extension" for "i have exteneded the orbit bechmark"."""
    assert added_words("ORBIT Image Sorting Benchmark Extension", [REAL_SAID], profile) == []
    assert added_words("Implementation and evaluation of a pipeline", ["implemented and evaluated a pipeline"], profile) == []
    assert added_words("Extended the benchmark.", ["an extension of the benchmark"], profile) == []
    # … but a role is not an action: "managed" does not make a "Manager", "led" no "Leader"
    assert added_words("Manager of the pipeline team", ["managed the pipeline team"], profile) == ["Manager"]
    assert added_words("Leader of the team", ["led the team"], profile) == ["Leader"]
    assert added_words("Station monitoring", ["stated monitoring"], profile) == ["Station"]


# ---- found in review -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("said, text, expected", [
    ("I built a scraper in Python. I haven't deployed it on Kubernetes yet.", "Built a scraper in Python and deployed it on Kubernetes.", ["deployed", "Kubernetes"]),
    ("I built a scraper in Python. I didn’t lead the team.", "Built a scraper in Python and lead the team.", ["lead", "team"]),
    ("I built a scraper in Python. I wasn't the team lead.", "Team lead who built a scraper in Python.", ["Team", "lead"]),
    ("I built a scraper in Python without Kubernetes or Docker", "Built a scraper in Python with Kubernetes and Docker.", ["Kubernetes", "Docker"]),
])
def test_what_is_denied_is_a_piece_of_its_own(profile, said, text, expected):
    """The denial is another piece of the split: the words it names are marked when the entry claims them."""
    mine, _denied = sentences(said)
    assert added_words(text, [mine], profile) == expected


@pytest.mark.parametrize("said, text, expected", [
    ("designed the architecture of the pipeline", "Pipeline Architect", ["Architect"]),
    ("did an analysis of sales data", "Sales Data Analyst", ["Analyst"]),
    ("maintained the lab repo", "Lab repo maintainer", ["maintainer"]),
    ("explained the model", "Model explainer", ["explainer"]),
    ("took a course in statistics", "Statistician", ["Statistician"]),
    ("built a data product", "Built production data", ["production"]),
    ("worked on public data", "Publication on data", ["Publication"]),
])
def test_a_role_or_another_word_is_not_a_spelling_of_what_the_user_wrote(profile, said, text, expected):
    assert added_words(text, [said], profile) == expected


def test_a_number_keeps_its_unit_and_a_short_token_is_listed_beside_a_longer_one(profile):
    assert added_words("Improved accuracy by 50%.", ["improved accuracy on 50 images"], profile) == ["50%"]
    assert added_words("Improved accuracy on 50 images.", ["improved accuracy on 50 images"], profile) == []
    assert added_words("Built it with HTML and ML.", ["built it"], profile) == ["HTML", "ML"]

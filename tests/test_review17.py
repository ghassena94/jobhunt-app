"""The independent review of iteration 17 — each verified finding with the reviewer's own inputs, red first."""
import pytest

from jobhunt.cv.commentfacts import pieces, sentences
from jobhunt.today import Twins


# ---- "that I …" is cut off only from an instruction to add it -----------------------------------------------------------

@pytest.mark.parametrize("text", [
    "It is not true that I built the Kafka pipeline with Spark.", "I never said that I built the Kafka pipeline.",
    "I can't say that I built the Kafka pipeline.", "It is false that we used Kafka.",
    "Es stimmt nicht, dass ich die Kafka Pipeline gebaut habe.", "The plan is that I build a Kafka pipeline.",
    "Der Plan ist, dass ich Kafka lerne.", "The posting requires that I know Kubernetes and Terraform.",
])
def test_a_that_clause_stays_with_the_clause_that_denies_or_plans_it(text):
    assert len(sentences(text)) == 1


def test_add_that_still_hands_the_statement_over():
    assert sentences("please add that I built a dashboard at Flavity") == ["I built a dashboard at Flavity"]
    assert sentences("erwähne, dass ich ein Dashboard gebaut habe") == ["ich ein Dashboard gebaut habe"]


# ---- a hard line break does not cut the "not" off -------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["I did not\nbuild the Kafka pipeline.", "I have never\nbuilt a Kafka pipeline.", "Ich habe nie\nmit Kafka gearbeitet."])
def test_a_line_that_ends_in_not_goes_on_in_the_next_line(text):
    (piece, start, end), = pieces(text)
    assert " ".join(text[start:end].split()) == piece


# ---- twins ---------------------------------------------------------------------------------------------------------------

def lead(id, **more):
    return {"id": id, "company": "Siemens", "title": "Werkstudent (w/m/d) Softwareentwicklung", "location": "Berlin", "hidden": False, "saved": False,
            "gone": False, "scopes": ["berlin"], "application_status": None, "cv_versions": 0, "posting_facts": None, **more}


def test_the_same_title_in_another_city_is_another_job():
    munich, berlin = lead(17, company="Siemens AG", location="München", hidden=True), lead(18)
    twins = Twins([munich, berlin])
    assert twins.stands_for(berlin) and not twins.put_away(berlin)
    same = Twins([lead(3, company="Siemens AG", location="Berlin (also Düsseldorf, Hamburg)", cv_versions=7), lead(403)])
    assert not same.stands_for(lead(403)) and same.touched(lead(403))

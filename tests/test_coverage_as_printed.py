"""T72 — keyword coverage reads the CV as it is printed (IDEAS #83): a German CV prints "KI / Automatisierung"
for the skill group "AI / Automation", "Deutsch (C1)" for "German (C1)", "Berufserfahrung" for the work
section — the Keywords tab must find what the ATS check finds. Pure, and S2 for the version route."""
import pytest

from jobhunt.analysis import cv_plain_text, keyword_coverage
from jobhunt.cv.ats import expected_text, read_back
from jobhunt.cv.render import printed_text, render_cv
from jobhunt.profile import load_profile
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of

KEYWORDS = ["Automatisierung", "KI", "Daten", "Deutsch", "Englisch", "Programmierung", "Berufserfahrung", "Python",
            "Kubernetes", "automation", "Sprachen"]


@pytest.fixture
def profile(cv_repo):
    profile = load_profile(cv_repo, "hybrid")
    profile.group("ai-ml").label = "AI / Automation"            # the owner's own label (the fixture says "AI / ML")
    return profile


def draft(profile, language):
    return profile.base_draft.model_copy(update={"language": language}, deep=True)


def status(profile, language, keywords=KEYWORDS):
    coverage = keyword_coverage(keywords, cv_plain_text(draft(profile, language), profile), profile)
    return {i["keyword"]: (i["status"], i.get("translation")) for i in coverage["items"]}


def test_a_german_cv_is_read_with_the_labels_it_prints(profile):
    german = status(profile, "de")
    assert german["Automatisierung"] == ("in_cv", None)            # printed: "KI / Automatisierung" — it was "≈ automation"
    assert german["KI"] == ("in_cv", None) and german["Daten"] == ("in_cv", None)
    assert german["Deutsch"] == ("in_cv", None) and german["Englisch"] == ("in_cv", None)     # "Deutsch (C1), Englisch (C1)"
    assert german["Programmierung"] == ("in_cv", None) and german["Sprachen"] == ("in_cv", None)
    assert german["Berufserfahrung"] == ("in_cv", None)            # the section title of a German CV
    assert german["Python"] == ("in_cv", None) and german["Kubernetes"][0] == "not_in_bank"


def test_the_english_cv_of_the_same_draft_keeps_the_translation_mark(profile):
    english = status(profile, "en")
    assert english["Automatisierung"] == ("in_cv", "automation")
    assert english["automation"] == ("in_cv", None)
    assert english["Deutsch"][1] is not None or english["Deutsch"][0] != "in_cv"      # "German (C1)": not the posting's word
    assert english["Python"] == ("in_cv", None)


def test_dates_are_read_as_printed_too(profile):
    text = cv_plain_text(draft(profile, "de"), profile)
    assert "heute" in text and "Present" not in text and "Okt 2025" in text
    assert "Present" in cv_plain_text(draft(profile, "en"), profile)


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_text_coverage_reads_is_the_text_the_page_shows(profile, language):
    """Every line `printed_text` gives is a line the tex prints (what the ATS check expects) and the other way round."""
    d = draft(profile, language)
    plain = lambda s: " ".join(s.replace("**", "").split())
    printed = {plain(line) for line in printed_text(profile, d)}
    on_page = expected_text(render_cv(profile, d)).lines
    for kind, line in on_page:
        if kind == "text" and ": " in line and line.split(": ", 1)[0] in printed:        # a skill line: "Label: a, b, c"
            label, items = line.split(": ", 1)
            assert label in printed and all(plain(item) in printed for item in items.split(", ")), line
        else:
            assert plain(line) in printed, (kind, line)
    assert len(printed) > 20


@pytest.mark.parametrize("language", ["en", "de"])
def test_keywords_tab_and_ats_check_agree_about_every_keyword(profile, language):
    d = draft(profile, language)
    tex = render_cv(profile, d)
    page = "\n".join(line for _, line in expected_text(tex).lines)
    ats = {k.keyword: k.status for k in read_back(page, tex, KEYWORDS).keywords}
    tab = status(profile, language)
    for keyword in KEYWORDS:
        covered, translated = tab[keyword][0] == "in_cv", tab[keyword][1] is not None
        assert covered == (ats[keyword] != "not_in_cv"), (keyword, tab[keyword], ats[keyword])
        assert translated == (ats[keyword] == "translation"), (keyword, tab[keyword], ats[keyword])


def test_version_route_shows_the_same_for_a_german_cv(paths, clock):
    client = make_client(make_deps(paths, clock))
    lead = lead_of(client, "Northwind AG")
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Working student. Python, Docker.\nStichworte: Daten, Sprachen, Deutsch"})
    assert client.post(f"/api/leads/{lead['id']}/analysis").status_code == 200
    version = make_cv(client, lead["id"], language="de")
    tab = {i["keyword"]: i for i in version["coverage"]["items"]}
    ats = {k["keyword"]: k["status"] for k in version["ats"]["keywords"]}
    for keyword in ("Daten", "Sprachen", "Deutsch"):
        assert tab[keyword]["status"] == "in_cv" and "translation" not in tab[keyword], tab[keyword]
        assert ats[keyword] == "found", (keyword, ats[keyword])

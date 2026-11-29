"""T60 — "Strict: treat new company names as errors" (REVIEW R2-5). S7 at `guard.check` / `check_text`,
S1 at `generate_cv`, S2 for the setting. Off (default): a name the Bank does not have is a warning — now in
German too, where there was no check at all. On: an error, and the text goes back to the owner's wording."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.compile import FakeCompiler
from jobhunt.cv.guard import check, check_text
from jobhunt.cv.pipeline import CvRequest, LeadInfo, generate_cv
from jobhunt.letters import write_cover_letter
from jobhunt.profile import load_profile
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_guard_normalise import AGENTS, entry_of, reword
from tests.test_profile import ACME

LEAD = LeadInfo(company="Northwind AG", title="AI Platform Working Student", label="MLOps", location="Berlin")
EN = "Built AI agents with **Claude Code** for Globex and Siemens, reducing manual effort by **50%**."
DE = "Entwickelte KI-Agenten mit **Claude Code** für Globex und Siemens und senkte den manuellen Aufwand um **50%**."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def draft(profile):
    return profile.base_draft.model_copy(deep=True)


def names(report, where, severity) -> list[str]:
    return sorted(f.excerpt for f in report.findings
                  if f.where == where and f.rule == "new-capitalised" and f.severity == severity)


# ---- the guard ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("language, text", [("en", EN), ("de", DE)])
def test_off_a_new_name_is_a_warning_in_both_languages(profile, draft, language, text):
    draft.language = language
    where = reword(draft, ACME, 0, text)
    report = check(draft, profile)
    assert names(report, where, "warning") == ["Globex", "Siemens"] and names(report, where, "error") == []
    assert report.ok


@pytest.mark.parametrize("language, text", [("en", EN), ("de", DE)])
def test_on_a_new_name_is_an_error_in_both_languages(profile, draft, language, text):
    draft.language = language
    where = reword(draft, ACME, 0, text)
    report = check(draft, profile, strict_names=True)
    assert names(report, where, "error") == ["Globex", "Siemens"] and not report.ok


@pytest.mark.parametrize("text", [
    "Entwickelte KI-Agenten mit **Claude Code** zur Automatisierung der Abläufe im Support und senkte den Aufwand um **50%**.",
    "Entwickelte KI-Agenten mit **Claude Code** für Kunden und Partner und senkte den manuellen Aufwand um **50%**.",
    "Entwickelte für das Team KI-Agenten mit **Claude Code**; der Aufwand bei Supportanfragen sank um **50%**.",
    "Baute bei Acme Motors KI-Agenten mit **Claude Code** für die Fachabteilung und senkte den Aufwand um **50%**.",
    "Entwickelte KI-Agenten mit **Claude Code** für wiederkehrende Aufgaben von Entwicklern und Endanwendern (**50%** weniger Aufwand).",
])
def test_ordinary_german_nouns_are_no_names(profile, draft, text):
    draft.language = "de"
    where = reword(draft, ACME, 0, text)
    for strict in (False, True):
        assert [f for f in check(draft, profile, strict_names=strict).findings
                if f.where == where and f.rule == "new-capitalised"] == []


@pytest.mark.parametrize("text, found", [
    ("Entwickelte KI-Agenten mit **Claude Code** bei der Globex GmbH und senkte den Aufwand um **50%**.", ["Globex"]),
    ("Entwickelte KI-Agenten mit **Claude Code**, eingesetzt von Deutsche Telekom, **50%** weniger Aufwand.", ["Deutsche", "Telekom"]),
    ("Entwickelte KI-Agenten mit **Claude Code** für Kunden wie die Initrode AG (**50%** weniger Aufwand).", ["Initrode"]),
])
def test_german_names_are_found_by_their_context(profile, draft, text, found):
    draft.language = "de"
    where = reword(draft, ACME, 0, text)
    assert names(check(draft, profile), where, "warning") == sorted(found)


def test_the_base_cv_passes_in_strict_mode_in_both_languages(profile, draft):
    for language in ("en", "de"):
        draft.language = language
        assert check(draft, profile, strict_names=True).findings == []


# ---- the pipeline ------------------------------------------------------------------------------------------

def run(profile, text, language, strict):
    def invent(req):
        if req.task != "cv_draft":
            return None
        draft = profile.base_draft.model_copy(deep=True)
        draft.language = language
        entry_of(draft, ACME).bullets[0].text = text
        return draft.model_dump()
    request = CvRequest(lead=LEAD, language=language, strict_names=strict)
    return generate_cv(request, profile=profile, provider=FakeProvider(invent), compiler=FakeCompiler())


@pytest.mark.parametrize("language, text", [("en", EN), ("de", DE)])
def test_off_the_cv_keeps_the_sentence_and_says_so(profile, language, text):
    result = run(profile, text, language, strict=False)
    assert "Globex" in result.tex and result.guard.ok
    assert {f.excerpt for f in result.guard.findings if f.rule == "new-capitalised"} == {"Globex", "Siemens"}


@pytest.mark.parametrize("language, text", [("en", EN), ("de", DE)])
def test_on_the_name_is_not_in_the_stored_cv(profile, language, text):
    result = run(profile, text, language, strict=True)
    assert "Globex" not in result.tex and "Siemens" not in result.tex and result.guard.ok
    assert entry_of(result.draft, ACME).bullets[0].text == AGENTS
    assert {(f.rule, f.action) for f in result.guard.findings if f.rule == "new-capitalised"} == {("new-capitalised", "reverted")}


# ---- letters and answers (review 3, R3-8): "I worked at Siemens" ---------------------------------------------

def letter_with(profile, sentence, strict, language="en", posting="We are Northwind."):
    answer = {"language": language, "greeting": "Dear Northwind team,", "closing": "Kind regards,\nAlex Example",
              "paragraphs": ["I am applying for the AI Platform Working Student position at Northwind AG.", sentence]}
    return write_cover_letter(LEAD, posting, profile, "", language, FakeProvider({"cover_letter": answer}),
                              strict_names=strict)[0]


@pytest.mark.parametrize("language, sentence, found", [
    ("en", "Previously I worked at Siemens and Deutsche Bank on similar agents.", {"Siemens", "Deutsche", "Bank"}),
    ("de", "Zuvor habe ich bei Siemens und Globex an ähnlichen Agenten gearbeitet.", {"Siemens", "Globex"}),
    ("en", "I would support Ms. Weber and her team.", {"Weber"}),      # an invented talk is its own rule (independent review 3)
])
def test_a_letter_that_names_an_employer_or_person_nobody_named(profile, language, sentence, found):
    off = letter_with(profile, sentence, False, language)
    assert sentence in off.text
    assert {(f.rule, f.severity, f.action) for f in off.findings} == {("new-capitalised", "warning", "flagged")}
    assert {f.excerpt for f in off.findings} == found
    on = letter_with(profile, sentence, True, language)
    assert sentence not in on.text and {(f.rule, f.action) for f in on.findings} == {("new-capitalised", "removed")}


def test_names_of_the_bank_the_job_and_the_posting_are_fine_in_a_letter(profile):
    for sentence in ("At Acme Motors I built AI agents with Claude Code.",
                     "I would like to work for Northwind because of your platform team.",
                     "Your work for Contoso, which the posting describes, is what I want to support.",
                     "I am available from January and study at Example University in Berlin."):
        result = letter_with(profile, sentence, True, posting="We are Northwind. We build tools for Contoso.")
        assert sentence in result.text and result.findings == [], sentence


def test_check_text_is_unchanged_without_a_name(profile):
    assert check_text("I built AI agents with Claude Code for support teams.", profile, "letter", strict_names=True) == []


# ---- the setting ----------------------------------------------------------------------------------------------

def test_the_setting_is_off_by_default_and_a_run_reads_it(paths, clock):
    deps = make_deps(paths, clock)
    profile = load_profile(deps.cv_repo(), "technical")

    def invent(req):
        if req.task != "cv_draft":
            return None
        draft = profile.base_draft.model_copy(deep=True)
        entry_of(draft, ACME).bullets[0].text = EN
        return draft.model_dump()
    deps.provider_factory = lambda: FakeProvider(invent)
    with make_client(deps) as client:
        assert client.get("/api/settings").json()["strict_names"] is False
        lead_id = lead_of(client, "Northwind AG")["id"]
        kept = make_cv(client, lead_id, category="technical")
        assert kept["guard"]["ok"] and "Globex" in str(kept["draft"])
        assert client.put("/api/settings", json={"strict_names": "yes"}).status_code == 422
        assert client.put("/api/settings", json={"strict_names": True}).json()["strict_names"] is True
        strict = make_cv(client, lead_id, category="technical")
        assert "Globex" not in str(strict["draft"])
        assert any(f["rule"] == "new-capitalised" and f["action"] == "reverted" for f in strict["guard"]["findings"])

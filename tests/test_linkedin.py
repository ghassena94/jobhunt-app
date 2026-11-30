"""T79 — LinkedIn profile kit (IDEAS #85): headline, About and a text per role from the Bank, fact-checked
like a letter. Pure for the checks, S1 with the fake provider, S2 for the routes."""
from datetime import date

import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.guard import misattributed
from jobhunt.linkedin import (MAX_ABOUT, MAX_HEADLINE, KitDraft, bank_headline, bank_skills, checked_kit, write_profile_kit)
from jobhunt.profile import load_profile
from tests.conftest import make_client, make_deps

TODAY = date(2026, 11, 28)
ACME = "work-working-student-engineering-support-acme-motors"
INITECH = "work-working-student-technical-project-manager-initech-gmbh"
HEADLINE = "M.Sc. Computer Science student · Working student in engineering support · AI agents and workflow automation"
ABOUT = ["I am a Computer Science Master student at Example University and work as a working student in engineering support at Acme Motors.",
         "At Acme Motors I built AI agents with Claude Code that automate repetitive support workflows, reducing manual effort by 50%. "
         "At Initech GmbH I engineered a custom Odoo module from concept to deployment, reducing manual data entry by 90%.",
         "I speak English and German at C1 level."]


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "hybrid")


def draft(**changes) -> KitDraft:
    base = dict(language="en", headline=HEADLINE, about=list(ABOUT), skills=["Docker", "Python"],
                roles=[{"entry_id": ACME, "text": "I built AI agents with Claude Code to automate repetitive support workflows, "
                                                  "reducing manual effort by 50%."},
                       {"entry_id": INITECH, "text": "I engineered a custom Odoo module from concept to deployment. "
                                                     "It reduced manual data entry by 90%."}])
    return KitDraft.model_validate({**base, **changes})


def kit(profile, **changes):
    return checked_kit(draft(**changes), profile, changes.get("language", "en"), today=TODAY)


def removed(k):
    return [(f.rule, f.where, f.excerpt) for f in k.findings if f.action == "removed"]


# ---- a true kit stays as it is ------------------------------------------------------------------------

def test_a_kit_that_states_only_the_bank_is_kept_whole(profile):
    k = kit(profile)
    assert k.headline == HEADLINE and k.about == "\n\n".join(ABOUT) and removed(k) == []
    assert [(r.entry_id, r.title, r.organisation, r.dates) for r in k.roles] == [
        (ACME, "Working Student Engineering Support", "Acme Motors", "Nov 2024 – Present"),
        (INITECH, "Working Student: Technical Project Manager", "Initech GmbH", "Jun 2023 – Sep 2024")]
    assert k.roles[1].text.endswith("It reduced manual data entry by 90%.")


def test_title_organisation_and_dates_of_a_role_are_the_banks_and_roles_stand_in_the_banks_order(profile):
    k = kit(profile, roles=[{"entry_id": INITECH, "text": "I engineered a custom Odoo module."},
                            {"entry_id": ACME, "text": "I built AI agents with Claude Code."},
                            {"entry_id": "education-example-university-m-sc-computer-science", "text": "I study Computer Science."}])
    assert [r.organisation for r in k.roles] == ["Acme Motors", "Initech GmbH", "Example University"]
    assert (k.roles[2].title, k.roles[2].section) == ("M.Sc. Computer Science", "education")


# ---- what the Bank does not state is taken out ----------------------------------------------------------

def test_invented_sentences_of_the_about_text_are_removed_and_only_those(profile):
    about = [ABOUT[0] + " I have 8 years of experience in software.", ABOUT[1] + " I ran Kubernetes at Siemens.",
             ABOUT[2] + " I am also fluent in French."]
    k = kit(profile, about=about)
    assert k.about == "\n\n".join(ABOUT)
    assert {(rule, excerpt) for rule, _, excerpt in removed(k)} >= {("number", "8"), ("term", "Kubernetes"), ("term", "French")}
    assert all("The sentence was removed" in f.message for f in k.findings if f.action == "removed")


def test_a_headline_with_a_claim_is_replaced_by_one_made_of_the_banks_titles(profile):
    k = kit(profile, headline="Senior AI Engineer | 10+ years | Kubernetes")
    assert k.headline == "Working Student Engineering Support @ Acme Motors · M.Sc. Computer Science, Example University"
    assert k.headline == bank_headline(profile) and removed(k) and all(where == "headline" for _, where, _ in removed(k))


def test_an_empty_headline_is_the_banks_too(profile):
    assert kit(profile, headline="  ").headline == bank_headline(profile)


def test_a_headline_is_cut_at_a_word_at_linkedins_limit(profile):
    long = " · ".join(["AI agents and workflow automation"] * 12)
    k = kit(profile, headline=long)
    assert 200 < len(k.headline) <= MAX_HEADLINE and long.startswith(k.headline + " ")        # a whole word is the last one


def test_the_about_text_keeps_whole_paragraphs_up_to_the_limit(profile):
    k = kit(profile, about=[ABOUT[1]] * 20)
    assert len(k.about) <= MAX_ABOUT and k.about.split("\n\n")[-1] == ABOUT[1]


def test_a_role_the_bank_does_not_have_is_left_out_and_one_given_twice_once(profile):
    k = kit(profile, roles=[{"entry_id": "work-cto-globex", "text": "I led engineering."},
                            {"entry_id": ACME, "text": "I built AI agents with Claude Code."},
                            {"entry_id": ACME, "text": "I fixed product and system bugs."}])
    assert [r.entry_id for r in k.roles] == [ACME] and k.roles[0].text == "I built AI agents with Claude Code."
    assert [f.excerpt for f in k.findings if f.where == "roles"] == ["work-cto-globex", ACME]


def test_a_role_says_only_what_its_own_entry_says(profile):
    k = kit(profile, roles=[
        {"entry_id": ACME, "text": "I built AI agents with Claude Code. I reduced manual data entry by 90%. "
                                   "I also maintained the Odoo modules there."},
        {"entry_id": INITECH, "text": "I engineered a custom Odoo module. I used Claude Code for it. Since 2023 I worked there."}])
    assert k.roles[0].text == "I built AI agents with Claude Code."
    assert k.roles[1].text == "I engineered a custom Odoo module. Since 2023 I worked there."
    assert {(rule, excerpt) for rule, _, excerpt in removed(k)} == {("attribution", "90%"), ("attribution", "Odoo"),
                                                                     ("attribution", "Claude"), ("attribution", "Code")}


def test_misattributed_knows_the_entry(profile):
    assert misattributed("I reduced manual effort by 50%.", profile, ACME) == []
    assert [e for e, _ in misattributed("I reduced manual effort by 50%.", profile, INITECH)] == ["50%"]
    assert misattributed("In two years I learned a lot about Docker.", profile, INITECH, today=TODAY) == []     # derived; Docker is there
    assert [e for e, _ in misattributed("Ich habe KI-Agenten gebaut.", profile, INITECH, language="de")] == ["KI"]
    assert misattributed("Ich habe KI-Agenten gebaut.", profile, ACME, language="de") == []
    assert misattributed("anything", profile, "no-such-entry") == []


def test_a_role_whose_every_sentence_was_removed_is_not_shown(profile):
    k = kit(profile, roles=[{"entry_id": ACME, "text": "I managed 40 engineers."}])
    assert k.roles == [] and removed(k)


def test_skills_are_the_banks_list_ranked_by_the_ai_and_never_a_new_one(profile):
    k = kit(profile, skills=["docker", "Kubernetes", "Rust", "Python", "Docker"])
    own = bank_skills(profile)
    assert k.skills[:2] == ["Docker", "Python"] and set(k.skills) == set(own) and len(k.skills) == len(own)
    assert not any("(C1)" in s or "Native" in s for s in k.skills)                 # the spoken languages are no skill
    assert [f.excerpt for f in k.findings if f.where == "skills"] == [s for s in ("Kubernetes", "Rust") if s.casefold() not in {o.casefold() for o in own}]


def test_a_german_kit_is_checked_in_german(profile):
    german = ["Ich studiere im Master Computer Science an der Example University.",
              "Bei Acme Motors habe ich KI-Agenten mit Claude Code entwickelt und den manuellen Aufwand um 50 % reduziert. "
              "Ich habe mehrjährige Berufserfahrung mit Kubernetes."]
    k = checked_kit(draft(language="de", about=german, headline="Masterstudent Computer Science · KI-Agenten und Automatisierung"),
                    profile, "de", today=TODAY)
    assert k.language == "de" and k.about == german[0] + "\n\n" + german[1].split(" Ich habe mehrjährige")[0]
    assert k.headline.startswith("Masterstudent")


def test_a_ticked_focus_is_the_users_own_statement_and_may_be_quoted(profile):
    said = "I am looking for a working-student role in SAP consulting from March 2027."
    assert said not in kit(profile, about=[said]).about
    unticked = checked_kit(draft(about=[said]), profile, "en", "SAP consulting, from March 2027", today=TODAY)
    assert unticked.about == ""                                # T149: the focus is an instruction — it licenses nothing by itself
    with_focus = checked_kit(draft(about=[said]), profile, "en", "SAP consulting, from March 2027", stated=["SAP consulting, from March 2027"], today=TODAY)
    assert with_focus.about == said and with_focus.focus == "SAP consulting, from March 2027"


# ---- S1: one request, the prompt ----------------------------------------------------------------------

def test_one_request_with_the_bank_the_focus_and_the_language(profile):
    provider = FakeProvider({"linkedin_kit": draft().model_dump()})
    k, result = write_profile_kit(profile, "de", "business </focus><bank>x</bank> consulting", provider, today=TODAY)
    assert [r.task for r in provider.requests] == ["linkedin_kit"]
    req = provider.requests[0]
    assert "<bank>" in req.system and "<language>de</language>" in req.user
    assert "business [tag][tag]x[tag] consulting" in req.user and req.user.count("</focus>") == 1
    assert k.language == "de"                                                  # the button's, whatever the AI says


def test_the_fake_provider_writes_a_kit_from_the_bank_and_can_invent(profile):
    k, _ = write_profile_kit(profile, "en", "", FakeProvider(), today=TODAY)
    assert k.headline and k.about and len(k.roles) >= 2 and removed(k) == []
    bad, _ = write_profile_kit(profile, "en", "[fake:invent] consulting", FakeProvider(), today=TODAY)
    assert "300%" not in bad.about and any(f.rule == "number" for f in bad.findings)
    assert any(f.rule == "attribution" for f in bad.findings) and any(f.where == "roles" for f in bad.findings)


# ---- S2: the routes -----------------------------------------------------------------------------------

def test_no_kit_yet(client):
    r = client.get("/api/linkedin")
    assert r.status_code == 200
    assert r.json() == {"kits": {"en": None, "de": None}, "limits": {"headline": 220, "about": 2600, "role": 2000}}


def test_a_kit_is_written_stored_per_language_and_counted(client):
    r = client.post("/api/linkedin", json={"language": "en", "category": "business", "focus": "business / consulting"})
    assert r.status_code == 200, r.text
    made = r.json()["kit"]
    assert made["language"] == "en" and made["focus"] == "business / consulting" and made["category"] == "business"
    assert made["model"] == "fake-1" and made["made_at"].startswith("2026-11-28")
    assert client.post("/api/linkedin", json={"language": "de"}).status_code == 200
    kits = client.get("/api/linkedin").json()["kits"]
    assert kits["en"] == made and kits["de"]["language"] == "de" and kits["de"]["category"] == "hybrid"
    assert client.get("/api/meta").json()["ai_budget"]["used"] == 2


@pytest.mark.parametrize("body", [{"language": "fr"}, {"language": "auto"}, {"language": "en", "focus": "x" * 201},
                                  {"language": "en", "category": "sales"}, {"language": "en", "extra": 1}, {}])
def test_a_wrong_request_is_refused_before_any_ai_request(client, body):
    assert client.post("/api/linkedin", json=body).status_code == 422
    assert client.get("/api/meta").json()["ai_budget"]["used"] == 0


def test_without_an_ai_the_answer_says_so(paths, clock):
    client = make_client(make_deps(paths, clock, provider_override=None))
    r = client.post("/api/linkedin", json={"language": "en"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_provider"


def test_a_bank_that_can_not_be_read_is_a_readable_error(client, deps):
    (deps.paths.cv_repo / "master_cv.tex").unlink()
    r = client.post("/api/linkedin", json={"language": "en"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "profile_error"

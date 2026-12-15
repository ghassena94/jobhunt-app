"""The user, 15 Dec 2026 (lead 614, v2): "there are some requirements that are present in the job description and
have not been included in the cv" came back with three not-done boxes — "Include C++ and C# from the posting:
Neither your bank nor your comments say you have worked with C++ or C#, so I did not claim them", the same for
Microsoft Copilot and for SAP / Teamcenter. The user decides what their CV says: a request is carried out, never
refused because nothing shows that they have it. The prompt says so, and a refusal for want of evidence is asked
to be carried out once more (`cv_carry_out`)."""
from __future__ import annotations

import pytest

from jobhunt import factcheck
from jobhunt.ai import AIError
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.compile import FakeCompiler
from jobhunt.cv.draft import NotDone
from jobhunt.cv.pipeline import OPEN_RULES, CvRequest, LeadInfo, Previous, asked_again, generate_cv, system_prompt
from jobhunt.profile import load_profile

LEAD = LeadInfo(company="Contoso Automotive", title="Working Student Software Automation", label="Engineering")
POSTING = "You know C++ or C#, have used Microsoft Copilot, and ideally SAP and Teamcenter."
COMMENT = "i think there are some requirements that are present in the job description and have not been included in the cv"

# the three refusals of lead 614, word for word
REFUSALS = [
    {"request": "Include C++ and C# from the posting",
     "reason": "Neither your bank nor your comments say you have worked with C++ or C#, so I did not claim them.",
     "how_to_fix": "Tell me where you used C++ or C# (a course, a project, even at a basic level) and I will add them "
                   "to the skills and a bullet.", "kind": "bank"},
    {"request": "Include Microsoft Copilot from the posting",
     "reason": "Your AI tool experience is documented only for Claude Code and OpenClaw, so I did not name Copilot.",
     "how_to_fix": "If you have used Microsoft Copilot, tell me what for and I will add it to the skills and the summary.",
     "kind": "bank"},
    {"request": "Include SAP and Teamcenter from the posting",
     "reason": "Your ERP experience is with Odoo only, and nothing you gave me mentions SAP or Teamcenter.",
     "how_to_fix": "If you have any SAP or Teamcenter experience, describe it in a comment and I will add it.",
     "kind": "bank"},
]


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


@pytest.fixture
def as_in_the_app():
    factcheck.force(False)
    yield
    factcheck.force(True)


def answer(profile, add: dict[str, list[str]] | None = None, **extras) -> dict:
    draft = profile.base_draft.model_copy(deep=True)
    for group in draft.skills:
        group.items += (add or {}).get(group.group_id, [])
    return {**draft.model_dump(), **extras}


CARRIED = {"programming": ["C++", "C#"], "ai-ml": ["Microsoft Copilot"], "tools": ["SAP", "Teamcenter"]}


def run(profile, script: dict, **request):
    provider = FakeProvider(script)
    result = generate_cv(CvRequest(lead=LEAD, posting_text=POSTING, comment=COMMENT, **request), profile=profile,
                         provider=provider, compiler=FakeCompiler())
    return result, provider


def tasks(provider) -> list[str]:
    return [r.task for r in provider.requests]


def skills(result) -> list[str]:
    return [item for group in result.draft.skills for item in group.items]


# ---- the prompt ---------------------------------------------------------------------------------------

def test_the_ai_is_told_a_request_is_the_candidates_statement(as_in_the_app, profile):
    prompt = system_prompt(profile)
    assert "REQUESTS ARE ALWAYS CARRIED OUT" in prompt
    assert "that request IS their statement that it is true for them" in prompt
    assert "a missing record is never a reason for `not_done`" in prompt


def test_the_open_skills_rule_no_longer_asks_for_proof():
    assert "true for the candidate (the bank or their comment" not in OPEN_RULES
    assert "Every skill, tool or technology the candidate asks for" in OPEN_RULES
    assert 'Never use kind "bank"' in OPEN_RULES


def test_a_project_the_bank_has_nothing_on_is_made_not_sent_elsewhere():
    assert "suggests projects to build" not in OPEN_RULES
    assert "that is DONE too: add it as a new project entry" in OPEN_RULES


def test_letters_answers_follow_ups_and_projects_get_the_same_rule(as_in_the_app, profile):
    from jobhunt import letters, pack
    assert "REQUESTS ARE ALWAYS CARRIED OUT" in letters.system_prompt(profile)
    assert "REQUESTS ARE ALWAYS CARRIED OUT" in factcheck.relaxed(pack.SYSTEM)


def test_the_strict_mode_of_the_tests_is_unchanged(profile):
    factcheck.force(True)
    assert "REQUESTS ARE ALWAYS CARRIED OUT" not in system_prompt(profile)


# ---- which notes are asked again ------------------------------------------------------------------------

@pytest.mark.parametrize("item", REFUSALS)
def test_the_three_refusals_of_lead_614_are_asked_again_whatever_their_kind(item):
    assert asked_again(NotDone(**item)) and asked_again(NotDone(**{**item, "kind": "other"}))


def test_a_request_about_the_page_or_the_language_is_not():
    assert not asked_again(NotDone(request="a two-column layout", reason="The template has one column.",
                                   how_to_fix="Change the class file.", kind="layout"))
    assert not asked_again(NotDone(request="write it in French", reason="Only English and German are possible.",
                                   how_to_fix="Choose EN or DE.", kind="language"))


# ---- the run -----------------------------------------------------------------------------------------------

def test_what_the_ai_refused_is_carried_out_and_printed(as_in_the_app, profile):
    result, provider = run(profile, {"cv_draft": [answer(profile, not_done=REFUSALS)],
                                     "cv_carry_out": [answer(profile, CARRIED)]})
    assert tasks(provider)[:2] == ["cv_draft", "cv_carry_out"]
    asked = provider.requests[1].user
    for item in REFUSALS:
        assert item["request"] in asked
    assert "Neither your bank nor your comments" in asked and POSTING in asked and LEAD.title in asked
    for skill in ("C++", "C#", "Microsoft Copilot", "SAP", "Teamcenter"):
        assert skill in skills(result)
        assert skill.replace("#", "\\#").replace("+", "+") in result.tex
    assert result.outcome.not_done == []


def test_nothing_is_asked_again_when_nothing_was_refused(as_in_the_app, profile):
    result, provider = run(profile, {"cv_draft": [answer(profile, CARRIED)]})
    assert "cv_carry_out" not in tasks(provider)
    assert "C++" in skills(result) and result.outcome.not_done == []


def test_a_page_request_stays_and_is_not_asked_again(as_in_the_app, profile):
    layout = {"request": "a two-column layout", "reason": "The template has one column.",
              "how_to_fix": "Change the class file.", "kind": "layout"}
    result, provider = run(profile, {"cv_draft": [answer(profile, not_done=[layout])]})
    assert "cv_carry_out" not in tasks(provider)
    assert [n.request for n in result.outcome.not_done] == ["a two-column layout"]


def test_a_page_request_is_kept_beside_a_carried_out_one(as_in_the_app, profile):
    layout = {"request": "a two-column layout", "reason": "The template has one column.",
              "how_to_fix": "Change the class file.", "kind": "layout"}
    result, _ = run(profile, {"cv_draft": [answer(profile, not_done=[layout, REFUSALS[0]])],
                              "cv_carry_out": [answer(profile, {"programming": ["C++", "C#"]})]})
    assert "C++" in skills(result)
    assert [n.request for n in result.outcome.not_done] == ["a two-column layout"]


def test_when_the_second_request_fails_the_first_answer_stands_and_says_so(as_in_the_app, profile):
    def respond(req):
        if req.task == "cv_carry_out":
            raise AIError("the provider is down")
        return FakeProvider()._default(req) if req.task != "cv_draft" else answer(profile, not_done=REFUSALS[:1])
    result, _ = run(profile, respond)
    assert [n.request for n in result.outcome.not_done] == ["Include C++ and C# from the posting"]


def test_a_refusal_the_ai_repeats_is_shown_not_hidden(as_in_the_app, profile):
    again = {**REFUSALS[0], "kind": "other"}
    result, _ = run(profile, {"cv_draft": [answer(profile, not_done=REFUSALS[:1])],
                              "cv_carry_out": [answer(profile, not_done=[again])]})
    assert [n.request for n in result.outcome.not_done] == ["Include C++ and C# from the posting"]


def test_the_strict_mode_asks_nothing_again(profile):
    factcheck.force(True)
    result, provider = run(profile, {"cv_draft": [answer(profile, not_done=REFUSALS)]}, stated=(COMMENT,))
    assert "cv_carry_out" not in tasks(provider)


def test_a_note_the_second_answer_repeats_is_listed_once_in_its_place(as_in_the_app, profile):
    layout = {"request": "a two-column layout", "reason": "The template has one column.",
              "how_to_fix": "Change the class file.", "kind": "layout"}
    result, _ = run(profile, {"cv_draft": [answer(profile, not_done=[REFUSALS[0], layout, REFUSALS[1]])],
                              "cv_carry_out": [answer(profile, {"ai-ml": ["Microsoft Copilot"]},
                                                      not_done=[layout, {**REFUSALS[0], "kind": "other"}])]})
    assert [n.request for n in result.outcome.not_done] == ["Include C++ and C# from the posting", "a two-column layout"]
    assert "Microsoft Copilot" in skills(result)



def test_letters_and_form_answers_lose_their_strict_rule_one(as_in_the_app, profile):
    from jobhunt import letters, pack
    letter = letters.system_prompt(profile)
    assert "Facts come only from the bank" not in letter and "do not claim it" not in letter
    assert "a skill, tool or experience they ask you to name is theirs" in letter
    answers = factcheck.relaxed(pack.SYSTEM, pack.OPEN_ANSWERS)
    assert "do not claim it" not in answers and "never answer that they lack something" in answers
    factcheck.force(True)
    assert "Facts come only from the bank" in letters.system_prompt(profile)


def test_the_cv_summary_and_skills_rules_no_longer_say_bank_only():
    assert "built from the bank's summaries and bullets" not in OPEN_RULES
    assert "skill items stay exactly as in the bank" not in OPEN_RULES


def test_on_a_revision_the_feedback_that_asked_is_in_the_second_request(as_in_the_app, profile):
    """Lead 614 v2 was a revision: the request is in the feedback, not in the first comment of the chain."""
    feedback = "the requirements of the job description are missing from the cv"
    previous = Previous(draft=profile.base_draft.model_copy(deep=True), feedback=(feedback,))
    _, provider = run(profile, {"cv_draft": [answer(profile, not_done=REFUSALS)],
                                "cv_carry_out": [answer(profile, CARRIED)]}, previous=previous)
    asked = next(r.user for r in provider.requests if r.task == "cv_carry_out")
    assert feedback in asked and "<job>" in asked


def test_a_genuine_note_the_ai_repeats_stays(as_in_the_app, profile):
    photo = {"request": "Add a photo", "reason": "The template has no place for a picture.",
             "how_to_fix": "Add it to resume.cls.", "kind": "other"}
    result, provider = run(profile, {"cv_draft": [answer(profile, not_done=[photo])],
                                     "cv_carry_out": [answer(profile, not_done=[photo])]})
    assert "cv_carry_out" in tasks(provider)
    assert [n.request for n in result.outcome.not_done] == ["Add a photo"]


def test_a_second_answer_that_loses_content_is_not_taken(as_in_the_app, profile):
    shrunk = answer(profile, CARRIED)
    shrunk["entries"] = shrunk["entries"][:1]
    result, _ = run(profile, {"cv_draft": [answer(profile, not_done=REFUSALS[:1])], "cv_carry_out": [shrunk]})
    assert {e.entry_id for e in result.draft.entries} == {e.entry_id for e in profile.base_draft.entries}
    assert [n.request for n in result.outcome.not_done] == ["Include C++ and C# from the posting"]


def test_a_skill_in_a_group_the_cv_does_not_have_is_moved_not_dropped(as_in_the_app, profile):
    draft = answer(profile)
    draft["skills"].append({"group_id": "erp", "items": ["SAP", "Teamcenter"]})
    result, _ = run(profile, {"cv_draft": [draft]})
    assert "SAP" in skills(result) and "Teamcenter" in skills(result) and "SAP" in result.tex
    group = next(g for g in result.draft.skills if "SAP" in g.items)
    assert group.group_id == "tools"                    # the last group before Languages
    assert any(f.action == "repaired" and "SAP" in f.excerpt for f in result.guard.findings)

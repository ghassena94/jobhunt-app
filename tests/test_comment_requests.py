"""What a comment asks for beyond choosing bullets: layout the app applies (`layout_requests`),
a fact the candidate states (`proposed_bank_bullets`: allowed in this CV, offered for the bank) and what
was not done (`not_done`) — through `generate_cv`, with a scripted provider."""
import pytest

from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.commentfacts import CommentBullet
from jobhunt.cv.compile import FakeCompiler
from jobhunt.cv.layout import Layout
from jobhunt.cv.pipeline import SYSTEM_RULES, CvRequest, LeadInfo, Previous, generate_cv, user_prompt
from jobhunt.profile import bullet_id, load_profile
from tests.conftest import entry_of
from tests.helpers import ACME, BSC

LEAD = LeadInfo(company="Northwind AG", title="Working Student Data Quality", label="Data", location="Berlin")
SAID = "add that i extended the ORBIT benchmark and built an end to end pipeline to test image sorting on machine learning algorithms downstream"
PIPELINE = "Extended the ORBIT benchmark and built an end-to-end pipeline to test image sorting on downstream machine learning algorithms."


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def answer(profile, mutate=lambda draft: None, **extras) -> dict:
    draft = profile.base_draft.model_copy(deep=True)
    mutate(draft)
    return {**draft.model_dump(), **extras}


def run(profile, response, **request):
    """`generate_cv` with a scripted answer; the comment and the feedback are what the candidate says (`stated`)."""
    if "stated" not in request:
        previous = request.get("previous")
        request["stated"] = tuple(t for t in (request.get("comment", ""), *(previous.feedback if previous else ())) if t)
    provider = FakeProvider({"cv_draft": [response]})
    result = generate_cv(CvRequest(lead=LEAD, **request), profile=profile, provider=provider, compiler=FakeCompiler())
    return result, provider


def bullets(draft, entry_id) -> list[str]:
    return [b.text for b in entry_of(draft, entry_id).bullets]


# ---- layout requests --------------------------------------------------------------------------------

def test_a_layout_request_of_the_ai_is_applied_by_the_app(profile):
    result, _ = run(profile, answer(profile, layout_requests=[
        {"kind": "link_label", "target": "linkedin", "label": "LinkedIn"},
        {"kind": "link_label", "target": "github", "label": "GitHub"},
        {"kind": "section_title", "target": "AI Projects", "label": "Projects"}]), comment="short links please")
    assert "\\href{https://www.linkedin.com/in/alex-example}{LinkedIn}" in result.tex
    assert "\\href{https://github.com/alex-example}{GitHub}" in result.tex
    assert "\\begin{rSection}{Projects}" in result.tex
    assert result.layout == Layout(link_labels={"linkedin": "LinkedIn", "github": "GitHub"},
                                   section_titles={"AI Projects": "Projects"})
    assert result.outcome.not_done == [] and len(result.outcome.applied) == 3
    assert result.draft.layout_requests == []                    # the stored draft is the CV's content only


def test_a_request_that_is_not_plain_text_is_refused_and_said(profile):
    result, _ = run(profile, answer(profile, layout_requests=[
        {"kind": "link_label", "target": "linkedin", "label": "\\textbf{LinkedIn}"},
        {"kind": "section_title", "target": "Hobbies", "label": "Interests"}]))
    assert "linkedin.com/in/alex-example}" in result.tex and "textbf{LinkedIn}" not in result.tex
    assert result.layout == Layout()
    assert [(n.kind, n.source) for n in result.outcome.not_done] == [("layout", "app"), ("layout", "app")]
    assert "Hobbies" in result.outcome.not_done[1].reason


def test_the_layout_of_settings_and_of_the_version_before_stay(profile):
    result, provider = run(profile, answer(profile, layout_requests=[
        {"kind": "section_title", "target": "AI Projects", "label": "Projects"}]),
        default_layout=Layout(link_labels={"linkedin": "LinkedIn"}), own_layout=Layout(link_labels={"github": "GitHub"}))
    assert "{LinkedIn}" in result.tex and "{GitHub}" in result.tex and "{Projects}" in result.tex
    assert result.layout == Layout(link_labels={"github": "GitHub"}, section_titles={"AI Projects": "Projects"})
    user = provider.requests[0].user                                # the AI is told what the page says now
    assert '"target": "linkedin"' in user and '"text": "LinkedIn"' in user and '"title": "AI Projects"' in user


def test_without_a_rename_the_ai_may_still_leave_a_project_section_out(profile):
    def delete_projects(draft):
        draft.entries = [e for e in draft.entries if not e.entry_id.startswith("projects-")]

    result, _ = run(profile, answer(profile, delete_projects), comment="no projects please")
    assert not [e for e in result.draft.entries if e.entry_id.startswith("projects-")]


# ---- facts stated in the comment --------------------------------------------------------------------

def proposing(profile, text=PIPELINE, entry_id=BSC, use=True):
    def add(draft):
        if use:
            entry_of(draft, entry_id).bullets.insert(0, type(draft.entries[0].bullets[0])(source_id="new-1", text=text, priority=1))
    return answer(profile, add, proposed_bank_bullets=[{"id": "new-1", "entry_id": entry_id, "text": text}])


def test_a_fact_of_the_comment_is_in_this_cv_and_offered_for_the_bank(profile):
    result, _ = run(profile, proposing(profile), comment=SAID)
    assert bullets(result.draft, BSC)[0] == PIPELINE
    assert "\\item Extended the ORBIT benchmark and built an end-to-end pipeline" in result.tex
    real_id = bullet_id(BSC, PIPELINE)
    assert entry_of(result.draft, BSC).bullets[0].source_id == real_id      # the id it will have in the bank
    assert [(p.bullet_id, p.entry_id, p.text, p.used) for p in result.outcome.proposed] == [(real_id, BSC, PIPELINE, True)]
    change = next(b for e in result.changes.entries for b in e.bullets if b.source_id == real_id)
    assert (change.status, change.from_comment) == ("added", True)
    assert result.outcome.not_done == []


def test_a_proposed_bullet_that_is_not_used_is_still_offered(profile):
    result, _ = run(profile, proposing(profile, use=False), comment=SAID)
    assert PIPELINE not in bullets(result.draft, BSC)
    assert [(p.text, p.used) for p in result.outcome.proposed] == [(PIPELINE, False)]


def test_spelling_of_the_comment_may_be_fixed(profile):
    said = "i have exteneded the orbit bechmark of the image sorting tool and built and end to end pipeline"
    text = "Extended the ORBIT benchmark of the image sorting tool and built an end-to-end pipeline."
    result, _ = run(profile, proposing(profile, text), comment=said)
    assert [p.text for p in result.outcome.proposed] == [text]


def test_a_bullet_for_an_entry_the_bank_does_not_have_is_no_proposal_for_the_bank(profile):
    result, _ = run(profile, answer(profile, proposed_bank_bullets=[
        {"id": "new-1", "entry_id": "projects-data-quality-pipeline", "text": PIPELINE}]), comment=SAID)
    assert result.outcome.proposed == []


def test_a_bullet_the_bank_already_has_is_no_proposal(profile):
    text = profile.entry(ACME).bullets[0].text
    result, _ = run(profile, answer(profile, proposed_bank_bullets=[{"id": "new-1", "entry_id": ACME, "text": text}]),
                    comment="say that i built AI agents with Claude Code")
    assert result.outcome.proposed == [] and result.outcome.not_done == []


def test_a_fact_stated_in_an_earlier_comment_is_still_usable_in_a_revision(profile):
    """Runs 4 → 5: the pipeline bullet of the version before is not in the bank yet — it must not fall out."""
    real_id = bullet_id(BSC, PIPELINE)
    previous = profile.base_draft.model_copy(deep=True)
    entry_of(previous, BSC).bullets.insert(0, type(previous.entries[0].bullets[0])(source_id=real_id, text=PIPELINE, priority=1))
    carried = [CommentBullet(bullet_id=real_id, entry_id=BSC, text=PIPELINE)]
    result, provider = run(profile, previous.model_dump(), comment="emphasize the thesis",
                           previous=Previous(draft=previous, feedback=[SAID, "shorter summary"]), comment_bullets=carried)
    assert bullets(result.draft, BSC)[0] == PIPELINE
    assert [(p.bullet_id, p.used) for p in result.outcome.proposed] == [(real_id, True)]
    user = provider.requests[0].user
    assert "<comment_bullets>" in user and real_id in user


# ---- what was not done ------------------------------------------------------------------------------

def test_what_the_ai_did_not_do_is_kept_as_data(profile):
    result, _ = run(profile, answer(profile, not_done=[
        {"request": "a two-column layout", "reason": "The template has one column.",
         "how_to_fix": "Change the class file.", "kind": "layout"},
        {"request": "  ", "reason": "", "how_to_fix": "", "kind": "other"}]), comment="two columns please")
    assert [(n.request, n.kind, n.source) for n in result.outcome.not_done] == [("a two-column layout", "layout", "ai")]


def test_a_refusal_of_something_the_app_did_is_dropped(profile):
    """The AI still says "I cannot rename" while its own layout request did it: that is not a refusal to show."""
    result, _ = run(profile, answer(profile, layout_requests=[{"kind": "section_title", "target": "AI Projects", "label": "Projects"}],
                                    not_done=[{"request": "rename AI Projects", "reason": "Section titles are fixed.",
                                               "how_to_fix": "Change the template.", "kind": "layout"}]))
    assert result.outcome.not_done == []


# ---- the prompt -------------------------------------------------------------------------------------

def test_the_rules_name_the_three_ways_and_feedback_stays_in_force():
    for word in ("layout_requests", "proposed_bank_bullets", "not_done", "still in force", "RENAME"):
        assert word in SYSTEM_RULES


def test_a_revision_sees_what_was_left_undone(profile):
    req = CvRequest(lead=LEAD, comment="thesis first", previous=Previous(draft=profile.base_draft, feedback=["rename it", "i told you"]),
                    previous_not_done=["rename AI Projects — Section titles are fixed."])
    user = user_prompt(req, profile)
    assert "<previous_not_done>\n- rename AI Projects — Section titles are fixed.\n</previous_not_done>" in user
    assert "<feedback>\n1. rename it\n2. i told you\n</feedback>" in user and "<layout>" in user
    assert '"layout_requests"' not in user                       # the drafts shown are the CV's content only


# ---- found in a real run -------------------------------------------------------------------------------

def test_a_fact_of_the_comment_is_not_dropped_as_another_wording_of_a_bank_bullet(profile):
    """The real thesis bullet and the stated fact share "benchmark of data … tools" — the app took the new bullet
    for a variant of the old one and removed it, while the rationale said it was added."""
    said = "add that i extended the benchmark of speech recognition tools and built an end to end pipeline to test image sorting"
    text = "Extended the benchmark of speech recognition tools and built an end-to-end pipeline to test image sorting."
    thesis = entry_of(profile.base_draft, BSC).bullets[0]
    assert "benchmark of speech recognition tools" in thesis.text
    result, _ = run(profile, proposing(profile, text), comment=said)
    assert bullets(result.draft, BSC)[:2] == [text, thesis.text]
    assert [(p.text, p.used) for p in result.outcome.proposed] == [(text, True)]


def test_a_handle_that_is_a_bank_id_replaces_nothing(profile):
    real = profile.entry(ACME).bullets[0]
    response = answer(profile, proposed_bank_bullets=[{"id": real.id, "entry_id": BSC, "text": PIPELINE}])
    result, _ = run(profile, response, comment=SAID)
    assert bullets(result.draft, ACME)[0] == real.text

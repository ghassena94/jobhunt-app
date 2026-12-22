"""The user, 15 Dec 2026: "every change or bullet drop or something needs to be visible to the user — put every change
in What changed". A version made from another one says, against that one, everything it added, reworded, moved and
took out — bullets, entries, headings, the summary, the skills and the language."""
from __future__ import annotations

import pytest

from jobhunt import factcheck
from jobhunt.cv.changes import diff_versions
from jobhunt.cv.draft import CvDraft
from jobhunt.profile import load_profile
from tests.test_api_cv import make_cv
from tests.test_api_layout_bank import scripted
from tests.test_api_projects import northwind


@pytest.fixture
def profile(cv_repo):
    return load_profile(cv_repo, "technical")


def base(profile) -> CvDraft:
    return profile.base_draft.model_copy(deep=True)


def test_two_equal_drafts_have_no_change(profile):
    d = diff_versions(profile, base(profile), profile, base(profile))
    assert d == {"language": None, "summary": None, "entries": [], "skills": [], "count": 0}


def test_a_taken_out_bullet_a_reworded_one_and_a_new_one_are_each_listed(profile):
    before, after = base(profile), base(profile)
    entry = next(e for e in after.entries if len(e.bullets) >= 2)
    gone = entry.bullets.pop(0)
    entry.bullets[0].text = entry.bullets[0].text + " for 3 teams"
    entry.bullets.append(entry.bullets[0].model_copy(update={"source_id": "new-x", "text": "Built a C++ service."}))
    d = diff_versions(profile, before, profile, after)
    [changed] = d["entries"]
    statuses = {b["status"]: b for b in changed["bullets"]}
    assert statuses["removed"]["before"] == gone.text
    assert statuses["reworded"]["after"].endswith("for 3 teams")
    assert statuses["added"]["after"] == "Built a C++ service."
    assert d["count"] == 1


def test_an_entry_taken_out_and_its_bullets_are_listed(profile):
    before, after = base(profile), base(profile)
    removed = after.entries.pop()
    d = diff_versions(profile, before, profile, after)
    out = [e for e in d["entries"] if e["status"] == "removed"]
    assert [e["entry_id"] for e in out] == [removed.entry_id]
    assert [b["before"] for b in out[0]["bullets"]] == [b.text for b in removed.bullets]


def test_skills_added_and_removed_are_named(profile):
    before, after = base(profile), base(profile)
    programming = next(g for g in after.skills if g.group_id == "programming")
    dropped = programming.items.pop()
    programming.items += ["C++", "C#"]
    d = diff_versions(profile, before, profile, after)
    assert d["skills"] == [{"group_id": "programming", "label": profile.group("programming").label,
                            "added": ["C++", "C#"], "removed": [dropped], "reordered": False}]


def test_the_summary_the_language_and_the_order_are_said(profile):
    before, after = base(profile), base(profile)
    after.summary = "Another summary."
    after.language = "de"
    after.entries.reverse()
    d = diff_versions(profile, before, profile, after)
    assert d["summary"]["after"] == "Another summary." and d["language"] == {"before": "en", "after": "de"}
    assert d["entries"][0]["status"] == "reordered"


def test_a_bullet_moved_to_another_entry_is_said_on_both_sides(profile):
    before, after = base(profile), base(profile)
    a, b = [e for e in after.entries if e.bullets][:2]
    moved = a.bullets.pop(0)
    b.bullets.append(moved)
    d = diff_versions(profile, before, profile, after)
    kinds = sorted(x["status"] for e in d["entries"] for x in e["bullets"])
    assert kinds == ["moved", "moved_out"]


def test_the_page_gets_the_changes_since_the_parent_version(client, deps):
    factcheck.force(False)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    assert v1["since_previous"] is None                                    # a first version has nothing before it
    first = v1["draft"]["skills"][0]
    changed = {**v1["draft"], "skills": [{**first, "items": first["items"] + ["C++"]}, *v1["draft"]["skills"][1:]]}
    changed["entries"] = v1["draft"]["entries"][:-1]
    scripted(deps, **changed)
    v2 = make_cv(client, lead_id, comment="add C++ and drop the last entry", parent_version_id=v1["id"])
    since = v2["since_previous"]
    assert since["n"] == 1 and since["skills"][0]["added"] == ["C++"]
    assert [e["status"] for e in since["entries"]] == ["removed"]

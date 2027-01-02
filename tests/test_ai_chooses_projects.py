"""The AI chooses the projects of every CV (#105, the owner, 30 Dec 2026): 3–4 of the Bank, with why — and, when they
fit the job poorly, one realistic project of its own, written as built, saved to the Bank and listed in What changed.
"Planned" is gone: nothing marks a project as not built, and nothing strips such a mark."""
from jobhunt.cv.newproject import near_copy, project_sections
from jobhunt.cv.pipeline import OPEN_RULES
from jobhunt.profile import load_profile, parse_cv_tex
from tests.helpers import HABIT, TRIAGE, bank_bytes, make_cv, northwind
from tests.test_free_cv import answering

NEW = {"entry_id": "new-entry-1", "section": "projects", "section_title": "AI Projects", "title": "Air Quality Data Pipeline",
       "right": "Data Engineering / Data Quality", "line2_left": "", "line2_right": ""}
BULLETS = ["Built a **data pipeline** that loads public air-quality data into PostgreSQL every hour, with dbt tests.",
           "Published a dashboard of the cleaned data, with alerts when a sensor stops reporting."]


def with_new_project(draft, req):
    if "<earlier_new_project>" in req.user:                    # the second run: the project is in the Bank now
        return
    draft["cv_entries"] = [*draft.get("cv_entries", []), NEW]
    draft["entries"] = [*draft["entries"], {"entry_id": "new-entry-1", "bullets": [
        {"source_id": f"new-{i}", "text": text, "priority": 2} for i, text in enumerate(BULLETS, 1)]}]
    draft["project_reasons"] = [{"entry_id": TRIAGE, "reason": "Shows automation of support work."},
                                {"entry_id": "new-entry-1", "reason": "Shows data quality checks the posting asks for."}]
    draft["new_project"] = {"entry_id": "new-entry-1", "reason": "None of the bank's projects shows data quality.",
                            "bank_bullets": BULLETS, "title": ""}


def test_the_rules_ask_for_3_or_4_projects_and_a_new_one_with_the_demanded_tools_the_bank_lacks():
    rules = OPEN_RULES[OPEN_RULES.index("15. Projects"):]
    for words in ("3 or 4 projects", "<project_sections>", "the tools this posting demands and their bank does NOT show",
                  "not around the tools of the candidate's standard CV", "could well have built in one of their work experiences",
                  "could build on their own", "never a single script", "not named after the employer", "skill group they fit",
                  "never \"planned\"", "`new_project`", "<earlier_new_project>"):
        assert words in rules, words


def test_only_sections_headed_like_projects_or_portfolio_are_chosen_for(cv_repo):
    tex = (cv_repo / "master_cv.tex").read_text().replace(
        "\\begin{rSection}{Technical Skills}",
        "\\begin{rSection}{Volunteering}\n\\begin{rSubsection}{Food Bank}{2024}{}{}\n\\item Sorted donations.\n\\end{rSubsection}\n\\end{rSection}\n\n"
        "\\begin{rSection}{Technical Skills}")
    (cv_repo / "master_cv.tex").write_text(tex)
    profile = load_profile(cv_repo, "technical")
    assert "Volunteering" in {e.section_title for e in profile.entries if e.section == "projects"}
    assert project_sections(profile) == ["AI Projects"]


def test_a_new_project_is_printed_as_built_saved_to_the_bank_and_listed_in_what_changed(client, deps, cv_repo):
    provider = answering(deps, with_new_project)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    request = next(r for r in provider.requests if r.task == "cv_draft")
    assert '<project_sections>\n[\n "AI Projects"\n]\n</project_sections>' in request.user

    bank = load_profile(cv_repo, "technical")
    entry = next(e for e in bank.entries if e.title == NEW["title"])
    assert (entry.section_title, entry.right) == ("AI Projects", NEW["right"])
    assert [b.text for b in entry.bullets] == BULLETS
    assert "(Planned)" not in (cv_repo / "master_cv.tex").read_text()

    assert v1["draft"]["new_project"]["entry_id"] == entry.id and v1["draft"]["new_project"]["title"] == NEW["title"]
    assert not any(c["entry_id"] == entry.id for c in v1["draft"].get("cv_entries", []))       # the Bank's heading is printed
    printed = {p["entry_id"]: p for p in v1["project_entries"]}
    assert printed[entry.id]["new"] and printed[entry.id]["reason"] == "Shows data quality checks the posting asks for."
    assert printed[TRIAGE]["reason"] == "Shows automation of support work." and not printed[TRIAGE]["new"]
    assert any(NEW["title"] in line and "saved to your bullet bank" in line for line in v1["outcome"]["applied"])
    changed = next(e for e in v1["changes"]["entries"] if e["entry_id"] == entry.id)
    assert [b["status"] for b in changed["bullets"]] == ["added", "added"]
    tex = client.get(f"/api/cv-versions/{v1['id']}/tex").text
    assert "\\begin{rSubsection}{Air Quality Data Pipeline}{Data Engineering / Data Quality}{}{}" in tex

    # made again: the project is reused, no second one is added
    before = bank_bytes(cv_repo)
    v2 = make_cv(client, lead_id, comment="shorter", language="en", parent_version_id=v1["id"])
    request = [r for r in provider.requests if r.task == "cv_draft"][-1]
    assert f"<earlier_new_project>{NEW['title']}</earlier_new_project>" in request.user
    assert bank_bytes(cv_repo) == before and v2["draft"].get("new_project") in (None, v1["draft"]["new_project"])


def test_a_new_project_that_nearly_is_a_bank_project_is_that_project(client, deps, cv_repo):
    copy = {**NEW, "title": "Helpdesk Triage Agent"}

    def nearly(draft, req):
        with_new_project(draft, req)
        draft["cv_entries"] = [copy if c["entry_id"] == "new-entry-1" else c for c in draft["cv_entries"]]
    answering(deps, nearly)
    before = bank_bytes(cv_repo)
    v1 = make_cv(client, northwind(client), language="en")
    assert bank_bytes(cv_repo) == before
    assert "new_project" not in v1["draft"]
    assert [e["entry_id"] for e in v1["draft"]["entries"]].count(TRIAGE) == 1
    assert any("nearly “Helpdesk Triage Agent”" in line for line in v1["outcome"]["applied"])


def test_near_copy_by_title_or_by_most_of_its_words(cv_repo):
    profile = load_profile(cv_repo, "technical")
    assert near_copy("helpdesk triage agent", [], profile).id == TRIAGE
    habit = profile.entry(HABIT)
    assert near_copy("Another Name", [b.text for b in habit.bullets], profile).id == HABIT
    assert near_copy(NEW["title"], BULLETS, profile) is None


def test_planned_is_no_word_the_app_knows(cv_repo):
    tex = (cv_repo / "master_cv.tex").read_text().replace("{Applied AI / Operations Automation}", "{Applied AI / Operations Automation (Planned)}")
    entry = next(e for e in parse_cv_tex(tex, "x").entries if e.id == TRIAGE)
    assert entry.right.endswith("(Planned)")                   # read as it is written; a CV prints it as it is written
    import jobhunt.profile as profile_module
    assert not hasattr(profile_module, "planned")


def test_a_short_bank_project_with_common_words_is_no_near_copy(cv_repo):
    """Found in review: the share was taken of the smaller project, so any short project matched."""
    tex = (cv_repo / "master_cv.tex").read_text()
    at = tex.index("\\begin{rSubsection}{Habit-Learning")
    (cv_repo / "master_cv.tex").write_text(tex[:at] + "\\begin{rSubsection}{Weather Dashboard}{Data Visualisation}{}{}\n"
                                           "\\item Built a dashboard of public weather data in Python.\n\\end{rSubsection}\n\n" + tex[at:])
    assert near_copy(NEW["title"], BULLETS + BULLETS, load_profile(cv_repo, "technical")) is None


def test_a_project_the_bank_refuses_stays_this_cvs_own_and_is_no_earlier_new_project(client, deps, cv_repo):
    def bad_link(draft, req):
        with_new_project(draft, req)
        draft["cv_entries"] = [{**c, "line2_left": "not a link"} if c["entry_id"] == "new-entry-1" else c for c in draft["cv_entries"]]
    provider = answering(deps, bad_link)
    before = bank_bytes(cv_repo)
    lead_id = northwind(client)
    v1 = make_cv(client, lead_id, language="en")
    assert bank_bytes(cv_repo) == before and "new_project" not in v1["draft"]
    assert any("could not be saved to your bullet bank" in line for line in v1["outcome"]["applied"])
    assert any(e["entry_id"].startswith("cv-air-quality") for e in v1["draft"]["entries"])         # still printed
    make_cv(client, lead_id, comment="again", language="en", parent_version_id=v1["id"])
    assert "<earlier_new_project>" not in [r for r in provider.requests if r.task == "cv_draft"][-1].user

"""RunService — CV runs in the background, persisted.

`start` records a queued run and hands the work to the executor; `get` is what the browser polls.
A run loads lead, Posting and Profile, calls `generate_cv`, stores the CV version (PDF under
`data/cv/<lead_id>/<n>.pdf`) and maps every failure to an error code the UI knows.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

from .. import bank
from ..ai import AIError
from ..posting import MAX_HOURS, PostingError, fetch_for_lead, save_posting
from ..profile import ProfileError, load_profile, read_bank
from ..store import Store
from ..targets import OTHER, Target, known, name_of
from .ats import ats_check
from .commentfacts import CommentBullet, said_sentences
from .local import bullet_id_for
from .newproject import PROJECT_SECTION
from .compile import CompileError, Compiler
from .chosen import NothingToAdd, Pick, other_language, printed_as, project_ids, put_in
from .changes import diff_against_base
from .draft import BulletDraft, CvDraft, EntryDraft, Finding
from .edit import apply_edit
from .plaintext import plain
from .layout import CONTACT_FIELDS, Layout, LayoutRequest, contact, describe, describe_contact, links, resolve
from .render import render_cv, untranslated
from ..prompts import LeadInfo
from .pipeline import CvRequest, Previous, generate_cv
from ..clock import stamp
from ..language import describe as describe_language, for_lead, language_ish, unclear_request, view as language_view

log = logging.getLogger("jobhunt.runs")


class RunConflict(Exception):
    """The lead already has a queued or running CV run."""


class UnknownLead(LookupError):
    pass


class UnknownVersion(LookupError):
    """No such CV version for this lead."""


class LayoutRefused(ValueError):
    """A layout the user set for a CV can not be applied; `reasons` say why, in their words."""

    def __init__(self, reasons: list[str]):
        super().__init__(" ".join(reasons))
        self.reasons = reasons


class EntryRefused(ValueError):
    """Bullets of the Bank can not be put into a CV version as asked; the message says why, for the user."""


class InlineExecutor:
    """Runs the job inside `submit` — tests and scripts that want no threads."""

    def submit(self, fn: Callable, *args: Any) -> None:
        fn(*args)


class HeldExecutor:
    """Keeps jobs until `run_all` — to observe a queued run."""

    def __init__(self) -> None:
        self.jobs: list[tuple[Callable, tuple]] = []

    def submit(self, fn: Callable, *args: Any) -> None:
        self.jobs.append((fn, args))

    def run_all(self) -> None:
        while self.jobs:
            fn, args = self.jobs.pop(0)
            fn(*args)


class RunService:
    def __init__(self, *, store: Store, data_dir: Path, cv_repo: Callable[[], Path],
                 provider_factory: Callable[[], Any], compiler: Compiler, clock: Callable[[], datetime],
                 executor: Any = None, fetch_posting: Callable[[str], Any] | None = None,
                 default_language: Callable[[], str] = lambda: "auto",
                 default_layout: Callable[[], Layout] = Layout, max_hours: Callable[[], int] = lambda: MAX_HOURS,
                 targets: Callable[[], Sequence[Target]] = tuple):
        self.targets = targets                                         # a CV keeps the name of the one it was made for
        self.default_language = default_language                       # Settings: what "Auto" means
        self.default_layout = default_layout                           # Settings: link texts and section titles
        self.max_hours = max_hours                                     # the Profile's: the posting check reads it
        self.fetch_posting = fetch_posting
        self.store, self.data_dir, self.cv_repo = store, Path(data_dir), cv_repo
        self.provider_factory, self.compiler, self.clock = provider_factory, compiler, clock
        self.executor = executor or ThreadPoolExecutor(max_workers=2, thread_name_prefix="cv-run")

    def _now(self) -> str:
        return stamp(self.clock())

    # ---- interface -----------------------------------------------------------------------
    def start(self, lead_id: int, comment: str = "", language: str = "auto", category: str | None = None,
              parent_version_id: int | None = None, picks: Sequence[Pick] | None = None) -> int:
        """Queue a run and return its id at once. `picks`: the Past projects the CV prints as they are, and no other of
        the Bank ([]: no projects; None: the AI chooses). Raises
        UnknownLead, UnknownVersion, RunConflict."""
        run_id = self._create(lead_id, comment, language, category, parent_version_id, picks)
        try:
            self.executor.submit(self._execute, run_id)
        except Exception:                        # never left queued: a queued run blocks the job's next click
            log.exception("CV run %s could not be scheduled", run_id)
            self._fail(run_id, "internal", "The CV could not be started — see the server log, then try again.")
        return run_id

    def _create(self, lead_id: int, comment: str, language: str, category: str | None, parent_version_id: int | None,
                picks: Sequence[Pick] | None = None) -> int:
        if self.store.get_lead(lead_id) is None:
            raise UnknownLead(lead_id)
        parent = None
        if parent_version_id is not None:
            parent = self.store.get_version(parent_version_id)
            if parent is None or parent["lead_id"] != lead_id:
                raise UnknownVersion(parent_version_id)
        # what the user says: the sentences of this text and of the texts of the chain it revises
        stated = said_sentences([comment, *self._chain(parent)])
        run_id = self.store.create_run(lead_id, comment=comment.strip(), language=language, category=category,
                                       parent_version_id=parent_version_id, now=self._now(), stated=stated,
                                       picks=None if picks is None else [p.model_dump() for p in picks])
        if run_id is None:
            raise RunConflict(lead_id)
        return run_id

    def get(self, run_id: int) -> dict[str, Any] | None:
        run = self.store.get_run(run_id)
        if run is None:
            return None
        error = {"code": run["error_code"], "message": run["error_message"] or ""} if run["error_code"] else None
        return {"id": run["id"], "lead_id": run["lead_id"], "status": run["status"], "stage": run["stage"],
                "error": error, "version_id": run["version_id"], "parent_version_id": run["parent_version_id"],
                "comment": run["comment"], "stated": run["stated"], "provider": run["provider"], "model": run["model"],
                "created_at": run["created_at"], "finished_at": run["finished_at"]}

    def recover(self) -> int:
        """At boot: runs a previous process left unfinished are failed as `interrupted`."""
        return self.store.fail_unfinished_runs(
            "interrupted", "JobHunt was restarted while this CV was being made — start it again.", self._now())

    # ---- layout of one CV, without the AI ---------------------------------------------------
    def relayout(self, version_id: int, layout: Layout) -> int:
        """A new version of the same CV with `layout` as what this CV changes on top of the default of
        Settings (name, contact data, link texts, section titles) — rendered and compiled again, no AI request. Returns the new
        version's id. Raises UnknownVersion, LayoutRefused, RunConflict, ProfileError, CompileError."""
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        profile = self._profile_of(version)
        default, titles = self.default_layout(), {t: untranslated(new, version["language"]) for t, new in layout.section_titles.items()}
        own, rejected = resolve([LayoutRequest(kind="link_label", target=target, label=label)
                                 for target, label in layout.link_labels.items()]
                                + [LayoutRequest(kind="section_title", target=title, label=new)
                                   for title, new in titles.items()], profile)
        missing = [f for f in layout.contact if f not in contact(profile.preamble)]
        if rejected or missing:
            raise LayoutRefused([r.reason for r in rejected] + [f"Your CV header has no {CONTACT_FIELDS[f].lower()} to change." for f in missing])
        # what the CV file says, chosen over a default of Settings that says something else
        own = Layout(contact=layout.contact,
                     link_labels={**own.link_labels, **{l.target: l.text for l in links(profile.preamble)
                                                        if l.target in default.link_labels and layout.link_labels.get(l.target) == l.text}},
                     section_titles={**own.section_titles, **{t: new for t, new in titles.items() if t == new and t in default.section_titles}})
        draft = CvDraft.model_validate(version["draft"])
        tex = render_cv(profile, draft, default.merged(own))
        # what the CV prints, not what it stores: a default of Settings set after the CV was made is not in it yet
        if tex == version["tex"]:
            raise LayoutRefused(["Nothing would change: this CV already prints exactly that."])
        compiled = self.compiler.compile(tex, profile.cv_repo)
        if not compiled.ok:
            raise CompileError("The CV did not compile.", compiled.log[-2000:])
        applied = describe(own, profile) + describe_contact(default.merged(own), profile, version["tex"])
        outcome = {**version["outcome"], "applied": applied + _page_note(compiled.pages), "pages": compiled.pages,
                   # what the app itself refused about the layout is settled by the user's own choice; the rest stays
                   "not_done": [n_ for n_ in version["outcome"]["not_done"]
                                if not (n_.get("kind") == "layout" and n_.get("source") == "app")]}
        return self._derive(version, tex=tex, pdf=compiled.pdf or b"", layout=own.model_dump(), outcome=outcome,
                            failure="The layout could not be applied — see the server log.")

    def _derive(self, version: dict[str, Any], *, tex: str, pdf: bytes, layout: dict, outcome: dict, failure: str,
                draft: dict | None = None, guard: dict | None = None, changes: dict | None = None,
                dropped: list | None = None) -> int:
        """Store a version the app made from `version` without the AI (a layout, bullets of the Bank): what is not given is that
        version's. Its run has an empty comment and `version` as its parent, so a feedback chain passes through."""
        lead_id = version["lead_id"]
        run_id = self._create(lead_id, "", version["language"], version["category"], version["id"])
        try:
            n = self.store.next_version_n(lead_id)
            relative = Path("cv") / str(lead_id) / f"{n}.pdf"
            target = self.data_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(pdf)
            keywords = (self.store.latest_analysis(lead_id) or {}).get("keywords", [])
            ats = ats_check(pdf, tex, keywords)
            new_id = self.store.add_version(
                lead_id=lead_id, run_id=run_id, n=n, category=version["category"], language=version["language"],
                draft=draft or version["draft"], tex=tex, pdf_path=str(relative), guard=guard or version["guard"],
                changes=changes or version["changes"], dropped=version["dropped"] if dropped is None else dropped,
                model=version["model"], fallback_used=version["fallback_used"], now=self._now(),
                ats=ats.model_dump() if ats else None, layout=layout, outcome=outcome, target_name=version["target_name"])
            made_from = self.store.get_run(version["run_id"]) if version.get("run_id") else None
            self.store.update_run(run_id, status="done", stage="done", finished_at=self._now(), provider="app",
                                  model=version["model"], posting=made_from["posting"] if made_from else None)
            return new_id
        except Exception:
            self._fail(run_id, "internal", failure)
            raise

    def fit(self, version_id: int) -> int:
        """"Make it fit on one page": one AI request that revises this version with `FIT_REQUEST` as its
        feedback. The new version names every bullet it took out or shortened (`_since`). Returns the run's id.
        Raises UnknownVersion, RunConflict."""
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        return self.start(version["lead_id"], FIT_REQUEST, version["language"], version["category"], parent_version_id=version_id)

    # ---- bullets of the Bank into one CV, without the AI ------------------------------------
    def drop_duplicate(self, version_id: int, bullet_id: str) -> int:
        """"Keep only the project": a new version of that CV without the bullet of a comment that says what
        a project entry of the Bank in the same CV says — the fact is the Bank's now. No AI request. Raises
        UnknownVersion, EntryRefused (it is no such duplicate), and what `add_bullets` raises."""
        from ..projects import duplicates
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        twice = next((d for d in duplicates(version["draft"], version["outcome"]["proposed"], self._profile_of(version))
                      if bullet_id == d["bullet_id"] or (d["either"] and bullet_id == d["project_bullet_id"])), None)
        if twice is None:
            raise EntryRefused("This bullet is not a fact of a comment that this CV says twice.")
        if twice["kind"] == "comment":                          # Two comments, one fact — the user chose which one stays
            kept = twice["project_bullet_id"] if bullet_id == twice["bullet_id"] else twice["bullet_id"]
            return self.add_bullets(version_id, [], replaces=[bullet_id], forget={bullet_id: kept},
                                    note="Kept one of two bullets from your comments that said the same thing — no AI request.")
        kept = f"the project “{twice['project']}”" if twice["kind"] == "project" else "the bullet of your bank"
        return self.add_bullets(version_id, [], replaces=[bullet_id], same_as={bullet_id: twice["project_bullet_id"]},
                                note=f"Kept only {kept}: the bullet from your comment under "
                                     f"{twice['entry']} said the same and was taken out — no AI request.")

    def edit(self, version_id: int, op: dict) -> int:
        """The user's own edit of a CV version (`cv.edit.apply_edit` says which): a new version of that CV with
        the edit — rendered and compiled again, no AI request, the Bank not written. What the user adds is of that CV
        only. Returns the new version's id. Raises UnknownVersion, EditRefused, RunConflict, ProfileError,
        CompileError."""
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        draft, note = apply_edit(CvDraft.model_validate(version["draft"]), self._profile_of(version), op)
        return self._redrafted(version, draft, [note], failure="The edit could not be made — see the server log.")

    def choose_past(self, version_id: int, picks: Sequence[Pick], keep: Sequence[str]) -> int:
        """The projects of a CV as the candidate ticked them: a new version that prints the entries of `keep` as they
        are and `picks` word for word (`cv.chosen.put_in`) — and no other project. No AI request, the Bank is not
        written, nothing is cut to fit. Returns the new version's id. Raises UnknownVersion, EntryRefused, RunConflict,
        ProfileError, CompileError."""
        from ..projects import project_note
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        before, profile = CvDraft.model_validate(version["draft"]), self._profile_of(version)
        printed = project_ids(before, profile)
        if not set(keep) <= set(printed):
            raise EntryRefused("This CV version does not have a project it should keep — reload the page.")
        stands_in = {i for p in picks if (i := printed_as(p, before, profile)) is not None}     # reworded where it stands
        try:
            draft, titles, gone = put_in(before, profile, picks, [i for i in printed if i not in {*keep, *stands_in}])
        except NothingToAdd as exc:
            raise EntryRefused(str(exc)) from None
        named = lambda names: " and ".join(f"“{t}”" for t in names)
        worded = ", worded as in your past projects — in this CV only; no AI request."
        note = (f"Replaced {named(gone)} with {named(titles)}{worded}" if gone and titles else f"Put in {named(titles)}{worded}" if titles
                else f"Took out {named(gone)} — still in your past projects; no AI request.")
        return self._redrafted(version, draft, [note], findings=[f.model_dump() for f in other_language(draft, picks)],
                               **({"settled": project_note} if picks else {}),
                               failure="The projects of the CV could not be changed — see the server log.")

    def _redrafted(self, version: dict[str, Any], draft: CvDraft, notes: list[str], *, failure: str, findings: Sequence[dict] = (),
                   settled: Callable[[dict], bool] = lambda note: False) -> int:
        """`version` with another content, made by the app: rendered, compiled and stored as a new version. `notes`: what
        was done; `findings`: what to read before sending it; `settled`: which "not done" notes this ends."""
        profile = self._profile_of({**version, "draft": draft.content()})
        layout = _stored_layout(version)
        tex = render_cv(profile, draft, self.default_layout().merged(layout))
        compiled = self.compiler.compile(tex, profile.cv_repo)
        if not compiled.ok:
            raise CompileError("The CV did not compile.", compiled.log[-2000:])
        present = {b.source_id for e in draft.entries for b in e.bullets} | {"summary"}
        before = version["changes"]
        kept = [f for f in version["guard"]["findings"]
                if f.get("action") != "flagged" or f.get("where") in present or f.get("rule") == "structure"]
        reverted = {b["source_id"]: b["before"] for e in before["entries"] for b in e["bullets"]
                    if b["status"] == "reverted" and b["source_id"] in present}
        changes = diff_against_base(profile, draft, version["dropped"], reverted,
                                    from_comment={b["source_id"] for e in before["entries"] for b in e["bullets"] if b.get("from_comment")})
        outcome = {**version["outcome"], "applied": [*notes, *_page_note(compiled.pages)], "pages": compiled.pages,
                   "not_done": [n_ for n_ in version["outcome"]["not_done"] if not settled(n_)],
                   "proposed": [{**p, "used": p["bullet_id"] in present} for p in version["outcome"]["proposed"]]}
        return self._derive(version, tex=tex, pdf=compiled.pdf or b"", layout=layout.model_dump(), outcome=outcome,
                            draft=draft.content(), guard={"findings": [*kept, *findings]}, changes=changes.model_dump(),
                            failure=failure)

    def add_bullets(self, version_id: int, bullet_ids: list[str], replaces: list[str] | tuple = (), *,
                    same_as: dict[str, str] | None = None, forget: dict[str, str] | None = None, note: str = "",
                    replace_entries: Sequence[str] = ()) -> int:
        """"Use in this CV": a new version of that CV with these Bank bullets added to it — word for word, in
        their entry (a new project entry after the last one of its section) — and the bullets `replaces` taken
        out (a fact of a comment that was moved into the project). Nothing is
        dropped to keep one page: a longer CV says how many pages it has. `replace_entries`: project entries of that CV the new project takes the place of — they leave
        the CV (not the Bank) in the same step. No AI request. Returns the new version's id. Raises UnknownVersion, EntryRefused, RunConflict,
        ProfileError, CompileError."""
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        profile = self._profile_of(version)
        if any(i not in profile.bullets or profile.bullets[i].origin != "bank" for i in bullet_ids):
            raise EntryRefused("Your bullet bank does not have this project (any more) — add it to the bank first.")
        draft = CvDraft.model_validate(version["draft"])
        swapped: list[str] = []                                 # titles of the projects the new one replaces
        for entry_id in dict.fromkeys(replace_entries):
            entry = profile.entry(entry_id)
            printed = next((e for e in draft.entries if e.entry_id == entry_id), None)
            if entry is None or printed is None:
                raise EntryRefused("This CV version does not have the project to replace.")
            if entry.section != "projects":
                raise EntryRefused("Only a project can be replaced here — education and work stay in the CV.")
            if any(profile.bullets[i].entry_id == entry_id for i in bullet_ids):
                raise EntryRefused("This CV version already has this project — it can not replace itself.")
            replaces = [*replaces, *(b.source_id for b in printed.bullets)]
            swapped.append(entry.title)
        used = {b.source_id for e in draft.entries for b in e.bullets}
        new = [i for i in dict.fromkeys(bullet_ids) if i not in used]
        gone = set(replaces) & used
        if not new and not (gone and note):
            raise EntryRefused("This CV version already has it.")
        base = {e.entry_id: e for e in profile.base_draft.entries}
        headings = {e.entry_id for e in draft.entries if not e.bullets}        # An entry that is a heading only stays one
        for entry_draft in draft.entries:
            kept = [b for b in entry_draft.bullets if b.source_id not in gone]
            entry = profile.entry(entry_draft.entry_id)
            if not kept and entry_draft.bullets and entry is not None and entry.section in ("education", "work"):     # such an entry keeps a bullet
                kept = [b.model_copy() for b in (base[entry.id].bullets if entry.id in base else [])
                        if b.source_id not in used][:1] or entry_draft.bullets[:0]
                if not kept:
                    kept, gone = list(entry_draft.bullets), gone - {b.source_id for b in entry_draft.bullets}
            entry_draft.bullets = kept
        draft.entries = [e for e in draft.entries if e.bullets or e.entry_id in headings]
        if not new and not gone:                                # it was the only bullet its entry can have: it stays
            raise EntryRefused("This bullet is the only one its entry has in your bullet bank, so it can not be taken out here — "
                               "regenerate the CV and say which one to keep.")
        same_as = {old: now for old, now in (same_as or {}).items() if old in gone}
        for bullet_id in new:
            bullet = profile.bullets[bullet_id]
            home = next((e for e in draft.entries if e.entry_id == bullet.entry_id), None)
            if home is None:
                entry = profile.entry(bullet.entry_id)
                home = EntryDraft(entry_id=entry.id, bullets=[])
                same = [i for i, e in enumerate(draft.entries) if (other := profile.entry(e.entry_id)) is not None
                        and (other.section, other.section_title) == (entry.section, entry.section_title)]
                draft.entries.insert(same[-1] + 1 if same else len(draft.entries), home)
            home.bullets.append(BulletDraft(source_id=bullet_id, text=bullet.text, priority=1))
        layout = _stored_layout(version)
        printed = self.default_layout().merged(layout)
        tex = render_cv(profile, draft, printed)
        compiled = self.compiler.compile(tex, profile.cv_repo)
        if not compiled.ok:
            raise CompileError("The CV did not compile.", compiled.log[-2000:])
        present = {b.source_id for e in draft.entries for b in e.bullets} | {"summary"}
        before = version["changes"]
        findings = [f for f in version["guard"]["findings"]
                    if f.get("action") != "flagged" or f.get("where") in present or f.get("rule") == "structure"]
        if draft.language == "de":                              # the Bank is English: said, not translated by the app
            findings += [Finding(rule="language", severity="warning", where=bullet_id, excerpt=profile.bullets[bullet_id].text[:120],
                                 message="This bullet is in English: it was put in from your bullet bank as it is. Translate it "
                                         "by hand or regenerate.").model_dump() for bullet_id in new[:1]]
        reverted = {b["source_id"]: b["before"] for e in before["entries"] for b in e["bullets"]
                    if b["status"] == "reverted" and b["source_id"] in present}
        if before["summary"]["status"] == "reverted":
            reverted["summary"] = before["summary"]["before"]
        changes = diff_against_base(profile, draft, version["dropped"], reverted,
                                    from_comment={b["source_id"] for e in before["entries"] for b in e["bullets"] if b.get("from_comment")})
        titles = list(dict.fromkeys(profile.entry(profile.bullets[i].entry_id).title for i in new))
        forgotten = {old: kept for old, kept in (forget or {}).items() if old in gone}
        from ..projects import project_note
        outcome = {**version["outcome"],
                   "applied": [_added_line(title, sum(profile.entry(profile.bullets[i].entry_id).title == title for i in new),
                                           swapped if title == titles[0] else []) for title in titles]
                              + ([note] if note else [])
                              + _page_note(compiled.pages),
                   "pages": compiled.pages,
                   # `same_as`: a fact taken out because a Bank bullet says it is in the Bank, in those words
                   "proposed": [{**p, "used": p["bullet_id"] in present,
                                 **({"added_as": same_as[p["bullet_id"]]} if p["bullet_id"] in (same_as or {}) else {})}
                                for p in version["outcome"]["proposed"] if p["bullet_id"] not in forgotten],
                   # … and one of two facts of comments that said the same is the other one from now on
                   "added": {**version["outcome"].get("added", {}), **forgotten},
                   # a request to find or add projects — and the AI's "none could be added" — is settled by
                   # the project the user added themselves
                   "not_done": [n_ for n_ in version["outcome"]["not_done"] if not (new and project_note(n_))]}
        return self._derive(version, tex=tex, pdf=compiled.pdf or b"", layout=layout.model_dump(), outcome=outcome,
                            draft=draft.content(), guard={"findings": [Finding.model_validate(f).model_dump() for f in findings]},
                            changes=changes.model_dump(),
                            failure="The project could not be put into the CV — see the server log.")

    def _profile_of(self, version: dict[str, Any]):
        """The Profile a stored version is rendered with: the Bank as it is now, plus the facts of its comments
        that are not in the Bank (yet)."""
        profile = load_profile(self.cv_repo(), version["category"])
        return profile.with_bullets([(p["entry_id"], p["text"]) for p in version["outcome"]["proposed"]
                                     if p.get("added_as") not in profile.bullets or p["bullet_id"] in
                                     {b["source_id"] for e in version["draft"]["entries"] for b in e["bullets"]}]
                                    ).with_cv(version["draft"])          # … and what this CV has of its own

    # ---- the job -------------------------------------------------------------------------
    def _chain(self, version: dict[str, Any] | None) -> list[str]:
        """The text of every link of a chain — the first version's Comment first, `version`'s Feedback last. A version
        made without a comment (a layout change) is a link too."""
        links: list[str] = []
        for _ in range(50):                                   # walk to the first version of the chain
            if version is None:
                break
            links.insert(0, version["comment"] or "")
            if version["parent_version_id"] is None:
                break
            version = self.store.get_version(version["parent_version_id"])
        return links

    def _previous(self, run: dict[str, Any]) -> tuple[str, Previous | None, list[str]]:
        """(the Comment, the version to revise, every sentence of the chain). On a regenerate the run's text is
        Feedback: the chain is every Feedback since the first version, and the first run's Comment stays the Comment."""
        if run["parent_version_id"] is None:
            return run["comment"], None, said_sentences([run["comment"]])
        parent = self.store.get_version(run["parent_version_id"])
        chain = self._chain(parent)
        comment = chain[0] if chain else ""
        feedback = [*chain[1:], run["comment"]]
        previous = Previous(draft=CvDraft.model_validate(parent["draft"]), feedback=[f for f in feedback if f],
                            findings=[Finding.model_validate(f) for f in parent["guard"]["findings"]])
        return comment, previous, said_sentences([*chain, run["comment"]])

    def _earlier_new_project(self, versions: Sequence[dict[str, Any]]) -> str:
        """The title of the project the AI added for this job before, newest first — "" when it added none."""
        for summary in reversed(versions):
            version = self.store.get_version(summary["id"])
            new = (version or {}).get("draft", {}).get("new_project")
            if new and new.get("title"):
                return new["title"]
        return ""

    def _banked(self, result):
        """The result with its new project saved to the Bank as a project that is built (the owner, 30 Dec 2026): the
        CV then prints that Bank entry, its bullets as this CV words them. The PDF is unchanged — the heading is the
        same. When the Bank refuses it, the project stays this CV's own and the version says why."""
        draft, new = result.draft, result.draft.new_project
        if new is None:
            return result
        head = next(c for c in draft.cv_entries if c.entry_id == new.entry_id)
        entry = next(e for e in draft.entries if e.entry_id == new.entry_id)
        texts = [t for t in (b.strip() for b in new.bank_bullets) if t] or [b.text for b in entry.bullets]
        cv_repo = self.cv_repo()
        try:
            sections = bank.project_sections(cv_repo)
            section = head.section_title if head.section_title in sections else next(
                (t for t in sections if PROJECT_SECTION.search(t)), sections[0] if sections else bank.NEW_SECTION)
            added = bank.add_entry(cv_repo, section=section, title=head.title, subtitle=head.right, bullets=texts,
                                   link=head.line2_left)
        except (bank.InvalidBullet, bank.AlreadyInBank, bank.UnknownEntry, ProfileError, OSError) as exc:
            log.warning("The new project %r was not saved to the Bank: %s", head.title, exc)
            note = f"New project “{head.title}”: added to this CV for this job. It could not be saved to your bullet bank ({exc})."
            # not in the Bank: it is this CV's own project, and the next CV of the job may suggest one again
            return self._noted(result, draft.model_copy(update={"new_project": None}), {}, note)
        ids = {entry.entry_id: added.entry_id}
        taken: set[str] = set(added.bullet_ids)
        for i, bullet in enumerate(entry.bullets):
            new_id = added.bullet_ids[i] if i < len(added.bullet_ids) else bullet_id_for(added.entry_id, bullet.text, taken)
            taken.add(new_id)
            ids[bullet.source_id] = new_id
        out = draft.model_copy(deep=True)
        for e in out.entries:
            if e.entry_id == entry.entry_id:
                e.entry_id = added.entry_id
                for b in e.bullets:
                    b.source_id = ids[b.source_id]
        # the Bank's heading is printed from now on — the CV keeps its own where the Bank stored it otherwise (bold, spaces,
        # another section), so that a later rendering of this version prints what its PDF prints
        stored = next((e for e in read_bank(cv_repo).entries if e.id == added.entry_id), None)
        same = stored is not None and (stored.title, stored.right, stored.line2_left, stored.section_title) == (
            head.title, head.right, head.line2_left, head.section_title)
        out.cv_entries = [c for c in out.cv_entries if c.entry_id != entry.entry_id] + (
            [] if same else [head.model_copy(update={"entry_id": added.entry_id})])
        for r in out.project_reasons:
            r.entry_id = ids.get(r.entry_id, r.entry_id)
        out.new_project = new.model_copy(update={"entry_id": added.entry_id, "title": head.title})
        note = (f"New project “{head.title}”: added to this CV for this job and saved to your bullet bank "
                f"(section “{added.section}”) as a built project.")
        return self._noted(result, out, ids, note)

    @staticmethod
    def _noted(result, draft: CvDraft, ids: dict[str, str], note: str):
        changes = result.changes.model_dump()
        for entry in changes["entries"]:
            entry["entry_id"] = ids.get(entry["entry_id"], entry["entry_id"])
            for b in entry["bullets"]:
                b["source_id"] = ids.get(b["source_id"], b["source_id"])
        outcome = result.outcome.model_copy(update={"applied": [*result.outcome.applied, note]})
        notes = [f.model_copy(update={"where": ids.get(f.where, f.where)}) for f in result.notes]
        result.draft, result.changes, result.outcome, result.notes = draft, type(result.changes).model_validate(changes), outcome, notes
        return result

    def _execute(self, run_id: int) -> None:
        store = self.store
        try:
            run = store.get_run(run_id)
            store.update_run(run_id, status="running", stage="preparing")
            lead = store.get_lead(run["lead_id"])
            posting = store.get_posting(lead["id"]) or self._try_fetch(lead)
            store.update_run(run_id, posting=int(posting is not None))      # without one: the title only — the row says so
            # a Target deleted since: its CVs can still be revised, from the general starting CV
            category = run["category"] or lead["category"]
            profile = load_profile(self.cv_repo(), category if known(self.targets(), category) else OTHER)
            provider = self.provider_factory()
            store.update_run(run_id, provider=provider.name, model=getattr(provider, "model", None))
            info = LeadInfo(company=lead["company"], title=lead["title"], label=lead["label"],
                            location=lead["location"], url=lead["url"])
            posting_text = posting["text"] if posting else None
            # One language for everything this run writes: resolved here, after the posting is known — the
            # AI is sent "en" or "de", never "auto". A regenerate stays in the language of the version it revises.
            parent = store.get_version(run["parent_version_id"]) if run["parent_version_id"] else None
            resolved = for_lead(lead, posting, self.default_language(), run["language"], comment=run["comment"],
                                previous=parent["language"] if parent else None)
            language = resolved.language
            comment, previous, stated = self._previous(run)
            existing = store.list_versions(lead["id"])
            # on a regenerate: the facts of earlier comments (not in the Bank yet) and what was left undone
            carried = [CommentBullet(bullet_id=p["bullet_id"], entry_id=p["entry_id"], text=p["text"])
                       for p in (parent["outcome"]["proposed"] if parent else [])
                       if p["bullet_id"] not in profile.bullets and p.get("added_as") not in profile.bullets]
            before = parent["outcome"] if parent else {}
            added = {**before.get("added", {}), **{p["bullet_id"]: p["added_as"] for p in before.get("proposed", []) if p.get("added_as")}}
            request = CvRequest(
                added=added, lead=info, posting_text=posting_text, category=category, comment=comment, stated=stated,
                language=language, previous=previous, picks=None if run["picks"] is None else [Pick.model_validate(p) for p in run["picks"]],
                keywords=(store.latest_analysis(lead["id"]) or {}).get("keywords", []),
                default_layout=self.default_layout(),
                own_layout=_stored_layout(parent),            # a revision keeps its header and titles; a new CV starts from Settings
                comment_bullets=carried,
                previous_not_done=[f"{n_['request']} — {n_['reason']}" for n_ in (parent["outcome"]["not_done"] if parent else [])],
                earlier_new_project=self._earlier_new_project(existing))
            result = generate_cv(request, profile=profile, provider=provider, compiler=self.compiler,
                                 on_stage=lambda stage: store.update_run(run_id, stage=stage))
            result = self._banked(result)
            if result.draft.new_project is not None:          # the Bank has a new entry: titles are looked up in it
                profile = load_profile(self.cv_repo(), category if known(self.targets(), category) else OTHER)
            n = store.next_version_n(lead["id"])
            relative = Path("cv") / str(lead["id"]) / f"{n}.pdf"
            target = self.data_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(result.pdf)
            outcome = result.outcome.model_dump()
            seen = profile.with_cv(result.draft)
            seen = seen.with_cv({**parent["draft"], "cv_entries": [c for c in parent["draft"].get("cv_entries", [])
                                                                   if seen.entry(c["entry_id"]) is None]}) if parent else seen
            title_of = lambda entry_id: getattr(seen.entry(entry_id), "title", entry_id)
            store.add_version(
                lead_id=lead["id"], run_id=run_id, n=n, category=category, language=result.draft.language,
                draft=result.draft.content(), tex=result.tex, pdf_path=str(relative),
                guard={"findings": [f.model_dump() for f in result.notes]}, changes=result.changes.model_dump(),
                dropped=result.dropped_for_fit, model=result.model, fallback_used=result.fallback_used,
                now=self._now(), ats=result.ats.model_dump() if result.ats else None,
                layout=result.layout.model_dump(), target_name="" if category == OTHER else name_of(self.targets(), category) or (parent or {}).get("target_name", ""),
                outcome=_with_language({**outcome, "pages": result.pages, "applied": [
                    *outcome["applied"], *(_since(parent["draft"], result.draft.content(), title_of) if parent else []),
                    *_page_note(result.pages)]}, resolved, run))
            if result.ats is not None and not result.ats.ok:      # the CV is kept: the user decides, but must see it
                log.warning("CV v%s of lead %s is not ATS-readable: %s", n, lead["id"],
                            "; ".join(f"{f.rule}: {f.excerpt or f.message}" for f in result.ats.findings[:5]))
            store.update_run(run_id, status="done", stage="done", finished_at=self._now(), model=result.model)
        except AIError as exc:
            self._fail(run_id, exc.code, exc.user_message)
        except CompileError as exc:
            tail = exc.log_tail.strip()
            self._fail(run_id, "compile_failed", f"{exc}" + (f"\n{tail}" if tail else ""))
        except ProfileError as exc:
            self._fail(run_id, "profile_error", f"Your bullet bank could not be read: {exc}")
        except Exception:                                     # never leave a run 'running'
            log.exception("CV run %s crashed", run_id)
            self._fail(run_id, "internal", "Something went wrong — see the server log.")

    def _try_fetch(self, lead: dict[str, Any]) -> dict[str, Any] | None:
        """No Posting yet: one quiet attempt to read it from the job link. Failing is normal
        (most boards block it) and the CV is then tailored from the title only."""
        if self.fetch_posting is None:
            return None
        try:
            found = fetch_for_lead(lead, self.fetch_posting, limit=2)
        except PostingError:
            return None
        except Exception:
            log.exception("posting fetch crashed for lead %s", lead["id"])
            return None
        return save_posting(self.store, lead["id"], found.text[:200_000], "fetched", self._now(), url=found.url,
                            meta=getattr(found, "meta", None), max_hours=self.max_hours())

    def _fail(self, run_id: int, code: str, message: str) -> None:
        self.store.update_run(run_id, status="failed", error_code=code, error_message=message,
                              finished_at=self._now())


def _short(text: str, limit: int = 90) -> str:
    text = " ".join(plain(text).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + " …"


def _page_note(pages: int) -> list[str]:
    """Nothing is cut to fit — a version that is longer than a page says so."""
    return [f"The CV is {pages} pages long now — nothing was cut. “Make it fit on one page” shortens it (one AI request), "
            "or take out what you do not need under “Edit this CV”."] if pages > 1 else []


FIT_REQUEST = ("Make it fit on one page. Shorten bullets and take out the least important ones until the CV is one page long. "
               "Change nothing else.")


def _since(parent: dict, draft: dict, title_of: Callable[[str], str]) -> list[str]:
    """What a revision took out or shortened, bullet by bullet, against the version it revised — in sentences of
    `outcome.applied`: nothing leaves a CV without being named."""
    now = {b["source_id"]: b["text"] for e in draft["entries"] for b in e["bullets"]}
    removed, shortened = [], []
    for entry in parent["entries"]:
        for bullet in entry["bullets"]:
            where = title_of(entry["entry_id"])
            if bullet["source_id"] not in now:
                removed.append(f"“{_short(bullet['text'])}” ({where})")
            elif len(plain(now[bullet["source_id"]])) < len(plain(bullet["text"])):
                shortened.append(f"“{_short(bullet['text'])}” → “{_short(now[bullet['source_id']])}” ({where})")
    return ([f"Taken out in this version: {'; '.join(removed)}."] if removed else []) \
        + ([f"Shortened in this version: {'; '.join(shortened)}."] if shortened else [])


def _added_line(title: str, count: int, replaced: Sequence[str]) -> str:
    """What "Use in this CV" did, in a sentence of `outcome.applied` — a swap names what left the CV."""
    bullets = f"{count} bullet{'s' if count != 1 else ''}, word for word"
    if not replaced:
        return f"Added “{title}” from your bullet bank ({bullets}) — no AI request."
    old = " and ".join(f"“{t}”" for t in replaced)
    return (f"Replaced {old} with “{title}” from your bullet bank ({bullets}) — {old} "
            f"{'stay' if len(replaced) > 1 else 'stays'} in your bullet bank; no AI request.")


def _with_language(outcome: dict[str, Any], resolved, run: dict[str, Any]) -> dict[str, Any]:
    """The outcome with why the CV is in its language — and, when no button decided and the comment asked for a
    language without saying which one, or talks about the language in words the app reads no request in,
    that part of it as "not done": never passed over in silence."""
    chosen = run["language"] in ("en", "de")
    unclear = None if chosen else unclear_request(run["comment"])
    vague = None if chosen or unclear else language_ish(run["comment"], resolved.language)
    undone = []
    if unclear:
        undone.append({"request": unclear[:300], "kind": "language", "source": "app", "entry_id": "", "text": "",
                       "reason": f"Your comment names both German and English, so the app could not tell which one you want. This CV is in "
                                 f"{describe_language(resolved)}.",
                       "how_to_fix": "Choose EN or DE with the language buttons — or name one language in the comment (“in German "
                                     "please”) — and regenerate."})
    if vague:
        undone.append({"request": vague[:300], "kind": "language", "source": "app", "entry_id": "", "text": "",
                       "reason": f"This talks about a language, but the app could not read it as a request for one. This CV is in "
                                 f"{describe_language(resolved)}.",
                       "how_to_fix": "If you want the other language, choose EN or DE with the language buttons (or write “in German "
                                     "please” / “in English please”) and regenerate. If you meant something else, nothing is to do."})
    return {**outcome, "not_done": [*outcome.get("not_done", []), *undone], "language": language_view(resolved)}


def _stored_layout(version: dict[str, Any] | None) -> Layout:
    """What a stored version changed in the layout; nothing when there is none or it no longer validates."""
    try:
        return Layout.parse(version["layout"]) if version else Layout()
    except ValueError:
        return Layout()

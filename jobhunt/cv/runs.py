"""RunService — CV runs in the background, persisted (DESIGN §3.11).

`start` records a queued run and hands the work to the executor; `get` is what the browser polls.
A run loads lead, Posting and Profile, calls `generate_cv`, stores the CV version (PDF under
`data/cv/<lead_id>/<n>.pdf`) and maps every failure to an error code the UI knows (DESIGN §4.1).
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

from ..ai import AIError
from ..posting import PostingError, fetch_for_lead, save_posting
from ..profile import ProfileError, load_profile
from ..store import Store
from .ats import ats_check
from .commentfacts import CommentBullet, tickable, ticked
from .compile import CompileError, Compiler
from .changes import diff_against_base
from .draft import BulletDraft, CvDraft, EntryDraft, Finding
from .edit import apply_edit
from .guard import GuardReport, check, plain
from .layout import Layout, LayoutRequest, describe, resolve
from .render import render_cv
from ..pack import make_documents
from ..prompts import LeadInfo
from .pipeline import CvRequest, Previous, generate_cv
from ..clock import local_day, stamp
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
                 facts: Callable[[], dict] = dict, strict_names: Callable[[], bool] = lambda: False,
                 default_language: Callable[[], str] = lambda: "auto",
                 default_layout: Callable[[], Layout] = Layout):
        self.default_language = default_language                       # Settings: what "Auto" means (T63)
        self.default_layout = default_layout                           # Settings: link texts and section titles (T99)
        self.fetch_posting, self.facts = fetch_posting, facts          # facts: the application facts of Settings (T34)
        self.strict_names = strict_names                               # Settings: new names are errors (T60)
        self.store, self.data_dir, self.cv_repo = store, Path(data_dir), cv_repo
        self.provider_factory, self.compiler, self.clock = provider_factory, compiler, clock
        self.executor = executor or ThreadPoolExecutor(max_workers=2, thread_name_prefix="cv-run")

    def _now(self) -> str:
        return stamp(self.clock())

    # ---- interface -----------------------------------------------------------------------
    def start(self, lead_id: int, comment: str = "", language: str = "auto", category: str | None = None,
              parent_version_id: int | None = None, *, pack: bool = False, questions: list[str] | None = None,
              stated: Sequence[str] = ()) -> int:
        """Queue a run and return its id at once. Raises UnknownLead, UnknownVersion, RunConflict, NotYourText.
        `pack` (T33): an apply-pack run — the CV if the lead has none, then the cover letter if there
        is none, then answers to the form's `questions`. `stated` (T135): the sentences the user ticked "I did
        this" — of this comment, or of an earlier text of the chain it revises; only they are facts of theirs."""
        run_id = self._create(lead_id, comment, language, category, parent_version_id, pack=pack, questions=questions, stated=stated)
        self.executor.submit(self._execute, run_id)
        return run_id

    def run_now(self, lead_id: int, comment: str = "", language: str = "auto", category: str | None = None, *,
                pack: bool = False, questions: list[str] | None = None) -> int:
        """The same run, done in the caller's thread: returns its id when it has finished (done or
        failed — read it with `get`). For work that is already in the background and must stay in
        order (the shortlist queue, T38). Raises UnknownLead, RunConflict."""
        run_id = self._create(lead_id, comment, language, category, None, pack=pack, questions=questions)
        self._execute(run_id)
        return run_id

    def _create(self, lead_id: int, comment: str, language: str, category: str | None, parent_version_id: int | None, *,
                pack: bool, questions: list[str] | None, stated: Sequence[str] = ()) -> int:
        if self.store.get_lead(lead_id) is None:
            raise UnknownLead(lead_id)
        parent = None
        if parent_version_id is not None:
            parent = self.store.get_version(parent_version_id)
            if parent is None or parent["lead_id"] != lead_id:
                raise UnknownVersion(parent_version_id)
        # T135: a tick is only ever on the user's own words — of this text or of one the chain already has
        stated = ticked(stated, [comment, *(text for text, _ in self._chain(parent))])
        run_id = self.store.create_run(lead_id, comment=comment.strip(), language=language, category=category,
                                       parent_version_id=parent_version_id, now=self._now(), pack=pack,
                                       questions=questions, stated=stated)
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
                "pack": run["pack"], "pack_result": run["pack_result"],
                "created_at": run["created_at"], "finished_at": run["finished_at"]}

    def recover(self) -> int:
        """At boot: runs a previous process left unfinished are failed as `interrupted`."""
        return self.store.fail_unfinished_runs(
            "interrupted", "JobHunt was restarted while this CV was being made — start it again.", self._now())

    # ---- layout of one CV, without the AI (T99) ---------------------------------------------
    def relayout(self, version_id: int, layout: Layout) -> int:
        """A new version of the same CV with `layout` as what this CV changes on top of the default of
        Settings (link texts, section titles) — rendered and compiled again, no AI request. Returns the new
        version's id. Raises UnknownVersion, LayoutRefused, RunConflict, ProfileError, CompileError."""
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        profile = self._profile_of(version)
        own, rejected = resolve([LayoutRequest(kind="link_label", target=target, label=label)
                                 for target, label in layout.link_labels.items()]
                                + [LayoutRequest(kind="section_title", target=title, label=new)
                                   for title, new in layout.section_titles.items()], profile)
        if rejected:
            raise LayoutRefused([r.reason for r in rejected])
        draft = CvDraft.model_validate(version["draft"])
        tex = render_cv(profile, draft, self.default_layout().merged(own))
        # what the CV prints, not what it stores: a default of Settings set after the CV was made is not in it yet
        if tex == version["tex"]:
            raise LayoutRefused(["Nothing would change: this CV already prints exactly that."])
        compiled = self.compiler.compile(tex, profile.cv_repo)
        if not compiled.ok:
            raise CompileError("The CV did not compile.", compiled.log[-2000:])
        outcome = {**version["outcome"], "applied": describe(own, profile) + _page_note(compiled.pages), "pages": compiled.pages,
                   # what the app itself refused about the layout is settled by the user's own choice; the rest stays
                   "not_done": [n_ for n_ in version["outcome"]["not_done"]
                                if not (n_.get("kind") == "layout" and n_.get("source") == "app")]}
        return self._derive(version, tex=tex, pdf=compiled.pdf or b"", layout=own.model_dump(), outcome=outcome,
                            failure="The layout could not be applied — see the server log.")

    def _derive(self, version: dict[str, Any], *, tex: str, pdf: bytes, layout: dict, outcome: dict, failure: str,
                draft: dict | None = None, guard: dict | None = None, changes: dict | None = None,
                dropped: list | None = None) -> int:
        """Store a version the app made from `version` without the AI (T99, T112): what is not given is that
        version's. Its run has an empty comment and `version` as its parent, so a feedback chain passes through."""
        lead_id = version["lead_id"]
        run_id = self._create(lead_id, "", version["language"], version["category"], version["id"], pack=False, questions=None)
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
                ats=ats.model_dump() if ats else None, layout=layout, outcome=outcome)
            self.store.update_run(run_id, status="done", stage="done", finished_at=self._now(), provider="app",
                                  model=version["model"])
            return new_id
        except Exception:
            self._fail(run_id, "internal", failure)
            raise

    def fit(self, version_id: int) -> int:
        """"Make it fit on one page" (T199): one AI request that revises this version with `FIT_REQUEST` as its
        feedback. The new version names every bullet it took out or shortened (`_since`). Returns the run's id.
        Raises UnknownVersion, RunConflict."""
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        return self.start(version["lead_id"], FIT_REQUEST, version["language"], version["category"], parent_version_id=version_id)

    # ---- bullets of the Bank into one CV, without the AI (T112) ------------------------------
    def drop_duplicate(self, version_id: int, bullet_id: str) -> int:
        """"Keep only the project" (T121): a new version of that CV without the bullet of a comment that says what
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
        if twice["kind"] == "comment":                          # T129: two comments, one fact — the user chose which one stays
            kept = twice["project_bullet_id"] if bullet_id == twice["bullet_id"] else twice["bullet_id"]
            return self.add_bullets(version_id, [], replaces=[bullet_id], forget={bullet_id: kept},
                                    note="Kept one of two bullets from your comments that said the same thing — no AI request.")
        kept = f"the project “{twice['project']}”" if twice["kind"] == "project" else "the bullet of your bank"
        return self.add_bullets(version_id, [], replaces=[bullet_id], same_as={bullet_id: twice["project_bullet_id"]},
                                note=f"Kept only {kept}: the bullet from your comment under "
                                     f"{twice['entry']} said the same and was taken out — no AI request.")

    def edit(self, version_id: int, op: dict) -> int:
        """The user's own edit of a CV version (T201; `cv.edit.apply_edit` says which): a new version of that CV with
        the edit — rendered and compiled again, no AI request, the Bank not written. What the user adds is of that CV
        only. Returns the new version's id. Raises UnknownVersion, EditRefused, RunConflict, ProfileError,
        CompileError."""
        version = self.store.get_version(version_id)
        if version is None:
            raise UnknownVersion(version_id)
        draft, note = apply_edit(CvDraft.model_validate(version["draft"]), self._profile_of(version), op)
        profile = self._profile_of({**version, "draft": draft.content()})
        layout = _stored_layout(version)
        tex = render_cv(profile, draft, self.default_layout().merged(layout))
        compiled = self.compiler.compile(tex, profile.cv_repo)
        if not compiled.ok:
            raise CompileError("The CV did not compile.", compiled.log[-2000:])
        present = {b.source_id for e in draft.entries for b in e.bullets} | {"summary"}
        before = version["changes"]
        findings = [f for f in version["guard"]["findings"]
                    if f.get("action") != "flagged" or f.get("where") in present or f.get("rule") == "structure"]
        reverted = {b["source_id"]: b["before"] for e in before["entries"] for b in e["bullets"]
                    if b["status"] == "reverted" and b["source_id"] in present}
        changes = diff_against_base(profile, draft, version["dropped"], reverted,
                                    from_comment={b["source_id"] for e in before["entries"] for b in e["bullets"] if b.get("from_comment")})
        outcome = {**version["outcome"], "applied": [note, *_page_note(compiled.pages)], "pages": compiled.pages,
                   "proposed": [{**p, "used": p["bullet_id"] in present} for p in version["outcome"]["proposed"]]}
        return self._derive(version, tex=tex, pdf=compiled.pdf or b"", layout=layout.model_dump(), outcome=outcome,
                            draft=draft.content(), guard={"findings": findings}, changes=changes.model_dump(),
                            failure="The edit could not be made — see the server log.")

    def add_bullets(self, version_id: int, bullet_ids: list[str], replaces: list[str] | tuple = (), *,
                    same_as: dict[str, str] | None = None, forget: dict[str, str] | None = None, note: str = "",
                    replace_entries: Sequence[str] = ()) -> int:
        """"Use in this CV": a new version of that CV with these Bank bullets added to it — word for word, in
        their entry (a new project entry after the last one of its section) — and the bullets `replaces` taken
        out (a fact of a comment that was moved into the project). The fact-guard checks the result. Nothing is
        dropped to keep one page (T199): a longer CV says how many pages it has. `replace_entries` (T196): project entries of that CV the new project takes the place of — they leave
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
        headings = {e.entry_id for e in draft.entries if not e.bullets}        # T201: an entry that is a heading only stays one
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
        keywords = (self.store.latest_analysis(version["lead_id"]) or {}).get("keywords", [])
        report = check(draft, profile, {k.casefold() for k in keywords}, strict_names=self.strict_names())
        if report.errors:
            raise EntryRefused("With this project the CV no longer passes the fact check ("
                               + "; ".join(dict.fromkeys(f.message for f in report.errors[:2]))
                               + ") — regenerate the CV instead: the project is in your bank now.")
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
                   # … and one of two facts of comments that said the same is the other one from now on (T129)
                   "added": {**version["outcome"].get("added", {}), **forgotten},
                   # a request to find or add projects — and the AI's "none could be added" (T198) — is settled by
                   # the project the user added themselves
                   "not_done": [n_ for n_ in version["outcome"]["not_done"] if not (new and project_note(n_))]}
        return self._derive(version, tex=tex, pdf=compiled.pdf or b"", layout=layout.model_dump(), outcome=outcome,
                            draft=draft.content(), guard=GuardReport(findings=[Finding.model_validate(f) for f in findings]).model_dump(),
                            changes=changes.model_dump(),
                            failure="The project could not be put into the CV — see the server log.")

    def _profile_of(self, version: dict[str, Any]):
        """The Profile a stored version is rendered with: the Bank as it is now, plus the facts of its comments
        that are not in the Bank (yet)."""
        profile = load_profile(self.cv_repo(), version["category"])
        return profile.with_bullets([(p["entry_id"], p["text"]) for p in version["outcome"]["proposed"]
                                     if p.get("added_as") not in profile.bullets or p["bullet_id"] in
                                     {b["source_id"] for e in version["draft"]["entries"] for b in e["bullets"]}]
                                    ).with_cv(version["draft"])          # T200: … and what this CV has of its own

    # ---- the job -------------------------------------------------------------------------
    def _chain(self, version: dict[str, Any] | None) -> list[tuple[str, list[str]]]:
        """(the text, what of it was ticked "I did this") of every link of a chain — the first version's Comment
        first, `version`'s Feedback last. A version made without a comment (a layout change, T99) is a link too."""
        links: list[tuple[str, list[str]]] = []
        for _ in range(50):                                   # walk to the first version of the chain
            if version is None:
                break
            links.insert(0, (version["comment"] or "", version.get("stated") or []))
            if version["parent_version_id"] is None:
                break
            version = self.store.get_version(version["parent_version_id"])
        return links

    def said(self, version: dict[str, Any]) -> list[dict]:
        """The sentences of a version's comments (the whole chain) as they can be ticked: [{text, hint, hint_text,
        ticked}] — for "tick afterwards and run again"."""
        chain = self._chain(version)
        texts = [text for text, _ in chain]                  # a tick may be on an earlier text of the chain ("tick afterwards")
        done = set(ticked([s for _, stated in chain for s in stated], texts, stored=True))
        seen, out = set(), []
        for text, _ in chain:
            for item in tickable(text):
                if item["text"] not in seen:
                    seen.add(item["text"])
                    out.append({**item, "ticked": item["text"] in done})
        return out

    def _previous(self, run: dict[str, Any]) -> tuple[str, Previous | None, list[str]]:
        """(the Comment, the version to revise, every sentence of the chain the user ticked "I did this"). On a
        regenerate the run's text is Feedback: the chain is every Feedback since the first version, and the first
        run's Comment stays the Comment."""
        if run["parent_version_id"] is None:
            return run["comment"], None, list(run["stated"])
        parent = self.store.get_version(run["parent_version_id"])
        chain = self._chain(parent)
        comment = chain[0][0] if chain else ""
        feedback = [text for text, _ in chain[1:]] + [run["comment"]]
        # a tick stored under an older rule (any stretch of the text) is checked again: what is no piece is no fact (review 17)
        texts = [text for text, _ in chain] + [run["comment"]]
        stated = ticked(list(dict.fromkeys([s for _, ticks in chain for s in ticks] + list(run["stated"]))), texts, stored=True)
        previous = Previous(draft=CvDraft.model_validate(parent["draft"]), feedback=[f for f in feedback if f],
                            findings=[Finding.model_validate(f) for f in parent["guard"]["findings"]])
        return comment, previous, stated

    def _execute(self, run_id: int) -> None:
        store = self.store
        try:
            run = store.get_run(run_id)
            store.update_run(run_id, status="running", stage="preparing")
            lead = store.get_lead(run["lead_id"])
            posting = store.get_posting(lead["id"]) or self._try_fetch(lead)
            category = run["category"] or lead["category"]
            profile = load_profile(self.cv_repo(), category)
            provider = self.provider_factory()
            store.update_run(run_id, provider=provider.name, model=getattr(provider, "model", None))
            info = LeadInfo(company=lead["company"], title=lead["title"], label=lead["label"],
                            location=lead["location"], url=lead["url"])
            posting_text = posting["text"] if posting else None
            # One language for everything this run writes (T63): resolved here, after the posting is known — the
            # AI is sent "en" or "de", never "auto". A regenerate stays in the language of the version it revises.
            parent = store.get_version(run["parent_version_id"]) if run["parent_version_id"] else None
            keep_cv = run["pack"] and store.next_version_n(lead["id"]) > 1      # a pack makes only what is missing
            versions = store.list_versions(lead["id"]) if keep_cv else []       # T70: its documents follow the CV it keeps
            resolved = for_lead(lead, posting, self.default_language(), run["language"], comment=run["comment"],
                                previous=parent["language"] if parent else None,
                                cv_language=versions[-1]["language"] if versions else None)
            language = resolved.language
            model = getattr(provider, "model", None)
            pack_result = None
            if not keep_cv:
                comment, previous, stated = self._previous(run)
                # T99: the layout of this job's CV stays — of the version revised, else of the job's newest one
                existing = store.list_versions(lead["id"])
                layout_from = parent or (store.get_version(existing[-1]["id"]) if existing else None)
                # T101 / T102: on a regenerate the facts of earlier comments (not in the Bank yet) and what was left undone
                carried = [CommentBullet(bullet_id=p["bullet_id"], entry_id=p["entry_id"], text=p["text"])
                           for p in (parent["outcome"]["proposed"] if parent else [])
                           if p["bullet_id"] not in profile.bullets and p.get("added_as") not in profile.bullets]
                before = parent["outcome"] if parent else {}
                added = {**before.get("added", {}), **{p["bullet_id"]: p["added_as"] for p in before.get("proposed", []) if p.get("added_as")}}
                request = CvRequest(
                    added=added, lead=info, posting_text=posting_text, category=category, comment=comment, stated=stated,
                    language=language, previous=previous,
                    keywords=(store.latest_analysis(lead["id"]) or {}).get("keywords", []),
                    strict_names=self.strict_names(), default_layout=self.default_layout(),
                    own_layout=_stored_layout(layout_from), comment_bullets=carried,
                    previous_not_done=[f"{n_['request']} — {n_['reason']}" for n_ in (parent["outcome"]["not_done"] if parent else [])])
                result = generate_cv(request, profile=profile, provider=provider, compiler=self.compiler,
                                     on_stage=lambda stage: store.update_run(run_id, stage=stage))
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
                    guard=result.guard.model_dump(), changes=result.changes.model_dump(),
                    dropped=result.dropped_for_fit, model=result.model, fallback_used=result.fallback_used,
                    now=self._now(), ats=result.ats.model_dump() if result.ats else None,
                    layout=result.layout.model_dump(),
                    outcome=_with_language({**outcome, "pages": result.pages, "applied": [
                        *outcome["applied"], *(_since(parent["draft"], result.draft.content(), title_of) if parent else []),
                        *_page_note(result.pages)]}, resolved, run))
                if result.ats is not None and not result.ats.ok:      # the CV is kept: the user decides, but must see it
                    log.warning("CV v%s of lead %s is not ATS-readable: %s", n, lead["id"],
                                "; ".join(f"{f.rule}: {f.excerpt or f.message}" for f in result.ats.findings[:5]))
                model = result.model
            if run["pack"]:
                pack_result = {"cv": "kept" if keep_cv else "made", **make_documents(
                    lead, info, posting_text, profile, provider, store=store, now=self._now, comment=run["comment"],
                    stated=run["stated"],
                    language=language, questions=run["pack_questions"] or [], facts=self.facts(),
                    on_stage=lambda stage: store.update_run(run_id, stage=stage), strict_names=self.strict_names(),
                    today=local_day(self.clock()))}
                store.update_run(run_id, pack_result=pack_result)
            store.update_run(run_id, status="done", stage="done", finished_at=self._now(), model=model)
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
                            meta=getattr(found, "meta", None))

    def _fail(self, run_id: int, code: str, message: str) -> None:
        self.store.update_run(run_id, status="failed", error_code=code, error_message=message,
                              finished_at=self._now())


def _short(text: str, limit: int = 90) -> str:
    text = " ".join(plain(text).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + " …"


def _page_note(pages: int) -> list[str]:
    """T199: nothing is cut to fit — a version that is longer than a page says so."""
    return [f"The CV is {pages} pages long now — nothing was cut. “Make it fit on one page” shortens it (one AI request), "
            "or take out what you do not need under “Edit this CV”."] if pages > 1 else []


FIT_REQUEST = ("Make it fit on one page. Shorten bullets and take out the least important ones until the CV is one page long. "
               "Change nothing else.")


def _since(parent: dict, draft: dict, title_of: Callable[[str], str]) -> list[str]:
    """What a revision took out or shortened, bullet by bullet, against the version it revised — in sentences of
    `outcome.applied` (T199): nothing leaves a CV without being named."""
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
    """What "Use in this CV" did, in a sentence of `outcome.applied` — a swap names what left the CV (T196)."""
    bullets = f"{count} bullet{'s' if count != 1 else ''}, word for word"
    if not replaced:
        return f"Added “{title}” from your bullet bank ({bullets}) — no AI request."
    old = " and ".join(f"“{t}”" for t in replaced)
    return (f"Replaced {old} with “{title}” from your bullet bank ({bullets}) — {old} "
            f"{'stay' if len(replaced) > 1 else 'stays'} in your bullet bank; no AI request.")


def _with_language(outcome: dict[str, Any], resolved, run: dict[str, Any]) -> dict[str, Any]:
    """The outcome with why the CV is in its language — and, when no button decided and the comment asked for a
    language without saying which one (T120), or talks about the language in words the app reads no request in
    (T137), that part of it as "not done": never passed over in silence."""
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

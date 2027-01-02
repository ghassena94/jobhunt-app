"""Past projects — every project the candidate already has written up, ready for the CV of another job.

`collect` reads them from the three places they are in: the project entries of the bullet bank, the projects any stored
CV version prints (also those of one CV only) and the written drafts of every job. One project is one row, however
many names and wordings it had: they belong together when they share the Bank entry, the CV entry, the title, a bullet
or the address of the project. Two entries of the Bank are one project only when they name the same address.

Nothing is stored: the list is read again every time, the most recently used first. Which of them a CV prints, the AI
chooses when it writes the CV (`cv.newproject`); the candidate's ticks (`picks`) are printed as they are."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

from .cv.chosen import Pick
from .language import detect
from .profile import normalise_text, read_bank
from .words import slug


class UnknownWording(LookupError):
    """No Past project has this wording (any more)."""


class TickedTwice(ValueError):
    """One project was ticked with two wordings."""


@dataclass
class Wording:
    """One way the project was written."""

    source: str                 # "bank" | "cv" | "draft"
    title: str
    right: str
    line2_left: str
    line2_right: str
    bullets: list[str]
    language: str
    date: str = ""              # "" for the Bank, which has no dates
    job: str = ""               # "Company — title" of the job it was written for
    entry_id: str = ""          # the entry it stands in: of the Bank, or "cv-…"

    @property
    def id(self) -> str:
        text = "\n".join([self.title, self.right, self.line2_left, self.line2_right, *self.bullets])
        return hashlib.sha1(text.encode()).hexdigest()[:16]


@dataclass
class PastProject:
    wordings: list[Wording]                     # newest first
    entry_id: str = ""                          # its entry of the Bank, "" when it is not there
    aliases: list[str] = field(default_factory=list)    # every entry id it ever had, in the Bank or in a CV
    title: str = ""


def _address(text: str) -> str:
    """The address of a project ("github.com/me/project") — one that names a repository, not only a site or a person."""
    out = re.sub(r"^https?://(?:www\.)?", "", (text or "").strip().casefold()).rstrip("/")
    out = re.sub(r"\.git$", "", out)
    return out if out.count("/") >= 2 else ""


def _job(row: dict) -> str:
    return " — ".join(p for p in (row.get("company"), row.get("job_title")) if p)


def _wordings(store, bank_entries) -> list[tuple[Wording, set[str]]]:
    """Every wording there is with the keys that say which project it is of."""
    found: list[tuple[Wording, set[str]]] = []

    def add(wording: Wording, *keys: str) -> None:
        wording.bullets = [b for b in wording.bullets if b.strip()]
        if not wording.bullets or not wording.title.strip():
            return
        title = slug(wording.title)
        own = {f"title:{title}"} if title else set()
        own |= {f"link:{a}" for a in [_address(wording.line2_left)] if a}
        own |= {f"bullet:{normalise_text(b)}" for b in wording.bullets}
        found.append((wording, own | {k for k in keys if k}))

    headings = {}
    for e in bank_entries:
        headings[e.id] = (e.title, e.right, e.line2_left, e.line2_right)
        texts = [b.text for b in e.bullets if not b.alternative]
        add(Wording("bank", *headings[e.id], texts, detect(" ".join(texts)) or "en", entry_id=e.id), f"entry:{e.id}")
    drafts = store.all_project_drafts()
    for draft in drafts:
        project, written = draft.get("project") or {}, draft.get("written") or {}
        entry_id = written.get("entry_id", "") if written.get("target") == "entry" else ""
        head = (project.get("title", ""), project.get("subtitle", ""), project.get("link", ""), "")
        if entry_id:
            headings.setdefault(entry_id, head)            # an entry that has left the Bank since
        texts = list(project.get("bullets") or [])
        add(Wording("draft", *head, texts, detect(" ".join(texts)) or "en", draft["updated_at"], _job(draft), entry_id),
            entry_id and f"entry:{entry_id}")
    for version in store.all_version_drafts():
        content = version["draft"]
        own = {c["entry_id"]: c for c in content.get("cv_entries") or []}
        for entry in content.get("entries", []):
            entry_id, made = entry["entry_id"], own.get(entry["entry_id"])
            if made is not None and made["section"] == "projects":
                head = (made["title"], made["right"], made["line2_left"], made["line2_right"])
            elif made is None and entry_id in headings:
                head = headings[entry_id]
            else:
                continue                                    # a degree, a job, or a project nothing knows the heading of
            add(Wording("cv", *head, [b["text"] for b in entry["bullets"]], version["language"], version["created_at"],
                        _job(version), entry_id), f"entry:{entry_id}")
    return found


def _fullest(wording: Wording, others: Sequence[Wording]) -> Wording:
    """A CV that printed two of three bullets is no wording of its own: the one with all three stands for it, so that
    a bullet left out once is still offered the next time."""
    mine = set(wording.bullets)
    fuller = [w for w in others if w.title == wording.title and w.language == wording.language and mine < set(w.bullets)]
    return max(fuller, key=lambda w: (len(w.bullets), w.date), default=wording)


def collect(store, cv_repo: Path) -> list[PastProject]:
    """Every Past project, the most recently used first. Raises ProfileError when the Bank can not be read."""
    entries = [e for e in read_bank(cv_repo).entries if e.section == "projects"]
    in_bank = {e.id: e for e in entries}
    found = _wordings(store, entries)
    parent = list(range(len(found)))
    has_bank = {i for i, (w, _) in enumerate(found) if w.source == "bank"}

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    # the surest sign first: an entry id, then the address, the title, a bullet
    by_key: dict[str, list[int]] = {}
    for i, (_, keys) in enumerate(found):
        for key in keys:
            by_key.setdefault(key, []).append(i)
    for kind in ("entry:", "link:", "title:", "bullet:"):
        for key in sorted(k for k in by_key if k.startswith(kind)):
            for other in by_key[key][1:]:
                a, b = root(by_key[key][0]), root(other)
                if a == b or (a in has_bank and b in has_bank and kind != "link:"):
                    continue
                parent[b] = a
                if b in has_bank:
                    has_bank.add(a)
    groups: dict[int, list[Wording]] = {}
    for i, (wording, _) in enumerate(found):
        groups.setdefault(root(i), []).append(wording)

    projects = []
    for wordings in groups.values():
        banked = [in_bank[w.entry_id] for w in wordings if w.source == "bank"]
        entry = banked[0] if banked else None
        newest: dict[str, Wording] = {}
        for w in sorted(wordings, key=lambda w: w.date, reverse=True):
            w = _fullest(w, wordings)
            newest.setdefault(w.id, w)
        listed = list(newest.values())
        aliases = list(dict.fromkeys(w.entry_id for w in wordings if w.entry_id))
        projects.append(PastProject(listed, entry.id if entry is not None else "", aliases,
                                    entry.title if entry is not None else listed[0].title))
    return sorted(projects, key=lambda p: (p.wordings[0].date, p.title), reverse=True)


# ---- what was ticked --------------------------------------------------------------------------------------

def picks(projects: Sequence[PastProject], ticked: Sequence[tuple[str, Sequence[int]]]) -> list[Pick]:
    """What was ticked — (id of a wording, positions of its bullets) — in the order it was ticked. Raises
    UnknownWording, TickedTwice."""
    home = {w.id: n for n, project in enumerate(projects) for w in project.wordings}
    of = [home.get(wording_id) for wording_id, _ in ticked]
    if None not in of and len(set(of)) != len(of):
        raise TickedTwice()
    return [_pick(projects, wording_id, bullets) for wording_id, bullets in ticked]


def _pick(projects: Sequence[PastProject], wording_id: str, bullets: Sequence[int]) -> Pick:
    for project in projects:
        wording = next((w for w in project.wordings if w.id == wording_id), None)
        if wording is None:
            continue
        wanted = sorted(set(bullets))
        if not wanted or wanted[0] < 0 or wanted[-1] >= len(wording.bullets):
            raise UnknownWording(wording_id)
        banked = {w.entry_id for w in project.wordings if w.source == "bank"}
        return Pick(entry_id=wording.entry_id if wording.entry_id in banked else project.entry_id, aliases=project.aliases, title=wording.title, right=wording.right, line2_left=wording.line2_left,
                    line2_right=wording.line2_right, bullets=[wording.bullets[i] for i in wanted],
                    language=wording.language)
    raise UnknownWording(wording_id)

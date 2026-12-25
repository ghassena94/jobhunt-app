"""Past projects — every project the candidate already has written up, ready for the CV of another job.

`collect` reads them from the three places they are in: the project entries of the bullet bank, the projects any stored
CV version prints (also those of one CV only) and the written drafts of every job. One project is one row, however
many names and wordings it had: they belong together when they share the Bank entry, the CV entry, the title, a bullet
or the address of the project. Two entries of the Bank are one project only when they name the same address.

`rank` puts first what shares the most words with a posting, German or English, and says which words. No AI, nothing
is stored: the list is read again every time. Project ideas nobody has written up are no Past projects; `open_ideas`
lists them apart."""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from .bilingual import match
from .cv.chosen import Pick, reads_planned, without_mark
from .cv.commentfacts import _FUNCTION, NEUTRAL_VERBS
from .cv.plaintext import plain
from .language import detect
from .profile import normalise_text, planned, read_bank
from .words import WordSet, german_stem, norm_word, slug, text_words, tokens

MAX_MATCHES = 10                # words shown per project
NAME_WEIGHT = 3.0               # a tool or a name says more than a plain word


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
    unbuilt: bool = False       # written from an idea, without a word of the candidate that it was built

    @property
    def id(self) -> str:
        text = "\n".join([self.title, self.right, self.line2_left, self.line2_right, *self.bullets])
        return hashlib.sha1(text.encode()).hexdigest()[:16]

    @property
    def planned(self) -> bool:
        return self.unbuilt or reads_planned(self.title, self.right, self.line2_left, self.bullets)


@dataclass
class PastProject:
    wordings: list[Wording]                     # newest first
    entry_id: str = ""                          # its entry of the Bank, "" when it is not there
    aliases: list[str] = field(default_factory=list)    # every entry id it ever had, in the Bank or in a CV
    title: str = ""
    planned: bool = False
    matches: list[str] = field(default_factory=list)
    score: float = 0.0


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
        title = slug(without_mark(wording.title))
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
        add(Wording("draft", *head, texts, detect(" ".join(texts)) or "en", draft["updated_at"], _job(draft), entry_id,
                    unbuilt=draft.get("source") == "idea" and not (draft.get("said") or "").strip()),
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
        is_planned = all(map(planned, banked)) if banked else listed[0].planned
        if not is_planned:                                  # built since: what said "not yet built" is out of date
            listed = [w for w in listed if not w.planned] or listed
        aliases = list(dict.fromkeys(w.entry_id for w in wordings if w.entry_id))
        projects.append(PastProject(listed, entry.id if entry is not None else "", aliases,
                                    without_mark(entry.title if entry is not None else listed[0].title), is_planned))
    return sorted(projects, key=lambda p: (p.wordings[0].date, p.title), reverse=True)


# ---- which of them fit a posting -----------------------------------------------------------------------

# words of nearly every posting and nearly every project: sharing them says nothing
_PLAIN = frozenset(german_stem(norm_word(w)) for w in (*NEUTRAL_VERBS, *"""planned designed used using work working team teams project projects
projekt projekte student students university support system systems tool tools solution solutions development experience knowledge skills
daily data-driven real different various several short small large first public user users customer customers company job role tasks task
result results report summary change changes quality high good best time open per each every each own plus step steps built build
aufgaben kenntnisse erfahrung unternehmen kunden arbeiten bereich studium universität berlin germany deutschland english german
englisch deutsch application applications anwendung anwendungen app process processes prozess prozesse set simple free year month""".split()))


def _parts(token: str) -> list[str]:
    """"Monitor/CloudWatch" is two words; "CI/CD", "A/B" and "KI-Agenten" stay one."""
    parts = [p for p in re.split(r"[/-]", token) if p]
    return parts if len(parts) > 1 and all(len(p) > 2 for p in parts) else [token]


def _terms(headings: Iterable[str], texts: Iterable[str], language: str) -> dict[str, tuple[str, bool]]:
    """The words a project can be found by: stem → (as written, is it a name or a tool?). A capital makes a name only
    inside an English sentence: a title and every German noun have one anyway."""
    out: dict[str, tuple[str, bool]] = {}
    for in_text, text in [*((False, t) for t in headings), *((True, t) for t in texts)]:
        for n, token in enumerate(tokens(plain(text))):
            for part in _parts(token):
                low = part.casefold()
                stem = german_stem(norm_word(low))
                name = bool(re.search(r"[A-Z].*[A-Z]|\d|[+#]|\w\.\w", part)) \
                    or (in_text and language == "en" and n > 0 and part[:1].isupper())
                if low in _FUNCTION or stem in _PLAIN or low in _PLAIN or not re.search(r"[^\W\d_]", part):
                    continue
                if len(part) < 2 or (len(part) < 5 and not name):
                    continue
                if stem not in out or (name and not out[stem][1]):
                    out[stem] = (part, name)
    return out


Terms = dict[str, tuple[str, bool]]


def _scored(items: Sequence[Sequence[Terms]], wanted: str) -> list[tuple[float, list[str]]]:
    """Per item (a project: the terms of each of its wordings) how much of it `wanted` asks for. The best wording
    counts, so that a project written ten times is not ten times as fitting; a word many items have counts less."""
    asked = WordSet(text_words(wanted), [wanted])
    stems = [{stem for terms in item for stem in terms} for item in items]
    hits: dict[str, bool] = {}
    for item in items:
        for terms in item:
            for stem, (word, _) in terms.items():
                if stem not in hits:
                    hits[stem] = match(word, asked)[0] is not None
    rarity = {stem: 1 + math.log(len(items) / sum(stem in s for s in stems)) for stem, hit in hits.items() if hit}
    out = []
    for item in items:
        best: tuple[float, list[str]] = (0.0, [])
        for terms in item:
            found = sorted(((NAME_WEIGHT if name else 1.0) * rarity[stem], word) for stem, (word, name) in terms.items() if hits[stem])
            score = round(sum(weight for weight, _ in found), 2)
            if score > best[0]:
                best = (score, [word for _, word in reversed(found)][:MAX_MATCHES])
        out.append(best)
    return out


def rank(projects: Sequence[PastProject], wanted: str) -> list[PastProject]:
    """The projects, the best match with `wanted` (a posting, or a job title) first; equal ones keep their order."""
    for project, (score, words) in zip(projects, _scored(
            [[_terms([without_mark(w.title), without_mark(w.right)], w.bullets, w.language) for w in p.wordings] for p in projects], wanted)):
        project.score, project.matches = score, words
    return sorted(projects, key=lambda p: -p.score)


def open_ideas(store, projects: Sequence[PastProject], wanted: str, lead_id: int) -> list[dict]:
    """The ideas of the other jobs that nobody has written up, best match first — things to build, nothing to add."""
    titles = {slug(without_mark(w.title)) for p in projects for w in p.wordings}
    started = {d["idea_id"] for d in store.all_project_drafts() if d.get("idea_id")}
    ideas = [i for i in store.all_project_ideas()
             if i["lead_id"] != lead_id and i["id"] not in started and slug(i.get("title", "")) not in titles]
    scored = _scored([[_terms([i.get("title", "")], [i.get("what_to_build", ""), "Tools: " + ", ".join(i.get("tools") or [])], "en")]
                      for i in ideas], wanted)
    out = [{"id": i["id"], "lead_id": i["lead_id"], "title": i.get("title", ""), "what_to_build": i.get("what_to_build", ""),
            "effort_hours": i.get("effort_hours"), "job": _job(i), "matches": words, "score": score}
           for i, (score, words) in zip(ideas, scored)]
    return sorted(out, key=lambda i: -i["score"])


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
                    language=wording.language, planned=project.planned)
    raise UnknownWording(wording_id)


_NOT_BUILT = re.compile(r"\s*[;,(–—-]*\s*(?:not\s+yet\s+built|not\s+built\s+yet|yet\s+to\s+be\s+built|noch\s+nicht\s+(?:gebaut|umgesetzt))\)?",
                        re.IGNORECASE)


def as_built(project: PastProject) -> dict:
    """Where "Mark as built" starts: the project's text without what says it is planned — for the candidate to
    correct before anything is written."""
    w = next((w for w in project.wordings if w.source == "bank"), project.wordings[0])
    return {"title": project.title, "right": without_mark(w.right), "link": w.line2_left,
            "bullets": [re.sub(r"^Planned\b", "Built", _NOT_BUILT.sub("", b)) for b in w.bullets]}

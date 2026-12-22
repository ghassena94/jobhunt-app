"""Lead import (DESIGN §4.3): lead lists → Store, idempotent, duplicates merged by key."""
from __future__ import annotations

import functools
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time as dtime, timezone
from pathlib import Path

from ..store import Store
from .markdown import (TRACKER_HEADER, LeadRow, alerts_updated, clean_url, lead_keys, parse_lead_list,
                       parse_tracker_line, render_app_list, split_tracker, tracker_cell, tracker_key, tracker_line)
from ..clock import stamp

# The lists the app reads. T202: `job_leads.md` ("berlin") and `job_leads_remote.md` ("remote") are retired — they
# were filled once by a manual search and never updated, so they are no longer read. The leads they brought stay in
# the store as they are (`_keep_unread`), and a lead that came from one of them is never marked gone for it.
LIST_FILES = {"app": "job_leads_app.md", "alerts": "job_leads_alerts.md"}
RETIRED_FILES = {"berlin": "job_leads.md", "remote": "job_leads_remote.md"}
# Precedence order: scalar fields of a merged lead come from the first list that has the job.
PRECEDENCE = ("app", "berlin", "remote", "alerts")


# One at a time (review 2): an import reads the lists, decides what is new or gone and rewrites nothing
# half-way; saving a CV or changing an application reads tracker.md, changes the store and writes the
# file back through one temporary file. The start-up pull-then-import runs in the background while the
# user already clicks, so these must not interleave. Re-entrant: adding a job imports, saving exports.
REPO_LOCK = threading.RLock()


def one_at_a_time(fn):
    """The function runs alone among everything that reads or writes the CV repo's lists and tracker."""
    @functools.wraps(fn)
    def alone(*args, **kwargs):
        with REPO_LOCK:
            return fn(*args, **kwargs)
    return alone


@dataclass
class ListStats:
    rows: int = 0
    new: int = 0
    merged: int = 0
    gone: int = 0


@dataclass
class ImportStats:
    lists: dict[str, ListStats] = field(default_factory=dict)
    alerts_updated: str | None = None
    duration_ms: int = 0
    tracker: dict = field(default_factory=lambda: {"rows": 0, "new_leads": 0})

    @property
    def new(self) -> int:
        return sum(s.new for s in self.lists.values())

    def to_dict(self) -> dict:
        return {"lists": {name: asdict(s) for name, s in self.lists.items()}, "new": self.new,
                "alerts_updated": self.alerts_updated, "duration_ms": self.duration_ms, "tracker": self.tracker}


def _group(rows: list[LeadRow]) -> list[list[LeadRow]]:
    """Rows sharing any dedupe key (transitively) describe one job."""
    parent = list(range(len(rows)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict[str, int] = {}
    for i, row in enumerate(rows):
        for key in row.keys:
            if key in owner:
                a, b = find(owner[key]), find(i)
                parent[max(a, b)] = min(a, b)
            else:
                owner[key] = i
    groups: dict[int, list[LeadRow]] = {}
    for i, row in enumerate(rows):
        groups.setdefault(find(i), []).append(row)
    return list(groups.values())


def _drop_ambiguous_keys(rows: list[LeadRow]) -> set[str]:
    """Each list is already free of duplicates, so a key carried by two rows of one list (a search
    page, a careers landing page, a generic "Werkstudent (m/w/d)" title) cannot identify a job.
    Such keys are removed from every row and returned. Rows left without any key keep their
    company+title key, so truly indistinguishable rows still collapse into one lead."""
    counts: dict[tuple[str, str], int] = {}
    for row in rows:
        for key in row.keys:
            counts[(row.list, key)] = counts.get((row.list, key), 0) + 1
    ambiguous = {key for (_, key), n in counts.items() if n > 1}
    for row in rows:
        kept = row.keys - ambiguous
        row.keys = kept or {k for k in row.keys if k.startswith("ct:")} or row.keys
    return ambiguous - set().union(*(r.keys for r in rows)) if rows else set()


def _merge(group: list[LeadRow]) -> dict:
    """One lead from the rows of a group; `group` is in precedence order."""
    def first(attr: str):
        return next((getattr(r, attr) for r in group if getattr(r, attr)), getattr(group[0], attr))

    primary = group[0]
    platforms, seen = [], set()
    for row in group:
        for p in row.platforms:
            if p["url"] not in seen:
                seen.add(p["url"])
                platforms.append(p)
    from_remote_list = next((r.remote for r in group if r.list == "remote"), "")
    return {
        "company": primary.company, "title": primary.title, "url": first("url"),
        "category": primary.category, "fit": first("fit"), "label": first("label"),
        "location": first("location"), "listing_status": first("listing_status"),
        "posted_date": primary.posted_date, "date_approx": primary.date_approx,
        "remote": from_remote_list or first("remote"),
        "platforms": platforms,
        "origins": [{"list": r.list, "num": r.num} for r in group],
        "seen_dates": sorted({r.posted_date for r in group if r.posted_date}),     # for the history, not stored on the lead
    }


_FIRST_OF_GROUP = ("company", "title", "category", "posted_date", "date_approx")      # as `_merge`: the primary row's
_FIRST_FILLED = ("url", "fit", "label", "location", "listing_status", "remote")      # as `_merge`: the first row that has it


def _keep_unread(lead: dict, old: dict | None, lists) -> dict:
    """`lead` (merged from the rows read now) with what the stored lead `old` got from a list this import does not
    read (T202: the retired lists): those origins stay, and so do their fields and links wherever that list comes
    before the lists read now — exactly what the merge gave while the list was still read."""
    kept = [o for o in (old or {}).get("origins", []) if o["list"] in PRECEDENCE and o["list"] not in lists]
    if not kept:
        return lead
    origins = sorted(kept + lead["origins"], key=lambda o: PRECEDENCE.index(o["list"]))
    first, second = (old, lead) if origins[0] in kept else (lead, old)
    platforms = list(first["platforms"])
    platforms += [p for p in second["platforms"] if all(p["url"] != q["url"] for q in platforms)]
    return {**lead, **{f: first[f] for f in _FIRST_OF_GROUP}, **{f: first[f] or second[f] for f in _FIRST_FILLED},
            "origins": origins, "platforms": platforms}


@one_at_a_time
def import_all(cv_repo: Path, store: Store, today: date, *, now: str | None = None,
               pulled: bool = False, lists: dict[str, str] | None = None) -> ImportStats:
    """Read the lead lists of the CV repo (`lists`: name → file, by default LIST_FILES) into the store. Safe to
    run any number of times."""
    started = time.monotonic()
    now = now or stamp(datetime.combine(today, dtime(), tzinfo=timezone.utc))
    lists = LIST_FILES if lists is None else lists
    stats = ImportStats(lists={name: ListStats() for name in PRECEDENCE if name in lists and name != "app"})
    rows: list[LeadRow] = []
    for name in (n for n in PRECEDENCE if n in lists):
        path = Path(cv_repo) / "application_cvs" / lists[name]
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        parsed = parse_lead_list(text, name)
        stats.lists.setdefault(name, ListStats()).rows = len(parsed)
        if name == "alerts":
            stats.alerts_updated = alerts_updated(text)
        rows.extend(parsed)                       # precedence order is kept: lists are read in order

    store.forget_keys(_drop_ambiguous_keys(rows))
    seen_ids: list[int] = []
    for group in _group(rows):
        keys = set().union(*(r.keys for r in group))
        lead_id, created = store.upsert_lead(_keep_unread(_merge(group), store.imported_lead(keys), lists), keys, now)
        seen_ids.append(lead_id)
        if created:
            stats.lists[group[0].list].new += 1
        for row in group[1:]:
            stats.lists[row.list].merged += 1
    for lead in store.mark_gone(seen_ids, lists, now, keep=set(PRECEDENCE) - set(lists)):
        first_list = next(o["list"] for o in lead["origins"] if o["list"] in lists)
        stats.lists.setdefault(first_list, ListStats()).gone += 1

    stats.tracker = import_tracker(cv_repo, store, now)
    stats.duration_ms = int((time.monotonic() - started) * 1000)
    store.record_import(now, pulled, stats.to_dict())
    return stats


# ---- jobs added in the app (job_leads_app.md) -----------------------------------------------------

def _app_list_path(cv_repo: Path) -> Path:
    return Path(cv_repo) / "application_cvs" / LIST_FILES["app"]


def _write_app_list(cv_repo: Path, rows: list[LeadRow]) -> None:
    path = _app_list_path(cv_repo)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(render_app_list(rows), encoding="utf-8")
    tmp.replace(path)


@one_at_a_time
def add_manual_lead(cv_repo: Path, store: Store, *, company: str, title: str, category: str, url: str = "",
                    location: str = "", label: str = "", fit: str = "", today: date,
                    now: str | None = None) -> tuple[int, bool]:
    """Add a job by hand: one row in job_leads_app.md, then the normal import — so a job that is
    already a lead (same link, or same company and title) merges into it instead of appearing twice.
    Returns (lead id, created). Raises ValueError for an empty company/title, an unknown category
    or a link that is not http(s)."""
    company, title = tracker_cell(company), tracker_cell(title)
    if not company or not title:
        raise ValueError("company and title are required")
    if category not in CATEGORIES:
        raise ValueError(f"unknown category '{category}'")
    url = clean_url(url)
    path = _app_list_path(cv_repo)
    rows = parse_lead_list(path.read_text(encoding="utf-8"), "app") if path.exists() else []
    keys = lead_keys(company, title, [url])
    known_before = {lead_id for lead_id in (store.find_lead_by_key(k) for k in keys) if lead_id is not None}
    row = next((r for r in rows if r.keys & keys), None)
    if row is None:
        row = LeadRow(list="app", num=max((r.num for r in rows), default=0) + 1, category=category, company=company,
                      title=title, url=url, fit=tracker_cell(fit), label=tracker_cell(label),
                      location=tracker_cell(location), listing_status="listed", posted_date=today.isoformat(),
                      date_approx=True, remote="", platforms=[{"name": "Link", "url": url}] if url else [], keys=keys)
        _write_app_list(cv_repo, rows + [row])
    import_all(cv_repo, store, today, now=now)
    lead = next(l for l in store.list_leads(include_gone=True)
                if {"list": "app", "num": row.num} in l["origins"])
    return lead["id"], not known_before


@one_at_a_time
def export_app_leads(cv_repo: Path, store: Store) -> None:
    """Rewrite job_leads_app.md from the store: every lead that was added in the app."""
    rows = []
    for lead in store.list_leads(include_gone=True):
        origin = next((o for o in lead["origins"] if o["list"] == "app"), None)
        if origin is None:
            continue
        own = [p for p in lead["platforms"] if p["name"] == "Link"] or ([{"name": "Link", "url": lead["url"]}] if lead["url"] else [])
        rows.append(LeadRow(list="app", num=origin["num"], category=lead["category"], company=lead["company"],
                            title=lead["title"], url=lead["url"], fit=lead["fit"], label=lead["label"],
                            location=lead["location"], listing_status=lead["listing_status"],
                            posted_date=lead["posted_date"], date_approx=lead["date_approx"], remote="",
                            platforms=own))
    _write_app_list(cv_repo, rows)


# ---- tracker.md ⇄ applications -------------------------------------------------------------------
# The app and the Claude Code workflow both write tracker.md. Each Application remembers the row as it
# was last read from or written to the file (`tracker_row`): a row that differs from it was edited by
# hand and wins; an unchanged row means the database is at least as new.

STATUSES = ("to-apply", "applied", "interview", "offer", "rejected", "ghosted")
CATEGORIES = ("technical", "hybrid", "business")


def _tracker_path(cv_repo: Path) -> Path:
    return Path(cv_repo) / "application_cvs" / "tracker.md"


def _row_of(app: dict) -> dict[str, str]:
    """The tracker row of an Application (as `Store.list_applications` returns it)."""
    folder = app["folder"] or ""
    in_folder = folder.split("/", 1)[0]
    return {"date": app["applied_on"] or app["created_on"] or "", "company": app["company"], "role": app["title"],
            "category": in_folder if in_folder in CATEGORIES else app["category"], "folder": folder,
            "status": app["status"], "next_step": app["next_step"] or ""}


def _owner(row: dict[str, str], apps: list[dict]) -> dict | None:
    """The Application a tracker row belongs to: the one that remembers exactly this row, else one of
    the same company and role (as the lead has them, or as its row had them) — the one in the same
    folder first. Company + role alone need not name one lead (two jobs can share them, and a merged
    lead has the wording of each of its lists), so the lead keys are not enough here."""
    line = tracker_line(row)
    exact = next((a for a in apps if a["tracker_row"] == line), None)
    if exact is not None:
        return exact
    key = tracker_key(row["company"], row["role"])

    def remembered(app: dict) -> str | None:
        was = parse_tracker_line(app["tracker_row"] or "")
        return tracker_key(was["company"], was["role"]) if was else None

    same = [a for a in apps if key in (tracker_key(a["company"], a["title"]), remembered(a))]
    return next((a for a in same if row["folder"] and a["folder"] == row["folder"]), same[0] if same else None)


def _real_day(text: str) -> str:
    """The date of a tracker row if it is a day of the calendar, else '' (2026-02-30 is a typo)."""
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return ""


@one_at_a_time
def import_tracker(cv_repo: Path, store: Store, now: str) -> dict:
    """Read tracker.md rows into Applications (see the rule above). Returns {"rows", "new_leads"}."""
    path = _tracker_path(cv_repo)
    stats = {"rows": 0, "new_leads": 0}
    if not path.exists():
        return stats
    _, lines, _ = split_tracker(path.read_text(encoding="utf-8"))
    apps = store.list_applications()
    for num, line in enumerate(lines, start=1):
        row = parse_tracker_line(line)
        if row is None or row["status"] not in STATUSES:
            continue
        stats["rows"] += 1
        seen = tracker_line(row)
        row["folder"] = row["folder"].rstrip("/")
        owner = _owner(row, apps)
        if owner is not None:
            apps.remove(owner)                         # one row, one Application
            if owner["tracker_row"] == seen:
                continue                               # unchanged in the file since the last sync
        key = tracker_key(row["company"], row["role"])
        lead_id = owner["lead_id"] if owner is not None else store.find_lead_by_key(key)
        if lead_id is None:
            category = row["category"] if row["category"] in CATEGORIES else "technical"
            lead_id, created = store.upsert_lead(
                {"company": row["company"], "title": row["role"], "url": "", "category": category, "fit": "",
                 "label": "", "location": "", "remote": "", "posted_date": None, "date_approx": False,
                 "listing_status": "listed", "platforms": [], "origins": [{"list": "tracker", "num": num}]},
                {key}, now)
            stats["new_leads"] += int(created)
        app = store.get_application(lead_id)
        if app is not None and app["tracker_row"] == seen:
            continue
        fields = {"status": row["status"], "next_step": row["next_step"], "folder": row["folder"] or None,
                  "tracker_row": seen}
        day = _real_day(row["date"])
        if day:
            fields["created_on" if row["status"] == "to-apply" else "applied_on"] = day
        store.upsert_application(lead_id, now=now, today=day or None, **fields)
    return stats


@one_at_a_time
def export_tracker(cv_repo: Path, store: Store) -> None:
    """Rewrite the table of tracker.md from the Applications. The text above (and below) the table is
    kept, rows keep their order, new Applications are appended, rows the app does not know stay as
    they are. Callers that change an Application run `import_tracker` first, so hand edits are not lost."""
    path = _tracker_path(cv_repo)
    head, lines, tail = split_tracker(path.read_text(encoding="utf-8")) if path.exists() else (TRACKER_HEADER, [], "")
    if not path.exists() or "|" not in head:
        head = head if "| Date |" in head else TRACKER_HEADER
    apps = store.list_applications()
    out: list[str] = []
    written: dict[int, str] = {}
    for line in lines:
        row = parse_tracker_line(line)
        app = _owner(row, apps) if row else None
        if app is None:
            out.append(line if line.endswith("\n") else line + "\n")
            continue
        apps.remove(app)
        written[app["lead_id"]] = tracker_line(_row_of(app))
        out.append(written[app["lead_id"]] + "\n")
    for app in apps:                                   # not in the file yet: oldest first
        written[app["lead_id"]] = tracker_line(_row_of(app))
        out.append(written[app["lead_id"]] + "\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(head + "".join(out) + tail, encoding="utf-8")
    tmp.replace(path)
    for lead_id, line in written.items():
        if (store.get_application(lead_id) or {}).get("tracker_row") != line:
            store.set_tracker_row(lead_id, line)

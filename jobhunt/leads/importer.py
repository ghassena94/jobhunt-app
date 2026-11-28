"""Lead import (DESIGN §4.3): lead lists → Store, idempotent, duplicates merged by key."""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time as dtime, timezone
from pathlib import Path

from ..store import Store
from .markdown import (TRACKER_HEADER, LeadRow, alerts_updated, parse_lead_list, parse_tracker_line, split_tracker,
                       tracker_key, tracker_line)

# Precedence order: scalar fields of a merged lead come from the first list that has the job.
LIST_FILES = {"app": "job_leads_app.md", "berlin": "job_leads.md", "remote": "job_leads_remote.md",
              "alerts": "job_leads_alerts.md"}
PRECEDENCE = list(LIST_FILES)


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
    }


def import_all(cv_repo: Path, store: Store, today: date, *, now: str | None = None) -> ImportStats:
    """Read every lead list of the CV repo into the store. Safe to run any number of times."""
    started = time.monotonic()
    now = now or datetime.combine(today, dtime(), tzinfo=timezone.utc).isoformat(timespec="seconds")
    stats = ImportStats(lists={name: ListStats() for name in PRECEDENCE if name != "app"})
    rows: list[LeadRow] = []
    for name in PRECEDENCE:
        path = Path(cv_repo) / "application_cvs" / LIST_FILES[name]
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
        lead_id, created = store.upsert_lead(_merge(group), set().union(*(r.keys for r in group)), now)
        seen_ids.append(lead_id)
        if created:
            stats.lists[group[0].list].new += 1
        for row in group[1:]:
            stats.lists[row.list].merged += 1
    for lead in store.mark_gone(seen_ids, LIST_FILES):
        first_list = next(o["list"] for o in lead["origins"] if o["list"] in LIST_FILES)
        stats.lists.setdefault(first_list, ListStats()).gone += 1

    stats.tracker = import_tracker(cv_repo, store, now)
    stats.duration_ms = int((time.monotonic() - started) * 1000)
    store.record_import(now, False, stats.to_dict())
    return stats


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


def import_tracker(cv_repo: Path, store: Store, now: str) -> dict:
    """Read tracker.md rows into Applications (see the rule above). Returns {"rows", "new_leads"}."""
    path = _tracker_path(cv_repo)
    stats = {"rows": 0, "new_leads": 0}
    if not path.exists():
        return stats
    _, lines, _ = split_tracker(path.read_text(encoding="utf-8"))
    for num, line in enumerate(lines, start=1):
        row = parse_tracker_line(line)
        if row is None or row["status"] not in STATUSES:
            continue
        stats["rows"] += 1
        key = tracker_key(row["company"], row["role"])
        lead_id = store.find_lead_by_key(key)
        if lead_id is None:
            category = row["category"] if row["category"] in CATEGORIES else "technical"
            lead_id, created = store.upsert_lead(
                {"company": row["company"], "title": row["role"], "url": "", "category": category, "fit": "",
                 "label": "", "location": "", "remote": "", "posted_date": None, "date_approx": False,
                 "listing_status": "listed", "platforms": [], "origins": [{"list": "tracker", "num": num}]},
                {key}, now)
            stats["new_leads"] += int(created)
        seen = tracker_line(row)
        app = store.get_application(lead_id)
        if app is not None and app["tracker_row"] == seen:
            continue                                   # unchanged in the file since the last sync
        fields = {"status": row["status"], "next_step": row["next_step"], "folder": row["folder"] or None,
                  "tracker_row": seen}
        if row["date"]:
            fields["created_on" if row["status"] == "to-apply" else "applied_on"] = row["date"]
        store.upsert_application(lead_id, now=now, today=row["date"] or None, **fields)
    return stats


def export_tracker(cv_repo: Path, store: Store) -> None:
    """Rewrite the table of tracker.md from the Applications. The text above (and below) the table is
    kept, rows keep their order, new Applications are appended, rows the app does not know stay as
    they are. Callers that change an Application run `import_tracker` first, so hand edits are not lost."""
    path = _tracker_path(cv_repo)
    head, lines, tail = split_tracker(path.read_text(encoding="utf-8")) if path.exists() else (TRACKER_HEADER, [], "")
    if not path.exists() or "|" not in head:
        head = head if "| Date |" in head else TRACKER_HEADER
    apps = {tracker_key(a["company"], a["title"]): a for a in store.list_applications()}
    out: list[str] = []
    written: dict[int, str] = {}
    for line in lines:
        row = parse_tracker_line(line)
        app = apps.pop(tracker_key(row["company"], row["role"]), None) if row else None
        if app is None:
            out.append(line if line.endswith("\n") else line + "\n")
            continue
        written[app["lead_id"]] = tracker_line(_row_of(app))
        out.append(written[app["lead_id"]] + "\n")
    for app in apps.values():                          # not in the file yet: oldest first
        written[app["lead_id"]] = tracker_line(_row_of(app))
        out.append(written[app["lead_id"]] + "\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".md.tmp")
    tmp.write_text(head + "".join(out) + tail, encoding="utf-8")
    tmp.replace(path)
    for lead_id, line in written.items():
        if (store.get_application(lead_id) or {}).get("tracker_row") != line:
            store.set_tracker_row(lead_id, line)

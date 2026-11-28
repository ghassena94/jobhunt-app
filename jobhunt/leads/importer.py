"""Lead import (DESIGN §4.3): lead lists → Store, idempotent, duplicates merged by key."""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time as dtime, timezone
from pathlib import Path

from ..store import Store
from .markdown import LeadRow, alerts_updated, parse_lead_list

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

    @property
    def new(self) -> int:
        return sum(s.new for s in self.lists.values())

    def to_dict(self) -> dict:
        return {"lists": {name: asdict(s) for name, s in self.lists.items()}, "new": self.new,
                "alerts_updated": self.alerts_updated, "duration_ms": self.duration_ms}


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

    stats.duration_ms = int((time.monotonic() - started) * 1000)
    store.record_import(now, False, stats.to_dict())
    return stats

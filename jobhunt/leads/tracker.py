"""tracker.md ⇄ Applications: the CV repo's table of applications, kept in step with the database."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from ..store import Store
from .jobs import CATEGORIES, STATUSES, one_at_a_time
from .trackermd import TRACKER_HEADER, parse_tracker_line, split_tracker, tracker_key, tracker_line

# ---- tracker.md ⇄ applications -------------------------------------------------------------------
# The app and the Claude Code workflow both write tracker.md. Each Application remembers the row as it
# was last read from or written to the file (`tracker_row`): a row that differs from it was edited by
# hand and wins; an unchanged row means the database is at least as new.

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
            lead_id, created = store.add_lead(
                {"company": row["company"], "title": row["role"], "category": category, "posted_date": None,
                 "date_approx": False, "platforms": [], "came_in": "hand"}, {key}, now)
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

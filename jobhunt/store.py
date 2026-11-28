"""Store — the only module that speaks SQL. One SQLite file, one connection per call.

Callers (and tests of other modules) use the intention-named methods and get plain dicts back.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

MIGRATIONS: list[str] = [
    """
    CREATE TABLE leads(
        id INTEGER PRIMARY KEY,
        company TEXT NOT NULL, title TEXT NOT NULL, url TEXT NOT NULL DEFAULT '',
        category TEXT NOT NULL, category_override TEXT,
        fit TEXT NOT NULL DEFAULT '', label TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
        remote TEXT NOT NULL DEFAULT '', posted_date TEXT, date_approx INTEGER NOT NULL DEFAULT 0,
        listing_status TEXT NOT NULL DEFAULT 'listed',
        platforms TEXT NOT NULL DEFAULT '[]', origins TEXT NOT NULL DEFAULT '[]',
        saved INTEGER NOT NULL DEFAULT 0, hidden INTEGER NOT NULL DEFAULT 0, gone INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '', first_seen_at TEXT NOT NULL, last_seen_at TEXT NOT NULL);
    CREATE TABLE lead_keys(key TEXT PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id));
    CREATE INDEX lead_keys_lead ON lead_keys(lead_id);
    CREATE TABLE postings(
        lead_id INTEGER PRIMARY KEY REFERENCES leads(id), text TEXT NOT NULL, source TEXT NOT NULL,
        url TEXT, fetched_at TEXT NOT NULL, ws_check TEXT);
    CREATE TABLE applications(
        lead_id INTEGER PRIMARY KEY REFERENCES leads(id), status TEXT NOT NULL, applied_on TEXT,
        next_step TEXT NOT NULL DEFAULT '', follow_up_on TEXT, folder TEXT, notes TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL);
    CREATE TABLE events(
        id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id), at TEXT NOT NULL,
        kind TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
    CREATE TABLE cv_runs(
        id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id), parent_version_id INTEGER,
        comment TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT 'auto', category TEXT,
        provider TEXT, model TEXT, status TEXT NOT NULL, stage TEXT NOT NULL DEFAULT '',
        error_code TEXT, error_message TEXT, created_at TEXT NOT NULL, finished_at TEXT);
    CREATE TABLE cv_versions(
        id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id),
        run_id INTEGER REFERENCES cv_runs(id), n INTEGER NOT NULL, category TEXT NOT NULL,
        language TEXT NOT NULL, draft TEXT NOT NULL, tex TEXT NOT NULL, pdf_path TEXT NOT NULL,
        guard TEXT NOT NULL, changes TEXT NOT NULL, dropped TEXT NOT NULL DEFAULT '[]', model TEXT,
        fallback_used INTEGER NOT NULL DEFAULT 0, saved_folder TEXT, created_at TEXT NOT NULL,
        UNIQUE(lead_id, n));
    CREATE TABLE analyses(
        id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id), data TEXT NOT NULL,
        model TEXT, created_at TEXT NOT NULL);
    CREATE TABLE docs(
        id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id), kind TEXT NOT NULL,
        data TEXT NOT NULL, model TEXT, created_at TEXT NOT NULL);
    CREATE TABLE imports(id INTEGER PRIMARY KEY, at TEXT NOT NULL, pulled INTEGER NOT NULL DEFAULT 0,
        stats TEXT NOT NULL);
    """,
]

# Lead columns owned by the import; user state (saved, hidden, notes, category_override) is never in here.
IMPORT_FIELDS = ("company", "title", "url", "category", "fit", "label", "location", "remote",
                 "posted_date", "date_approx", "listing_status", "platforms", "origins")
LEAD_SELECT = """
    SELECT l.*, a.status AS application_status,
           (SELECT MAX(n) FROM cv_versions v WHERE v.lead_id = l.id) AS cv_versions
    FROM leads l LEFT JOIN applications a ON a.lead_id = l.id
"""


class Store:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
                db.executescript(sql)
                db.execute(f"PRAGMA user_version = {i}")

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.db_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    # ---- leads ---------------------------------------------------------------------------
    @staticmethod
    def _lead(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        override = d.pop("category_override")
        d["category"] = override or d["category"]
        for key in ("platforms", "origins"):
            d[key] = json.loads(d[key])
        for key in ("saved", "hidden", "gone", "date_approx"):
            d[key] = bool(d[key])
        d["cv_versions"] = d["cv_versions"] or 0
        return d

    def upsert_lead(self, lead: dict[str, Any], keys: Iterable[str], now: str) -> tuple[int, bool]:
        """Create the lead, or refresh the import-owned fields of the lead that already holds one
        of `keys`. Returns (lead id, created). User state is left alone."""
        keys = sorted(set(keys))
        values = {f: lead[f] for f in IMPORT_FIELDS}
        values["platforms"] = json.dumps(values["platforms"], ensure_ascii=False)
        values["origins"] = json.dumps(values["origins"], ensure_ascii=False)
        values["date_approx"] = int(bool(values["date_approx"]))
        with self._tx() as db:
            marks = ",".join("?" * len(keys))
            row = db.execute(f"SELECT MIN(lead_id) FROM lead_keys WHERE key IN ({marks})", keys).fetchone()
            lead_id, created = row[0], False
            if lead_id is None:
                cols = list(values) + ["first_seen_at", "last_seen_at"]
                cur = db.execute(
                    f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                    [*values.values(), now, now])
                lead_id, created = cur.lastrowid, True
            else:
                sets = ",".join(f"{c}=?" for c in values)
                db.execute(f"UPDATE leads SET {sets}, last_seen_at=?, gone=0 WHERE id=?",
                           [*values.values(), now, lead_id])
            db.executemany("INSERT OR IGNORE INTO lead_keys(key, lead_id) VALUES (?, ?)",
                           [(k, lead_id) for k in keys])
        return lead_id, created

    def forget_keys(self, keys: Iterable[str]) -> None:
        """Drop dedupe keys that turned out not to identify a single job."""
        with self._tx() as db:
            db.executemany("DELETE FROM lead_keys WHERE key = ?", [(k,) for k in set(keys)])

    def mark_gone(self, seen_ids: Iterable[int], lists: Iterable[str]) -> list[dict[str, Any]]:
        """Flag leads that came from one of `lists` but were not seen in this import. Returns the
        leads that are newly gone."""
        seen, lists = set(seen_ids), set(lists)
        newly_gone = []
        with self._tx() as db:
            for row in db.execute(LEAD_SELECT + " WHERE l.gone = 0").fetchall():
                lead = self._lead(row)
                if lead["id"] in seen or not any(o["list"] in lists for o in lead["origins"]):
                    continue
                db.execute("UPDATE leads SET gone=1 WHERE id=?", (lead["id"],))
                newly_gone.append(lead)
        return newly_gone

    def list_leads(self, include_gone: bool = False) -> list[dict[str, Any]]:
        """Leads still in a list, plus gone ones the user saved or applied to."""
        where = "" if include_gone else " WHERE l.gone = 0 OR l.saved = 1 OR a.lead_id IS NOT NULL"
        with self._tx() as db:
            return [self._lead(r) for r in db.execute(LEAD_SELECT + where + " ORDER BY l.id")]

    def get_lead(self, lead_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute(LEAD_SELECT + " WHERE l.id = ?", (lead_id,)).fetchone()
        return self._lead(row) if row else None

    def get_lead_detail(self, lead_id: int) -> dict[str, Any] | None:
        lead = self.get_lead(lead_id)
        if lead is None:
            return None
        return {"lead": lead, "posting": None, "application": None, "events": [], "versions": [],
                "analysis": None, "docs": []}

    def set_lead_flags(self, lead_id: int, *, saved: bool | None = None, hidden: bool | None = None,
                       notes: str | None = None, category: str | None = None) -> dict[str, Any] | None:
        changes: dict[str, Any] = {}
        if saved is not None:
            changes["saved"] = int(saved)
        if hidden is not None:
            changes["hidden"] = int(hidden)
        if notes is not None:
            changes["notes"] = notes
        if category is not None:
            changes["category_override"] = category
        if changes:
            with self._tx() as db:
                sets = ",".join(f"{c}=?" for c in changes)
                db.execute(f"UPDATE leads SET {sets} WHERE id=?", [*changes.values(), lead_id])
        return self.get_lead(lead_id)

    # ---- imports -------------------------------------------------------------------------
    def record_import(self, at: str, pulled: bool, stats: dict[str, Any]) -> None:
        with self._tx() as db:
            db.execute("INSERT INTO imports(at, pulled, stats) VALUES (?, ?, ?)",
                       (at, int(pulled), json.dumps(stats, ensure_ascii=False)))

    def last_import(self) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute("SELECT * FROM imports ORDER BY id DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return {"at": row["at"], "pulled": bool(row["pulled"]), "stats": json.loads(row["stats"])}

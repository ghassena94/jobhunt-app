"""Store — the only module that speaks SQL. One SQLite file, one connection per call.

Callers (and tests of other modules) use the intention-named methods and get plain dicts back.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date as _date
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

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
    """
    ALTER TABLE applications ADD COLUMN created_on TEXT;
    ALTER TABLE applications ADD COLUMN tracker_row TEXT;
    """,
    """
    ALTER TABLE postings ADD COLUMN facts TEXT;
    """,
    """
    ALTER TABLE cv_runs ADD COLUMN pack INTEGER NOT NULL DEFAULT 0;
    ALTER TABLE cv_runs ADD COLUMN pack_questions TEXT;
    ALTER TABLE cv_runs ADD COLUMN pack_result TEXT;
    """,
    """
    CREATE TABLE app_state(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """,
    """
    CREATE TABLE lead_history(
        id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id), at TEXT NOT NULL,
        kind TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '');
    CREATE INDEX lead_history_lead ON lead_history(lead_id);
    """,
    """
    ALTER TABLE cv_versions ADD COLUMN ats TEXT;
    """,
    """
    ALTER TABLE postings ADD COLUMN language TEXT;
    """,
    """
    ALTER TABLE cv_versions ADD COLUMN layout TEXT;
    ALTER TABLE cv_versions ADD COLUMN outcome TEXT;
    """,
    """
    CREATE TABLE project_ideas(
        id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id), data TEXT NOT NULL,
        model TEXT, created_at TEXT NOT NULL);
    CREATE INDEX project_ideas_lead ON project_ideas(lead_id);
    CREATE TABLE project_drafts(
        id INTEGER PRIMARY KEY, lead_id INTEGER NOT NULL REFERENCES leads(id),
        idea_id INTEGER REFERENCES project_ideas(id), data TEXT NOT NULL, model TEXT,
        created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
    CREATE INDEX project_drafts_lead ON project_drafts(lead_id);
    """,
    # The sentences of the run's comment the user ticked "I did this" (a JSON list). NULL: a run made before
    # ticks existed — the facts it accepted from its comment stay with its versions (`outcome.proposed`).
    """
    ALTER TABLE cv_runs ADD COLUMN stated TEXT;
    """,
    # The interview of an application (JSON: at, place, interviewer, thanked_on, followed_up_on) — and the
    # people of a job (JSON list: name, role, email, linkedin), the user's own once they edit what the posting names;
    # the documents of the posting the user ticked as ready.
    """
    ALTER TABLE applications ADD COLUMN interview TEXT;
    CREATE TABLE lead_people(lead_id INTEGER PRIMARY KEY REFERENCES leads(id), contacts TEXT, documents TEXT);
    """,
    # Where a company lists its own jobs (a job board with its name there, or its careers site — from the
    # links of the user's leads, confirmed by the user, or pasted), the link of a job at the company the user picked
    # for a lead (the lists own `leads.platforms`: an import would overwrite it there), and what a public address
    # answered, kept for a day (a board's listing, a robots.txt).
    """
    CREATE TABLE company_sources(company TEXT PRIMARY KEY, kind TEXT NOT NULL, slug TEXT NOT NULL DEFAULT '', url TEXT NOT NULL,
                                 origin TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE lead_links(lead_id INTEGER PRIMARY KEY REFERENCES leads(id), url TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE web_cache(url TEXT PRIMARY KEY, at TEXT NOT NULL, value TEXT NOT NULL);
    """,
    # A job the user archived (the old "hidden") says why — no longer available, not for them, or something
    # else in their words — and since when. A job hidden before has no reason.
    """
    ALTER TABLE leads ADD COLUMN archive_reason TEXT;
    ALTER TABLE leads ADD COLUMN archive_note TEXT;
    ALTER TABLE leads ADD COLUMN archived_on TEXT;
    """,
    # Jobs come in by alert or by hand, straight into the database: the markdown lists, the list a job came from,
    # the old search's listing status and the "dropped out of its list" flag are gone.
    """
    ALTER TABLE leads ADD COLUMN came_in TEXT NOT NULL DEFAULT 'alert';
    ALTER TABLE leads ADD COLUMN last_alert TEXT;
    UPDATE leads SET came_in = 'hand' WHERE origins LIKE '%"list": "app"%' OR origins LIKE '%"list": "tracker"%';
    UPDATE leads SET last_alert = COALESCE((SELECT MAX(substr(h.detail, -10)) FROM lead_history h
                                            WHERE h.lead_id = leads.id AND h.kind = 'reposted'), posted_date)
        WHERE came_in = 'alert';
    ALTER TABLE leads DROP COLUMN listing_status;
    ALTER TABLE leads DROP COLUMN origins;
    ALTER TABLE leads DROP COLUMN gone;
    DELETE FROM lead_history WHERE kind IN ('gone', 'relisted');
    DROP TABLE imports;
    """,
    # The keyword fit label and the week's best five are gone: the label is dropped, and the state of the best-five
    # pick and of the pack queue is deleted. The AI analysis and its score stay.
    """
    ALTER TABLE leads DROP COLUMN fit;
    DELETE FROM app_state WHERE key IN ('best5_pick', 'best5_seen_week', 'pack_queue');
    """,
    # Applications live only in the database: no Application folder in the CV repo and no tracker.md row. A CV
    # version is marked as the one chosen for the application instead of naming its folder. The mark of a Bank
    # edit waiting to be published goes with the publish action.
    """
    INSERT INTO events(lead_id, at, kind, detail)
        SELECT lead_id, updated_at, 'note', 'Folder in the CV repo: ' || folder FROM applications
        WHERE folder IS NOT NULL AND trim(folder) != '';
    ALTER TABLE applications DROP COLUMN folder;
    ALTER TABLE applications DROP COLUMN tracker_row;
    ALTER TABLE cv_versions ADD COLUMN saved INTEGER NOT NULL DEFAULT 0;
    UPDATE cv_versions SET saved = 1 WHERE saved_folder IS NOT NULL;
    UPDATE cv_versions SET saved = 0 WHERE saved = 1
        AND id NOT IN (SELECT max(id) FROM cv_versions WHERE saved = 1 GROUP BY lead_id);   -- one chosen CV per job
    ALTER TABLE cv_versions DROP COLUMN saved_folder;
    DELETE FROM app_state WHERE key = 'bank_edited';
    """,
    # The answers to application-form questions and the apply-pack run that wrote them with a CV and a letter are
    # gone: the stored answers are deleted, and a run is a CV run only. Letters, CV versions and their runs stay.
    """
    DELETE FROM docs WHERE kind = 'form_answers';
    ALTER TABLE cv_runs DROP COLUMN pack;
    ALTER TABLE cv_runs DROP COLUMN pack_questions;
    ALTER TABLE cv_runs DROP COLUMN pack_result;
    """,
    # A Job untouched for more than STALE_AFTER_DAYS after its last alert is archived as Stale by the fetch that
    # finds it (`archive_batch`: that fetch, for its Undo); one the user brought back stays until a newer alert
    # (`kept_on`). The old Berlin and Remote search lists are retired: their jobs that never came in by an alert
    # and that the user has not touched are archived as Stale once.
    """
    ALTER TABLE leads ADD COLUMN archive_batch TEXT;
    ALTER TABLE leads ADD COLUMN kept_on TEXT;
    UPDATE leads SET hidden = 1, archive_reason = 'stale', archive_note = NULL, archived_on = date('now', 'localtime'),
                     archive_batch = 'migration'
        WHERE hidden = 0 AND came_in = 'alert'
          AND NOT EXISTS (SELECT 1 FROM json_each(leads.platforms) p WHERE json_extract(p.value, '$.name') LIKE '% alert')
          AND saved = 0 AND trim(notes) = ''
          AND NOT EXISTS (SELECT 1 FROM cv_versions v WHERE v.lead_id = leads.id)
          AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.lead_id = leads.id);
    """,
    # Where a rejection happened (before_interview / after_interview; NULL for an Application that is not rejected,
    # and for a rejection recorded before the stage was asked), and the day the candidate dismissed the Ghosted
    # suggestion for an Application: it is not suggested again.
    """
    ALTER TABLE applications ADD COLUMN rejection_stage TEXT;
    ALTER TABLE applications ADD COLUMN ghosted_dismissed_on TEXT;
    """,
    # Stale now means no alert for more than 60 days (it was 30): the jobs archived as Stale whose last alert is 60 days
    # old or less come back once, unprotected, so a later fetch archives them when they pass 60 days.
    """
    UPDATE leads SET hidden = 0, archive_reason = NULL, archive_note = NULL, archived_on = NULL, archive_batch = NULL,
                     kept_on = NULL
        WHERE hidden = 1 AND archive_reason = 'stale'
          AND COALESCE(last_alert, substr(first_seen_at, 1, 10)) >= date('now', 'localtime', '-60 days');
    """,
    # What a CV run was made from: 1 — the job's Posting, 0 — the job title only (no Posting stored and none could be
    # read); NULL — not known yet (queued), or a run made before it was recorded.
    """
    ALTER TABLE cv_runs ADD COLUMN posting INTEGER;
    CREATE INDEX IF NOT EXISTS cv_runs_lead ON cv_runs(lead_id);
    """,
    # The Past projects the candidate ticked for a run (a JSON list of `cv.chosen.Pick`): printed as they are.
    """
    ALTER TABLE cv_runs ADD COLUMN picks TEXT;
    """,
    # Targets instead of three fixed categories: `category` is the key of the Job's Target from now on. A CV keeps the
    # name of the Target it was made for. A Job added by hand was given its category by the candidate: it stays there.
    # `adopt_former_categories`: this install gets the three as its Targets at the next start (targets.py).
    """
    ALTER TABLE cv_versions ADD COLUMN target_name TEXT NOT NULL DEFAULT '';
    UPDATE cv_versions SET target_name = CASE category WHEN 'technical' THEN 'Technical' WHEN 'hybrid' THEN 'Hybrid'
                                                       WHEN 'business' THEN 'Business / IS' ELSE '' END;
    UPDATE leads SET category_override = category WHERE came_in = 'hand' AND category_override IS NULL;
    INSERT OR REPLACE INTO app_state(key, value) SELECT 'adopt_former_categories', '1' WHERE EXISTS (SELECT 1 FROM leads);
    """,
]

REPOST_AFTER_DAYS = 7           # a posting date this much later than the last known one is a new posting
STALE_AFTER_DAYS = 60           # an untouched job whose last alert is older than this is archived as Stale

# The day a job last came in: its last alert, or — added by hand before that day was stored — the day it was added.
LAST_ALERT_SQL = "COALESCE(leads.last_alert, substr(leads.first_seen_at, 1, 10))"
# Touched: saved, a CV made for it, an application or notes. A touched job is never archived automatically.
UNTOUCHED_SQL = """leads.saved = 0 AND trim(leads.notes) = ''
    AND NOT EXISTS (SELECT 1 FROM cv_versions v WHERE v.lead_id = leads.id)
    AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.lead_id = leads.id)"""

# The columns a new lead is created with; user state (saved, hidden, notes, category_override) is never in here.
LEAD_FIELDS = ("company", "title", "url", "category", "label", "location", "remote",
               "posted_date", "date_approx", "platforms", "came_in", "last_alert")
CAME_IN = ("alert", "hand")
LEAD_SELECT = """
    SELECT l.*, a.status AS application_status,
           (SELECT MAX(n) FROM cv_versions v WHERE v.lead_id = l.id) AS cv_versions,
           (SELECT MAX(v.created_at) FROM cv_versions v WHERE v.lead_id = l.id) AS cv_at,
           (SELECT MAX(d.created_at) FROM docs d WHERE d.lead_id = l.id AND d.kind = 'cover_letter') AS letter_at,
           (SELECT p.ws_check FROM postings p WHERE p.lead_id = l.id) AS ws_check,
           (SELECT p.facts FROM postings p WHERE p.lead_id = l.id) AS posting_facts,
           (SELECT json_extract(n.data, '$.score') FROM analyses n WHERE n.lead_id = l.id ORDER BY n.id DESC LIMIT 1) AS fit_score,
           (SELECT COUNT(*) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'reposted') AS reposts,
           (SELECT MIN(substr(h.detail, 1, 10)) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'reposted') AS first_posted,
           (SELECT MAX(substr(h.detail, -10)) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'reposted') AS newest_posted,
           (SELECT MAX(h.at) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'reposted') AS news_at,
           (SELECT k.url FROM lead_links k WHERE k.lead_id = l.id) AS own_url,
           EXISTS (SELECT 1 FROM postings p WHERE p.lead_id = l.id) AS has_posting,
           (SELECT json_object('id', r.id, 'status', r.status, 'code', r.error_code, 'error', r.error_message,
                               'posting', r.posting,
                               'version_id', (SELECT v.id FROM cv_versions v WHERE v.run_id = r.id),
                               'n', (SELECT v.n FROM cv_versions v WHERE v.run_id = r.id))
              FROM cv_runs r WHERE r.lead_id = l.id ORDER BY r.id DESC LIMIT 1) AS cv_run
    FROM leads l LEFT JOIN applications a ON a.lead_id = l.id
"""


DOC_KINDS = ("cover_letter", "interview_prep", "follow_up")


class Store:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
        if 0 < version < len(MIGRATIONS):
            self._back_up(version)
        db = sqlite3.connect(self.db_path, timeout=10)
        try:
            for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
                # one migration and its version number as one transaction: a migration that fails half-way leaves
                # the database as it was, and the next start tries it again
                db.executescript(f"BEGIN;\n{sql}\nPRAGMA user_version = {i};\nCOMMIT;")
        except Exception:
            if db.in_transaction:
                db.rollback()
            raise
        finally:
            db.close()

    def _back_up(self, version: int) -> None:
        """A copy of the database as it was before an update changes it: `jobhunt.db.bak-v<version>` beside it."""
        target = self.db_path.with_name(f"{self.db_path.name}.bak-v{version}")
        if target.exists():
            return
        source, copy = sqlite3.connect(self.db_path, timeout=10), sqlite3.connect(target)
        try:
            source.backup(copy)
        finally:
            copy.close()
            source.close()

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
        d["by_hand"] = override is not None                  # put there by the candidate: sorting leaves it alone
        d["platforms"] = json.loads(d["platforms"])
        for key in ("saved", "hidden", "date_approx", "has_posting"):
            d[key] = bool(d[key])
        d["cv_versions"] = d["cv_versions"] or 0
        check = d.pop("ws_check")
        d["posting_warning"] = bool(check) and not json.loads(check).get("ok", True)
        d["posting_facts"] = json.loads(d["posting_facts"]) if d["posting_facts"] else None
        d["cv_run"] = json.loads(d["cv_run"]) if d["cv_run"] else None          # the job's latest CV run
        d["first_posted"] = min((day for day in (d["first_posted"], d["posted_date"]) if day), default=None)
        d["newest_posted"] = max((day for day in (d["newest_posted"], d["posted_date"]) if day), default=None)
        d["last_alert"] = d["last_alert"] or d["first_seen_at"][:10]
        # The job's page at the company, picked by the user — the first of the lead's links (the lists' own
        # `platforms` column is left alone: the next import writes it again)
        if d["own_url"] and all(p.get("url") != d["own_url"] for p in d["platforms"]):
            d["platforms"] = [{"name": "Company site", "url": d["own_url"]}, *d["platforms"]]
        return d

    def add_lead(self, lead: dict[str, Any], keys: Iterable[str], now: str) -> tuple[int, bool]:
        """The lead that already holds one of `keys`, or a new one made from `lead` (LEAD_FIELDS).
        → (lead id, created). An existing lead is left as it is."""
        keys = sorted(set(keys))
        with self._tx() as db:
            db.execute("BEGIN IMMEDIATE")              # look up and insert as one step: two at once must not make two leads
            lead_id = self._lead_of_keys(db, keys)
            if lead_id is not None:
                db.executemany("INSERT OR IGNORE INTO lead_keys(key, lead_id) VALUES (?, ?)", [(k, lead_id) for k in keys])
                return lead_id, False
            return self._insert_lead(db, lead, keys, now), True

    def record_alert(self, lead: dict[str, Any], keys: Iterable[str], now: str) -> tuple[int, bool]:
        """A job an alert announced (`lead`: LEAD_FIELDS, `posted_date` = the day of the alert). A new job becomes a
        lead. A known one gets the alert's links it lacks and its keys; its last alert moves to this day, and when
        this day is REPOST_AFTER_DAYS or more after the last alert, its history gets a `reposted` entry. A job added
        by hand counts from the day it was added, and an older alert does not move that back; its first alert is no
        repost. A job archived as Stale that the
        alert moves forward is restored; one archived for another reason stays archived. → (lead id, created)."""
        from .leads.keys import url_key
        keys = sorted(set(keys))
        day = lead.get("posted_date")
        with self._tx() as db:
            db.execute("BEGIN IMMEDIATE")
            lead_id = self._lead_of_keys(db, keys)
            if lead_id is None:
                return self._insert_lead(db, {**lead, "last_alert": day}, keys, now), True
            old = db.execute("SELECT platforms, last_alert, hidden, archive_reason, came_in, posted_date FROM leads WHERE id=?",
                             (lead_id,)).fetchone()
            platforms = json.loads(old["platforms"])
            have = {url_key(p["url"]) or p["url"] for p in platforms}
            platforms += [p for p in lead["platforms"] if (url_key(p["url"]) or p["url"]) not in have]
            last = old["last_alert"]
            db.execute("UPDATE leads SET platforms=?, last_seen_at=?, last_alert=? WHERE id=?",
                       (json.dumps(platforms, ensure_ascii=False), now, max(d for d in (last, day) if d) if (last or day) else None,
                        lead_id))
            db.executemany("INSERT OR IGNORE INTO lead_keys(key, lead_id) VALUES (?, ?)", [(k, lead_id) for k in keys])
            if day and (not last or day > last):
                # newer than any alert so far: a job kept by the user follows the 60 days again, and a Stale one is fresh
                db.execute("UPDATE leads SET kept_on=NULL WHERE id=?", (lead_id,))
                if old["hidden"] and old["archive_reason"] == "stale":
                    db.execute("UPDATE leads SET hidden=0, archive_reason=NULL, archive_note=NULL, archived_on=NULL, "
                               "archive_batch=NULL WHERE id=?", (lead_id,))
            if old["came_in"] == "hand" and last == old["posted_date"]:
                last = None                     # the day it was added by hand is no alert: its first alert is no repost
            if day and last and (_date.fromisoformat(day) - _date.fromisoformat(last)).days >= REPOST_AFTER_DAYS:
                db.execute("INSERT INTO lead_history(lead_id, at, kind, detail) VALUES (?, ?, 'reposted', ?)",
                           (lead_id, now, f"{last} → {day}"))
            return lead_id, False

    @staticmethod
    def _lead_of_keys(db: sqlite3.Connection, keys: list[str]) -> int | None:
        if not keys:
            return None
        row = db.execute(f"SELECT MIN(lead_id) FROM lead_keys WHERE key IN ({','.join('?' * len(keys))})", keys).fetchone()
        return row[0]

    @staticmethod
    def _insert_lead(db: sqlite3.Connection, lead: dict[str, Any], keys: list[str], now: str) -> int:
        values = {f: lead.get(f) for f in LEAD_FIELDS}
        if values["came_in"] not in CAME_IN:
            raise ValueError(f"unknown came_in {values['came_in']!r}")
        values["platforms"] = json.dumps(values["platforms"] or [], ensure_ascii=False)
        values["date_approx"] = int(bool(values["date_approx"]))
        for f in ("url", "label", "location", "remote"):
            values[f] = values[f] or ""
        cols = list(values) + ["first_seen_at", "last_seen_at"]
        cur = db.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                         [*values.values(), now, now])
        db.executemany("INSERT OR IGNORE INTO lead_keys(key, lead_id) VALUES (?, ?)", [(k, cur.lastrowid) for k in keys])
        return cur.lastrowid

    def lead_history(self, lead_id: int) -> list[dict[str, Any]]:
        """What happened to the lead's posting, oldest first: `reposted`."""
        with self._tx() as db:
            rows = db.execute("SELECT at, kind, detail FROM lead_history WHERE lead_id=? ORDER BY id", (lead_id,)).fetchall()
        return [dict(r) for r in rows]

    def list_leads(self) -> list[dict[str, Any]]:
        with self._tx() as db:
            return [self._lead(r) for r in db.execute(LEAD_SELECT + " ORDER BY l.id")]

    def get_lead(self, lead_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute(LEAD_SELECT + " WHERE l.id = ?", (lead_id,)).fetchone()
        return self._lead(row) if row else None

    def get_lead_detail(self, lead_id: int) -> dict[str, Any] | None:
        lead = self.get_lead(lead_id)
        if lead is None:
            return None
        active = self.active_run(lead_id)
        return {"lead": lead, "posting": self.get_posting(lead_id), "application": self.get_application(lead_id),
                "events": self.list_events(lead_id), "history": self.lead_history(lead_id),
                "versions": self.list_versions(lead_id), "active_run": active["id"] if active else None,
                "analysis": self.latest_analysis(lead_id),
                "docs": {kind: self.latest_doc(lead_id, kind) for kind in DOC_KINDS}}

    def sort_leads(self, places: dict[int, str], *, keep: Sequence[str]) -> None:
        """Give each lead the category in `places`. One the candidate moved by hand keeps its place while that is one of
        `keep`; else it is sorted like any other from now on."""
        with self._tx() as db:
            marks = ",".join("?" * len(keep))
            db.execute(f"UPDATE leads SET category_override=NULL WHERE category_override NOT IN ({marks})", tuple(keep))
            db.executemany("UPDATE leads SET category=? WHERE id=? AND category<>? AND category_override IS NULL",
                           [(key, lead_id, key) for lead_id, key in places.items()])

    def set_lead_flags(self, lead_id: int, *, saved: bool | None = None, hidden: bool | None = None,
                       notes: str | None = None, category: str | None = None, archive_reason: str | None = None,
                       archive_note: str | None = None, on: str | None = None) -> dict[str, Any] | None:
        """`hidden` is "archived": archiving stores the reason, the user's note and the day (`on`); restoring clears
        them and keeps the job from being archived as Stale again until a newer alert (`kept_on` = `on`)."""
        changes: dict[str, Any] = {}
        if saved is not None:
            changes["saved"] = int(saved)
        if hidden is not None:
            changes["hidden"] = int(hidden)
            changes["archive_reason"] = archive_reason if hidden else None
            changes["archive_note"] = (archive_note or "").strip() or None if hidden else None
            changes["archived_on"] = on if hidden else None
            changes["archive_batch"] = None
            if not hidden:
                changes["kept_on"] = on
        if notes is not None:
            changes["notes"] = notes
        if category is not None:
            changes["category_override"] = category
        if changes:
            with self._tx() as db:
                sets = ",".join(f"{c}=?" for c in changes)
                db.execute(f"UPDATE leads SET {sets} WHERE id=?", [*changes.values(), lead_id])
        return self.get_lead(lead_id)

    def archive_stale(self, today: str, before: str, batch: str) -> int:
        """Archive as Stale every job an alert brought in that is not archived, not Touched, whose last alert is before
        `before` and that the user has not brought back since that alert (`record_alert` clears `kept_on`). `batch` names this run for `undo_archive`. → how many."""
        with self._tx() as db:
            return db.execute(
                f"UPDATE leads SET hidden = 1, archive_reason = 'stale', archive_note = NULL, archived_on = ?, archive_batch = ? "
                f"WHERE hidden = 0 AND came_in = 'alert' AND kept_on IS NULL AND {LAST_ALERT_SQL} < ? AND {UNTOUCHED_SQL}",
                (today, batch, before)).rowcount

    def undo_archive(self, batch: str, today: str) -> int:
        """Restore the jobs `archive_stale` archived as `batch` and that are still archived so. → how many."""
        with self._tx() as db:
            return db.execute(
                "UPDATE leads SET hidden = 0, archive_reason = NULL, archive_note = NULL, archived_on = NULL, "
                "archive_batch = NULL, kept_on = ? WHERE archive_batch = ? AND hidden = 1 AND archive_reason = 'stale'",
                (today, batch)).rowcount

    def first_lead_at(self) -> str | None:
        """When the first job came in — the app's first day."""
        with self._tx() as db:
            row = db.execute("SELECT MIN(first_seen_at) FROM leads").fetchone()
        return row[0]

    # ---- small app state (a mark, a setting of the data itself) ---------------------------
    def get_state(self, key: str) -> str | None:
        with self._tx() as db:
            row = db.execute("SELECT value FROM app_state WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def set_state(self, key: str, value: str) -> None:
        with self._tx() as db:
            db.execute("INSERT INTO app_state(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (key, value))

    # ---- postings ------------------------------------------------------------------------
    def put_posting(self, lead_id: int, text: str, source: str, at: str, url: str | None = None,
                    ws_check: dict | None = None, facts: dict | None = None, language: str | None = None) -> dict[str, Any]:
        """`language`: what `language.detect` says about the text ("de" | "en" | None = neither); stored as
        "" when it was looked at and is neither, so the backfill does not look again."""
        with self._tx() as db:
            db.execute("INSERT INTO postings(lead_id, text, source, url, fetched_at, ws_check, facts, language) "
                       "VALUES (?,?,?,?,?,?,?,?) "
                       "ON CONFLICT(lead_id) DO UPDATE SET text=excluded.text, source=excluded.source, "
                       "url=excluded.url, fetched_at=excluded.fetched_at, ws_check=excluded.ws_check, facts=excluded.facts, "
                       "language=excluded.language",
                       (lead_id, text, source, url, at, json.dumps(ws_check, ensure_ascii=False) if ws_check else None,
                        json.dumps(facts, ensure_ascii=False) if facts else None, language or ""))
        return self.get_posting(lead_id)

    def postings_without_language(self) -> list[tuple[int, str]]:
        with self._tx() as db:
            return [(r["lead_id"], r["text"]) for r in db.execute("SELECT lead_id, text FROM postings WHERE language IS NULL")]

    def set_posting_language(self, lead_id: int, language: str | None) -> None:
        with self._tx() as db:
            db.execute("UPDATE postings SET language=? WHERE lead_id=?", (language or "", lead_id))

    def postings_without_facts(self) -> list[tuple[int, str]]:
        with self._tx() as db:
            return [(r["lead_id"], r["text"]) for r in db.execute("SELECT lead_id, text FROM postings WHERE facts IS NULL")]

    def postings_without_fact(self, name: str) -> list[tuple[int, str, dict]]:
        """Postings whose stored facts do not have that key yet: (lead id, text, facts)."""
        with self._tx() as db:
            rows = db.execute("SELECT lead_id, text, facts FROM postings WHERE facts IS NOT NULL").fetchall()
        return [(r["lead_id"], r["text"], facts) for r in rows if name not in (facts := json.loads(r["facts"]))]

    def set_posting_facts(self, lead_id: int, facts: dict) -> None:
        with self._tx() as db:
            db.execute("UPDATE postings SET facts=? WHERE lead_id=?", (json.dumps(facts, ensure_ascii=False), lead_id))

    def delete_posting(self, lead_id: int) -> None:
        with self._tx() as db:
            db.execute("DELETE FROM postings WHERE lead_id=?", (lead_id,))

    def posting_checks(self) -> list[tuple[int, dict]]:
        """(lead id, working-student check) of every posting that has one."""
        with self._tx() as db:
            rows = db.execute("SELECT lead_id, ws_check FROM postings WHERE ws_check IS NOT NULL").fetchall()
        return [(r["lead_id"], json.loads(r["ws_check"])) for r in rows]

    def set_posting_check(self, lead_id: int, check: dict) -> None:
        with self._tx() as db:
            db.execute("UPDATE postings SET ws_check=? WHERE lead_id=?", (json.dumps(check, ensure_ascii=False), lead_id))

    def get_posting(self, lead_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute("SELECT * FROM postings WHERE lead_id=?", (lead_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["ws_check"] = json.loads(d["ws_check"]) if d["ws_check"] else None
        d["facts"] = json.loads(d["facts"]) if d["facts"] else None
        d["language"] = d.get("language") or None
        return d

    # ---- fit analyses --------------------------------------------------------------------
    def add_analysis(self, lead_id: int, data: dict, model: str | None, now: str) -> dict[str, Any]:
        with self._tx() as db:
            db.execute("INSERT INTO analyses(lead_id, data, model, created_at) VALUES (?,?,?,?)",
                       (lead_id, json.dumps(data, ensure_ascii=False), model, now))
        return self.latest_analysis(lead_id)

    def latest_analysis(self, lead_id: int) -> dict[str, Any] | None:
        """The newest analysis of the lead: its fields plus id, model, created_at."""
        with self._tx() as db:
            row = db.execute("SELECT * FROM analyses WHERE lead_id=? ORDER BY id DESC LIMIT 1", (lead_id,)).fetchone()
        if row is None:
            return None
        return {**json.loads(row["data"]), "id": row["id"], "model": row["model"], "created_at": row["created_at"]}

    # ---- docs: cover letter, interview prep ----------------------------------------------
    def add_doc(self, lead_id: int, kind: str, data: dict, model: str | None, now: str) -> dict[str, Any]:
        with self._tx() as db:
            db.execute("INSERT INTO docs(lead_id, kind, data, model, created_at) VALUES (?,?,?,?,?)",
                       (lead_id, kind, json.dumps(data, ensure_ascii=False), model, now))
        return self.latest_doc(lead_id, kind)

    def latest_doc(self, lead_id: int, kind: str) -> dict[str, Any] | None:
        """The newest document of that kind: its fields plus id, model, created_at."""
        with self._tx() as db:
            row = db.execute("SELECT * FROM docs WHERE lead_id=? AND kind=? ORDER BY id DESC LIMIT 1",
                             (lead_id, kind)).fetchone()
        if row is None:
            return None
        return {**json.loads(row["data"]), "id": row["id"], "model": row["model"], "created_at": row["created_at"]}

    def doc_kinds(self) -> dict[int, set[str]]:
        """lead id → the kinds of documents stored for it."""
        out: dict[int, set[str]] = {}
        with self._tx() as db:
            for row in db.execute("SELECT DISTINCT lead_id, kind FROM docs"):
                out.setdefault(row["lead_id"], set()).add(row["kind"])
        return out

    def update_doc(self, doc_id: int, **changes: Any) -> None:
        """Merge fields into a stored document (an edit of the user)."""
        with self._tx() as db:
            row = db.execute("SELECT data FROM docs WHERE id=?", (doc_id,)).fetchone()
            if row is not None:
                db.execute("UPDATE docs SET data=? WHERE id=?",
                           (json.dumps({**json.loads(row["data"]), **changes}, ensure_ascii=False), doc_id))

    # ---- CV runs -------------------------------------------------------------------------
    RUN_FIELDS = ("status", "stage", "error_code", "error_message", "finished_at", "provider", "model", "posting")

    def create_run(self, lead_id: int, *, comment: str, language: str, category: str | None,
                   parent_version_id: int | None, now: str, stated: Sequence[str] = (),
                   picks: Sequence[dict] | None = None) -> int | None:
        """A queued run for the lead, or None when the lead already has a queued/running one."""
        with self._tx() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM cv_runs WHERE lead_id=? AND status IN ('queued','running')",
                          (lead_id,)).fetchone():
                return None
            cur = db.execute(
                "INSERT INTO cv_runs(lead_id, parent_version_id, comment, language, category, status, stage, "
                "created_at, stated, picks) VALUES (?,?,?,?,?,'queued','queued',?,?,?)",
                (lead_id, parent_version_id, comment, language, category, now,
                 json.dumps(list(stated), ensure_ascii=False),
                 json.dumps(list(picks), ensure_ascii=False) if picks is not None else None))
            return cur.lastrowid

    def update_run(self, run_id: int, **changes: Any) -> None:
        unknown = set(changes) - set(self.RUN_FIELDS)
        if unknown:
            raise ValueError(f"not a run field: {sorted(unknown)}")
        with self._tx() as db:
            sets = ",".join(f"{c}=?" for c in changes)
            db.execute(f"UPDATE cv_runs SET {sets} WHERE id=?", [*changes.values(), run_id])

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute("SELECT r.*, (SELECT id FROM cv_versions v WHERE v.run_id = r.id) AS version_id "
                             "FROM cv_runs r WHERE r.id=?", (run_id,)).fetchone()
        if row is None:
            return None
        run = dict(row)
        run["stated"] = json.loads(run["stated"]) if run["stated"] else []
        run["picks"] = json.loads(run["picks"]) if run["picks"] else None      # None: the AI chooses the projects; []: none
        return run

    def active_run(self, lead_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute("SELECT id FROM cv_runs WHERE lead_id=? AND status IN ('queued','running') "
                             "ORDER BY id DESC LIMIT 1", (lead_id,)).fetchone()
        return self.get_run(row["id"]) if row else None

    def fail_unfinished_runs(self, code: str, message: str, now: str) -> int:
        """Runs a previous process left queued/running can never finish."""
        with self._tx() as db:
            cur = db.execute("UPDATE cv_runs SET status='failed', error_code=?, error_message=?, finished_at=? "
                             "WHERE status IN ('queued','running')", (code, message, now))
            return cur.rowcount

    # ---- CV versions ---------------------------------------------------------------------
    _VERSION_JSON = ("draft", "guard", "changes", "dropped")

    @classmethod
    def _version(cls, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        for key in cls._VERSION_JSON:
            d[key] = json.loads(d[key])
        d["ats"] = json.loads(d["ats"]) if d["ats"] else None       # None: stored before the ATS check
        # layout and outcome: a version stored before they existed changed no layout and has nothing to tell about requests
        d["layout"] = json.loads(d["layout"]) if d["layout"] else {"link_labels": {}, "section_titles": {}}
        d["outcome"] = json.loads(d["outcome"]) if d["outcome"] else {"not_done": [], "proposed": [], "applied": [], "language": None}
        d["fallback_used"] = bool(d["fallback_used"])
        d["saved"] = bool(d["saved"])
        d["stated"] = json.loads(d["stated"]) if d.get("stated") else []     # What of its comment was ticked "I did this"
        return d

    def count_versions(self) -> int:
        """How many CV versions the app has made at all."""
        with self._tx() as db:
            return db.execute("SELECT COUNT(*) FROM cv_versions").fetchone()[0]

    def next_version_n(self, lead_id: int) -> int:
        with self._tx() as db:
            return db.execute("SELECT COALESCE(MAX(n), 0) + 1 FROM cv_versions WHERE lead_id=?", (lead_id,)).fetchone()[0]

    def add_version(self, *, lead_id: int, run_id: int | None, n: int, category: str, language: str,
                    draft: dict, tex: str, pdf_path: str, guard: dict, changes: dict, dropped: list,
                    model: str, fallback_used: bool, now: str, ats: dict | None = None,
                    layout: dict | None = None, outcome: dict | None = None, target_name: str = "") -> int:
        """`layout`: what this CV changes on top of the default of Settings; `outcome`: what
        became of the requests of its comment."""
        with self._tx() as db:
            cur = db.execute(
                "INSERT INTO cv_versions(lead_id, run_id, n, category, language, draft, tex, pdf_path, guard, "
                "changes, dropped, model, fallback_used, created_at, ats, layout, outcome, target_name) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (lead_id, run_id, n, category, language, json.dumps(draft, ensure_ascii=False), tex, pdf_path,
                 json.dumps(guard, ensure_ascii=False), json.dumps(changes, ensure_ascii=False),
                 json.dumps(dropped, ensure_ascii=False), model, int(fallback_used), now,
                 json.dumps(ats, ensure_ascii=False) if ats else None,
                 json.dumps(layout, ensure_ascii=False) if layout else None,
                 json.dumps(outcome, ensure_ascii=False) if outcome else None, target_name))
            return cur.lastrowid

    _VERSION_SELECT = ("SELECT v.*, r.comment AS comment, r.parent_version_id AS parent_version_id, r.stated AS stated "
                       "FROM cv_versions v LEFT JOIN cv_runs r ON r.id = v.run_id")

    def get_version(self, version_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute(self._VERSION_SELECT + " WHERE v.id=?", (version_id,)).fetchone()
        return self._version(row) if row else None

    def list_versions(self, lead_id: int) -> list[dict[str, Any]]:
        """Version summaries of a lead, v1 first (no draft / tex / reports)."""
        with self._tx() as db:
            rows = db.execute(self._VERSION_SELECT + " WHERE v.lead_id=? ORDER BY v.n", (lead_id,)).fetchall()
        keep = ("id", "n", "category", "target_name", "language", "model", "fallback_used", "saved", "created_at",
                "comment", "parent_version_id")
        return [{k: v for k, v in self._version(r).items() if k in keep} for r in rows]

    def mark_proposal_added(self, version_id: int, proposed_id: str, bank_id: str) -> None:
        """The proposed bullet of a version was added to the Bank — maybe in other words — as `bank_id`."""
        with self._tx() as db:
            row = db.execute("SELECT outcome FROM cv_versions WHERE id=?", (version_id,)).fetchone()
            if row is None or not row["outcome"]:
                return
            outcome = json.loads(row["outcome"])
            for proposed in outcome.get("proposed", []):
                if proposed.get("bullet_id") == proposed_id:
                    proposed["added_as"] = bank_id
            db.execute("UPDATE cv_versions SET outcome=? WHERE id=?", (json.dumps(outcome, ensure_ascii=False), version_id))

    def drop_not_done(self, version_id: int, index: int, request: str) -> bool:
        """The user deleted item `index` of what this version left undone; `request` must still be its text (else
        the list changed meanwhile and nothing is deleted). Its later revisions are no longer told about it."""
        with self._tx() as db:
            row = db.execute("SELECT outcome FROM cv_versions WHERE id=?", (version_id,)).fetchone()
            if row is None or not row["outcome"]:
                return False
            outcome = json.loads(row["outcome"])
            undone = outcome.get("not_done", [])
            if not 0 <= index < len(undone) or undone[index].get("request") != request:
                return False
            del undone[index]
            db.execute("UPDATE cv_versions SET outcome=? WHERE id=?", (json.dumps(outcome, ensure_ascii=False), version_id))
            return True

    # ---- projects for a job: ideas to do, and drafts of the user's own project ---------------------
    @staticmethod
    def _project(row: sqlite3.Row) -> dict[str, Any]:
        return {**json.loads(row["data"]), **{k: row[k] for k in row.keys() if k != "data"}}

    def add_project_ideas(self, lead_id: int, ideas: Iterable[dict], model: str | None, now: str) -> None:
        with self._tx() as db:
            db.executemany("INSERT INTO project_ideas(lead_id, data, model, created_at) VALUES (?,?,?,?)",
                           [(lead_id, json.dumps(idea, ensure_ascii=False), model, now) for idea in ideas])

    def list_project_ideas(self, lead_id: int) -> list[dict[str, Any]]:
        """The ideas suggested for the lead, oldest first: their fields plus id, lead_id, model, created_at."""
        with self._tx() as db:
            rows = db.execute("SELECT * FROM project_ideas WHERE lead_id=? ORDER BY id", (lead_id,)).fetchall()
        return [self._project(r) for r in rows]

    def get_project_idea(self, idea_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute("SELECT * FROM project_ideas WHERE id=?", (idea_id,)).fetchone()
        return self._project(row) if row else None

    def update_project_idea(self, idea_id: int, **changes: Any) -> None:
        """Merge fields into a stored idea (`todo`, the user's plan to build it)."""
        with self._tx() as db:
            row = db.execute("SELECT data FROM project_ideas WHERE id=?", (idea_id,)).fetchone()
            if row is not None:
                db.execute("UPDATE project_ideas SET data=? WHERE id=?",
                           (json.dumps({**json.loads(row["data"]), **changes}, ensure_ascii=False), idea_id))

    def list_planned_ideas(self) -> list[dict[str, Any]]:
        """The ideas of every lead that the user planned to build and has not built yet, oldest first."""
        with self._tx() as db:
            rows = db.execute("SELECT * FROM project_ideas ORDER BY id").fetchall()
        ideas = [self._project(r) for r in rows]
        return [i for i in ideas if i.get("todo") and not i["todo"].get("done_on")]

    def add_project_draft(self, lead_id: int, data: dict, model: str | None, now: str, idea_id: int | None = None) -> int:
        with self._tx() as db:
            return db.execute("INSERT INTO project_drafts(lead_id, idea_id, data, model, created_at, updated_at) VALUES (?,?,?,?,?,?)",
                              (lead_id, idea_id, json.dumps(data, ensure_ascii=False), model, now, now)).lastrowid

    def get_project_draft(self, draft_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute("SELECT * FROM project_drafts WHERE id=?", (draft_id,)).fetchone()
        return self._project(row) if row else None

    def list_project_drafts(self, lead_id: int) -> list[dict[str, Any]]:
        with self._tx() as db:
            rows = db.execute("SELECT * FROM project_drafts WHERE lead_id=? ORDER BY id", (lead_id,)).fetchall()
        return [self._project(r) for r in rows]

    # what the Past projects of every job are read from (`pastprojects`)
    def _of_every_job(self, table: str) -> list[dict[str, Any]]:
        with self._tx() as db:
            rows = db.execute(f"SELECT t.*, l.company, l.title AS job_title FROM {table} t JOIN leads l ON l.id = t.lead_id "
                              "ORDER BY t.id").fetchall()
        return [self._project(r) for r in rows]

    def all_project_drafts(self) -> list[dict[str, Any]]:
        """The drafts of every job, oldest first, with the `company` and `job_title` of their job."""
        return self._of_every_job("project_drafts")

    def all_project_ideas(self) -> list[dict[str, Any]]:
        return self._of_every_job("project_ideas")

    def all_version_drafts(self) -> list[dict[str, Any]]:
        """The content of every CV version there is, oldest first, with the job it was made for."""
        with self._tx() as db:
            rows = db.execute("SELECT v.id, v.lead_id, v.language, v.created_at, v.draft, l.company, l.title AS job_title "
                              "FROM cv_versions v JOIN leads l ON l.id = v.lead_id ORDER BY v.id").fetchall()
        return [{**dict(r), "draft": json.loads(r["draft"])} for r in rows]

    def update_project_draft(self, draft_id: int, now: str, **changes: Any) -> None:
        """Merge fields into a stored draft."""
        with self._tx() as db:
            row = db.execute("SELECT data FROM project_drafts WHERE id=?", (draft_id,)).fetchone()
            if row is not None:
                db.execute("UPDATE project_drafts SET data=?, updated_at=? WHERE id=?",
                           (json.dumps({**json.loads(row["data"]), **changes}, ensure_ascii=False), now, draft_id))

    def delete_project_draft(self, draft_id: int) -> None:
        with self._tx() as db:
            db.execute("DELETE FROM project_drafts WHERE id=?", (draft_id,))

    def choose_version(self, version_id: int, now: str) -> bool:
        """Make the version the one CV chosen for its job's application: every other version of the job is
        unmarked in the same transaction, and a `cv_saved` event is recorded when the choice changes.
        → True when it changed."""
        with self._tx() as db:
            row = db.execute("SELECT lead_id, n FROM cv_versions WHERE id=?", (version_id,)).fetchone()
            if row is None:
                return False
            chosen = [r[0] for r in db.execute("SELECT id FROM cv_versions WHERE lead_id=? AND saved=1", (row[0],))]
            if chosen == [version_id]:
                return False
            db.execute("UPDATE cv_versions SET saved = (id = ?) WHERE lead_id=?", (version_id, row[0]))
            db.execute("INSERT INTO events(lead_id, at, kind, detail) VALUES (?, ?, 'cv_saved', ?)", (row[0], now, f"v{row[1]}"))
            return True

    # ---- applications and events ---------------------------------------------------------
    APPLICATION_FIELDS = ("status", "applied_on", "next_step", "follow_up_on", "notes", "created_on", "interview",
                          "rejection_stage", "ghosted_dismissed_on")

    @staticmethod
    def _application(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["interview"] = json.loads(d["interview"]) if d.get("interview") else None
        return d

    def find_lead_by_key(self, key: str) -> int | None:
        with self._tx() as db:
            row = db.execute("SELECT lead_id FROM lead_keys WHERE key=?", (key,)).fetchone()
        return row["lead_id"] if row else None

    def get_application(self, lead_id: int) -> dict[str, Any] | None:
        with self._tx() as db:
            row = db.execute("SELECT * FROM applications WHERE lead_id=?", (lead_id,)).fetchone()
        return self._application(row) if row else None

    def upsert_application(self, lead_id: int, *, now: str, today: str | None = None, **fields: Any) -> dict[str, Any]:
        """Create the lead's Application (it then needs a `status`) or change the given fields."""
        unknown = set(fields) - set(self.APPLICATION_FIELDS)
        if unknown:
            raise ValueError(f"not an application field: {sorted(unknown)}")
        if isinstance(fields.get("interview"), dict):
            fields["interview"] = json.dumps(fields["interview"], ensure_ascii=False)
        with self._tx() as db:
            db.execute("BEGIN IMMEDIATE")
            exists = db.execute("SELECT 1 FROM applications WHERE lead_id=?", (lead_id,)).fetchone()
            if not exists:
                if not fields.get("status"):
                    raise ValueError("a new application needs a status")
                fields.setdefault("created_on", today or now[:10])
                for text_field in ("next_step", "notes"):
                    fields[text_field] = fields.get(text_field) or ""
                cols = ["lead_id", *fields, "updated_at"]
                db.execute(f"INSERT INTO applications({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                           [lead_id, *fields.values(), now])
            elif fields:
                sets = ",".join(f"{c}=?" for c in fields)
                db.execute(f"UPDATE applications SET {sets}, updated_at=? WHERE lead_id=?",
                           [*fields.values(), now, lead_id])
        return self.get_application(lead_id)

    def list_applications(self) -> list[dict[str, Any]]:
        """Every Application with its lead's company, title and category, oldest first."""
        with self._tx() as db:
            rows = db.execute(
                "SELECT a.*, l.company, l.title, COALESCE(l.category_override, l.category) AS category, l.url "
                "FROM applications a JOIN leads l ON l.id = a.lead_id "
                "ORDER BY COALESCE(a.applied_on, a.created_on, ''), a.lead_id").fetchall()
        return [self._application(r) for r in rows]

    def chosen_cvs(self) -> list[dict[str, Any]]:
        """The CV chosen for each Application, newest first: {lead_id, company, title, status, version_id, n,
        language, created_at}."""
        with self._tx() as db:
            rows = db.execute(
                "SELECT a.lead_id, l.company, l.title, a.status, v.id AS version_id, v.n, v.language, v.created_at "
                "FROM applications a JOIN leads l ON l.id = a.lead_id JOIN cv_versions v ON v.lead_id = a.lead_id AND v.saved = 1 "
                "ORDER BY v.created_at DESC, v.id DESC").fetchall()
        return [dict(r) for r in rows]

    # ---- the people and the documents of a job ----------------------------------
    def get_lead_people(self, lead_id: int) -> dict[str, Any]:
        """{"contacts": list | None, "documents": list} — None: the user has not edited the contacts (the posting's count)."""
        with self._tx() as db:
            row = db.execute("SELECT contacts, documents FROM lead_people WHERE lead_id=?", (lead_id,)).fetchone()
        return {"contacts": json.loads(row["contacts"]) if row and row["contacts"] else None,
                "documents": json.loads(row["documents"]) if row and row["documents"] else []}

    def set_lead_people(self, lead_id: int, *, contacts: list | None = None, documents: list | None = None) -> None:
        with self._tx() as db:
            db.execute("INSERT OR IGNORE INTO lead_people(lead_id) VALUES (?)", (lead_id,))
            for column, value in (("contacts", contacts), ("documents", documents)):
                if value is not None:
                    db.execute(f"UPDATE lead_people SET {column}=? WHERE lead_id=?", (json.dumps(value, ensure_ascii=False), lead_id))

    # ---- the company's own job pages ---------------------------------------------------
    def get_company_source(self, company: str) -> dict[str, Any] | None:
        """`company`: `company_key` of its name."""
        with self._tx() as db:
            row = db.execute("SELECT * FROM company_sources WHERE company=?", (company,)).fetchone()
        return dict(row) if row else None

    def list_company_sources(self) -> list[dict[str, Any]]:
        with self._tx() as db:
            return [dict(row) for row in db.execute("SELECT * FROM company_sources ORDER BY company")]

    def set_company_source(self, company: str, kind: str, slug: str, url: str, origin: str, at: str) -> None:
        with self._tx() as db:
            db.execute("INSERT INTO company_sources(company, kind, slug, url, origin, at) VALUES (?, ?, ?, ?, ?, ?) "
                       "ON CONFLICT(company) DO UPDATE SET kind=excluded.kind, slug=excluded.slug, url=excluded.url, "
                       "origin=excluded.origin, at=excluded.at", (company, kind, slug, url, origin, at))

    def set_lead_link(self, lead_id: int, url: str, at: str) -> None:
        with self._tx() as db:
            db.execute("INSERT INTO lead_links(lead_id, url, at) VALUES (?, ?, ?) "
                       "ON CONFLICT(lead_id) DO UPDATE SET url=excluded.url, at=excluded.at", (lead_id, url, at))

    def delete_lead_link(self, lead_id: int) -> None:
        with self._tx() as db:
            db.execute("DELETE FROM lead_links WHERE lead_id=?", (lead_id,))

    def get_cached(self, url: str) -> dict[str, str] | None:
        with self._tx() as db:
            row = db.execute("SELECT at, value FROM web_cache WHERE url=?", (url,)).fetchone()
        return dict(row) if row else None

    def put_cached(self, url: str, at: str, value: str) -> None:
        with self._tx() as db:
            db.execute("INSERT INTO web_cache(url, at, value) VALUES (?, ?, ?) "
                       "ON CONFLICT(url) DO UPDATE SET at=excluded.at, value=excluded.value", (url, at, value))
            db.execute("DELETE FROM web_cache WHERE at < ?", (at[:10],))      # what is older than today is of no use: read for a day only

    def add_event(self, lead_id: int, at: str, kind: str, detail: str = "") -> None:
        with self._tx() as db:
            db.execute("INSERT INTO events(lead_id, at, kind, detail) VALUES (?,?,?,?)", (lead_id, at, kind, detail))

    def list_events(self, lead_id: int) -> list[dict[str, Any]]:
        with self._tx() as db:
            rows = db.execute("SELECT id, at, kind, detail FROM events WHERE lead_id=? ORDER BY id", (lead_id,)).fetchall()
        return [dict(r) for r in rows]

    def list_all_events(self) -> list[dict[str, Any]]:
        """Every event of every lead, oldest first: `[{lead_id, at, kind, detail}]`."""
        with self._tx() as db:
            return [dict(r) for r in db.execute("SELECT lead_id, at, kind, detail FROM events ORDER BY at, id")]

    def events_of_kinds(self, kinds: tuple[str, ...]) -> list[dict[str, Any]]:
        """Every event of these kinds, oldest first: `[{lead_id, at, kind, detail}]`."""
        marks = ",".join("?" * len(kinds))
        with self._tx() as db:
            return [dict(r) for r in db.execute(f"SELECT lead_id, at, kind, detail FROM events WHERE kind IN ({marks}) ORDER BY at, id", kinds)]

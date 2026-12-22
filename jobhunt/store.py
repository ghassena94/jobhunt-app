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
    # T135: the sentences of the run's comment the user ticked "I did this" (a JSON list). NULL: a run made before
    # ticks existed — the facts it accepted from its comment stay with its versions (`outcome.proposed`).
    """
    ALTER TABLE cv_runs ADD COLUMN stated TEXT;
    """,
    # T156: the interview of an application (JSON: at, place, interviewer, thanked_on, followed_up_on) — and, T166, the
    # people of a job (JSON list: name, role, email, linkedin), the user's own once they edit what the posting names;
    # the documents of the posting the user ticked as ready (T165).
    """
    ALTER TABLE applications ADD COLUMN interview TEXT;
    CREATE TABLE lead_people(lead_id INTEGER PRIMARY KEY REFERENCES leads(id), contacts TEXT, documents TEXT);
    """,
    # T183: where a company lists its own jobs (a job board with its name there, or its careers site — from the
    # links of the user's leads, confirmed by the user, or pasted), the link of a job at the company the user picked
    # for a lead (the lists own `leads.platforms`: an import would overwrite it there), and what a public address
    # answered, kept for a day (a board's listing, a robots.txt).
    """
    CREATE TABLE company_sources(company TEXT PRIMARY KEY, kind TEXT NOT NULL, slug TEXT NOT NULL DEFAULT '', url TEXT NOT NULL,
                                 origin TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE lead_links(lead_id INTEGER PRIMARY KEY REFERENCES leads(id), url TEXT NOT NULL, at TEXT NOT NULL);
    CREATE TABLE web_cache(url TEXT PRIMARY KEY, at TEXT NOT NULL, value TEXT NOT NULL);
    """,
    # T186: a job the user archived (the old "hidden") says why — no longer available, not for them, or something
    # else in their words — and since when. A job hidden before has no reason.
    """
    ALTER TABLE leads ADD COLUMN archive_reason TEXT;
    ALTER TABLE leads ADD COLUMN archive_note TEXT;
    ALTER TABLE leads ADD COLUMN archived_on TEXT;
    """,
]

REPOST_AFTER_DAYS = 7           # a posting date this much later than the last known one is a new posting (T39)

# Lead columns owned by the import; user state (saved, hidden, notes, category_override) is never in here.
IMPORT_FIELDS = ("company", "title", "url", "category", "fit", "label", "location", "remote",
                 "posted_date", "date_approx", "listing_status", "platforms", "origins")
LEAD_SELECT = """
    SELECT l.*, a.status AS application_status,
           (SELECT MAX(n) FROM cv_versions v WHERE v.lead_id = l.id) AS cv_versions,
           (SELECT p.ws_check FROM postings p WHERE p.lead_id = l.id) AS ws_check,
           (SELECT p.facts FROM postings p WHERE p.lead_id = l.id) AS posting_facts,
           (SELECT json_extract(n.data, '$.score') FROM analyses n WHERE n.lead_id = l.id ORDER BY n.id DESC LIMIT 1) AS fit_score,
           (SELECT COUNT(*) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'reposted') AS reposts,
           (SELECT MIN(substr(h.detail, 1, 10)) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'reposted') AS first_posted,
           (SELECT MAX(substr(h.detail, -10)) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'reposted') AS newest_posted,
           (SELECT COUNT(*) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'relisted') AS relisted,
           (SELECT MAX(h.at) FROM lead_history h WHERE h.lead_id = l.id AND h.kind IN ('reposted', 'relisted')) AS news_at,
           (SELECT MAX(h.at) FROM lead_history h WHERE h.lead_id = l.id AND h.kind = 'gone') AS gone_at,
           (SELECT k.url FROM lead_links k WHERE k.lead_id = l.id) AS own_url
    FROM leads l LEFT JOIN applications a ON a.lead_id = l.id
"""


DOC_KINDS = ("cover_letter", "interview_prep", "follow_up", "form_answers")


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
        check = d.pop("ws_check")
        d["posting_warning"] = bool(check) and not json.loads(check).get("ok", True)
        d["posting_facts"] = json.loads(d["posting_facts"]) if d["posting_facts"] else None
        d["first_posted"] = min((day for day in (d["first_posted"], d["posted_date"]) if day), default=None)
        d["newest_posted"] = max((day for day in (d["newest_posted"], d["posted_date"]) if day), default=None)   # T42
        d["relisted"] = bool(d["relisted"])
        # T183: the job's page at the company, picked by the user — the first of the lead's links (the lists' own
        # `platforms` column is left alone: the next import writes it again)
        if d["own_url"] and all(p.get("url") != d["own_url"] for p in d["platforms"]):
            d["platforms"] = [{"name": "Company site", "url": d["own_url"]}, *d["platforms"]]
        return d

    def upsert_lead(self, lead: dict[str, Any], keys: Iterable[str], now: str) -> tuple[int, bool]:
        """Create the lead, or refresh the import-owned fields of the lead that already holds one
        of `keys`. Returns (lead id, created). User state is left alone.
        What the refresh would lose is kept in `lead_history` (T39): `relisted` when the lead was gone,
        `reposted` (`<old> → <new>`) for every posting date — the lead's own or one of `lead["seen_dates"]`,
        the dates of all list rows of this job — that is REPOST_AFTER_DAYS or more after the last known one."""
        keys = sorted(set(keys))
        values = {f: lead[f] for f in IMPORT_FIELDS}
        values["platforms"] = json.dumps(values["platforms"], ensure_ascii=False)
        values["origins"] = json.dumps(values["origins"], ensure_ascii=False)
        values["date_approx"] = int(bool(values["date_approx"]))
        with self._tx() as db:
            db.execute("BEGIN IMMEDIATE")              # look up and insert as one step: two imports at once made two leads (review 2)
            marks = ",".join("?" * len(keys))
            row = db.execute(f"SELECT MIN(lead_id) FROM lead_keys WHERE key IN ({marks})", keys).fetchone()
            lead_id, created = row[0], False
            known: list[str] = []                      # posting dates this lead is already known to have had
            if lead_id is not None:
                old = db.execute("SELECT posted_date, gone FROM leads WHERE id=?", (lead_id,)).fetchone()
                if old["gone"]:
                    db.execute("INSERT INTO lead_history(lead_id, at, kind) VALUES (?, ?, 'relisted')", (lead_id, now))
                known = [old["posted_date"]] if old["posted_date"] else []
                for h in db.execute("SELECT detail FROM lead_history WHERE lead_id=? AND kind='reposted'", (lead_id,)):
                    known += h["detail"].split(" → ")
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
            seen = sorted({day for day in [*(lead.get("seen_dates") or []), lead["posted_date"]] if day})
            last = max(known) if known else (seen[0] if seen else None)
            for day in seen:
                if (_date.fromisoformat(day) - _date.fromisoformat(last)).days >= REPOST_AFTER_DAYS:
                    db.execute("INSERT INTO lead_history(lead_id, at, kind, detail) VALUES (?, ?, 'reposted', ?)",
                               (lead_id, now, f"{last} → {day}"))
                    last = day
        return lead_id, created

    def lead_history(self, lead_id: int) -> list[dict[str, Any]]:
        """What the import saw happen to the lead, oldest first: `reposted`, `gone`, `relisted`."""
        with self._tx() as db:
            rows = db.execute("SELECT at, kind, detail FROM lead_history WHERE lead_id=? ORDER BY id", (lead_id,)).fetchall()
        return [dict(r) for r in rows]

    def forget_keys(self, keys: Iterable[str]) -> None:
        """Drop dedupe keys that turned out not to identify a single job."""
        with self._tx() as db:
            db.executemany("DELETE FROM lead_keys WHERE key = ?", [(k,) for k in set(keys)])

    def imported_lead(self, keys: Iterable[str]) -> dict[str, Any] | None:
        """The import-owned fields, as stored, of the lead `upsert_lead` would refresh for `keys` — None if it is new."""
        keys = sorted(set(keys))
        with self._tx() as db:
            row = db.execute(f"SELECT * FROM leads WHERE id = (SELECT MIN(lead_id) FROM lead_keys WHERE key IN "
                             f"({','.join('?' * len(keys))}))", keys).fetchone()
        if row is None:
            return None
        return {f: json.loads(row[f]) if f in ("platforms", "origins") else row[f] for f in IMPORT_FIELDS}

    def mark_gone(self, seen_ids: Iterable[int], lists: Iterable[str], now: str = "",
                  keep: Iterable[str] = ()) -> list[dict[str, Any]]:
        """Flag leads that came from one of `lists` but were not seen in this import — never one that (also) came
        from a list in `keep` (a list that is no longer read, T202). Returns the leads that are newly gone."""
        seen, lists, keep = set(seen_ids), set(lists), set(keep)
        newly_gone = []
        with self._tx() as db:
            for row in db.execute(LEAD_SELECT + " WHERE l.gone = 0").fetchall():
                lead = self._lead(row)
                came = {o["list"] for o in lead["origins"]}
                if lead["id"] in seen or not came & lists or came & keep:
                    continue
                db.execute("UPDATE leads SET gone=1 WHERE id=?", (lead["id"],))
                db.execute("INSERT INTO lead_history(lead_id, at, kind) VALUES (?, ?, 'gone')", (lead["id"], now))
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
        active = self.active_run(lead_id)
        return {"lead": lead, "posting": self.get_posting(lead_id), "application": self.get_application(lead_id),
                "events": self.list_events(lead_id), "history": self.lead_history(lead_id),
                "versions": self.list_versions(lead_id), "active_run": active["id"] if active else None,
                "analysis": self.latest_analysis(lead_id),
                "docs": {kind: self.latest_doc(lead_id, kind) for kind in DOC_KINDS}}

    def set_lead_flags(self, lead_id: int, *, saved: bool | None = None, hidden: bool | None = None,
                       notes: str | None = None, category: str | None = None, archive_reason: str | None = None,
                       archive_note: str | None = None, archived_on: str | None = None) -> dict[str, Any] | None:
        """`hidden` is "archived" (T186): archiving stores the reason, the user's note and the day; restoring clears them."""
        changes: dict[str, Any] = {}
        if saved is not None:
            changes["saved"] = int(saved)
        if hidden is not None:
            changes["hidden"] = int(hidden)
            changes["archive_reason"] = archive_reason if hidden else None
            changes["archive_note"] = (archive_note or "").strip() or None if hidden else None
            changes["archived_on"] = archived_on if hidden else None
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

    def first_import_at(self) -> str | None:
        with self._tx() as db:
            row = db.execute("SELECT at FROM imports ORDER BY id LIMIT 1").fetchone()
        return row["at"] if row else None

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
        "" when it was looked at and is neither, so the backfill does not look again (T63)."""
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
    RUN_FIELDS = ("status", "stage", "error_code", "error_message", "finished_at", "provider", "model", "pack_result")

    def create_run(self, lead_id: int, *, comment: str, language: str, category: str | None,
                   parent_version_id: int | None, now: str, pack: bool = False,
                   questions: list[str] | None = None, stated: Sequence[str] = ()) -> int | None:
        """A queued run for the lead, or None when the lead already has a queued/running one.
        `pack`: an apply-pack run (T33) with the `questions` of the form."""
        with self._tx() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM cv_runs WHERE lead_id=? AND status IN ('queued','running')",
                          (lead_id,)).fetchone():
                return None
            cur = db.execute(
                "INSERT INTO cv_runs(lead_id, parent_version_id, comment, language, category, status, stage, "
                "created_at, pack, pack_questions, stated) VALUES (?,?,?,?,?,'queued','queued',?,?,?,?)",
                (lead_id, parent_version_id, comment, language, category, now, int(pack),
                 json.dumps(questions or [], ensure_ascii=False) if pack else None,
                 json.dumps(list(stated), ensure_ascii=False)))
            return cur.lastrowid

    def update_run(self, run_id: int, **changes: Any) -> None:
        unknown = set(changes) - set(self.RUN_FIELDS)
        if unknown:
            raise ValueError(f"not a run field: {sorted(unknown)}")
        if isinstance(changes.get("pack_result"), dict):
            changes["pack_result"] = json.dumps(changes["pack_result"], ensure_ascii=False)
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
        run["pack"] = bool(run["pack"])
        for key in ("pack_questions", "pack_result"):
            run[key] = json.loads(run[key]) if run[key] else None
        run["stated"] = json.loads(run["stated"]) if run["stated"] else []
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
        d["ats"] = json.loads(d["ats"]) if d["ats"] else None       # None: stored before the ATS check (T40)
        # T99–T102; a version stored before them changed no layout and has nothing to tell about requests
        d["layout"] = json.loads(d["layout"]) if d["layout"] else {"link_labels": {}, "section_titles": {}}
        d["outcome"] = json.loads(d["outcome"]) if d["outcome"] else {"not_done": [], "proposed": [], "applied": [], "language": None}
        d["fallback_used"] = bool(d["fallback_used"])
        d["stated"] = json.loads(d["stated"]) if d.get("stated") else []     # T135: what of its comment was ticked "I did this"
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
                    layout: dict | None = None, outcome: dict | None = None) -> int:
        """`layout` (T99): what this CV changes on top of the default of Settings; `outcome` (T102): what
        became of the requests of its comment."""
        with self._tx() as db:
            cur = db.execute(
                "INSERT INTO cv_versions(lead_id, run_id, n, category, language, draft, tex, pdf_path, guard, "
                "changes, dropped, model, fallback_used, created_at, ats, layout, outcome) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (lead_id, run_id, n, category, language, json.dumps(draft, ensure_ascii=False), tex, pdf_path,
                 json.dumps(guard, ensure_ascii=False), json.dumps(changes, ensure_ascii=False),
                 json.dumps(dropped, ensure_ascii=False), model, int(fallback_used), now,
                 json.dumps(ats, ensure_ascii=False) if ats else None,
                 json.dumps(layout, ensure_ascii=False) if layout else None,
                 json.dumps(outcome, ensure_ascii=False) if outcome else None))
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
        keep = ("id", "n", "category", "language", "model", "fallback_used", "saved_folder", "created_at",
                "comment", "parent_version_id")
        return [{k: v for k, v in self._version(r).items() if k in keep} for r in rows]

    def mark_proposal_added(self, version_id: int, proposed_id: str, bank_id: str) -> None:
        """T104: the proposed bullet of a version was added to the Bank — maybe in other words — as `bank_id`."""
        with self._tx() as db:
            row = db.execute("SELECT outcome FROM cv_versions WHERE id=?", (version_id,)).fetchone()
            if row is None or not row["outcome"]:
                return
            outcome = json.loads(row["outcome"])
            for proposed in outcome.get("proposed", []):
                if proposed.get("bullet_id") == proposed_id:
                    proposed["added_as"] = bank_id
            db.execute("UPDATE cv_versions SET outcome=? WHERE id=?", (json.dumps(outcome, ensure_ascii=False), version_id))

    # ---- projects for a job (T111): ideas to do, and drafts of the user's own project ---------------------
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
        """Merge fields into a stored idea (T132: `todo`, the user's plan to build it)."""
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

    def set_version_saved(self, version_id: int, folder: str) -> None:
        with self._tx() as db:
            db.execute("UPDATE cv_versions SET saved_folder=? WHERE id=?", (folder, version_id))

    # ---- applications and events ---------------------------------------------------------
    APPLICATION_FIELDS = ("status", "applied_on", "next_step", "follow_up_on", "folder", "notes", "created_on",
                          "tracker_row", "interview")

    @staticmethod
    def _application(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["interview"] = json.loads(d["interview"]) if d.get("interview") else None      # T156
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
        """Create the lead's Application (it then needs a `status`) or change the given fields.
        `tracker_row` is the row as last read from / written to tracker.md."""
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

    def folder_owner(self, folder: str) -> int | None:
        """The lead whose Application uses this folder (relative to application_cvs/)."""
        with self._tx() as db:
            row = db.execute("SELECT lead_id FROM applications WHERE folder=?", (folder,)).fetchone()
        return row["lead_id"] if row else None

    # ---- the people and the documents of a job (T165, T166) ----------------------------------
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

    # ---- the company's own job pages (T183) ---------------------------------------------------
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

    def last_event_times(self) -> dict[int, str]:
        """lead id → the time of its newest event."""
        with self._tx() as db:
            return {r["lead_id"]: r["at"] for r in db.execute("SELECT lead_id, MAX(at) AS at FROM events GROUP BY lead_id")}

    def events_of_kinds(self, kinds: tuple[str, ...]) -> list[dict[str, Any]]:
        """Every event of these kinds, oldest first: `[{lead_id, at, kind, detail}]`."""
        marks = ",".join("?" * len(kinds))
        with self._tx() as db:
            return [dict(r) for r in db.execute(f"SELECT lead_id, at, kind, detail FROM events WHERE kind IN ({marks}) ORDER BY at, id", kinds)]

    def set_tracker_row(self, lead_id: int, line: str) -> None:
        """Remember the row as written to tracker.md (does not count as a change of the Application)."""
        with self._tx() as db:
            db.execute("UPDATE applications SET tracker_row=? WHERE lead_id=?", (line, lead_id))

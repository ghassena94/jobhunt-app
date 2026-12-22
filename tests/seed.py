"""The jobs every test starts with (tests/fixtures/leads.json): written straight into the database, the way the
app stores them. Lead ids follow the order of the file, starting at 1."""
from __future__ import annotations

import json
from pathlib import Path

from jobhunt.store import Store

LEADS = Path(__file__).parent / "fixtures" / "leads.json"


def seed_leads(store: Store, now: str) -> None:
    import sqlite3
    for lead in json.loads(LEADS.read_text(encoding="utf-8")):
        reposted = [h["detail"][-10:] for h in lead["history"] if h["kind"] == "reposted"]
        last = max([d for d in (lead["posted_date"], *reposted) if d], default=None)
        lead_id, _ = store.add_lead({**lead, "last_alert": last if lead["came_in"] == "alert" else None}, lead["keys"], now)
        if lead["history"]:
            db = sqlite3.connect(store.db_path)
            with db:
                db.executemany("INSERT INTO lead_history(lead_id, at, kind, detail) VALUES (?, ?, ?, ?)",
                               [(lead_id, h["at"], h["kind"], h["detail"]) for h in lead["history"]])
            db.close()

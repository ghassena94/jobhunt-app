""""Fetch new jobs" (T191): read the new alert e-mails, add their jobs to the alerts list, import — one click, no AI.

What it remembers (~/.jobhunt/alerts_state.json, 0600): the Message-IDs of the mails already read (so a second click
adds nothing twice) and the time and result of the last fetch. The mails themselves are never stored.
"""
from __future__ import annotations

import json
import os
import tempfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable

from ..leads.importer import one_at_a_time
from . import leadlist
from .imap import MailError, fetch_alert_mails
from .parse import parse_mail

FIRST_DAYS = 30            # the first fetch looks this far back
OVERLAP_DAYS = 2           # later fetches start a little before the last one (IMAP SINCE is by day)
MAX_REMEMBERED = 5000


class NotConnected(Exception):
    pass


def _state_path(home: Path) -> Path:
    return home / "alerts_state.json"


def load_state(home: Path) -> dict:
    try:
        state = json.loads(_state_path(home).read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(home: Path, state: dict) -> None:
    home.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=home, prefix=".alerts-", suffix=".tmp")          # created 0600
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(tmp, _state_path(home))


def since_day(state: dict, today: date) -> date:
    last = state.get("last_day")
    try:
        return date.fromisoformat(last) - timedelta(days=OVERLAP_DAYS) if last else today - timedelta(days=FIRST_DAYS)
    except ValueError:
        return today - timedelta(days=FIRST_DAYS)


@one_at_a_time
def fetch_new_jobs(*, home: Path, repo: Path, address: str | None, password: str | None, today: date, now: str,
                   import_leads: Callable[[], str | None], connect: Callable | None = None) -> dict[str, Any]:
    """Raises NotConnected (no address / password) or MailError. → {"mails", "new", "by_source", "unreadable",
    "skipped_known", "since", "at", "import_error"}."""
    if not address or not password:
        raise NotConnected("Connect the mailbox of your job alerts first: Settings → Job alerts.")
    if not (repo / "application_cvs").is_dir():
        raise MailError(f"CV repo not found at {repo} — check Settings.")
    state = load_state(home)
    read = list(state.get("read", []))
    since = since_day(state, today)
    mails = fetch_alert_mails(address, password, since, skip=set(read), connect=connect)

    jobs, unreadable, per_mail = [], Counter(), Counter()
    for mail in mails:
        source, found, is_alert = parse_mail(mail.sender, mail.subject, mail.text, mail.html)
        if source is None:
            continue
        if is_alert and not found:
            unreadable[source] += 1
        per_mail[source] += 1
        jobs += [(job, mail.day) for job in found]

    seen, new = leadlist.merge(leadlist.load_seen(repo), jobs, leadlist.known_keys(repo))
    if new or mails:
        leadlist.write(repo, seen, today, len(new))
    by_source = Counter(seen[key]["platform"].split()[0] for key in new)

    state["read"] = (read + [m.message_id for m in mails])[-MAX_REMEMBERED:]
    state["last_day"] = today.isoformat()
    result = {"mails": len(mails), "new": len(new), "by_source": dict(by_source), "unreadable": dict(unreadable),
              "found": len(jobs), "since": since.isoformat(), "at": now}
    state["last"] = result
    save_state(home, state)
    result["import_error"] = import_leads() if (new or mails) else None
    return result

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
from .parse import AlertJob, parse_mail
from .stepstone import job_url

FIRST_DAYS = 30            # the first fetch looks this far back
OVERLAP_DAYS = 2           # later fetches start a little before the last one (IMAP SINCE is by day)
MAX_REMEMBERED = 5000
MAX_RESOLVE = 25           # StepStone click links asked per fetch (T203); cards beyond it wait for the next fetch
MAX_UNRESOLVED = 500       # StepStone jobs (company and title, no link) remembered as not resolving: not asked again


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


def _stepstone_jobs(cards: list[tuple[AlertJob, date, str]], seen: dict, resolve: Callable[[str], str | None] | None,
                    failed: list[str]) -> tuple[list[tuple[AlertJob, date]], dict[str, int], set[str]]:
    """StepStone cards (card, day of its mail, Message-ID) → jobs with their id and clean address (T203).
    → (jobs, {"resolved", "unresolved", "waiting"}, the Message-IDs of mails with a card that waits).
    A card costs one request to StepStone, so none is made for a card the list would not keep (place, title), for
    one whose job the list already has from StepStone (same company and title — later mails repeat a job under a new
    link), for one that did not resolve before (`failed`, added to here: company and title, never the link) or twice
    in one fetch; at most MAX_RESOLVE are made. The click link ends here: it is not in what is returned."""
    jobs, count, waiting = [], {"resolved": 0, "unresolved": 0, "waiting": 0}, set()
    have = {leadlist.same_job(r.get("company", ""), r.get("title", "")) for r in seen.values()
            if any("stepstone." in str(url) for url in (r.get("url"), *(l[1] for l in r.get("links", []))))}
    have |= set(failed)
    asked = 0
    for card, day, ident in sorted(cards, key=lambda c: c[1], reverse=True):
        same = leadlist.same_job(card.company, card.title)
        if same in have or leadlist.wanted(card) is None:
            continue
        if asked >= MAX_RESOLVE:
            count["waiting"] += 1
            waiting.add(ident)
            continue
        have.add(same)
        asked += bool(resolve)
        job_id = resolve(card.link) if resolve else None
        if not job_id:
            count["unresolved"] += 1
            if resolve:
                failed.append(same)
            continue
        count["resolved"] += 1
        jobs.append((AlertJob(card.source, card.title, card.company, card.location, job_url(job_id), "ss:" + job_id), day))
    return jobs, count, waiting


@one_at_a_time
def fetch_new_jobs(*, home: Path, repo: Path, address: str | None, password: str | None, today: date, now: str,
                   import_leads: Callable[[], str | None], connect: Callable | None = None,
                   resolve: Callable[[str], str | None] | None = None) -> dict[str, Any]:
    """Raises NotConnected (no address / password) or MailError. → {"mails", "new", "by_source", "unreadable",
    "found", "stepstone", "since", "at", "import_error"}. `resolve`: a StepStone card's click link → its job id
    (`stepstone.resolve_click`); without it no StepStone link is requested and those cards count as unresolved."""
    if not address or not password:
        raise NotConnected("Connect the mailbox of your job alerts first: Settings → Job alerts.")
    if not (repo / "application_cvs").is_dir():
        raise MailError(f"CV repo not found at {repo} — check Settings.")
    state = load_state(home)
    read = list(state.get("read", []))
    since = since_day(state, today)
    mails = fetch_alert_mails(address, password, since, skip=set(read), connect=connect)

    jobs, cards, unreadable, per_mail = [], [], Counter(), Counter()
    for mail in mails:
        source, found, is_alert = parse_mail(mail.sender, mail.subject, mail.text, mail.html)
        if source is None:
            continue
        if is_alert and not found:
            unreadable[source] += 1
        per_mail[source] += 1
        jobs += [(job, mail.day) for job in found if not job.link]
        cards += [(job, mail.day, mail.message_id) for job in found if job.link]

    before = leadlist.load_seen(repo)
    failed = [str(f) for f in state.get("stepstone_unresolved", [])]
    resolved, stepstone, waiting = _stepstone_jobs(cards, before, resolve, failed)
    state["stepstone_unresolved"] = failed[-MAX_UNRESOLVED:]
    jobs += resolved
    seen, new = leadlist.merge(before, jobs)
    if new or mails:
        leadlist.write(repo, seen, today, len(new))
    by_source = Counter(seen[key]["platform"].split()[0] for key in new)

    # a mail with a card that waits is read again at the next fetch — and the next fetch looks as far back as this one
    state["read"] = (read + [m.message_id for m in mails if m.message_id not in waiting])[-MAX_REMEMBERED:]
    if not waiting:
        state["last_day"] = today.isoformat()
    result = {"mails": len(mails), "new": len(new), "by_source": dict(by_source), "unreadable": dict(unreadable),
              "found": len(jobs), "stepstone": stepstone, "since": since.isoformat(), "at": now}
    state["last"] = result
    save_state(home, state)
    result["import_error"] = import_leads() if (new or mails) else None
    return result

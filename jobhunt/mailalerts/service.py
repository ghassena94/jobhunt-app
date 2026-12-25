""""Fetch new jobs": read the new alert e-mails and add their jobs to the database — one click, no AI.

What it remembers (in the database): the Message-IDs of the mails already read (so a second click adds nothing
twice), the StepStone jobs whose link did not resolve, and the time and result of the last fetch. The mails
themselves are never stored.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Iterable, Sequence

from ..candidate import DEFAULT_COUNTRY
from ..leads.jobs import one_at_a_time
from ..leads.keys import lead_keys
from ..store import STALE_AFTER_DAYS, Store
from ..targets import Target, sort_title
from . import rules
from .imap import MailError, fetch_alert_mails
from .parse import LABEL, AlertJob, parse_mail
from .stepstone import job_url

FIRST_DAYS = 30            # the first fetch looks this far back
OVERLAP_DAYS = 2           # later fetches start a little before the last one (IMAP SINCE is by day)
MAX_REMEMBERED = 5000
MAX_RESOLVE = 25           # StepStone click links asked per fetch; cards beyond it wait for the next fetch
MAX_UNRESOLVED = 500       # StepStone jobs (company and title, no link) remembered as not resolving: not asked again
STATE_KEY = "alerts"


class NotConnected(Exception):
    pass


def load_state(store: Store, home: Path | None = None) -> dict:
    """What the fetches remember. A state left in ~/.jobhunt/alerts_state.json by an older JobHunt is read once."""
    raw = store.get_state(STATE_KEY)
    if raw is None and home is not None:
        try:
            raw = (home / "alerts_state.json").read_text(encoding="utf-8")
        except OSError:
            raw = None
    try:
        state = json.loads(raw) if raw else {}
    except ValueError:
        state = {}
    return state if isinstance(state, dict) else {}


def save_state(store: Store, state: dict, home: Path | None = None) -> None:
    store.set_state(STATE_KEY, json.dumps(state))
    old = home / "alerts_state.json" if home is not None else None
    if old is not None and old.exists():
        old.replace(old.with_name("alerts_state.json.moved-to-database"))     # read once; the database has it now


def forget_read_mails(store: Store) -> None:
    """The next fetch reads the last FIRST_DAYS of alert mail again — after the places changed, so jobs skipped
    before can come in. Jobs already in the database are not added twice."""
    state = load_state(store)
    state.pop("read", None)
    state.pop("last_day", None)
    save_state(store, state)


def mark_undone(store: Store, batch: str, restored: int) -> None:
    """The last fetch's archiving was undone: its result says so (`undone`: how many came back)."""
    state = load_state(store)
    if (state.get("last") or {}).get("archive_batch") == batch:
        state["last"]["undone"] = restored
        save_state(store, state)


def since_day(state: dict, today: date) -> date:
    last = state.get("last_day")
    try:
        return date.fromisoformat(last) - timedelta(days=OVERLAP_DAYS) if last else today - timedelta(days=FIRST_DAYS)
    except ValueError:
        return today - timedelta(days=FIRST_DAYS)


def _stepstone_jobs(cards: list[tuple[AlertJob, date, str]], have: set[str], resolve: Callable[[str], str | None] | None,
                    failed: list[str], keep: Callable[[AlertJob], bool]) -> tuple[list[tuple[AlertJob, date]], dict[str, int], set[str]]:
    """StepStone cards (card, day of its mail, Message-ID) → jobs with their id and clean address.
    → (jobs, {"resolved", "unresolved", "waiting"}, the Message-IDs of mails with a card that waits).
    A card costs one request to StepStone, so none is made for a card JobHunt would not keep (`keep`), for one whose
    job is already known from StepStone (`have`: same company and title — later mails repeat a job under a new
    link), for one that did not resolve before (`failed`, added to here: company and title, never the link) or twice
    in one fetch; at most MAX_RESOLVE are made. The click link ends here: it is not in what is returned."""
    jobs, count, waiting = [], {"resolved": 0, "unresolved": 0, "waiting": 0}, set()
    have = have | set(failed)
    asked = 0
    for card, day, ident in sorted(cards, key=lambda c: c[1], reverse=True):
        same = rules.same_job(card.company, card.title)
        if same in have or not keep(card):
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


def _stepstone_known(store: Store) -> set[str]:
    """Company and title of every job that already has a StepStone link."""
    return {rules.same_job(l["company"], l["title"]) for l in store.list_leads()
            if any("stepstone." in str(url) for url in (l["url"], *(p["url"] for p in l["platforms"])))}


def _add(store: Store, job: AlertJob, day: date, now: str, country: str = DEFAULT_COUNTRY,
         targets: Sequence[Target] = ()) -> tuple[int, bool]:
    lead = {"company": job.company, "title": job.title, "url": job.url, "category": sort_title(job.title, targets),
            "label": "", "location": job.location,
            "remote": "fully" if rules.is_remote(job.location, country) else "", "posted_date": day.isoformat(),
            "date_approx": False, "platforms": [{"name": LABEL[job.source], "url": job.url}], "came_in": "alert"}
    return store.record_alert(lead, lead_keys(job.company, job.title, [job.url]) | {job.key}, now)


@one_at_a_time
def fetch_new_jobs(*, store: Store, address: str | None, password: str | None, today: date, now: str,
                   places: Iterable[str], remote: bool, home: Path | None = None, connect: Callable | None = None,
                   resolve: Callable[[str], str | None] | None = None, country: str = DEFAULT_COUNTRY,
                   targets: Sequence[Target] = ()) -> dict[str, Any]:
    """Raises NotConnected (no address / password) or MailError. → {"mails", "new", "by_source", "unreadable",
    "found", "stepstone", "since", "at", "archived", "archive_batch"}. A job is kept when `rules.wanted` says so for
    the candidate's `places` and `remote`, and sorted into their `targets`. `resolve`: a StepStone card's click link → its job id
    (`stepstone.resolve_click`); without it no StepStone link is requested and those cards count as unresolved.
    At the end every job untouched for more than STALE_AFTER_DAYS after its Last alert is archived as Stale;
    `archive_batch` names them for `Store.undo_archive`."""
    if not address or not password:
        raise NotConnected("Connect the mailbox of your job alerts first: Settings → Job alerts.")
    places = list(places)
    keep = lambda job: rules.wanted(job, places, remote, country)
    state = load_state(store, home)
    read = list(state.get("read", []))
    since = since_day(state, today)
    mails = fetch_alert_mails(address, password, since, skip=set(read), connect=connect)

    jobs, cards, unreadable = [], [], Counter()
    for mail in mails:
        source, found, is_alert = parse_mail(mail.sender, mail.subject, mail.text, mail.html)
        if source is None:
            continue
        if is_alert and not found:
            unreadable[source] += 1
        jobs += [(job, mail.day) for job in found if not job.link]
        cards += [(job, mail.day, mail.message_id) for job in found if job.link]

    failed = [str(f) for f in state.get("stepstone_unresolved", [])]
    resolved, stepstone, waiting = _stepstone_jobs(cards, _stepstone_known(store), resolve, failed, keep)
    state["stepstone_unresolved"] = failed[-MAX_UNRESOLVED:]
    jobs += resolved
    by_source: Counter = Counter()
    for job, day in sorted(jobs, key=lambda j: j[1]):          # oldest first: a job's first alert gives its date
        if not job.key or not job.url or not keep(job):
            continue
        _, created = _add(store, job, day, now, country, targets)
        by_source[LABEL[job.source].split()[0]] += created

    # a mail with a card that waits is read again at the next fetch — and the next fetch looks as far back as this one
    state["read"] = (read + [m.message_id for m in mails if m.message_id not in waiting])[-MAX_REMEMBERED:]
    if not waiting:
        state["last_day"] = today.isoformat()
    archived = store.archive_stale(today.isoformat(), (today - timedelta(days=STALE_AFTER_DAYS)).isoformat(), batch=now)
    result = {"mails": len(mails), "new": sum(by_source.values()), "by_source": {k: v for k, v in by_source.items() if v},
              "unreadable": dict(unreadable), "found": len(jobs), "stepstone": stepstone, "since": since.isoformat(), "at": now,
              "archived": archived, "archive_batch": now}
    state["last"] = result
    save_state(store, state, home)
    return result

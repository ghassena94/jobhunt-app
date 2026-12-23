"""Keeping a Posting: stored with its working-student check and its facts."""
from __future__ import annotations

from ..language import detect
from .check import MAX_HOURS, with_max_hours, working_student_check
from .facts import posting_facts, start_day, text_deadline


def save_posting(store, lead_id: int, text: str, source: str, at: str, url: str | None = None,
                 meta: dict | None = None, max_hours: int = MAX_HOURS) -> dict:
    """Store the posting of a lead together with its working-student check (for the Profile's `max_hours`) and its
    facts."""
    check = working_student_check(text, (meta or {}).get("employment") or (), max_hours)
    return store.put_posting(lead_id, text, source, at, url=url, ws_check=check.to_dict(), facts=posting_facts(text, meta),
                             language=detect(text))                # read once, here


def recheck_hours(store, max_hours: int) -> int:
    """The Profile's max hours changed: every stored check says again whether the posting asks for too many. → how
    many checks changed."""
    changed = 0
    for lead_id, check in store.posting_checks():
        new = with_max_hours(check, max_hours)
        if new != check:
            store.set_posting_check(lead_id, new)
            changed += 1
    return changed


def hand_over(store, url: str, text: str, at: str, max_hours: int = MAX_HOURS) -> tuple[int | None, dict | None]:
    """Text the user selected on a job page (the bookmarklet): stored as the Posting of the lead
    that has this page among its links — matched by the lead's dedupe keys only, nothing is requested.
    Returns (lead id, posting), or (None, None) for a page no lead knows. Raises ValueError unless
    `url` is an http(s) link and there is text."""
    from urllib.parse import urlsplit

    from ..leads.keys import page_keys
    url, text = url.strip(), text.strip()
    try:
        parts = urlsplit(url)
        is_web = parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        is_web = False
    if not is_web or not text:
        raise ValueError("url: an http(s) link and some text are needed")
    lead_id = next((found for found in (store.find_lead_by_key(k) for k in page_keys(url)) if found is not None), None)
    if lead_id is None:
        return None, None
    return lead_id, save_posting(store, lead_id, text, "browser", at, url=url, max_hours=max_hours)


def backfill_facts(store) -> int:
    """Postings stored before facts existed get them from their text (once, at start)."""
    rows = store.postings_without_facts()
    for lead_id, text in rows:
        store.set_posting_facts(lead_id, posting_facts(text))
    late = store.postings_without_fact("deadline")                # facts stored before the deadline was read: what they have stays
    for lead_id, text, facts in late:
        store.set_posting_facts(lead_id, {**facts, "deadline": text_deadline(text)})
    for lead_id, text, facts in store.postings_without_fact("start_date"):      # stored before the start date was read
        store.set_posting_facts(lead_id, {**facts, "start_date": start_day(text)})
        late.append((lead_id, text, facts))
    unread = store.postings_without_language()                    # stored before the language was detected
    for lead_id, text in unread:
        store.set_posting_language(lead_id, detect(text))
    return len(rows) + len(late) + len(unread)

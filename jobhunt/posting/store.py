"""Keeping a Posting: stored with its working-student check and its facts."""
from __future__ import annotations

from .check import working_student_check
from .facts import text_deadline, posting_facts


def save_posting(store, lead_id: int, text: str, source: str, at: str, url: str | None = None,
                 meta: dict | None = None) -> dict:
    """Store the posting of a lead together with its working-student check and its facts."""
    check = working_student_check(text, (meta or {}).get("employment") or ())
    return store.put_posting(lead_id, text, source, at, url=url, ws_check=check.to_dict(), facts=posting_facts(text, meta))


def backfill_facts(store) -> int:
    """Postings stored before facts existed get them from their text (once, at start)."""
    rows = store.postings_without_facts()
    for lead_id, text in rows:
        store.set_posting_facts(lead_id, posting_facts(text))
    late = store.postings_without_fact("deadline")                # facts stored before T31: what they have stays
    for lead_id, text, facts in late:
        store.set_posting_facts(lead_id, {**facts, "deadline": text_deadline(text)})
    return len(rows) + len(late)

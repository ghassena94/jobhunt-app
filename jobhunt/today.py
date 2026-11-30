"""Today — what to do today, from everything the app already knows (T36).

Five sections in the order of urgency (and on the first day a sixth, "Start here", T84), each line with exactly one next action:
follow-ups that are due, saved jobs that close this week, applications whose documents are ready to
send, leads that are new since the user last said "seen" — and, last, saved jobs that can no longer
be applied to (T45: the deadline has passed, or the job left the lists), with one step that removes
them from Saved. A job is listed once. Nothing here is stored except the mark of the last visit.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from .applications import pipeline_view
from .cv.shortlist import finished_note, paused_note
from .leads.view import FIT_RANK, applied_companies, present
from .store import Store

SEEN_KEY = "today_seen_at"
MAX_NEW = 12
MAX_START = 8           # the first day's "Start here" (T84)
READY_DOCS = {"cover_letter", "form_answers"}
TITLES = (("follow_ups", "Follow-ups due"), ("deadlines", "Closing this week"), ("ready", "Ready to send"),
          ("new", "New since your last visit"), ("start", "Start here — the best of your leads"),
          ("closed", "Closed or gone"))
BULK = {"closed": {"label": "Remove from Saved", "path": "/today/unsave-closed"}}      # the one section-wide action


def seen_mark(store: Store) -> str | None:
    """Since when a lead counts as new: the last "seen", else the first import (so that a fresh
    install does not call every lead new)."""
    return store.get_state(SEEN_KEY) or store.first_import_at()


def mark_seen(store: Store, now: str) -> None:
    store.set_state(SEEN_KEY, now)


def _item(lead_id: int, company: str, title: str, category: str, detail: str, label: str, tab: str) -> dict[str, Any]:
    return {"lead_id": lead_id, "company": company, "title": title, "category": category, "detail": detail,
            "action": {"label": label, "href": f"#/lead/{lead_id}/{tab}"}}


def _days(n: int) -> str:
    return "closes today" if n == 0 else "closes tomorrow" if n == 1 else f"closes in {n} days"


def _new_detail(lead: dict) -> str:
    lists = {o["list"] for o in lead["origins"]}
    parts = [f"fit: {lead['fit']}" if lead["fit"] else "", lead["location"],
             "added by you" if "app" in lists else "from alert" if lists == {"alerts"} else "",
             f"posted {lead['newest_posted']}" if lead["newest_posted"] and "app" not in lists else "",
             f"reposted ×{lead['reposts']} (first posted {lead['first_posted']})" if lead["reposts"] else "",
             "listed again" if lead["relisted"] else "",
             f"you applied at this company ({lead['also_applied']['status']})" if lead.get("also_applied") else ""]
    return " · ".join(p for p in parts if p)


def closed_saved(leads: list[dict]) -> list[tuple[dict, str]]:
    """Saved jobs that can no longer be applied to (T45): (lead as `present` gives it, why). Not
    hidden, not applied to; the deadline has passed, or the lead is in no list any more."""
    out = []
    for lead in leads:
        if not lead["saved"] or lead["hidden"] or lead["application_status"] not in (None, "to-apply"):
            continue
        if lead["closes_in_days"] is not None and lead["closes_in_days"] < 0:
            out.append((lead, f"applications closed on {lead['closes_on']}"))
        elif lead["gone"]:
            since = f" since {lead['gone_at'][:10]}" if lead.get("gone_at") else ""
            out.append((lead, f"no longer in the job lists{since}"))
    return out


def unsave_closed(store: Store, today: date) -> int:
    """Remove exactly the jobs of the `closed` section from Saved. Nothing is deleted: postings, CV
    versions and an Application stay, and a lead that is still listed is still in the lists."""
    closed = closed_saved([present(lead, today) for lead in store.list_leads()])
    for lead, _ in closed:
        store.set_lead_flags(lead["id"], saved=False)
    return len(closed)


def budget_note(budget: dict[str, Any] | None) -> dict[str, str] | None:
    """One line when today's AI budget is used up (T59) — every AI button would answer with the same message."""
    if not budget or budget.get("left") != 0:
        return None
    return {"key": "ai_budget", "href": "#/settings",
            "text": f"Today's AI budget is used up ({budget['used']} of {budget['limit']} requests) — nothing more is "
                    "sent to the AI today. Raise the limit in Settings if you want to go on."}


def today_view(store: Store, today: date, *, budget: dict[str, Any] | None = None) -> dict[str, Any]:
    applied = applied_companies(store.list_applications())
    leads = [present(lead, today, applied) for lead in store.list_leads()]
    by_id = {lead["id"]: lead for lead in leads}
    since = seen_mark(store)
    listed: set[int] = set()
    sections: dict[str, list[dict]] = {key: [] for key, _ in TITLES}

    for app in pipeline_view(store, today):
        if not (app["follow_up_due"] or app["possibly_ghosted"] or app["nudge"]):
            continue
        sent = f"applied on {app['applied_on']}" if app["applied_on"] else ""
        if app["follow_up_due"]:
            due_today = app["follow_up_on"] == today.isoformat()
            detail, label = ("follow-up is due today" if due_today else f"follow-up was due on {app['follow_up_on']}"), "Draft e-mail"
        elif app["nudge"]:                                    # T123: one / two weeks without a reply, nothing planned
            advice = "one week: a short follow-up is fine now" if app["nudge"] < 14 else "two weeks: follow up once more, or move on"
            detail, label = f"{app['days_since_applied']} days ago, no reply — {advice}", "Draft e-mail"
        else:
            detail, label = f"quiet for {app['days_quiet']} days", "Update status"
        item = _item(app["lead_id"], app["company"], app["title"], app["category"], " · ".join(p for p in (sent, detail) if p), label, "activity")
        if label == "Draft e-mail":                           # T130: sent it? One click plans the next one in a week
            item["done"] = {"label": "Done · +7", "path": f"/leads/{app['lead_id']}/application/followed-up"}
        sections["follow_ups"].append(item)
        listed.add(app["lead_id"])

    def line(lead: dict, detail: str, label: str, tab: str) -> dict:
        listed.add(lead["id"])
        return _item(lead["id"], lead["company"], lead["title"], lead["category"], detail, label, tab)

    for lead in sorted((l for l in leads if l["closing_soon"]), key=lambda l: l["closes_in_days"]):
        has_cv = lead["cv_versions"] > 0
        detail = f"{_days(lead['closes_in_days'])} · {lead['closes_on']} · " + (f"CV v{lead['cv_versions']}" if has_cv else "no CV yet")
        sections["deadlines"].append(line(lead, detail, "Apply" if has_cv else "Make CV", "activity" if has_cv else "cv"))

    cv = lambda lead: f"CV v{lead['cv_versions']}" if lead["cv_versions"] > 0 else "no CV yet"
    for lead, why in closed_saved([l for l in leads if l["id"] not in listed]):
        sections["closed"].append(line(lead, f"{why} · {cv(lead)}", "Look", "posting"))

    kinds = store.doc_kinds()
    for lead in leads:
        if (lead["id"] not in listed and not lead["hidden"] and lead["application_status"] in (None, "to-apply")
                and lead["cv_versions"] > 0 and READY_DOCS <= kinds.get(lead["id"], set())):
            sections["ready"].append(line(lead, f"CV v{lead['cv_versions']} · cover letter · form answers",
                                          "Review & send", "activity"))

    new = [l for l in leads if since and (l["first_seen_at"] > since or (l["news_at"] or "") > since)      # new, reposted or back (T39)
           and l["id"] not in listed and not l["hidden"]
           and not l["gone"] and l["application_status"] is None and l["scopes"]]
    newest_best = lambda l: (FIT_RANK.get(l["fit"], 5), -(date.fromisoformat(l["newest_posted"]).toordinal() if l["newest_posted"] else 0),
                             l["id"])
    new.sort(key=newest_best)
    total_new = len(new)
    sections["new"] = [_item(l["id"], l["company"], l["title"], l["category"], _new_detail(l), "Review", "posting")
                       for l in new[:MAX_NEW]]

    # T84: the first day. A fresh install calls no lead new (seen_mark), so the first session had nothing to triage.
    # Until the user has pressed "Seen" once — and while nothing is new — the best leads nobody has touched are offered.
    if store.get_state(SEEN_KEY) is None and not new:
        start = [l for l in leads if l["id"] not in listed and not l["hidden"] and not l["saved"] and not l["gone"]
                 and l["application_status"] is None and l["cv_versions"] == 0 and l["scopes"]]
        start.sort(key=newest_best)
        sections["start"] = [_item(l["id"], l["company"], l["title"], l["category"], _new_detail(l), "Review", "posting")
                             for l in start[:MAX_START]]

    out = [{"key": key, "title": title, "items": sections[key], "total": total_new if key == "new" else len(sections[key]),
            "bulk": BULK.get(key)} for key, title in TITLES]
    # a queue that waits for an answer (T51), and what the shortlist queue made since "Seen" (T41)
    notes = [note for note in (budget_note(budget), paused_note(store), finished_note(store, since)) if note]
    return {"date": today.isoformat(), "since": since, "sections": out,
            "count": sum(len(s["items"]) for s in out if s["key"] != "start"),      # a suggestion is not something that waits
            "notes": notes}

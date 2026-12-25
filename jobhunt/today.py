"""Today — what to do today, from everything the app already knows.

Five sections in the order of urgency (and on the first day a sixth, "Start here"), each line with exactly one next action:
follow-ups that are due, applications that are probably ghosted (a suggestion: the user confirms or dismisses it),
saved jobs that close this week, applications whose documents are ready to
send, leads that are new since the user last said "seen" — and, last, saved jobs that can no longer
be applied to (the deadline has passed, or the job left the lists), with one step that removes
them from Saved. A job is listed once. Nothing here is stored except the mark of the last visit.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Mapping, Sequence

from .applications import GHOSTED_AFTER_DAYS, pipeline_view
from .candidate import CandidateProfile
from .config import REQUIRED_FACTS
from .prompts import FACT_LABELS
from .leads.view import STEP_TAB, applied_companies, company_key, job_key, present
from .posting.check import working_student_check
from .store import Store
from .targets import Target

SEEN_KEY = "today_seen_at"
MAX_NEW = 12
MAX_START = 8           # the first day's "Start here"
MAX_IN_PROGRESS = 5     # Home's In progress list under Today; the rest is one link away
READY_DOCS = {"cover_letter"}
TITLES = (("interviews", "Upcoming interviews"), ("follow_ups", "Follow-ups due"), ("ghosted", "Probably ghosted"),
          ("deadlines", "Closing this week"), ("ready", "Ready to send"),
          ("builds", "Projects you planned to build"), ("new", "New since your last visit"),
          ("start", "Start here — your newest leads"), ("closed", "Closed or gone"))
BULK = {"closed": {"label": "Remove from Saved", "path": "/today/unsave-closed"}}        # the one section-wide action
SUGGESTIONS = ("start",)        # a list the app offers: nothing in it waits for the user


def seen_mark(store: Store) -> str | None:
    """Since when a lead counts as new: the last "seen", else the first import (so that a fresh
    install does not call every lead new)."""
    return store.get_state(SEEN_KEY) or store.first_lead_at()


def mark_seen(store: Store, now: str) -> None:
    store.set_state(SEEN_KEY, now)


def _item(lead_id: int, company: str, title: str, category: str, detail: str, label: str, tab: str) -> dict[str, Any]:
    return {"lead_id": lead_id, "company": company, "title": title, "category": category, "detail": detail,
            "action": {"label": label, "href": f"#/lead/{lead_id}/{tab}"}}


def _days(n: int) -> str:
    return "closes today" if n == 0 else "closes tomorrow" if n == 1 else f"closes in {n} days"


def _new_detail(lead: dict) -> str:
    by_hand = lead["came_in"] == "hand"
    parts = [lead["location"],
             "added by you" if by_hand else "from alert",
             f"posted {lead['newest_posted']}" if lead["newest_posted"] and not by_hand else "",
             f"reposted ×{lead['reposts']} (first posted {lead['first_posted']})" if lead["reposts"] else "",
             f"you applied at this company ({lead['also_applied']['status']})" if lead.get("also_applied") else ""]
    return " · ".join(p for p in parts if p)


def _interview_detail(app: dict) -> str:
    """`Interview in 5 days · Thursday 3 December, 14:00 · Zoom · with Frau Weber` — on the day: what comes after it."""
    meeting, days = app["interview"], app["interview_in_days"]
    day = date.fromisoformat(meeting["at"][:10])
    time = meeting["at"][11:]
    when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
    said = time if days == 0 else f"{day:%A} {day.day} {day:%B}" + (f", {time}" if time else "")
    parts = [f"Interview {when}", said, meeting.get("place"), f"with {meeting['interviewer']}" if meeting.get("interviewer") else ""]
    return " · ".join(p for p in parts if p) + (" — afterwards: a thank-you within 24 h" if days == 0 else "")


def closed_saved(leads: list[dict]) -> list[tuple[dict, str]]:
    """Saved jobs that can no longer be applied to: (lead as `present` gives it, why). Not
    hidden, not applied to; the deadline has passed."""
    out = []
    for lead in leads:
        if not lead["saved"] or lead["hidden"] or lead["application_status"] not in (None, "to-apply"):
            continue
        if lead["closes_in_days"] is not None and lead["closes_in_days"] < 0:
            out.append((lead, f"applications closed on {lead['closes_on']}"))
    return out


def unsave_closed(store: Store, today: date) -> int:
    """Remove exactly the jobs of the `closed` section from Saved. Nothing is deleted: postings, CV
    versions and an Application stay."""
    closed = closed_saved([present(lead, today) for lead in store.list_leads()])
    for lead, _ in closed:
        store.set_lead_flags(lead["id"], saved=False)
    return len(closed)


BUILD_SOON_DAYS = 7


def planned_builds(store: Store, leads: dict[int, dict], today: date) -> list[dict[str, Any]]:
    """The ideas the user planned to build ("Build by <date>"), from a week before the day on. Until the day the
    line opens the idea; from the day on it asks "Done? Write what you built" — the Projects panel with an empty "You
    said" — or moves the plan a week. A plan is a date on an idea: nothing of it is a fact. Soonest first."""
    out = []
    for idea in sorted(store.list_planned_ideas(), key=lambda i: i["todo"]["build_by"]):
        lead = leads.get(idea["lead_id"])
        days = (date.fromisoformat(idea["todo"]["build_by"]) - today).days
        if lead is None or lead["hidden"] or days > BUILD_SOON_DAYS:
            continue
        when = "today" if days == 0 else "tomorrow" if days == 1 else f"in {days} days" if days > 0 else \
            "yesterday" if days == -1 else f"{-days} days ago"
        parts = [f"you planned to build this by {idea['todo']['build_by']}", when, f"~{idea['effort_hours']} h" if days > 0 else ""]
        item = {"lead_id": lead["id"], "company": lead["company"], "title": idea["title"], "category": lead["category"],
                "detail": " · ".join(p for p in parts if p),
                "action": {"label": "Open the idea", "href": f"#/lead/{lead['id']}/projects"}}
        if days <= 0:
            item["action"] = {"label": "Done? Write what you built", "href": f"#/lead/{lead['id']}/built-{idea['id']}"}
            item["second"] = {"label": "Not yet · +7", "path": f"/projects/ideas/{idea['id']}/todo/postpone"}
        out.append(item)
    return out


# ---- the first day's leads: where the job is, and whether a working student can take it --------------------

# what a title says that a working student can not take: a senior or lead role, an apprenticeship, a thesis, a
# trainee programme — and more hours than the Profile's, named without "per week"
_NOT_FOR_A_STUDENT = (r"\b(?:senior|lead|principal|head\s+of|director|ausbildung|azubi|auszubildende\w*|trainee|thesis|"
                      r"abschlussarbeit|bachelorarbeit|masterarbeit|duales\s+studium|(?:{hours})\s*(?:h|hrs?|hours?|std|stunden))\b")


def for_a_working_student(lead: dict, candidate: CandidateProfile | None = None) -> bool:
    """Can a working student take this job, by what the lead says: no internship-only, no full-time job, not more
    hours than the Profile's (the stored posting's check, else the title's), no senior role, thesis or apprenticeship."""
    candidate = candidate or CandidateProfile()
    text = f"{lead['title']} {lead.get('label') or ''}"
    not_for_a_student = re.compile(_NOT_FOR_A_STUDENT.format(hours=candidate.too_many_hours()), re.IGNORECASE)
    return not (lead["posting_warning"] or not working_student_check(text, max_hours=candidate.max_hours).ok
                or not_for_a_student.search(text))


class Twins:
    """One job that came from two sources is two leads in the store (a real merge is not built yet). For what
    Today suggests they are one job: the lead the user has done most with stands for it (applied, then a CV, saved, a
    posting, the older one), and what they did with one counts for the other."""

    def __init__(self, leads: list[dict], candidate: CandidateProfile | None = None):
        self.candidate = candidate or CandidateProfile()
        groups: dict[tuple[str, str], list[dict]] = {}
        for lead in leads:                                   # … in the same place: the same title in München and in Berlin is two jobs
            groups.setdefault((*job_key(lead), self._place(lead)), []).append(lead)
        self._group = {lead["id"]: group for group in groups.values() for lead in group}

    def _place(self, lead: dict) -> str:
        location = lead.get("location") or ""
        first = re.findall(r"[^\W\d_]+", location.casefold())
        place = self.candidate.place_in(location)
        return place.casefold() if place else first[0] if first else ""

    def _all(self, lead: dict) -> list[dict]:
        return self._group.get(lead["id"], [lead])

    def stands_for(self, lead: dict) -> bool:
        """Is `lead` the one of its job that is shown?"""
        best = min(self._all(lead), key=lambda l: (l["application_status"] in (None, "to-apply"), -l["cv_versions"], not l["saved"],
                                                   l.get("posting_facts") is None, l["id"]))
        return best["id"] == lead["id"]

    def put_away(self, lead: dict) -> bool:
        """Did the user apply to this job or archive it — under any of its leads? Archived as Stale by the app is not
        the user's doing."""
        return any((l["hidden"] and l.get("archive_reason") != "stale") or l["application_status"] not in (None, "to-apply") for l in self._all(lead))

    def touched(self, lead: dict) -> bool:
        """… or do anything else with it: saved it, made a CV for it."""
        return self.put_away(lead) or any(l["saved"] or l["cv_versions"] > 0 or l["application_status"] is not None for l in self._all(lead))


def in_the_profile_places(lead: dict, candidate: CandidateProfile | None = None) -> bool:
    """Is the job in one of the Profile's places, or remote (the "remote" list, or the location says so)?"""
    return (candidate or CandidateProfile()).fits_location(lead.get("location") or "", lead.get("scopes") or ())


def is_ready(lead: dict, kinds: dict[int, set[str]]) -> bool:
    """An application that waits to be sent: a CV and a cover letter — and no application beyond `to-apply`."""
    return (not lead["hidden"] and lead["application_status"] in (None, "to-apply") and lead["cv_versions"] > 0
            and READY_DOCS <= kinds.get(lead["id"], set()))


def companies_busy(leads: list[dict], kinds: dict[int, set[str]]) -> dict[str, set[int]]:
    """Where the user is already: company → the leads with an application (any status) or documents that wait."""
    busy: dict[str, set[int]] = {}
    for lead in leads:
        if lead["application_status"] is not None or is_ready(lead, kinds):
            busy.setdefault(company_key(lead["company"]), set()).add(lead["id"])
    return busy


def week_sent(store: Store, today: date, goal: int) -> dict[str, Any]:
    """The applications sent in this calendar week (Monday to Sunday, by the day they were sent — whatever
    became of them since), beside the goal of Settings (0: none)."""
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    sent = sum(1 for app in store.list_applications()
               if app["status"] != "to-apply" and monday.isoformat() <= (app["applied_on"] or "") <= sunday.isoformat())
    return {"sent": sent, "goal": goal, "from": monday.isoformat(), "to": sunday.isoformat()}


REVIEW_FROM_WEEKDAY = 4         # Friday (Monday is 0): from then until Sunday Today shows the week's review
_REPLY = {"interview": "interviews", "offer": "interviews", "rejected": "rejections"}


def weekly_review(store: Store, today: date, goal: int, sections: dict[str, list[dict]], targets: Sequence[Target] = ()) -> dict[str, Any] | None:
    """On Friday (and over the weekend) the week in one card — what was sent beside the goal, the answers that came
    this week (a status that became interview, offer or rejected), the reply rates per Target, and how many
    follow-ups are open and interviews ahead. None from Monday to Thursday. Derived; nothing is stored."""
    if today.weekday() < REVIEW_FROM_WEEKDAY:
        return None
    from .applications import _local_day, reply_rates
    week = week_sent(store, today, goal)
    monday, sunday = date.fromisoformat(week["from"]), date.fromisoformat(week["to"])
    sent = sorted((a for a in store.list_applications() if a["status"] != "to-apply" and week["from"] <= (a["applied_on"] or "") <= week["to"]),
                  key=lambda a: (a["applied_on"], a["lead_id"]))
    answered: dict[str, set[int]] = {"replied": set(), "interviews": set(), "rejections": set()}
    for event in store.events_of_kinds(("status",)):
        became = (event["detail"] or "").rsplit("→ ", 1)[-1].strip()
        if became in _REPLY and monday <= _local_day(event["at"]) <= sunday:
            answered["replied"].add(event["lead_id"])
            answered[_REPLY[became]].add(event["lead_id"])
    n, to_go = week["sent"], max(goal - week["sent"], 0)
    text = f"{n} sent this week" if not goal else f"{n} of {goal} sent — goal reached ✓" if not to_go else f"{n} of {goal} sent — {to_go} to go"
    return {"title": f"Your week — {monday.day} {monday:%B} to {sunday.day} {sunday:%B}", "sent": n, "goal": goal, "text": text,
            "applications": [{"lead_id": a["lead_id"], "company": a["company"], "title": a["title"], "status": a["status"],
                              "applied_on": a["applied_on"]} for a in sent],
            "replies": {key: len(leads) for key, leads in answered.items()},
            "by_category": reply_rates(store, targets),
            "open_follow_ups": len(sections["follow_ups"]), "interviews_ahead": len(sections["interviews"])}


def budget_note(budget: dict[str, Any] | None) -> dict[str, str] | None:
    """One line when today's AI budget is used up — every AI button would answer with the same message."""
    if not budget or budget.get("left") != 0:
        return None
    return {"key": "ai_budget", "href": "#/settings",
            "text": f"Today's AI budget is used up ({budget['used']} of {budget['limit']} requests) — nothing more is "
                    "sent to the AI today. Raise the limit in Settings if you want to go on."}


def facts_card(facts: Mapping[str, str] | None) -> dict[str, Any] | None:
    """The application facts only the user knows — start, hours a week, remote or on-site. Until the three are
    stated Today says so, prominently: a cover letter would say nothing about availability. None when they are set,
    or when there are no settings to read."""
    if facts is None:
        return None
    missing = [{"key": name, "label": FACT_LABELS[name]} for name in REQUIRED_FACTS if not (facts.get(name) or "").strip()]
    if not missing:
        return None
    n = len(missing)
    return {"missing": missing, "href": "#/settings/facts",
            "text": f"Set your application facts before you apply — {n} {'is' if n == 1 else 'are'} missing: "
                    + ", ".join(m["label"] for m in missing),
            "detail": "Only you know them. Until they are set, your cover letters say nothing about your availability. "
                      "The app never guesses them."}


def today_view(store: Store, today: date, *, budget: dict[str, Any] | None = None,
               weekly_goal: int = 0, facts: Mapping[str, str] | None = None,
               candidate: CandidateProfile | None = None, targets: Sequence[Target] = ()) -> dict[str, Any]:
    """`weekly_goal`: the applications per week the user aims at (Settings; 0: none); `candidate`: the Profile (where,
    how many hours) the first day's leads are chosen by."""
    candidate = candidate or CandidateProfile()
    applied = applied_companies(store.list_applications())
    leads = [present(lead, today, applied) for lead in store.list_leads()]
    by_id = {lead["id"]: lead for lead in leads}
    since = seen_mark(store)
    listed: set[int] = set()
    sections: dict[str, list[dict]] = {key: [] for key, _ in TITLES}
    twins = Twins(leads, candidate)

    board = pipeline_view(store, today)
    # the interviews ahead, the soonest first — the one line of Today that is about getting the job
    for app in sorted((a for a in board if a["interview_in_days"] is not None and a["interview_in_days"] >= 0),
                      key=lambda a: a["interview"]["at"]):
        sections["interviews"].append(_item(app["lead_id"], app["company"], app["title"], app["category"],
                                            _interview_detail(app), "Open", "activity"))   # the Prep tab is hidden for now
        listed.add(app["lead_id"])
    for app in board:                                         # … and the ones without a date: nothing else would ask
        if app["status"] == "interview" and not app["interview"]:
            sections["interviews"].append(_item(app["lead_id"], app["company"], app["title"], app["category"],
                                                "in the interview stage — no date yet: add it for the countdown and the thank-you",
                                                "Set the date", "activity"))
            listed.add(app["lead_id"])

    # no reply 30 days after the last follow-up: Ghosted is suggested — the candidate confirms or dismisses, the app
    # never sets it
    for app in board:
        if app["lead_id"] in listed or not app["possibly_ghosted"]:
            continue
        item = _item(app["lead_id"], app["company"], app["title"], app["category"], app["ghosted_detail"], "Confirm ghosted", "activity")
        item["action"]["path"] = f"/leads/{app['lead_id']}/application/ghosted"
        item["second"] = {"label": "Dismiss", "path": f"/leads/{app['lead_id']}/application/ghosted/dismiss"}
        sections["ghosted"].append(item)
        listed.add(app["lead_id"])

    for app in board:
        if app["lead_id"] in listed or not (app["follow_up_due"] or app["nudge"] or app["thank_you_due"]
                                            or app["interview_follow_up_due"]):
            continue
        sent = f"applied on {app['applied_on']}" if app["applied_on"] else ""
        if app["thank_you_due"] or app["interview_follow_up_due"]:      # after an interview
            day = app["interview"]["at"][:10]
            after = -app["interview_in_days"]
            if app["thank_you_due"]:
                detail = f"interview was {'yesterday' if after == 1 else f'{after} days ago'} ({day}) — send a short thank-you within 24 h"
                item = _item(app["lead_id"], app["company"], app["title"], app["category"], detail, "Draft thank-you", "activity")
                item["second"] = {"label": "Sent", "path": f"/leads/{app['lead_id']}/application/thanked"}
            else:
                detail = f"{after} days since your interview ({day}), no word — a short follow-up is fine now"
                item = _item(app["lead_id"], app["company"], app["title"], app["category"], detail, "Draft e-mail", "activity")
                item["second"] = {"label": "Done · +7", "path": f"/leads/{app['lead_id']}/application/followed-up"}
            sections["follow_ups"].append(item)
            listed.add(app["lead_id"])
            continue
        if app["follow_up_due"]:
            due_today = app["follow_up_on"] == today.isoformat()
            detail, label = ("follow-up is due today" if due_today else f"follow-up was due on {app['follow_up_on']}"), "Draft e-mail"
        else:                                                 # one / two weeks without a reply, nothing planned
            advice = "one week: a short follow-up is fine now" if app["nudge"] < 14 else "two weeks: follow up once more, or move on"
            detail, label = f"{app['days_since_applied']} days ago, no reply — {advice}", "Draft e-mail"
        item = _item(app["lead_id"], app["company"], app["title"], app["category"], " · ".join(p for p in (sent, detail) if p), label, "activity")
        if label == "Draft e-mail":                           # sent it? One click plans the next one in a week
            item["second"] = {"label": "Done · +7", "path": f"/leads/{app['lead_id']}/application/followed-up"}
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
    sections["builds"] = planned_builds(store, by_id, today)

    new = [l for l in leads if since and (l["first_seen_at"] > since or (l["news_at"] or "") > since)      # new, reposted or back, in the Profile's places
           and l["id"] not in listed and not l["hidden"]
           and l["application_status"] is None and l["scopes"] and in_the_profile_places(l, candidate)]
    newest = lambda l: (-(date.fromisoformat(l["newest_posted"]).toordinal() if l["newest_posted"] else 0), l["id"])
    new.sort(key=newest)
    total_new = len(new)
    sections["new"] = [_item(l["id"], l["company"], l["title"], l["category"], _new_detail(l), "Review", "posting")
                       for l in new[:MAX_NEW]]

    for lead in leads:
        if lead["id"] not in listed and is_ready(lead, kinds):
            sections["ready"].append(line(lead, f"CV v{lead['cv_versions']} · cover letter",
                                          "Review & send", "activity"))

    # The first day. A fresh install calls no lead new (seen_mark), so the first session had nothing to triage.
    # Until the user has pressed "Seen" once — and while nothing is new — the newest leads nobody has touched are
    # offered: no internship, full-time job, more hours than the Profile's or senior role, in its places or remote; a job that came from
    # two sources is one job — not offered again when the user has a CV for it under its other lead.
    if store.get_state(SEEN_KEY) is None and not new:
        start = [l for l in leads if l["id"] not in listed and not l["hidden"] and not l["saved"]
                 and l["application_status"] is None and l["cv_versions"] == 0 and l["scopes"]
                 and twins.stands_for(l) and not twins.touched(l) and for_a_working_student(l, candidate) and in_the_profile_places(l, candidate)]
        start.sort(key=newest)
        # no company the user is at already (an application, documents that wait), and a company once: its newest lead
        busy, once = companies_busy(leads, kinds), set()
        kept = []
        for l in start:
            company = company_key(l["company"])
            if company not in once and not busy.get(company, set()) - {l["id"]}:
                once.add(company)
                kept.append(l)
        start = kept
        sections["start"] = [_item(l["id"], l["company"], l["title"], l["category"], _new_detail(l), "Review", "posting")
                             for l in start[:MAX_START]]

    out = [{"key": key, "title": title, "items": sections[key], "total": total_new if key == "new" else len(sections[key]),
            "bulk": BULK.get(key)} for key, title in TITLES]
    notes = [note for note in (budget_note(budget),) if note]
    return {"date": today.isoformat(), "since": since, "sections": out,
            "count": sum(len(s["items"]) for s in out if s["key"] not in SUGGESTIONS),  # a suggestion is not something that waits
            "notes": notes, "week": week_sent(store, today, weekly_goal), "setup_facts": facts_card(facts),
            "review": weekly_review(store, today, weekly_goal, sections, targets), "ghosted_after_days": GHOSTED_AFTER_DAYS,
            "in_progress": in_progress_list(leads, {i["lead_id"] for i in sections["ready"]})}


def in_progress_list(leads: list[dict], ready: set[int]) -> dict[str, Any]:
    """Home's list under Today: the Jobs in progress (the sidebar's In progress), the newest work first, at most
    `MAX_IN_PROGRESS`. A Job that Today lists as Ready to send is left out here, so it shows once, with its
    "Review & send"; `total` counts every Job in progress, as the sidebar does. Not a Today section: Today's count is unchanged."""
    jobs = sorted((l for l in leads if l["in_progress"]), key=lambda l: (l["last_work_at"], l["id"]), reverse=True)
    items = []
    for lead in (l for l in jobs if l["id"] not in ready):
        done = [f"CV v{lead['cv_versions']} · {lead['cv_at'][:10]}" if lead["cv_versions"] else "no CV yet",
                "cover letter" if lead["has_letter"] else "no cover letter", "posting" if lead["has_posting"] else "no posting"]
        item = _item(lead["id"], lead["company"], lead["title"], lead["category"], " · ".join(done),
                     lead["next_step"], STEP_TAB[lead["next_step"]])
        item["last_work_at"] = lead["last_work_at"]
        items.append(item)
    return {"items": items[:MAX_IN_PROGRESS], "total": len(jobs)}

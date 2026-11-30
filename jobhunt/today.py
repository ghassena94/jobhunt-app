"""Today — what to do today, from everything the app already knows (T36).

Five sections in the order of urgency (and on the first day a sixth, "Start here", T84), each line with exactly one next action:
follow-ups that are due, saved jobs that close this week, applications whose documents are ready to
send, leads that are new since the user last said "seen" — and, last, saved jobs that can no longer
be applied to (T45: the deadline has passed, or the job left the lists), with one step that removes
them from Saved. A job is listed once. Nothing here is stored except the mark of the last visit.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Callable

from . import bilingual
from .applications import pipeline_view
from .cv.shortlist import finished_note, paused_note
from .leads.view import FIT_RANK, applied_companies, company_key, job_key, present
from .posting.check import working_student_check
from .store import Store
from .words import WordSet, text_words

SEEN_KEY = "today_seen_at"
MAX_NEW = 12
MAX_START = 8           # the first day's "Start here" (T84)
READY_DOCS = {"cover_letter", "form_answers"}
TITLES = (("interviews", "Upcoming interviews"), ("follow_ups", "Follow-ups due"), ("deadlines", "Closing this week"), ("ready", "Ready to send"),
          ("builds", "Projects you planned to build"), ("new", "New since your last visit"),
          ("start", "Start here — the best of your leads"), ("best5", "This week's best 5 to apply to"), ("closed", "Closed or gone"))
BULK = {"closed": {"label": "Remove from Saved", "path": "/today/unsave-closed"},        # the one section-wide action
        "best5": {"label": "Seen — until next Monday", "path": "/today/best5/seen"}}
SUGGESTIONS = ("start", "best5")        # lists the app offers: nothing in them waits for the user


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


BUILD_SOON_DAYS = 7


def planned_builds(store: Store, leads: dict[int, dict], today: date) -> list[dict[str, Any]]:
    """T132: the ideas the user planned to build ("Build by <date>"), from a week before the day on. Until the day the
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


# ---- this week's best five (T133) ---------------------------------------------------------------------------

BEST = 5
BEST_SEEN_KEY = "best5_seen_week"
FIT_POINTS = {"high": 40, "med-high": 30, "med": 20, "med-low": 10, "low": 0}
UNKNOWN_FIT_POINTS = 10
FRESH_POINTS = {"this week": 20, "1–2 weeks": 12, "2–4 weeks": 5, "older": 0, "unknown": 3}
MATCH_POINTS, MAX_MATCHES = 4, 4
SAVED_POINTS = 5
# T138: where the job is — the owner looks in Berlin, or remote within Germany
BERLIN_POINTS, REMOTE_POINTS = 10, 8
_BERLIN = re.compile(r"\bberlin\b", re.IGNORECASE)
_NOT_REMOTE = re.compile(r"\b(?:no|not|kein\w*|ohne|without)\s+(?:\w+\s+)?(?:remote|home[\s-]?office)", re.IGNORECASE)
_REMOTE = re.compile(r"\bremote\b|\bhome[\s-]?office\b|\bdeutschlandweit\b|\bortsunabhängig\b|\bmobiles\s+arbeiten\b", re.IGNORECASE)
# … and what it is about, read from the title and the label in both languages (`bilingual`): the first group that
# names it counts. (the name shown, its points, the words that say it — as an English CV writes them)
FOCUS: tuple[tuple[str, int, tuple[str, ...]], ...] = (
    ("AI / ML", 15, ("AI", "artificial intelligence", "machine learning", "ML", "LLM", "GenAI", "generative AI", "agents", "agentic",
                     "automation", "Automatisierungstechnik", "NLP", "data science", "deep learning", "chatbot", "copilot")),
    ("data", 10, ("data", "analytics", "analysis", "BI", "business intelligence", "database", "SQL", "reporting")),
    ("business / product engineering", 6, ("product", "product management", "software", "Softwareentwicklung", "engineering",
                                           "engineer", "developer", "development", "process optimization", "digitalization",
                                           "requirements")),
)
# words of a subject that mean something else in these titles: a travel agent is no AI agent, data entry is no data work,
# sales development develops no software (review 16)
_OTHER_MEANING = re.compile(r"\b(?:travel|mail|call|sales|insurance|estate|booking|service|customer|reise|versicherungs)[\s-]+agent\w*|"
                            r"\bdata\s+entry\b|\bdatene(?:ingabe|rfassung)\b|"
                            r"\b(?:sales|business|real\s+estate|property|people|talent|personal|customer)\s+develop\w+", re.IGNORECASE)


# what a title says that a working student can not take: a senior or lead role, an apprenticeship, a thesis, a
# trainee programme — and hours above 20 named without "per week"
_NOT_FOR_A_STUDENT = re.compile(r"\b(?:senior|lead|principal|head\s+of|director|ausbildung|azubi|auszubildende\w*|trainee|thesis|"
                                r"abschlussarbeit|bachelorarbeit|masterarbeit|duales\s+studium|(?:2[1-9]|[34]\d)\s*(?:h|hrs?|hours?|std|stunden))\b",
                                re.IGNORECASE)


def for_a_working_student(lead: dict) -> bool:
    """Can a working student take this job, by what the lead says: no internship-only, no full-time job, not more
    than 20 h a week (the stored posting's check, else the title's), no senior role, thesis or apprenticeship."""
    text = f"{lead['title']} {lead.get('label') or ''}"
    return not (lead["posting_warning"] or not working_student_check(text).ok or _NOT_FOR_A_STUDENT.search(text))


class Twins:
    """T153 — one job that came from two sources is two leads in the store (a real merge is IDEAS #37). For what
    Today suggests they are one job: the lead the user has done most with stands for it (applied, then a CV, saved, a
    posting, the older one), and what they did with one counts for the other."""

    def __init__(self, leads: list[dict]):
        groups: dict[tuple[str, str], list[dict]] = {}
        for lead in leads:                                   # … in the same place: the same title in München and in Berlin is two jobs
            groups.setdefault((*job_key(lead), self._place(lead)), []).append(lead)
        self._group = {lead["id"]: group for group in groups.values() for lead in group}

    @staticmethod
    def _place(lead: dict) -> str:
        location = lead.get("location") or ""
        first = re.findall(r"[^\W\d_]+", location.casefold())
        return "berlin" if _BERLIN.search(location) else first[0] if first else ""

    def _all(self, lead: dict) -> list[dict]:
        return self._group.get(lead["id"], [lead])

    def stands_for(self, lead: dict) -> bool:
        """Is `lead` the one of its job that is shown?"""
        best = min(self._all(lead), key=lambda l: (bool(l.get("gone")) or not l.get("scopes", True),      # a lead that left the lists stands for none that is listed
                                                   l["application_status"] in (None, "to-apply"), -l["cv_versions"], not l["saved"],
                                                   l.get("posting_facts") is None, l["id"]))
        return best["id"] == lead["id"]

    def put_away(self, lead: dict) -> bool:
        """Did the user apply to this job or hide it — under any of its leads?"""
        return any(l["hidden"] or l["application_status"] not in (None, "to-apply") for l in self._all(lead))

    def touched(self, lead: dict) -> bool:
        """… or do anything else with it: saved it, made a CV for it."""
        return self.put_away(lead) or any(l["saved"] or l["cv_versions"] > 0 or l["application_status"] is not None for l in self._all(lead))


SECOND_POSTING_MARGIN = 4       # T154: points a company's second posting must be ahead of the lead it takes the place of
MAX_PER_COMPANY = 2


def week_of(today: date) -> str:
    year, week, _ = today.isocalendar()
    return f"{year}-W{week:02d}"                 # a week starts on Monday


def mark_best_seen(store: Store, today: date) -> None:
    store.set_state(BEST_SEEN_KEY, week_of(today))


def _bank_matches(text: str, skills: list[str]) -> list[str]:
    """The skills of the bullet bank that `text` names, as the bank writes them, in the bank's order, each once — in
    another word form ("agent" for "Agents") or in the other language ("KI-Agenten" for "AI Agents", `bilingual`)."""
    words = WordSet(text_words(text), [text])
    found = []
    for skill in skills:
        name = re.sub(r"\s*\(.*?\)", "", skill.replace("**", "")).strip()
        if len(name) >= 2 and name not in found and bilingual.match(name, words)[0]:
            found.append(name)
    return found


def _focus(text: str) -> tuple[str, int]:
    """(the subject a title names — "AI / ML", "data", "business / product engineering" — and its points); ("", 0)."""
    text = _OTHER_MEANING.sub(" ", text)
    words = WordSet(text_words(text), [text])
    for name, points, terms in FOCUS:
        if any(bilingual.match(term, words)[0] for term in terms):
            return name, points
    return "", 0


def _place_points(lead: dict) -> int:
    """Berlin counts most, remote work (the lists' "remote" scope, or the location says so) nearly as much."""
    location = lead.get("location") or ""
    if _BERLIN.search(location):
        return BERLIN_POINTS
    if _NOT_REMOTE.search(location):
        return 0
    return REMOTE_POINTS if _REMOTE.search(location) or "remote" in (lead.get("scopes") or ()) else 0


def best_five(store: Store, leads: list[dict], today: date, listed: set[int],
              skills: Callable[[str], list[str]] | None = None, twins: Twins | None = None) -> list[dict[str, Any]]:
    """The five leads to apply to this week: not applied to, not hidden, still listed and open, something a working
    student can take (no internship, no full-time job, not more than 20 h a week), from a company without an
    application — ranked by the lists' fit, the freshness of the posting, where the job is (Berlin, remote), what its
    title is about (AI / ML, data, business / product engineering), the skills of the bullet bank that the title, the
    label and the stored posting name (in either language), and whether the job is saved. Equal scores: the one that
    closes first, then the newest posting. One lead per company — and a second one only where it is clearly better
    (`SECOND_POSTING_MARGIN`) than the lead that would otherwise take the last place (T154); never a third. A job that
    is two leads (two sources) is one job (`Twins`, T153). Deterministic; no AI."""
    twins = twins or Twins(leads)
    ranked = []
    for lead in leads:
        if not twins.stands_for(lead) or twins.put_away(lead):
            continue
        if (lead["id"] in listed or lead["hidden"] or lead["gone"] or lead["application_status"] not in (None, "to-apply")
                or not lead["scopes"] or lead.get("also_applied")
                or (lead["closes_in_days"] is not None and lead["closes_in_days"] < 0)):
            continue
        text = f"{lead['title']} {lead.get('label') or ''}"
        if not for_a_working_student(lead):
            continue                                                            # the stored posting's check, else the title's
        if lead.get("posting_facts") is not None:
            text += " " + ((store.get_posting(lead["id"]) or {}).get("text") or "")
        focus, focus_points = _focus(f"{lead['title']} {lead.get('label') or ''}")
        matches = _bank_matches(text, skills(lead["category"]) if skills else [])
        score = (FIT_POINTS.get(lead["fit"], UNKNOWN_FIT_POINTS) + FRESH_POINTS[lead["freshness"]] + _place_points(lead) + focus_points
                 + MATCH_POINTS * min(len(matches), MAX_MATCHES) + SAVED_POINTS * bool(lead["saved"]))
        closes = lead["closes_in_days"] if lead["closes_in_days"] is not None else 10 ** 6       # no deadline known: after those that have one
        posted = lead.get("newest_posted") or lead.get("posted_date")
        ranked.append((-score, closes, -(date.fromisoformat(posted).toordinal() if posted else 0), lead["id"], lead, matches, focus))
    ranked.sort(key=lambda r: r[:4])
    company = lambda row: company_key(row[4]["company"])
    chosen, waiting, companies = [], [], set()
    for row in ranked:                                       # one company once: its best lead
        if company(row) in companies:
            waiting.append(row)
        elif len(chosen) < BEST:
            chosen.append(row)
            companies.add(company(row))
    for row in waiting:                                      # T154: a second posting that is clearly better than the last of the five
        if len(chosen) == BEST and sum(company(c) == company(row) for c in chosen) < MAX_PER_COMPANY \
                and company(chosen[-1]) != company(row) and -row[0] >= -chosen[-1][0] + SECOND_POSTING_MARGIN:
            chosen[-1] = row
            chosen.sort(key=lambda r: r[:4])
    out = []
    for *_, lead, matches, focus in chosen:
        fresh = {"this week": "posted this week", "unknown": ""}.get(lead["freshness"], f"posted {lead['freshness']} ago")
        detail = " · ".join(p for p in (f"fit: {lead['fit']}" if lead["fit"] else "", fresh, lead["location"], focus,
                                        f"your bank has: {', '.join(matches[:MAX_MATCHES])}" if matches else "") if p)
        item = _item(lead["id"], lead["company"], lead["title"], lead["category"], detail, "Make CV", "make")
        if lead["cv_versions"] > 0:
            item["action"] = {"label": "Open CV", "href": f"#/lead/{lead['id']}/cv"}
        elif store.get_posting(lead["id"]):                   # the posting is there: one click makes the CV (and spends the request)
            item["action"] = {"label": "Make CV — 1 AI request", "href": f"#/lead/{lead['id']}/cv"}
            item["start"] = {"path": f"/leads/{lead['id']}/cv-runs"}
        out.append(item)
    return out


PACK_REQUESTS = 3               # of one apply pack, at least: the CV, the cover letter, the form answers


def prepare_offer(items: list[dict], budget: dict[str, Any] | None, no_posting: int = 0) -> dict[str, Any] | None:
    """"Prepare all five" (T140): what the click would do, said before it — how many jobs, how many of them have no
    posting yet (T152: those are read from the job page first, and never tailored to the title alone without the
    user saying so), about how many AI requests (`requests`: for the jobs that have their posting; `requests_max`: if
    every job is prepared), how many are left today (None: no daily limit). None when the list is empty."""
    if not items:
        return None
    return {"label": f"Prepare all {len(items)}", "path": "/today/best5/prepare", "jobs": len(items), "no_posting": no_posting,
            "requests": PACK_REQUESTS * (len(items) - no_posting), "requests_max": PACK_REQUESTS * len(items),
            "left": (budget or {}).get("left")}


def week_sent(store: Store, today: date, goal: int) -> dict[str, Any]:
    """T141: the applications sent in this calendar week (Monday to Sunday, by the day they were sent — whatever
    became of them since), beside the goal of Settings (0: none)."""
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    sent = sum(1 for app in store.list_applications()
               if app["status"] != "to-apply" and monday.isoformat() <= (app["applied_on"] or "") <= sunday.isoformat())
    return {"sent": sent, "goal": goal, "from": monday.isoformat(), "to": sunday.isoformat()}


def budget_note(budget: dict[str, Any] | None) -> dict[str, str] | None:
    """One line when today's AI budget is used up (T59) — every AI button would answer with the same message."""
    if not budget or budget.get("left") != 0:
        return None
    return {"key": "ai_budget", "href": "#/settings",
            "text": f"Today's AI budget is used up ({budget['used']} of {budget['limit']} requests) — nothing more is "
                    "sent to the AI today. Raise the limit in Settings if you want to go on."}


def today_view(store: Store, today: date, *, budget: dict[str, Any] | None = None,
               skills: Callable[[str], list[str]] | None = None, weekly_goal: int = 0) -> dict[str, Any]:
    """`skills`: category → the skills of the bullet bank (for "this week's best 5"); None: no bank to read.
    `weekly_goal`: the applications per week the user aims at (Settings; 0: none)."""
    applied = applied_companies(store.list_applications())
    leads = [present(lead, today, applied) for lead in store.list_leads()]
    by_id = {lead["id"]: lead for lead in leads}
    since = seen_mark(store)
    listed: set[int] = set()
    sections: dict[str, list[dict]] = {key: [] for key, _ in TITLES}
    twins = Twins(leads)

    board = pipeline_view(store, today)
    # T156: the interviews ahead, the soonest first — the one line of Today that is about getting the job
    for app in sorted((a for a in board if a["interview_in_days"] is not None and a["interview_in_days"] >= 0),
                      key=lambda a: a["interview"]["at"]):
        sections["interviews"].append(_item(app["lead_id"], app["company"], app["title"], app["category"],
                                            _interview_detail(app), "Prep", "prep"))
        listed.add(app["lead_id"])
    for app in board:                                         # … and the ones without a date: nothing else would ask
        if app["status"] == "interview" and not app["interview"]:
            sections["interviews"].append(_item(app["lead_id"], app["company"], app["title"], app["category"],
                                                "in the interview stage — no date yet: add it for the countdown, the calendar and the thank-you",
                                                "Set the date", "activity"))
            listed.add(app["lead_id"])

    for app in board:
        if app["lead_id"] in listed or not (app["follow_up_due"] or app["possibly_ghosted"] or app["nudge"] or app["thank_you_due"]
                                            or app["interview_follow_up_due"]):
            continue
        sent = f"applied on {app['applied_on']}" if app["applied_on"] else ""
        if app["thank_you_due"] or app["interview_follow_up_due"]:      # T156: after an interview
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
        elif app["nudge"]:                                    # T123: one / two weeks without a reply, nothing planned
            advice = "one week: a short follow-up is fine now" if app["nudge"] < 14 else "two weeks: follow up once more, or move on"
            detail, label = f"{app['days_since_applied']} days ago, no reply — {advice}", "Draft e-mail"
        else:
            detail, label = f"quiet for {app['days_quiet']} days", "Update status"
        item = _item(app["lead_id"], app["company"], app["title"], app["category"], " · ".join(p for p in (sent, detail) if p), label, "activity")
        if label == "Draft e-mail":                           # T130: sent it? One click plans the next one in a week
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
    for lead in leads:
        if (lead["id"] not in listed and not lead["hidden"] and lead["application_status"] in (None, "to-apply")
                and lead["cv_versions"] > 0 and READY_DOCS <= kinds.get(lead["id"], set())):
            sections["ready"].append(line(lead, f"CV v{lead['cv_versions']} · cover letter · form answers",
                                          "Review & send", "activity"))

    sections["builds"] = planned_builds(store, by_id, today)

    new = [l for l in leads if since and (l["first_seen_at"] > since or (l["news_at"] or "") > since)      # new, reposted or back (T39)
           and l["id"] not in listed and not l["hidden"]
           and not l["gone"] and l["application_status"] is None and l["scopes"]]
    newest_best = lambda l: (FIT_RANK.get(l["fit"], 5), -(date.fromisoformat(l["newest_posted"]).toordinal() if l["newest_posted"] else 0),
                             l["id"])
    new.sort(key=newest_best)
    total_new = len(new)
    sections["new"] = [_item(l["id"], l["company"], l["title"], l["category"], _new_detail(l), "Review", "posting")
                       for l in new[:MAX_NEW]]

    # T133: a new pick every Monday, until "Seen" — from the first day on (T138), each lead in one list only
    if store.get_state(BEST_SEEN_KEY) != week_of(today):
        sections["best5"] = best_five(store, leads, today, listed | {i["lead_id"] for i in sections["new"]}, skills, twins)
    best = {i["lead_id"] for i in sections["best5"]}

    # T84: the first day. A fresh install calls no lead new (seen_mark), so the first session had nothing to triage.
    # Until the user has pressed "Seen" once — and while nothing is new — the best leads nobody has touched are offered.
    # T153: what the best five leave out is left out here too (an internship, a full-time job, more than 20 h, a
    # senior role, a place that is neither Berlin nor remote), and a job that came from two sources is one job — not
    # offered again when the user has a CV for it under its other lead.
    if store.get_state(SEEN_KEY) is None and not new:
        start = [l for l in leads if l["id"] not in listed and l["id"] not in best and not l["hidden"] and not l["saved"] and not l["gone"]
                 and l["application_status"] is None and l["cv_versions"] == 0 and l["scopes"]
                 and twins.stands_for(l) and not twins.touched(l) and for_a_working_student(l) and _place_points(l) > 0]
        start.sort(key=newest_best)
        sections["start"] = [_item(l["id"], l["company"], l["title"], l["category"], _new_detail(l), "Review", "posting")
                             for l in start[:MAX_START]]

    out = [{"key": key, "title": title, "items": sections[key], "total": total_new if key == "new" else len(sections[key]),
            "bulk": BULK.get(key),
            **({"prepare": prepare_offer(sections[key], budget, sum(1 for i in sections[key] if not store.get_posting(i["lead_id"])))}
               if key == "best5" else {})}
           for key, title in TITLES]
    # a queue that waits for an answer (T51), and what the shortlist queue made since "Seen" (T41)
    notes = [note for note in (budget_note(budget), paused_note(store), finished_note(store, since)) if note]
    return {"date": today.isoformat(), "since": since, "sections": out,
            "count": sum(len(s["items"]) for s in out if s["key"] not in SUGGESTIONS),      # a suggestion is not something that waits
            "notes": notes, "week": week_sent(store, today, weekly_goal)}

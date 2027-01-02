"""Applications — where each one stands, kept in the database only.

`save_version` marks a CV version as the one chosen for the application; `set_status` changes an Application.
Neither writes a file: the CV repo is only read, and the PDFs stay in the app's data folder.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any, Callable, Mapping, Sequence

from .leads.jobs import STATUSES, one_at_a_time
from .targets import OTHER, Target, name_of
from .leads.view import applied_companies, company_key
from .posting.conflicts import fact_conflicts
from .posting.documents import required_documents
from .store import Store
from .clock import local_day, stamp


class UnknownVersion(LookupError):
    pass


class UnknownLead(LookupError):
    pass


class AlreadyApplied(Exception):
    """Another job of the same company already has a sent application. `other`: {lead_id, title,
    status, applied_on}; `company`: the name as that application has it."""

    def __init__(self, other: dict[str, Any], company: str):
        super().__init__(company)
        self.other, self.company = other, company

    @property
    def message(self) -> str:
        when = f", {self.other['applied_on']}" if self.other.get("applied_on") else ""
        return (f"You already applied at {self.company}: {self.other['title']} ({self.other['status']}{when}). "
                "Apply for this job as well?")


SENT = ("applied", "interview", "offer")        # an application that went out and has not ended
# The Rejection stage: where the employer said no. Asked for whenever an Application becomes rejected.
REJECTION_STAGES = {"before_interview": "before any interview", "after_interview": "after an interview"}


class RejectionStageNeeded(ValueError):
    """The Application becomes rejected without its Rejection stage."""

    def __init__(self):
        super().__init__("a rejection needs its stage: rejection_stage is before_interview or after_interview")


def _inline(text: Any) -> str:
    """Untrusted text as one harmless line."""
    return re.sub(r"\s+", " ", "".join(ch for ch in str(text or "") if ch >= " " or ch in "\n\t")).strip()


# ---- interface ----------------------------------------------------------------------------------

@one_at_a_time
def save_version(version_id: int, *, store: Store, clock: Callable[[], datetime]) -> dict[str, Any]:
    """Choose the CV version for the job's application: the version is marked, and the job gets an Application
    (`to-apply`) if it has none. No file is written; the PDF stays in the app's data folder and is downloaded from
    the CV tab. Returns the Application. Raises UnknownVersion."""
    version = store.get_version(version_id)
    if version is None:
        raise UnknownVersion(version_id)
    now, today = stamp(clock()), local_day(clock())
    lead_id = version["lead_id"]
    if store.get_application(lead_id) is None:
        store.upsert_application(lead_id, status="to-apply", now=now, today=today.isoformat())
    store.choose_version(version_id, now)                 # the one chosen CV: the job's other versions are unmarked
    return store.get_application(lead_id)


def record_portal_opened(lead_id: int, *, store: Store, clock: Callable[[], datetime]) -> None:
    """The user clicked through to the job page from the checklist: one `portal_opened` event, however
    often it happens. Raises UnknownLead."""
    if store.get_lead(lead_id) is None:
        raise UnknownLead(lead_id)
    if not any(e["kind"] == "portal_opened" for e in store.list_events(lead_id)):
        store.add_event(lead_id, stamp(clock()), "portal_opened")


@one_at_a_time
def set_status(lead_id: int, status: str | None, *, applied_on: str | None = None, next_step: str | None = None,
               follow_up_on: str | None = None, notes: str | None = None, confirm_duplicate: bool = False,
               interview: Mapping[str, Any] | None = None, rejection_stage: str | None = None,
               store: Store, clock: Callable[[], datetime]) -> dict[str, Any]:
    """Change the lead's Application (creating it needs a status).
    Becoming `applied` sets applied_on = today and follow_up_on = applied_on + 7 days unless given (a week
    after the day it was sent, also when that day is given and lies in the past).
    `status=None` keeps the status. Raises UnknownLead, ValueError — and AlreadyApplied when
    the job becomes a sent application (applied / interview / offer) while another job of the same
    company already has an application beyond `to-apply`, unless `confirm_duplicate`. Nothing is
    changed then.
    `interview`: {at, place, interviewer} — the keys given change, the others stay; `at` is a day or a day
    and a time (`2026-12-03`, `2026-12-03T14:00`), "" clears the interview. A date on an application that is not in
    an interview yet moves it there (to-apply / applied → interview) unless `status` says otherwise.
    `rejection_stage` (before_interview / after_interview) is required when the Application becomes rejected
    (RejectionStageNeeded otherwise), may be added to one that is rejected already, and is refused on any other; leaving
    rejected clears it."""
    if status is not None and status not in STATUSES:
        raise ValueError(f"unknown status '{status}' — one of {', '.join(STATUSES)}")
    for value in (applied_on, follow_up_on):
        if value:
            date.fromisoformat(value)                         # ValueError for anything but YYYY-MM-DD
    if store.get_lead(lead_id) is None:
        raise UnknownLead(lead_id)
    now, today = stamp(clock()), local_day(clock())
    before = store.get_application(lead_id)
    meeting = _interview_change(interview, (before or {}).get("interview")) if interview is not None else _KEEP
    if meeting not in (_KEEP, None) and status is None and (before or {}).get("status") in (None, "to-apply", "applied"):
        status = "interview"                                  # a date for an interview: that is where the application is
    if before is None and status is None:
        raise ValueError("a new application needs a status")
    was_status = (before or {}).get("status")
    ends_as = status or was_status
    if rejection_stage is not None and rejection_stage not in REJECTION_STAGES:
        raise ValueError(f"unknown rejection stage '{rejection_stage}' — one of {', '.join(REJECTION_STAGES)}")
    if rejection_stage is not None and ends_as != "rejected":
        raise ValueError("a rejection stage belongs to a rejected application")
    if ends_as == "rejected" and was_status != "rejected" and rejection_stage is None:
        raise RejectionStageNeeded()
    if status in SENT and (before is None or before["status"] == "to-apply") and not confirm_duplicate:
        applications = store.list_applications()
        company = store.get_lead(lead_id)["company"]
        others = [a for a in applied_companies(applications).get(company_key(company), []) if a["lead_id"] != lead_id]
        if others:
            raise AlreadyApplied(others[0], next(a["company"] for a in applications if a["lead_id"] == others[0]["lead_id"]))
    fields: dict[str, Any] = {}
    if status is not None:
        fields["status"] = status
    becomes_applied = status == "applied" and (before is None or before["status"] != "applied")
    if applied_on is not None:
        fields["applied_on"] = applied_on or None
    elif becomes_applied:
        fields["applied_on"] = today.isoformat()
    elif status == "interview" and not (before or {}).get("applied_on"):
        fields["applied_on"] = today.isoformat()              # an interview for a job never marked applied: the day it is recorded
    if follow_up_on is not None:
        fields["follow_up_on"] = follow_up_on or None
    elif (applied_on and before and not becomes_applied and before.get("applied_on") and before.get("follow_up_on")
          == (date.fromisoformat(before["applied_on"]) + timedelta(days=FOLLOW_UP_DAYS)).isoformat()):
        # the day applied is corrected and the follow-up is still the one the app set: it moves with it
        fields["follow_up_on"] = (date.fromisoformat(applied_on) + timedelta(days=FOLLOW_UP_DAYS)).isoformat()
    elif becomes_applied:
        sent = date.fromisoformat(fields["applied_on"]) if fields.get("applied_on") else today
        fields["follow_up_on"] = (sent + timedelta(days=FOLLOW_UP_DAYS)).isoformat()
    if next_step is not None:
        fields["next_step"] = next_step.strip()
    if notes is not None:
        fields["notes"] = notes
    if meeting is not _KEEP and meeting != (before or {}).get("interview"):
        fields["interview"] = meeting or ""
    if ends_as != "applied" and (before or {}).get("ghosted_dismissed_on"):
        fields["ghosted_dismissed_on"] = None                # the dismissal was for the wait that has now ended
    if rejection_stage is not None:
        fields["rejection_stage"] = rejection_stage
    elif ends_as != "rejected" and (before or {}).get("rejection_stage"):
        fields["rejection_stage"] = None                     # they came back: the rejection is no longer where it stands
    application = store.upsert_application(lead_id, now=now, today=today.isoformat(), **fields)
    old = before["status"] if before else None
    if status is not None and status != old:
        store.add_event(lead_id, now, "status", f"{old} → {status}" if old else status)
    # The timeline: what the user did, in order. A date given while creating or applying is not news.
    was = before or {}
    if "next_step" in fields and fields["next_step"] != (was.get("next_step") or ""):
        store.add_event(lead_id, now, "next_step", fields["next_step"] or "(cleared)")
    if follow_up_on is not None and before is not None and not becomes_applied \
            and (fields["follow_up_on"] or None) != (was.get("follow_up_on") or None):
        store.add_event(lead_id, now, "follow_up", f"{was.get('follow_up_on') or 'none'} → {fields['follow_up_on'] or 'none'}")
    if notes is not None and notes.strip() and notes != (was.get("notes") or ""):
        store.add_event(lead_id, now, "note", _inline(notes)[:200])
    if rejection_stage is not None and rejection_stage != was.get("rejection_stage"):
        store.add_event(lead_id, now, "rejection_stage", REJECTION_STAGES[rejection_stage])
    if "interview" in fields and _interview_said(meeting) != _interview_said(was.get("interview")):
        store.add_event(lead_id, now, "interview", _interview_said(meeting) or "(cleared)")
    return store.get_application(lead_id) or application


FOLLOW_UP_DAYS = 7

# ---- the interview of an application -------------------------------------------------------------------
_KEEP = object()
MAX_PLACE, MAX_INTERVIEWER = 300, 120
_INTERVIEW_AT = re.compile(r"^\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2})?$")
THANK_YOU_DAYS = 2               # the days after an interview on which Today asks for the thank-you ("within 24 h", and one more)
INTERVIEW_FOLLOW_UP_DAYS = 5     # quiet days after an interview before a follow-up is fine


def interview_day(interview: Mapping[str, Any] | None) -> date | None:
    return date.fromisoformat(interview["at"][:10]) if interview and interview.get("at") else None


def _interview_change(given: Mapping[str, Any], before: Mapping[str, Any] | None) -> dict[str, Any] | None:
    """The interview after the change: None when `at` is "", else what was there with the given keys on top. A new
    day starts again (no thank-you sent, no follow-up). Raises ValueError for a date that is none, a text that is
    too long or a key nobody knows."""
    unknown = set(given) - {"at", "place", "interviewer"}
    if unknown:
        raise ValueError(f"not a field of an interview: {sorted(unknown)}")
    out = {"at": "", "place": "", "interviewer": "", "thanked_on": None, "followed_up_on": None, **(before or {})}
    for key, limit in (("place", MAX_PLACE), ("interviewer", MAX_INTERVIEWER)):
        if given.get(key) is not None:
            text = _inline(given[key])
            if len(text) > limit:
                raise ValueError(f"interview.{key}: at most {limit} characters")
            out[key] = text
    if given.get("at") is not None:
        at = str(given["at"]).strip()
        if not at:
            return None
        if not _INTERVIEW_AT.match(at):
            raise ValueError("interview.at: a day (2026-12-03) or a day and a time (2026-12-03T14:00)")
        when = datetime.fromisoformat(at)                     # ValueError: 30 February, 25 o'clock
        if not 2000 <= when.year <= 2100:
            raise ValueError("interview.at: a year between 2000 and 2100")
        if at[:10] != out["at"][:10]:                         # another day starts again; a corrected time does not
            out.update(thanked_on=None, followed_up_on=None)
        out["at"] = at
    if not out["at"]:
        raise ValueError("interview.at: an interview needs its day")
    return out


def _interview_said(interview: Mapping[str, Any] | None) -> str:
    """The interview as the timeline says it: `2026-12-03 14:00 · Zoom · Frau Weber`."""
    if not interview:
        return ""
    return " · ".join(p for p in (interview["at"].replace("T", " "), interview.get("place"), interview.get("interviewer")) if p)


class NotOpen(Exception):
    """The lead has no application that waits for an answer (applied / interview)."""


@one_at_a_time
def followed_up(lead_id: int, *, store: Store, clock: Callable[[], datetime]) -> dict[str, Any]:
    """"Done · +7": the follow-up was sent — the next one is a week from today. One `followed_up` event.
    Raises UnknownLead, NotOpen."""
    if store.get_lead(lead_id) is None:
        raise UnknownLead(lead_id)
    application = store.get_application(lead_id)
    if application is None or application["status"] not in OPEN_STATUSES:
        raise NotOpen(lead_id)
    now, today = stamp(clock()), local_day(clock())
    next_on = (today + timedelta(days=FOLLOW_UP_DAYS)).isoformat()
    meeting = application.get("interview")
    if application["status"] == "interview" and meeting and interview_day(meeting) <= today:
        # after an interview the follow-up is about the interview — Today asks again a week from now
        store.upsert_application(lead_id, now=now, today=today.isoformat(), interview={**meeting, "followed_up_on": today.isoformat()})
        store.add_event(lead_id, now, "followed_up", f"after the interview — next reminder on {next_on}")
    else:
        # a new follow-up: a dismissed Ghosted suggestion may come back after another 30 days without a reply
        store.upsert_application(lead_id, now=now, today=today.isoformat(), follow_up_on=next_on, ghosted_dismissed_on=None)
        store.add_event(lead_id, now, "followed_up", f"next follow-up on {next_on}")
    return store.get_application(lead_id)


@one_at_a_time
def thanked(lead_id: int, *, store: Store, clock: Callable[[], datetime]) -> dict[str, Any]:
    """"Sent" of Today's thank-you line: the thank-you after the interview went out. One `thank_you` event.
    Raises UnknownLead, NotOpen (no interview that has taken place)."""
    if store.get_lead(lead_id) is None:
        raise UnknownLead(lead_id)
    application = store.get_application(lead_id)
    now, today = stamp(clock()), local_day(clock())
    meeting = (application or {}).get("interview")
    if application is None or application["status"] != "interview" or not meeting or interview_day(meeting) > today:
        raise NotOpen(lead_id)
    if meeting.get("thanked_on"):
        return application                                    # said once
    store.upsert_application(lead_id, now=now, today=today.isoformat(), interview={**meeting, "thanked_on": today.isoformat()})
    store.add_event(lead_id, now, "thank_you", "sent")
    return store.get_application(lead_id)


@one_at_a_time
def confirm_ghosted(lead_id: int, *, store: Store, clock: Callable[[], datetime]) -> dict[str, Any]:
    """"Confirm ghosted" of Today's suggestion: the candidate sets the status ghosted. Raises UnknownLead, NotOpen (no
    application that waits for a reply)."""
    _waiting_for_a_reply(lead_id, store)
    return set_status(lead_id, "ghosted", store=store, clock=clock)


@one_at_a_time
def dismiss_ghosted(lead_id: int, *, store: Store, clock: Callable[[], datetime]) -> dict[str, Any]:
    """"Dismiss" of Today's suggestion: the status stays, and Ghosted is not suggested for this Application again.
    One `ghosted_dismissed` event. Raises UnknownLead, NotOpen."""
    application = _waiting_for_a_reply(lead_id, store)
    if application.get("ghosted_dismissed_on"):
        return application
    now, today = stamp(clock()), local_day(clock())
    store.upsert_application(lead_id, now=now, today=today.isoformat(), ghosted_dismissed_on=today.isoformat())
    store.add_event(lead_id, now, "ghosted_dismissed", "still waiting — Ghosted is not suggested again")
    return store.get_application(lead_id)


def _waiting_for_a_reply(lead_id: int, store: Store) -> dict[str, Any]:
    if store.get_lead(lead_id) is None:
        raise UnknownLead(lead_id)
    application = store.get_application(lead_id)
    if application is None or application["status"] != "applied":
        raise NotOpen(lead_id)
    return application


def rejection_counts(store: Store) -> dict[str, int]:
    """The rejection log as counts: rejected Applications per Rejection stage; `not_recorded` for a rejection from
    before the stage was asked."""
    counts = {stage: 0 for stage in REJECTION_STAGES} | {"not_recorded": 0}
    for app in store.list_applications():
        if app["status"] == "rejected":
            counts[app["rejection_stage"] if app["rejection_stage"] in REJECTION_STAGES else "not_recorded"] += 1
    return counts


# ---- the pipeline board -------------------------------------------------------------------------

GHOSTED_AFTER_DAYS = 30       # days without a reply after the last follow-up before Today suggests Ghosted
OPEN_STATUSES = ("applied", "interview")
# A follow-up date and the "no reply" reminders are for an application nobody answered. One that is in an
# interview was answered: its dates are the interview's (`interview_in_days`, `thank_you_due`, `interview_follow_up_due`).
FOLLOW_UP_STATUSES = ("applied",)
NUDGE_DAYS = (7, 14)            # days after an application without a reply at which Today reminds
SENT_STATUSES = ("applied", "interview", "offer", "rejected", "ghosted")
REPLIED_STATUSES = ("interview", "offer", "rejected")
# What ends the quiet week of an application — news about it: a status that changed (not the marking as
# applied itself), a note, a next step. The user's own date edits, a follow-up sent and work on the documents do not.
NEWS_KINDS = ("status", "note", "next_step")
_MARKED_APPLIED = ("applied", "to-apply → applied")


def _last_news(store: Store) -> dict[int, date]:
    """lead id → the day of the newest news about its application."""
    out: dict[int, date] = {}
    for event in store.events_of_kinds(NEWS_KINDS):
        if not (event["kind"] == "status" and (event["detail"] or "") in _MARKED_APPLIED):
            out[event["lead_id"]] = _local_day(event["at"])
    return out


def _local_day(text: str) -> date:
    return local_day(datetime.fromisoformat(text))


def _day(text: str | None) -> date | None:
    """A stored day, or None when there is none — or it is no day (a value from an older version)."""
    try:
        return date.fromisoformat(text) if text else None
    except ValueError:
        return None


# What is not a reply from the employer: the app's own follow-up planning, the follow-up the candidate sent, the
# dismissed suggestion, and the marking as applied itself.
_NOT_A_REPLY = ("follow_up", "followed_up", "ghosted_dismissed")


def _ghost_events(store: Store) -> dict[int, list[dict[str, Any]]]:
    out: dict[int, list[dict[str, Any]]] = {}
    for event in store.list_all_events():
        out.setdefault(event["lead_id"], []).append(event)
    return out


def _ghosted(app: Mapping[str, Any], events: Any, today: date) -> str | None:
    """Is Ghosted suggested for this Application — and why, in the one wording the app shows? Status `applied`, not
    dismissed, and no reply `GHOSTED_AFTER_DAYS` days after the last follow-up sent (the newest "Done" — else the day it
    was sent): nothing but follow-up planning recorded on it since."""
    applied_on = _day(app["applied_on"])
    if app["status"] != "applied" or app["ghosted_dismissed_on"] or applied_on is None:
        return None
    sent = [_local_day(e["at"]) for e in events if e["kind"] == "followed_up"]
    since = max([applied_on, *sent])
    replied = any(_local_day(e["at"]) > since for e in events
                  if e["kind"] not in _NOT_A_REPLY and not (e["kind"] == "status" and (e["detail"] or "") in _MARKED_APPLIED))
    if replied or (today - since).days < GHOSTED_AFTER_DAYS:
        return None
    if since == applied_on:
        return f"no reply {GHOSTED_AFTER_DAYS} days after you applied on {applied_on.isoformat()}"
    return f"applied on {applied_on.isoformat()} · no reply {GHOSTED_AFTER_DAYS} days after your follow-up on {since.isoformat()}"


def pipeline_view(store: Store, today: date) -> list[dict[str, Any]]:
    """Every Application as the board shows it — but not one still to apply whose job is archived. Derived at read time, never stored:
    `follow_up_due` (the follow-up date has come and the application is still open),
    `possibly_ghosted` / `ghosted_detail` (`_ghosted`: a suggestion only — the status changes when the candidate
    confirms),
    `closes_on` / `closes_in_days` (the deadline of the lead's posting, `leads.view.closing`)."""
    from .leads.view import closing
    last_news, ghost_events = _last_news(store), _ghost_events(store)
    leads = store.list_leads()
    closes = {lead["id"]: closing(lead, today) for lead in leads}
    archived = {lead["id"] for lead in leads if lead["hidden"]}
    out = []
    for app in store.list_applications():
        if app["status"] == "to-apply" and app["lead_id"] in archived:     # archived before it was sent: not on the board
            continue
        deadline = closes.get(app["lead_id"], {})
        app["closes_on"], app["closes_in_days"] = deadline.get("closes_on"), deadline.get("closes_in_days")
        app["follow_up_due"] = bool(app["follow_up_on"]) and app["follow_up_on"] <= today.isoformat() \
            and app["status"] in FOLLOW_UP_STATUSES
        app["ghosted_detail"] = _ghosted(app, ghost_events.get(app["lead_id"], ()), today)
        app["possibly_ghosted"] = app["ghosted_detail"] is not None
        # how long ago it was sent — and, with no reply, no follow-up planned and a week without news (by
        # `_last_news`, not any event), the reminder of one week (7) or two (14). Once Ghosted is suggested, that is
        # the line.
        sent_on = _day(app["applied_on"])
        since = (today - sent_on).days if sent_on and app["status"] != "to-apply" else None
        app["days_since_applied"] = max(0, since) if since is not None else None
        news = last_news.get(app["lead_id"])
        no_news = news is None or (today - news).days >= NUDGE_DAYS[0]
        waiting = (app["status"] == "applied" and since is not None and not app["follow_up_on"] and not app["possibly_ghosted"]
                   and no_news)
        app["nudge"] = max((n for n in NUDGE_DAYS if since >= n), default=None) if waiting else None
        # the interview — how far away it is; afterwards the thank-you (the next day, and one more), then, after
        # five days without news and a week after each follow-up, the question how it stands
        meeting = app["interview"] if app["status"] == "interview" else None
        day = interview_day(meeting)
        app["interview_in_days"] = (day - today).days if day else None
        after = (today - day).days if day else None
        app["thank_you_due"] = bool(day) and 1 <= after <= THANK_YOU_DAYS and not meeting.get("thanked_on")
        heard = news is not None and news > day and (today - news).days < NUDGE_DAYS[0] if day else False
        asked = meeting.get("followed_up_on") if day else None
        app["interview_follow_up_due"] = (bool(day) and after >= INTERVIEW_FOLLOW_UP_DAYS and not heard
                                          and not (asked and (today - date.fromisoformat(asked)).days < FOLLOW_UP_DAYS))
        out.append(app)

    def urgency(app: dict[str, Any]) -> tuple:
        """What waits to be sent comes first, the soonest deadline on top: a deadline ahead, then
        none, then a passed one; everything else keeps its order (oldest first)."""
        if app["status"] != "to-apply":
            return (1, 0, "")
        days = app["closes_in_days"]
        return (0, 1, "") if days is None else (0, 0, app["closes_on"]) if days >= 0 else (0, 2, app["closes_on"])

    return sorted(out, key=urgency)


NO_CV = "no_cv"


def reply_rates(store: Store, targets: Sequence[Target] = ()) -> list[dict[str, Any]]:
    """Of the applications that were sent, how many got an answer — per Target (the one of the CV that was saved
    for the application — else of the newest CV made for the job; `no_cv` for an application the app made no CV for)
    and for all ("all", last). `replied`: interview, offer or rejection;
    `interviews`: interview or offer; `rate`: replied in per cent of sent, None when nothing was sent. Counted
    from the statuses as they are now — a hint about which CV works, not a statistic."""
    counts: dict[str, dict[str, int]] = {}
    names = {OTHER: name_of(targets, OTHER), **{t.key: t.name for t in targets}}
    for app in store.list_applications():
        if app["status"] not in SENT_STATUSES:
            continue
        versions = store.list_versions(app["lead_id"])
        saved = [v for v in versions if v["saved"]]                     # the CV chosen for the application
        # an application the app made no CV for ("Mark applied" without a CV) says nothing
        # about which of the app's CVs works — it has a row of its own, not the job's category
        sent = (saved or versions)[-1] if versions else None
        category = sent["category"] if sent else NO_CV
        if sent:
            names.setdefault(category, sent["target_name"] or category)      # a deleted Target
        for key in (category, "all"):
            row = counts.setdefault(key, {"sent": 0, "replied": 0, "interviews": 0})
            row["sent"] += 1
            row["replied"] += app["status"] in REPLIED_STATUSES
            row["interviews"] += app["status"] in ("interview", "offer")
    counts.setdefault("all", {"sent": 0, "replied": 0, "interviews": 0})
    order = ([t.key for t in targets if t.key in counts] + sorted(c for c in counts if c not in (*(t.key for t in targets), "all", NO_CV))
             + [c for c in (NO_CV,) if c in counts] + ["all"])
    return [{"category": c, "name": names.get(c, ""), **counts[c], "rate": round(100 * counts[c]["replied"] / counts[c]["sent"]) if counts[c]["sent"] else None}
            for c in order]


# ---- apply checklist ----------------------------------------------------------------------------

CHECKLIST = (("cv_saved", "CV chosen for the application"), ("cover_letter", "Cover letter written"),
             ("portal_opened", "Job page opened"), ("applied", "Marked applied"), ("follow_up", "Follow-up date set"))


def apply_checklist(lead_id: int, store: Store, my_facts: Mapping[str, str] | None = None, today: date | None = None) -> dict[str, Any]:
    """Where the application stands, from stored facts only (versions, events, documents, the
    application row): {"steps": [{"key", "label", "done", "detail"}], "next": first open key | None}."""
    events = store.list_events(lead_id)
    application = store.get_application(lead_id) or {}
    saved = [v for v in store.list_versions(lead_id) if v["saved"]]
    opened = any(e["kind"] == "portal_opened" for e in events)
    letter = store.get_letter(lead_id)
    status = application.get("status")
    facts = {
        "cv_saved": (bool(saved), f"v{saved[-1]['n']}" if saved else ""),
        "cover_letter": (letter is not None, f"v{letter['n']}" if letter else ""),
        "portal_opened": (opened, ""),
        "applied": (status not in (None, "to-apply"), application.get("applied_on") or ""),
        "follow_up": (bool(application.get("follow_up_on")), application.get("follow_up_on") or ""),
    }
    # a follow-up date belongs to an application nobody answered — from the interview on it is no step
    steps = [{"key": key, "label": label, "done": facts[key][0], "detail": facts[key][1] if facts[key][0] else ""}
             for key, label in CHECKLIST if key != "follow_up" or status in (None, "to-apply", *FOLLOW_UP_STATUSES)]
    # What the posting asks to be sent. The CV and the letter are the app's to see; the rest — a transcript, a
    # certificate of enrolment — only the user knows: their tick is stored.
    ticked = set(store.get_lead_people(lead_id)["documents"])
    seen = {"cv": bool(saved), "cover_letter": letter is not None}
    posting = store.get_posting(lead_id)
    documents = [{**doc, "auto": doc["key"] in seen, "done": seen[doc["key"]] if doc["key"] in seen else doc["key"] in ticked}
                 for doc in required_documents((posting or {}).get("text"))]
    # where the posting and the user's facts disagree (start, hours a week) — said, never acted on
    conflicts = fact_conflicts((posting or {}).get("text"), my_facts, today) if my_facts and today else []
    return {"steps": steps, "next": next((s["key"] for s in steps if not s["done"]), None), "documents": documents,
            "conflicts": conflicts}


class NotADocument(ValueError):
    """The posting asks for no such document, or it is one the app sees itself (the CV, the letter)."""


def tick_document(lead_id: int, key: str, done: bool, *, store: Store) -> dict[str, Any]:
    """The user has (or has not) a document the posting asks for ready. Returns the checklist.
    Raises UnknownLead, NotADocument."""
    if store.get_lead(lead_id) is None:
        raise UnknownLead(lead_id)
    asked = {d["key"] for d in apply_checklist(lead_id, store)["documents"] if not d["auto"]}
    if key not in asked:
        raise NotADocument(key)
    ticked = set(store.get_lead_people(lead_id)["documents"])
    store.set_lead_people(lead_id, documents=sorted(ticked | {key} if done else ticked - {key}))
    return apply_checklist(lead_id, store)

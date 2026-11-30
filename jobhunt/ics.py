"""Deadlines and follow-up dates as an iCalendar file (T37) — for the calendar the week is planned in.

`calendar_file` is text only: nothing is sent anywhere, the user downloads the file and opens it in a
calendar app. Events are all-day and have stable UIDs, so importing a newer file updates the events
instead of doubling them. RFC 5545: CRLF line ends, lines folded at 75 octets, text escaped.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from .applications import FOLLOW_UP_STATUSES, pipeline_view
from .leads.view import present, wants_deadline
from .store import Store

HEADER = ("BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//JobHunt//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
          "X-WR-CALNAME:JobHunt")


def escape(text: str) -> str:
    """TEXT value: backslash, semicolon and comma escaped, a line break written as \\n, control characters dropped."""
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n")
    return "".join(c for c in text if c >= " ")


def fold(line: str) -> str:
    """A content line of more than 75 octets continues on the next line after one space."""
    parts, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            parts.append(current)
            current, size = " ", 1
        current += char
        size += width
    return "\r\n".join([*parts, current])


def _day(iso: str) -> str:
    return iso.replace("-", "")


def _event(uid: str, stamp: str, day: str, summary: str, description: str, alarm: str = "") -> list[str]:
    lines = ["BEGIN:VEVENT", f"UID:{uid}@jobhunt.local", f"DTSTAMP:{stamp}", f"DTSTART;VALUE=DATE:{_day(day)}",
             f"DTEND;VALUE=DATE:{_day((date.fromisoformat(day) + timedelta(days=1)).isoformat())}",
             f"SUMMARY:{escape(summary)}", f"DESCRIPTION:{escape(description)}", "TRANSP:TRANSPARENT"]
    if alarm:                                   # 09:00 on the day before an all-day event
        lines += _alarm(alarm, "-PT15H")
    return [*lines, "END:VEVENT"]


TZID = "Europe/Berlin"          # where the user is: an interview at 14:00 is at 14:00 there, summer and winter
# T179: the zone's rules travel with the file (RFC 5545 §3.6.5) — a calendar that does not know "Europe/Berlin" by
# name still puts the event at the right hour. The EU's rule since 1996: the last Sunday of March and of October.
VTIMEZONE = ("BEGIN:VTIMEZONE", f"TZID:{TZID}", f"X-LIC-LOCATION:{TZID}",
             "BEGIN:DAYLIGHT", "TZOFFSETFROM:+0100", "TZOFFSETTO:+0200", "TZNAME:CEST", "DTSTART:19700329T020000",
             "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU", "END:DAYLIGHT",
             "BEGIN:STANDARD", "TZOFFSETFROM:+0200", "TZOFFSETTO:+0100", "TZNAME:CET", "DTSTART:19701025T030000",
             "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU", "END:STANDARD", "END:VTIMEZONE")


def _alarm(text: str, trigger: str) -> list[str]:
    return ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{escape(text)}", f"TRIGGER:{trigger}", "END:VALARM"]


def _interview(app: dict[str, Any], stamp: str, base_url: str) -> list[str]:
    """The interview: with a time, an hour in Berlin's time with a reminder the day before and one 30 minutes before;
    without one, an all-day event with a reminder at 09:00 the day before (as for a deadline)."""
    meeting = app["interview"]
    at = meeting["at"]
    if "T" in at:
        start = datetime.fromisoformat(at)                  # local time, as the user typed it
        when = [f"DTSTART;TZID={TZID}:{start:%Y%m%dT%H%M%S}", f"DTEND;TZID={TZID}:{start + timedelta(hours=1):%Y%m%dT%H%M%S}"]
        alarms = _alarm("Interview tomorrow: " + app["company"], "-P1D") + _alarm("Interview in 30 minutes: " + app["company"], "-PT30M")
    else:
        when = [f"DTSTART;VALUE=DATE:{_day(at)}", f"DTEND;VALUE=DATE:{_day((date.fromisoformat(at) + timedelta(days=1)).isoformat())}"]
        alarms = _alarm("Interview tomorrow: " + app["company"], "-PT15H")
    who = f"With {meeting['interviewer']}. " if meeting.get("interviewer") else ""
    lines = ["BEGIN:VEVENT", f"UID:jobhunt-interview-{app['lead_id']}@jobhunt.local", f"DTSTAMP:{stamp}", *when,
             f"SUMMARY:{escape('Interview: ' + app['company'] + ' — ' + app['title'])}",
             f"DESCRIPTION:{escape(who + 'Prepare: ' + base_url + '/#/lead/' + str(app['lead_id']) + '/prep')}"]
    if meeting.get("place"):
        lines.append(f"LOCATION:{escape(meeting['place'])}")
    return [*lines, *alarms, "END:VEVENT"]


def calendar_file(store: Store, today: date, now: datetime, base_url: str) -> str:
    """One event per deadline of a job the user means to apply to (saved or to-apply; not hidden, not
    applied to, not passed), one per interview that is ahead (T156) and one per follow-up date of an application
    nobody answered yet (`applied` — not one that is in an interview). `base_url`: where the
    app answers, for the link in the description."""
    stamp = now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines: list[str] = list(HEADER)
    leads: list[dict[str, Any]] = [present(lead, today) for lead in store.list_leads(include_gone=True)]
    for lead in sorted((l for l in leads if wants_deadline(l) and (l["closes_in_days"] or 0) >= 0 and l["closes_on"]),
                       key=lambda l: (l["closes_on"], l["id"])):
        has_cv = lead["cv_versions"] > 0
        lines += _event(f"jobhunt-deadline-{lead['id']}", stamp, lead["closes_on"],
                        f"Deadline: {lead['company']} — {lead['title']}",
                        f"Applications close on {lead['closes_on']}. " + (f"CV v{lead['cv_versions']} is ready." if has_cv else "No CV yet.")
                        + f"\n{base_url}/#/lead/{lead['id']}/{'activity' if has_cv else 'cv'}",
                        alarm=f"Deadline tomorrow: {lead['company']}")
    board = pipeline_view(store, today)
    if any(a["interview_in_days"] is not None and a["interview_in_days"] >= 0 and "T" in a["interview"]["at"] for a in board):
        lines[len(HEADER):len(HEADER)] = VTIMEZONE          # before the events, and only when a time needs it
    # T156: an interview that is still ahead, with its time and place; a day without a time is an all-day event
    for app in sorted((a for a in board if a["interview_in_days"] is not None and a["interview_in_days"] >= 0),
                      key=lambda a: (a["interview"]["at"], a["lead_id"])):
        lines += _interview(app, stamp, base_url)
    for app in sorted((a for a in board if a["follow_up_on"] and a["status"] in FOLLOW_UP_STATUSES),
                      key=lambda a: (a["follow_up_on"], a["lead_id"])):
        about = (f"Applied on {app['applied_on']}. " if app["applied_on"] else "") + (f"Next step: {app['next_step']}" if app["next_step"] else "")
        lines += _event(f"jobhunt-followup-{app['lead_id']}", stamp, app["follow_up_on"],
                        f"Follow up: {app['company']} — {app['title']}",
                        f"{about.strip()}\n{base_url}/#/lead/{app['lead_id']}/activity".strip())
    return "\r\n".join(fold(line) for line in [*lines, "END:VCALENDAR"]) + "\r\n"

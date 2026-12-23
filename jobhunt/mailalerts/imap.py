"""Reading the job-alert e-mails from Gmail over IMAP — read-only.

Only the Gmail label "Job Alerts" is opened — never the inbox or "All Mail" — with EXAMINE (read-only: nothing is marked read, moved or deleted) and every message is
fetched with BODY.PEEK. Only mails from the alert senders of LinkedIn, Indeed, Glassdoor and StepStone are asked for, from a
day on. The login is the Gmail address and a Google *app password* (Google account → Security → App passwords);
it is never logged — errors are reported without it.
"""
from __future__ import annotations

import email
import imaplib
import re
import socket
from dataclasses import dataclass
from datetime import date, datetime
from email import policy
from email.utils import parsedate_to_datetime
from typing import Callable

HOST = "imap.gmail.com"
LABEL = "Job Alerts"            # the one Gmail label the app opens
SENDERS = ("jobalerts-noreply@linkedin.com", "jobs-noreply@linkedin.com", "indeed.com", "glassdoor.com",
           "jobagent.stepstone.de")          # StepStone's "Jobagent": info@jobagent.stepstone.de
MAX_MAILS = 300
TIMEOUT = 30


class MailError(Exception):
    """A message for the user (never the password)."""


@dataclass(frozen=True)
class Mail:
    message_id: str
    day: date
    sender: str
    subject: str
    text: str
    html: str


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def imap_day(day: date) -> str:
    """01-Dec-2026 — IMAP wants English month names whatever the locale."""
    return f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year}"


def _alerts_folder(conn) -> str:
    """The Gmail label LABEL as an IMAP folder — the only place the app looks (the user's safety rule).
    Never "All Mail" or the inbox: without the label there is nothing to read."""
    typ, folders = conn.list()
    for raw in folders or []:
        line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        m = re.search(r'"([^"]+)"\s*$', line) or re.search(r"(\S+)\s*$", line)
        if m and m.group(1).casefold() == LABEL.casefold():
            return f'"{m.group(1)}"'
    raise MailError(f"There is no Gmail label “{LABEL}”. JobHunt reads only that label: create a Gmail filter that puts "
                    "your LinkedIn, Indeed, Glassdoor and StepStone alerts there (Settings → Job alerts says how).")


def _parts(msg) -> tuple[str, str]:
    text = html = ""
    for part in msg.walk():
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        kind = part.get_content_type()
        try:
            body = part.get_content()
        except (LookupError, ValueError):
            body = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if kind == "text/plain" and not text:
            text = body
        elif kind == "text/html" and not html:
            html = body
    return text, html


def _mail(raw: bytes) -> Mail | None:
    msg = email.message_from_bytes(raw, policy=policy.default)
    try:
        day = parsedate_to_datetime(str(msg["Date"])).date()
    except (TypeError, ValueError):
        day = datetime.now().date()
    text, html = _parts(msg)
    ident = str(msg["Message-ID"] or "").strip() or f"{msg['From']}|{msg['Date']}|{msg['Subject']}"
    return Mail(ident, day, str(msg["From"] or ""), str(msg["Subject"] or ""), text, html)


def fetch_alert_mails(address: str, password: str, since: date, *, skip: set[str] = frozenset(),
                      connect: Callable = None) -> list[Mail]:
    """The alert mails from `since` on, oldest first, without those whose Message-ID is in `skip`.
    Raises MailError with a sentence for the user."""
    connect = connect or (lambda: imaplib.IMAP4_SSL(HOST, timeout=TIMEOUT))
    try:
        conn = connect()
    except (OSError, socket.timeout, imaplib.IMAP4.error) as exc:
        raise MailError(f"Gmail could not be reached ({type(exc).__name__}) — check the internet connection.") from None
    try:
        try:
            conn.login(address, password)
        except imaplib.IMAP4.error:
            raise MailError("Gmail refused the login. Check the address and the app password (Settings → Job alerts); "
                            "a normal Google password does not work here.") from None
        typ, _ = conn.select(_alerts_folder(conn), readonly=True)     # EXAMINE: read-only, the label only
        if typ != "OK":
            raise MailError("Gmail did not open the mailbox.")
        ids: list[bytes] = []
        for sender in SENDERS:
            typ, data = conn.search(None, "SINCE", imap_day(since), "FROM", f'"{sender}"')
            if typ == "OK" and data and data[0]:
                ids += data[0].split()
        mails: list[Mail] = []
        for num in sorted(set(ids), key=int)[-MAX_MAILS:]:
            typ, data = conn.fetch(num, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
            head = b"".join(p[1] for p in data or [] if isinstance(p, tuple))
            m = re.search(rb"Message-ID:\s*(\S+)", head, re.IGNORECASE)
            if m and m.group(1).decode("utf-8", "replace").strip() in skip:
                continue
            typ, data = conn.fetch(num, "(BODY.PEEK[])")
            raw = next((p[1] for p in data or [] if isinstance(p, tuple)), None)
            if typ == "OK" and raw:
                mail = _mail(raw)
                if mail and mail.message_id not in skip:
                    mails.append(mail)
        return sorted(mails, key=lambda m: m.day)
    except (OSError, socket.timeout) as exc:
        raise MailError(f"The connection to Gmail broke off ({type(exc).__name__}). Try again.") from None
    except imaplib.IMAP4.error:
        raise MailError("Gmail answered with an error. Try again in a minute.") from None
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def check_login(address: str, password: str, *, connect: Callable = None) -> None:
    """Raises MailError when the address and app password do not open the mailbox."""
    connect = connect or (lambda: imaplib.IMAP4_SSL(HOST, timeout=TIMEOUT))
    try:
        conn = connect()
    except (OSError, socket.timeout, imaplib.IMAP4.error) as exc:
        raise MailError(f"Gmail could not be reached ({type(exc).__name__}) — check the internet connection.") from None
    try:
        conn.login(address, password)
    except imaplib.IMAP4.error:
        raise MailError("Gmail refused the login. Check the address and the app password; a normal Google password "
                        "does not work here.") from None
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def probe_mailbox(address: str, password: str, *, connect: Callable = None) -> int:
    """The check of the setup's "Test mailbox": the login works and the label is there, read-only. → how many e-mails
    the label holds. Raises MailError with a plain reason (wrong password, label missing, Gmail not reached)."""
    connect = connect or (lambda: imaplib.IMAP4_SSL(HOST, timeout=TIMEOUT))
    try:
        conn = connect()
    except (OSError, socket.timeout, imaplib.IMAP4.error) as exc:
        raise MailError(f"Gmail could not be reached ({type(exc).__name__}) — check the internet connection.") from None
    try:
        try:
            conn.login(address, password)
        except imaplib.IMAP4.error:
            raise MailError("Wrong password: Gmail refused the login. Use a Google app password (16 letters, "
                            "myaccount.google.com/apppasswords) — your normal Google password does not work here.") from None
        typ, data = conn.select(_alerts_folder(conn), readonly=True)
        if typ != "OK":
            raise MailError(f"Gmail did not open the label “{LABEL}”.")
        try:
            return int((data or [b"0"])[0])
        except (TypeError, ValueError):
            return 0
    except (OSError, socket.timeout) as exc:
        raise MailError(f"The connection to Gmail broke off ({type(exc).__name__}). Try again.") from None
    except imaplib.IMAP4.error:                          # after the login: listing or opening the label failed
        raise MailError("Gmail answered with an error. Try again in a minute.") from None
    finally:
        try:
            conn.logout()
        except Exception:
            pass

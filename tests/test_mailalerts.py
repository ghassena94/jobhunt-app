"""T191: "Fetch new jobs" — job-alert e-mails of LinkedIn, Indeed and Glassdoor → the alerts list → the jobs page.
No AI; Gmail is a fake here (never the real mailbox)."""
from __future__ import annotations

import imaplib
import json
from datetime import date
from email.message import EmailMessage

import pytest

from jobhunt.mailalerts import leadlist
from jobhunt.mailalerts.imap import MailError, fetch_alert_mails, imap_day
from jobhunt.mailalerts.parse import parse_glassdoor, parse_indeed, parse_linkedin, parse_mail, source_of
from jobhunt.mailalerts.service import fetch_new_jobs, load_state

LINKEDIN_TEXT = """Ihre Jobbenachrichtigung
Werkstudent KI-Agenten (m/w/d)
Northwind AG
Berlin
Jobangebot ansehen: https://www.linkedin.com/comm/jobs/view/4300000001/?trackingId=abc&otpToken=SECRET123

---------------------------------------------------------

Working Student Data Engineering (f/m/d)
Contoso GmbH
Deutschland
Jobangebot ansehen: https://www.linkedin.com/comm/jobs/view/4300000002/?otpToken=SECRET456

---------------------------------------------------------

Senior Backend Engineer
Fabrikam
Berlin
Jobangebot ansehen: https://www.linkedin.com/comm/jobs/view/4300000003/

---------------------------------------------------------

Werkstudent Vertrieb
Woodgrove
München
Jobangebot ansehen: https://www.linkedin.com/comm/jobs/view/4300000004/
"""

INDEED_HTML = """<html><head><style>.x{color:red}</style></head><body>
<table><tr><td><a href="https://de.indeed.com/rc/clk/dl?jk=abc123def456&from=ja&tk=TOKEN">Werkstudent Data Analytics (m/w/d)</a></td></tr>
<tr><td>Litware GmbH</td></tr><tr><td>Berlin</td></tr><tr><td>Neu</td></tr></table>
<table><tr><td><a href="https://de.indeed.com/pagead/clk?mo=r&ad=x&vjk=ffee00112233&tk=TOKEN">Werkstudent KI-Automatisierung</a></td></tr>
<tr><td>Contoso GmbH</td></tr><tr><td>10115 Berlin</td></tr></table>
<a href="https://de.indeed.com/jobs?q=werkstudent">Alle Jobs ansehen</a>
<a href="https://de.indeed.com/unsubscribe?t=TOKEN">Abmelden</a>
</body></html>"""

GLASSDOOR_HTML = """<html><body>
<div><a href="https://www.glassdoor.de/partner/jobListing.htm?pos=101&jobListingId=1009876543210&token=SECRET">
<span>Werkstudent Product Management (m/w/d)</span></a><p>Tailspin Toys</p><p>Berlin</p><p>4,2 ★</p></div>
<div><a href="https://www.glassdoor.de/partner/jobListing.htm?jobListingId=1009876543211">Working Student Data Engineering (f/m/d)</a>
<p>Contoso GmbH</p><p>Deutschland</p></div>
</body></html>"""


def test_linkedin_cards_are_read_and_the_login_tokens_never_kept():
    jobs = parse_linkedin(LINKEDIN_TEXT)
    assert [j.title for j in jobs][:2] == ["Werkstudent KI-Agenten (m/w/d)", "Working Student Data Engineering (f/m/d)"]
    assert jobs[0].company == "Northwind AG" and jobs[0].location == "Berlin"
    assert jobs[0].url == "https://www.linkedin.com/jobs/view/4300000001/" and jobs[0].key == "li:4300000001"
    assert not any("SECRET" in j.url or "otp" in j.url for j in jobs)


def test_indeed_cards_are_read_from_the_html():
    jobs = parse_indeed(INDEED_HTML)
    assert [(j.title, j.company, j.location) for j in jobs] == [
        ("Werkstudent Data Analytics (m/w/d)", "Litware GmbH", "Berlin"),
        ("Werkstudent KI-Automatisierung", "Contoso GmbH", "10115 Berlin")]
    assert jobs[0].url == "https://de.indeed.com/viewjob?jk=abc123def456" and jobs[1].key == "in:ffee00112233"
    assert not any("TOKEN" in j.url for j in jobs)


def test_glassdoor_cards_are_read_from_the_html():
    jobs = parse_glassdoor(GLASSDOOR_HTML)
    assert [(j.title, j.company, j.location) for j in jobs] == [
        ("Werkstudent Product Management (m/w/d)", "Tailspin Toys", "Berlin"),
        ("Working Student Data Engineering (f/m/d)", "Contoso GmbH", "Deutschland")]
    assert jobs[0].url == "https://www.glassdoor.de/job-listing/j?jl=1009876543210"


def test_a_confirmation_mail_is_no_unreadable_alert():
    source, jobs, is_alert = parse_mail("Indeed <donotreply@jobalert.indeed.com>",
                                        "Ihre Job-E-Mail für Werkstudent AI Jobs in Berlin wurde aktiviert", "", "<p>Danke</p>")
    assert (source, jobs, is_alert) == ("indeed", [], False)
    assert source_of("LinkedIn <jobalerts-noreply@linkedin.com>") == "linkedin"
    assert source_of("someone@example.com") is None


def test_the_list_keeps_berlin_and_remote_student_jobs_and_merges_one_job_of_two_sites(cv_repo):
    day = date(2026, 12, 4)
    jobs = [(j, day) for j in parse_linkedin(LINKEDIN_TEXT) + parse_glassdoor(GLASSDOOR_HTML)]
    seen, new = leadlist.merge({}, jobs, set())
    titles = sorted(seen[k]["title"] for k in new)
    assert titles == ["Werkstudent KI-Agenten (m/w/d)", "Werkstudent Product Management (m/w/d)",
                      "Working Student Data Engineering (f/m/d)"]          # no senior job, no Munich job, the twin once
    twin = next(r for r in seen.values() if r["company"] == "Contoso GmbH")
    assert twin["links"] == [["Glassdoor alert", "https://www.glassdoor.de/job-listing/j?jl=1009876543211"]]
    again, more = leadlist.merge(seen, jobs, set())
    assert more == [] and again == seen


def test_the_list_file_is_read_by_the_lead_import(cv_repo):
    from jobhunt.leads.markdown import parse_lead_list
    day = date(2026, 12, 4)
    seen, new = leadlist.merge({}, [(j, day) for j in parse_indeed(INDEED_HTML)], set())
    leadlist.write(cv_repo, seen, day, len(new))
    rows = parse_lead_list((cv_repo / "application_cvs" / "job_leads_alerts.md").read_text(encoding="utf-8"), "alerts")
    assert {(r.company, r.title, r.posted_date) for r in rows} == {
        ("Litware GmbH", "Werkstudent Data Analytics (m/w/d)", "2026-12-04"), ("Contoso GmbH", "Werkstudent KI-Automatisierung", "2026-12-04")}
    assert all(r.platforms and r.platforms[0]["name"] == "Indeed alert" for r in rows)


# ---- the mailbox (a fake IMAP server) ------------------------------------------------------------------------------

def _raw(sender: str, subject: str, day: str, *, text: str = "", html: str = "", ident: str) -> bytes:
    msg = EmailMessage()
    msg["From"], msg["Subject"], msg["Date"], msg["Message-ID"] = sender, subject, day, ident
    msg.set_content(text or "-")
    if html:
        msg.add_alternative(html, subtype="html")
    return msg.as_bytes()


class FakeImap:
    """Gmail as the app uses it. Records what is asked so the tests can see it stays read-only."""

    def __init__(self, mails: list[bytes], password: str = "abcdabcdabcdabcd", label: bool = True):
        self.mails, self.password, self.calls, self.readonly, self.label = mails, password, [], None, label

    def __call__(self):
        return self

    def login(self, user, password):
        self.calls.append("login")
        if password != self.password:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")
        return "OK", [b""]

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Alle Nachrichten"',
                      *([b'(\\HasNoChildren) "/" "Job Alerts"'] if self.label else [])]

    def select(self, box, readonly=False):
        self.box, self.readonly = box, readonly
        return "OK", [str(len(self.mails)).encode()]

    def search(self, charset, *criteria):
        self.calls.append(("search", criteria))
        sender = criteria[-1].strip('"')
        hits = [str(i + 1).encode() for i, raw in enumerate(self.mails) if sender.encode() in raw.split(b"\n", 1)[0] + raw]
        return "OK", [b" ".join(hits)]

    def fetch(self, num, what):
        self.calls.append(("fetch", what))
        assert "PEEK" in what                                   # never marks a mail read
        raw = self.mails[int(num) - 1]
        if "HEADER.FIELDS" in what:
            ident = next(l for l in raw.split(b"\n") if l.lower().startswith(b"message-id"))
            return "OK", [(b"1", ident + b"\r\n"), b")"]
        return "OK", [(b"1", raw), b")"]

    def store(self, *a):                                         # pragma: no cover — must never be called
        raise AssertionError("the app must not change the mailbox")

    def logout(self):
        self.calls.append("logout")


def _mailbox() -> FakeImap:
    return FakeImap([
        _raw("LinkedIn <jobalerts-noreply@linkedin.com>", "Neue Jobs", "Thu, 03 Dec 2026 07:00:00 +0100", text=LINKEDIN_TEXT, ident="<li-1@linkedin.com>"),
        _raw("Indeed <alert@indeed.com>", "2 neue Jobs", "Fri, 04 Dec 2026 07:00:00 +0100", html=INDEED_HTML, ident="<in-1@indeed.com>"),
        _raw("Glassdoor <noreply@glassdoor.com>", "Neue Jobs für dich", "Fri, 04 Dec 2026 08:00:00 +0100", html=GLASSDOOR_HTML, ident="<gd-1@glassdoor.com>"),
        _raw("Indeed <donotreply@jobalert.indeed.com>", "Ihre Job-E-Mail wurde aktiviert", "Fri, 04 Dec 2026 09:00:00 +0100",
             html="<p>Aktiviert</p>", ident="<in-2@indeed.com>"),
    ])


def test_the_mailbox_is_opened_read_only_and_only_alert_senders_are_asked_for():
    box = _mailbox()
    mails = fetch_alert_mails("me@gmail.com", "abcdabcdabcdabcd", date(2026, 11, 1), connect=box)
    assert box.readonly is True and box.box == '"Job Alerts"'          # T192: only the label, never the inbox or All Mail
    assert {c[1][-1] for c in box.calls if c[0] == "search"} == {'"jobalerts-noreply@linkedin.com"', '"jobs-noreply@linkedin.com"',
                                                                  '"indeed.com"', '"glassdoor.com"'}
    assert all(c[1][:2] == ("SINCE", "01-Nov-2026") for c in box.calls if c[0] == "search")
    assert [m.day for m in mails] == sorted(m.day for m in mails) and len(mails) == 4
    assert box.calls[-1] == "logout"


def test_without_the_job_alerts_label_nothing_is_read():
    box = _mailbox()
    box.label = False
    with pytest.raises(MailError) as err:
        fetch_alert_mails("me@gmail.com", "abcdabcdabcdabcd", date(2026, 11, 1), connect=box)
    assert "Job Alerts" in str(err.value)
    assert not any(c[0] in ("search", "fetch") for c in box.calls if isinstance(c, tuple)) and box.readonly is None


def test_a_wrong_password_is_a_sentence_without_the_password():
    with pytest.raises(MailError) as err:
        fetch_alert_mails("me@gmail.com", "wrongwrongwrongw", date(2026, 11, 1), connect=_mailbox())
    assert "app password" in str(err.value) and "wrongwrong" not in str(err.value)


def test_imap_days_are_english_whatever_the_locale():
    assert imap_day(date(2026, 3, 5)) == "05-Mar-2026"


def test_fetching_twice_adds_nothing_twice(tmp_path, cv_repo):
    imports = []
    run = lambda: fetch_new_jobs(home=tmp_path / "home", repo=cv_repo, address="me@gmail.com", password="abcdabcdabcdabcd",
                                 today=date(2026, 12, 5), now="2026-12-05T08:00:00Z", import_leads=lambda: imports.append(1), connect=_mailbox())
    first = run()
    assert first["mails"] == 4 and first["new"] == 5 and first["unreadable"] == {}
    assert first["by_source"] == {"LinkedIn": 1, "Indeed": 2, "Glassdoor": 2}   # Contoso: once, by the newer mail
    assert first["since"] == "2026-11-05" and imports == [1]
    second = run()
    assert second["mails"] == 0 and second["new"] == 0 and imports == [1]   # nothing new: no rewrite, no import
    state = load_state(tmp_path / "home")
    assert state["last_day"] == "2026-12-05" and len(state["read"]) == 4
    assert "SECRET" not in json.dumps(state) and "SECRET" not in (cv_repo / "alerts" / "seen.json").read_text()


def test_an_alert_the_parser_can_not_read_is_reported(tmp_path, cv_repo):
    box = FakeImap([_raw("Glassdoor <noreply@glassdoor.com>", "Neue Jobs für dich", "Fri, 04 Dec 2026 08:00:00 +0100",
                         html="<p>A new layout with no job link</p>", ident="<gd-9@glassdoor.com>")])
    result = fetch_new_jobs(home=tmp_path / "home", repo=cv_repo, address="me@gmail.com", password="abcdabcdabcdabcd",
                            today=date(2026, 12, 5), now="x", import_leads=lambda: None, connect=box)
    assert result["unreadable"] == {"glassdoor": 1} and result["new"] == 0


# ---- the API ---------------------------------------------------------------------------------------------------

def test_connect_fetch_and_the_jobs_appear(deps, client):
    deps.mail_connect = _mailbox()
    assert client.get("/api/alerts").json()["connected"] is False
    assert client.post("/api/alerts/fetch").status_code == 409

    bad = client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "my-normal-password1"})
    assert bad.status_code == 422 and "16 letters" in bad.json()["error"]["message"]
    wrong = client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "zzzz zzzz zzzz zzzz"})
    assert wrong.status_code == 422 and "zzzz" not in wrong.text
    ok = client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "abcd abcd abcd abcd"})
    assert ok.status_code == 200 and ok.json()["connected"] is True and "abcd" not in ok.text

    done = client.post("/api/alerts/fetch").json()
    assert done["new"] == 5 and done["import_error"] is None
    titles = {l["title"] for l in client.get("/api/leads").json()["leads"]}
    assert {"Werkstudent KI-Agenten (m/w/d)", "Werkstudent Data Analytics (m/w/d)", "Werkstudent Product Management (m/w/d)"} <= titles
    assert client.get("/api/alerts").json()["last"]["new"] == 5

    assert client.delete("/api/alerts/account").json()["connected"] is False

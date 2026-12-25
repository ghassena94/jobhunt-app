""""Fetch new jobs" — job-alert e-mails of LinkedIn, Indeed, Glassdoor and StepStone → jobs in the database → the jobs page.
No AI; Gmail is a fake here (never the real mailbox)."""
from __future__ import annotations

import json
from datetime import date

import pytest

from jobhunt.mailalerts import rules
from jobhunt.mailalerts.imap import MailError, fetch_alert_mails, imap_day
from jobhunt.mailalerts.parse import parse_glassdoor, parse_indeed, parse_linkedin, parse_mail, source_of
from jobhunt.mailalerts.service import load_state
from jobhunt.store import Store
from tests.helpers import BERLIN, GLASSDOOR_HTML, INDEED_HTML, LINKEDIN_TEXT, PLACES, SS, SS_SENDER, STEPSTONE_HTML, STEPSTONE_TEXT, FakeImap, FakeStepstone, _fetch, _mailbox, _raw, _resolver, _ss_mail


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




def test_kept_are_student_jobs_in_the_places_or_remote():
    jobs = parse_linkedin(LINKEDIN_TEXT) + parse_glassdoor(GLASSDOOR_HTML)
    kept = sorted(j.title for j in jobs if rules.wanted(j, PLACES, True))
    assert kept == ["Werkstudent KI-Agenten (m/w/d)", "Werkstudent Product Management (m/w/d)",
                    "Working Student Data Engineering (f/m/d)", "Working Student Data Engineering (f/m/d)"]   # no senior, no Munich
    assert sorted(j.title for j in jobs if rules.wanted(j, PLACES, False)) == [
        "Werkstudent KI-Agenten (m/w/d)", "Werkstudent Product Management (m/w/d)"]          # "Deutschland" is remote
    assert [j.company for j in jobs if rules.wanted(j, ["München"], False)] == ["Woodgrove"]


# ---- the mailbox (a fake IMAP server) ------------------------------------------------------------------------------







def test_the_mailbox_is_opened_read_only_and_only_alert_senders_are_asked_for():
    box = _mailbox()
    mails = fetch_alert_mails("me@gmail.com", "abcdabcdabcdabcd", date(2026, 11, 1), connect=box)
    assert box.readonly is True and box.box == '"Job Alerts"'          # only the label, never the inbox or All Mail
    assert {c[1][-1] for c in box.calls if c[0] == "search"} == {'"jobalerts-noreply@linkedin.com"', '"jobs-noreply@linkedin.com"',
                                                                  '"indeed.com"', '"glassdoor.com"', '"jobagent.stepstone.de"'}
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




def test_fetching_twice_adds_nothing_twice_and_writes_no_file(tmp_path, cv_repo):
    store = Store(tmp_path / "x.db")
    before = sorted(p.relative_to(cv_repo) for p in cv_repo.rglob("*"))
    first = _fetch(store, _mailbox())
    assert first["mails"] == 4 and first["new"] == 5 and first["unreadable"] == {}
    assert first["by_source"] == {"LinkedIn": 2, "Indeed": 2, "Glassdoor": 1}    # Contoso: by its first (LinkedIn) alert
    assert first["since"] == "2026-11-05"
    second = _fetch(store, _mailbox())
    assert second["mails"] == 0 and second["new"] == 0 and len(store.list_leads()) == 5
    state = load_state(store)
    assert state["last_day"] == "2026-12-05" and len(state["read"]) == 4 and "SECRET" not in json.dumps(state)
    assert all("SECRET" not in json.dumps(l) for l in store.list_leads())
    assert sorted(p.relative_to(cv_repo) for p in cv_repo.rglob("*")) == before        # the CV repo is never written
    assert not (tmp_path / "home").exists()


def test_one_job_from_two_sites_is_one_job_with_both_links(tmp_path):
    store = Store(tmp_path / "x.db")
    _fetch(store, _mailbox())
    contoso = [l for l in store.list_leads() if l["company"] == "Contoso GmbH" and "Data Engineering" in l["title"]]
    assert len(contoso) == 1 and contoso[0]["came_in"] == "alert"
    assert [p["name"] for p in contoso[0]["platforms"]] == ["LinkedIn alert", "Glassdoor alert"]
    assert all(l["came_in"] == "alert" for l in store.list_leads())


def test_the_places_decide_which_jobs_are_kept(tmp_path):
    store = Store(tmp_path / "x.db")
    _fetch(store, _mailbox(), places=["München"], remote=False)
    assert [l["company"] for l in store.list_leads()] == ["Woodgrove"]


def test_a_state_of_an_older_jobhunt_is_read_once_from_home(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "alerts_state.json").write_text(json.dumps({"read": ["<old@x>"], "last_day": "2026-12-01"}))
    store = Store(tmp_path / "x.db")
    result = _fetch(store, _mailbox(), home=home)
    assert result["since"] == "2026-11-29" and "<old@x>" in load_state(store)["read"]


def test_a_job_announced_again_a_week_later_is_a_repost(tmp_path):
    store = Store(tmp_path / "x.db")
    _fetch(store, _mailbox())
    box = _mailbox()
    box.mails = [m.replace(b"<", b"<again-", 1) if b"Message-ID" in m else m for m in box.mails]
    late = date(2026, 12, 20)
    box2 = FakeImap([_raw("LinkedIn <jobalerts-noreply@linkedin.com>", "Neue Jobs", "Sun, 20 Dec 2026 08:00:00 +0100",
                          text=LINKEDIN_TEXT, ident="<li-again@linkedin.com>")])
    result = _fetch(store, box2, today=late)
    assert result["new"] == 0
    lead = next(l for l in store.list_leads() if l["company"] == "Northwind AG")
    assert lead["reposts"] == 1 and lead["newest_posted"] == "2026-12-20"


def test_an_alert_the_parser_can_not_read_is_reported(tmp_path):
    box = FakeImap([_raw("Glassdoor <noreply@glassdoor.com>", "Neue Jobs für dich", "Fri, 04 Dec 2026 08:00:00 +0100",
                         html="<p>A new layout with no job link</p>", ident="<gd-9@glassdoor.com>")])
    result = _fetch(Store(tmp_path / "x.db"), box)
    assert result["unreadable"] == {"glassdoor": 1} and result["new"] == 0


# ---- the API ---------------------------------------------------------------------------------------------------

def test_connect_fetch_and_the_jobs_appear(deps, client):
    deps.mail_connect = _mailbox()
    client.put("/api/settings", json=BERLIN)
    assert client.get("/api/alerts").json()["connected"] is False
    assert client.post("/api/alerts/fetch").status_code == 409

    bad = client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "my-normal-password1"})
    assert bad.status_code == 422 and "16 letters" in bad.json()["error"]["message"]
    wrong = client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "zzzz zzzz zzzz zzzz"})
    assert wrong.status_code == 422 and "zzzz" not in wrong.text
    ok = client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "abcd abcd abcd abcd"})
    assert ok.status_code == 200 and ok.json()["connected"] is True and "abcd" not in ok.text

    done = client.post("/api/alerts/fetch").json()
    assert done["new"] == 5
    titles = {l["title"] for l in client.get("/api/leads").json()["leads"]}
    assert {"Werkstudent KI-Agenten (m/w/d)", "Werkstudent Data Analytics (m/w/d)", "Werkstudent Product Management (m/w/d)"} <= titles
    assert client.get("/api/alerts").json()["last"]["new"] == 5

    assert client.delete("/api/alerts/account").json()["connected"] is False


# ---- StepStone ("Jobagent") alerts — cards carry a personal click link; the job id comes from one request ---------
# Synthetic mail: the structure of a real one (30 Nov 2026), invented tokens and names.











def test_stepstone_cards_are_the_matches_only_with_the_longer_title_and_no_job_address_yet():
    from jobhunt.mailalerts.parse import parse_stepstone
    cards = parse_stepstone(STEPSTONE_TEXT, STEPSTONE_HTML)
    assert [(c.title, c.company, c.location) for c in cards] == [
        ("Werkstudent KI-Automatisierung & Prozessdig…", "Litware GmbH", "Mitte Berlin"),      # the text part cuts later than the HTML
        ("Werkstudent:in Data Engineering (m/w/d)", "Proseware AG", "Berlin-Mitte"),
        ("Werkstudent Vertrieb", "Woodgrove", "München")]
    assert [c.link for c in cards] == [f"{SS}FAKEcard{n}~~/AAAfake~/t{n}~" for n in "123"]     # only links of cards
    assert all(c.source == "stepstone" and c.url == "" and c.key == "" for c in cards)
    assert source_of(SS_SENDER) == "stepstone"
    assert parse_mail(SS_SENDER, "Litware GmbH und 2 andere Firmen suchen Kandidaten wie Dich", STEPSTONE_TEXT, STEPSTONE_HTML)[1] == cards


def test_stepstone_html_alone_gives_the_same_cards_and_no_other_link_is_ever_a_card():
    from jobhunt.mailalerts.parse import parse_stepstone
    cards = parse_stepstone("-", STEPSTONE_HTML)
    assert [(c.title, c.company, c.location, c.link.removeprefix(SS)[:9]) for c in cards] == [
        ("Werkstudent KI-Automatisierung & Proz…", "Litware GmbH", "Mitte Berlin", "FAKEcard1"),
        ("Werkstudent:in Data Engineering (m/w/d)", "Proseware AG", "Berlin-Mitte", "FAKEcard2"),
        ("Werkstudent Vertrieb", "Woodgrove", "München", "FAKEcard3")]
    # a mail without the "other applicants" block: the links after the cards (more jobs, settings, unsubscribe, footer) are no cards
    cut = lambda body, start, end: body[:body.index(start)] + body[body.index(end):]
    text = cut(STEPSTONE_TEXT, "Andere Bewerber", "Weitere passende")
    html = cut(STEPSTONE_HTML, "<h2>Andere Bewerber", f'<a href="{SS}FAKEmore"')
    for found in (parse_stepstone(text, ""), parse_stepstone("", html), parse_stepstone(text, html)):
        assert [c.link.removeprefix(SS)[:9] for c in found] == ["FAKEcard1", "FAKEcard2", "FAKEcard3"]


def test_a_job_about_data_protection_is_a_card_and_a_link_that_changes_the_subscription_never_is():
    from jobhunt.mailalerts.parse import parse_stepstone
    title = "Werkstudent Datenschutz & Kontakt-Management (m/w/d)"
    for cards in (parse_stepstone(STEPSTONE_TEXT.replace("Werkstudent Vertrieb", title), ""), parse_stepstone("", STEPSTONE_HTML.replace("Werkstudent Vertrieb", title))):
        assert [c.title for c in cards][2:] == [title]
    # a layout where the links below the cards look like cards (a title, a link, two more lines) and no known heading ends the matches
    text = f"Werkstudent Data\n{SS}FAKEcard1\nLitware GmbH\nBerlin\n\nNewsletter abmelden\n{SS}FAKEunsubscribe\nStepstone\nBerlin\n\nJobagent pausieren\n{SS}FAKEpause\nStepstone\nBerlin\n"
    html = (f'<a href="{SS}FAKEcard1">Werkstudent Data</a><p>Litware GmbH</p><p>Berlin</p><a href="{SS}FAKEunsubscribe">Newsletter abmelden</a><p>Stepstone</p><p>Berlin</p>'
            f'<a href="{SS}FAKEsettings">Meine Einstellungen</a><p>Stepstone</p><p>Berlin</p>')
    for cards in (parse_stepstone(text, ""), parse_stepstone("", html)):
        assert [c.link for c in cards] == [f"{SS}FAKEcard1"]


def test_the_http_library_does_not_log_a_click_link_or_the_login_token(caplog):
    import logging

    import jobhunt.mailalerts.stepstone  # noqa: F401 — installs the filter
    caplog.set_level(logging.DEBUG)
    logging.getLogger("httpx").info('HTTP Request: %s %s "%s"', "GET", f"{SS}FAKEcard1~~/x", "HTTP/1.1 302 Found")
    logging.getLogger("httpcore.http11").debug("receive_response_headers.complete return_value=%r", [(b"Location", b"https://www.stepstone.de/x?magicLink=eyFAKE")])
    logging.getLogger("httpx").info('HTTP Request: %s %s "%s"', "GET", "https://jobs.example/1", "HTTP/1.1 200 OK")
    assert "FAKE" not in caplog.text and "jobs.example" in caplog.text


def test_the_job_id_is_read_from_the_return_address_and_the_login_token_is_dropped():
    from jobhunt.mailalerts.stepstone import job_id_of, job_url
    location = ("https://www.stepstone.de/v2/magiclink/exchange?magicLink=eyFAKE.LOGIN.JWT&returnUrl=%2Fstellenangebote----14812436-inline.html"
                "%3FCID%3Dx%26noti_subscription_id%3DJA-1&offer_position=5")
    assert job_id_of(location) == "14812436"
    assert job_url("14812436") == "https://www.stepstone.de/stellenangebote----14812436-inline.html"
    assert job_id_of("https://www.stepstone.de/stellenangebote--Werkstudent-IT-Berlin-Litware-GmbH--14812436-inline.html?x=1") == "14812436"
    assert job_id_of("https://www.stepstone.de/x?returnUrl=https%3A%2F%2Fwww.stepstone.de%2Fstellenangebote----14812436-inline.html") == "14812436"
    assert job_id_of("https://www.stepstone.de/x?returnUrl=https%3A%2F%2Fevil.example%2Fstellenangebote----14812436-inline.html") is None
    for other in (None, "", "https://www.stepstone.de/v2/magiclink/exchange?magicLink=eyFAKE", "https://www.stepstone.de/jobs/werkstudent",
                  "https://evil.example/x?returnUrl=%2Fstellenangebote----14812436-inline.html",
                  "https://www.stepstone.de.evil.example/stellenangebote----14812436-inline.html"):
        assert job_id_of(other) is None


def test_only_a_click_link_of_stepstone_is_ever_requested():
    site = FakeStepstone()
    resolve = _resolver(site)
    assert resolve(f"{SS}FAKEcard1~~/x") == "14812436" and site.asked == [f"{SS}FAKEcard1~~/x"]
    for link in ("http://click.stepstone.de/f/a/FAKEcard1", "https://click.stepstone.de.evil.example/f/a/FAKEcard1", "https://www.stepstone.de/f/a/FAKEcard1",
                 "https://user@click.stepstone.de/f/a/FAKEcard1", "https://click.stepstone.de:8443/f/a/FAKEcard1", "https://evil.example/?u=click.stepstone.de",
                 "file:///etc/passwd", "", None):
        assert resolve(link) is None
    assert len(site.asked) == 1                                     # nothing but the one card link went out

    def down(link):
        raise OSError(f"could not reach {link}")
    from jobhunt.mailalerts.stepstone import resolve_click
    assert resolve_click(f"{SS}FAKEcard1", get=down) is None      # not fatal




def _ss_fetch(store, box, site, **kw):
    return _fetch(store, box, resolve=_resolver(site), **kw)


def _ss_jobs(store) -> dict:
    return {l["url"].split("----")[-1].split("-")[0]: l for l in store.list_leads() if "stepstone" in l["url"]}


def test_stepstone_jobs_are_added_with_their_clean_address_and_nothing_personal_is_kept(tmp_path, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    site = FakeStepstone()
    # the same alert twice (a later mail repeats the jobs under new personal links)
    again = _ss_mail("<ss-2@stepstone.de>", "Tue, 01 Dec 2026 07:00:00 +0100", STEPSTONE_TEXT.replace("~/t", "~/later"), STEPSTONE_HTML.replace("~/t", "~/later"))
    store = Store(tmp_path / "x.db")
    result = _ss_fetch(store, FakeImap([_ss_mail("<ss-1@stepstone.de>"), again]), site)
    assert result["mails"] == 2 and result["new"] == 2 and result["by_source"] == {"StepStone": 2} and result["unreadable"] == {}
    assert result["stepstone"] == {"resolved": 2, "unresolved": 0, "waiting": 0}
    # one request per job: the Munich job, the "other applicants" job, more-jobs, settings, unsubscribe and the footer are never asked
    assert sorted(site.tokens) == ["FAKEcard1", "FAKEcard2"]
    jobs = _ss_jobs(store)
    litware = jobs["14812436"]
    assert (litware["title"], litware["company"], litware["location"], litware["posted_date"], litware["category"]) == (
        "Werkstudent KI-Automatisierung & Prozessdig…", "Litware GmbH", "Mitte Berlin", "2026-12-01", "business")
    assert "fit" not in litware
    assert litware["url"] == "https://www.stepstone.de/stellenangebote----14812436-inline.html"
    assert litware["platforms"] == [{"name": "StepStone alert", "url": litware["url"]}]
    assert "14812437" in jobs and "14812438" not in jobs
    kept = json.dumps(store.list_leads()) + json.dumps(load_state(store)) + caplog.text
    assert "click.stepstone" not in kept and "magic" not in kept.casefold() and "eyFAKE" not in kept and "FAKE" not in kept

    # a later mail with the same jobs: known by company and title — no request at all
    site.asked.clear()
    later = _ss_fetch(store, FakeImap([_ss_mail("<ss-3@stepstone.de>", "Wed, 02 Dec 2026 07:00:00 +0100", STEPSTONE_TEXT.replace("~/t", "~/third"), "")]), site)
    assert later["new"] == 0 and site.asked == [] and later["stepstone"] == {"resolved": 0, "unresolved": 0, "waiting": 0}


def test_a_stepstone_card_that_does_not_resolve_is_skipped_and_counted(tmp_path):
    site = FakeStepstone(broken=("FAKEcard1",))
    store = Store(tmp_path / "x.db")
    result = _ss_fetch(store, FakeImap([_ss_mail("<ss-1@stepstone.de>")]), site)
    assert result["new"] == 1 and result["stepstone"] == {"resolved": 1, "unresolved": 1, "waiting": 0}
    assert set(_ss_jobs(store)) == {"14812437"}
    state = load_state(store)
    assert state["read"] == ["<ss-1@stepstone.de>"] and len(state["stepstone_unresolved"]) == 1 and "FAKE" not in json.dumps(state)
    # the job comes again in a later mail: it did not resolve, so it is not asked a second time
    site.asked.clear()
    later = _ss_fetch(store, FakeImap([_ss_mail("<ss-2@stepstone.de>", "Wed, 02 Dec 2026 07:00:00 +0100")]), site)
    assert site.asked == [] and later["stepstone"] == {"resolved": 0, "unresolved": 0, "waiting": 0}


def test_without_a_resolver_no_stepstone_link_is_requested_and_the_other_sites_still_work(tmp_path):
    box = _mailbox()
    box.mails.append(_ss_mail("<ss-1@stepstone.de>"))
    result = _fetch(Store(tmp_path / "x.db"), box)
    assert result["new"] == 5 and result["stepstone"] == {"resolved": 0, "unresolved": 2, "waiting": 0}


def test_requests_to_stepstone_are_capped_and_the_rest_waits_for_the_next_fetch(tmp_path, monkeypatch):
    from jobhunt.mailalerts import service
    monkeypatch.setattr(service, "MAX_RESOLVE", 1)
    site = FakeStepstone()
    box = FakeImap([_ss_mail("<ss-1@stepstone.de>")])
    store = Store(tmp_path / "x.db")
    first = _ss_fetch(store, box, site)
    assert first["new"] == 1 and first["stepstone"] == {"resolved": 1, "unresolved": 0, "waiting": 1} and len(site.asked) == 1
    state = load_state(store)
    assert state["read"] == [] and "last_day" not in state          # the mail is read again next time
    second = _ss_fetch(store, box, site)
    assert second["new"] == 1 and second["stepstone"] == {"resolved": 1, "unresolved": 0, "waiting": 0}
    assert sorted(site.tokens) == ["FAKEcard1", "FAKEcard2"]         # each job asked once
    assert load_state(store)["read"] == ["<ss-1@stepstone.de>"]


def test_stepstone_alerts_arrive_through_the_api_and_tests_never_reach_the_site(deps, client):
    assert deps.resolve_alert_link(f"{SS}FAKEcard1") is None          # the test wiring: no network
    site = FakeStepstone()
    deps.mail_connect, deps.resolve_alert_link = FakeImap([_ss_mail("<ss-1@stepstone.de>")]), _resolver(site)
    client.put("/api/settings", json=BERLIN)
    client.put("/api/alerts/account", json={"address": "me@gmail.com", "app_password": "abcd abcd abcd abcd"})
    done = client.post("/api/alerts/fetch").json()
    assert done["new"] == 2 and done["by_source"] == {"StepStone": 2} and "click.stepstone" not in json.dumps(done)
    lead = next(l for l in client.get("/api/leads").json()["leads"] if l["company"] == "Proseware AG")
    assert lead["url"] == "https://www.stepstone.de/stellenangebote----14812437-inline.html"
    assert [p["name"] for p in lead["platforms"]] == ["StepStone alert"] and "alerts" in lead["scopes"]
    assert '"jobagent.stepstone.de"' in {c[1][-1] for c in deps.mail_connect.calls if c[0] == "search"}

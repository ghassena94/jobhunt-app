"""The company's own posting for a job whose only link is LinkedIn: a careers source per company
(seeded from the user's other leads), public job-board listings probed by a guessed name (one GET per host, robots.txt
respected, a day's cache, never LinkedIn), the lead's title, city and employment matched against the board, at most
three candidates — and nothing stored before the user says "this is the job". No test uses the network: the answers
are the recorded files of tests/fixtures/ats (SOURCES.txt). The fixture clock is 2026-11-28 12:00 UTC."""
import time
from datetime import timedelta

import httpx
import pytest

from jobhunt import careers
from jobhunt.posting import Page, PostingBlocked, PostingText, fetch_page, fetch_posting
from tests.conftest import make_client, make_deps
from tests.helpers import CONTENTBIRD, LINKEDIN, NOW, PERSONIO, Boards, add_job, lead, linkedin_job, read
from tests.helpers import Web as MockWeb

POSTING = ("Werkstudent*in Forward Deployment Content Agents (m/w/d) bei contentbird in Berlin. Du arbeitest 16–20 Stunden pro Woche "
           "mit unseren Kunden an Content Agents, baust Workflows mit Python und bringst deine Ideen ein. Wir bieten dir ein Team, "
           "das dich ernst nimmt, flexible Zeiten in der Prüfungsphase und ein Büro in Berlin-Mitte. Bewirb dich mit Lebenslauf. ") * 2






# ---- names a board may be listed under --------------------------------------------------------------------------

@pytest.mark.parametrize("company, slugs", [
    ("contentbird GmbH", ["contentbird", "contentbird-gmbh"]),
    ("Campana & Schott", ["campanaschott", "campana-schott"]),
    ("Doc Cirrus GmbH", ["doccirrus", "doc-cirrus", "doc-cirrus-gmbh"]),
    ("Müller & Söhne GmbH", ["muellersoehne", "mueller-soehne", "mueller-soehne-gmbh"]),
    ("GEA Group", ["geagroup", "gea-group", "gea"]),
    ("1KOMMA5°", ["1komma5"]),
    ("nu:legal", ["nulegal", "nu-legal"]),
    ("Heartbeat AI GmbH (1KOMMA5°)", ["heartbeatai", "heartbeat-ai", "heartbeat-ai-gmbh"]),
    ("", []),
])
def test_the_names_a_company_may_have_on_a_board(company, slugs):
    assert careers.slug_variants(company) == slugs


@pytest.mark.parametrize("url, board", [
    ("https://1komma5grad.jobs.personio.de/job/2376808", ("personio", "1komma5grad")),
    ("https://finanztip.jobs.personio.com/job/2876611?language=de", ("personio", "finanztip")),
    ("https://jobs.ashbyhq.com/Clera/00e3430f-9ad6-4d8c-88ff-a01930bf72f9", ("ashby", "Clera")),
    ("https://job-boards.eu.greenhouse.io/superchat/jobs/4771743101", ("greenhouse", "superchat")),
    ("https://boards.greenhouse.io/traderepublicbank/jobs/7781222003", ("greenhouse", "traderepublicbank")),
    ("https://jobs.lever.co/example/7b1c3f0e-0000-4000-8000-000000000001", ("lever", "example")),
    ("https://example.recruitee.com/o/werkstudent-business-intelligence", ("recruitee", "example")),
    ("https://jobs.smartrecruiters.com/ScalableGmbH/744000161476969", ("smartrecruiters", "ScalableGmbH")),
    ("https://join.com/companies/chaptersgroupcom/16761163-ai-platform-working-student", ("join", "chaptersgroupcom")),
    ("https://jobs.siemens.com/careers/job/563156", None),
    ("https://de.linkedin.com/jobs/view/1", None),
    ("https://evil.example/?u=contentbird.jobs.personio.de", None),
    ("not a link", None),
])
def test_a_link_that_is_a_job_board_names_the_board(url, board):
    found = careers.board_of(url)
    assert (found and (found["kind"], found["slug"])) == board


# ---- what a board lists -----------------------------------------------------------------------------------------

@pytest.mark.parametrize("kind, slug, file, n, first", [
    ("personio", "contentbird", "personio_contentbird.xml", 4,
     ("Account Executive / Sales Manager Mittelstand / Midmarket – B2B AI-SaaS (m/w/d)", "https://contentbird.jobs.personio.de/job/2763233", "Berlin", False)),
    ("ashby", "moss", "ashby_moss.json", 4, ("Working Student Finance (f/m/d)", None, "Berlin", True)),
    ("greenhouse", "superchat", "greenhouse_superchat.json", 3,
     ("Technical Support Manager | Working Student / Werkstudent (m/w/d)", None, "Berlin, Berlin, Germany", True)),
    ("smartrecruiters", "ScalableGmbH", "smartrecruiters_scalable.json", 4, ("Werkstudent Partnerships (m/w/d)", None, "Berlin", True)),
    ("join", "chaptersgroupcom", "join_chapters.html", 4,
     ("AI Platform Engineer (m/w/d) | AI Hub für 10+ Unternehmen", "https://join.com/companies/chaptersgroupcom/16965713-ai-platform-engineer-m-w-d-oder-ai-hub-fuer-10-unternehmen", "Berlin", False)),
    ("lever", "example", "lever_example.json", 2,
     ("Working Student Data Engineering (m/f/d)", "https://jobs.lever.co/example/7b1c3f0e-0000-4000-8000-000000000001", "Berlin", True)),
    ("recruitee", "example", "recruitee_example.json", 2,
     ("Werkstudent Business Intelligence (m/w/d)", "https://example.recruitee.com/o/werkstudent-business-intelligence", "Berlin", True)),
])
def test_the_listing_of_each_board_is_read(kind, slug, file, n, first):
    offers = careers.parse_offers(kind, slug, read(file))
    title, url, city, student = first
    assert len(offers) == n and all(o["title"] and o["url"].startswith("https://") for o in offers)
    assert (offers[0]["title"], offers[0]["location"], offers[0]["student"]) == (title, city, student)
    assert url is None or offers[0]["url"] == url


@pytest.mark.parametrize("kind, text", [
    ("personio", "<html><body>Page Not Found</body></html>"), ("ashby", "Unauthorized"), ("greenhouse", '{"status": 404}'),
    ("lever", '{"ok":false,"error":"Document not found"}'), ("recruitee", '{"error":"Not Found"}'), ("join", "<html></html>"),
    ("smartrecruiters", "[]"), ("ashby", '{"jobs": "x"}'), ("lever", "[1, 2]"), ("personio", ""),
])
def test_an_answer_that_is_no_listing_is_no_board(kind, text):
    with pytest.raises(ValueError):
        careers.parse_offers(kind, "x", text)


def test_a_description_from_the_listing_is_kept_as_text_for_student_jobs_only():
    offers = {o["title"]: o for o in careers.parse_offers("personio", "contentbird", read("personio_contentbird.xml"))}
    assert offers[CONTENTBIRD]["text"].startswith("Intro\n") and "<p>" not in offers[CONTENTBIRD]["text"]
    assert offers["Forward Deployment Specialist Content Agents (m/w/d)"]["text"] == ""


# ---- which of them is the lead's job ------------------------------------------------------------------------------



def test_the_job_is_matched_by_title_city_and_employment():
    offers = careers.parse_offers("personio", "contentbird", read("personio_contentbird.xml"))
    found = careers.candidates(lead(), offers)
    assert [c["title"] for c in found] == [CONTENTBIRD, "Forward Deployment Specialist Content Agents (m/w/d)"]     # the student job first
    assert found[0]["url"] == "https://contentbird.jobs.personio.de/job/2902984" and found[0]["location"] == "Berlin"
    assert found[0]["score"] > found[1]["score"] and "text" not in found[0]
    assert careers.candidates(lead(title="Werkstudent Controlling (m/w/d)"), offers) == []


@pytest.mark.parametrize("title, offer, city, is_it", [
    ("Working Student AI Research (m/f/d)", "Working Student – AI Research", "Potsdam", True),
    ("Werkstudent:in Data Science", "Werkstudent (m/w/d) Data Science", "Berlin", True),
    ("Werkstudent (w/m/d) Data Science", "Working Student Data Science (all genders)", "Berlin", True),       # the same job in the other language's words
    ("Werkstudent Softwareentwicklung (m/w/d)", "Werkstudent Softwareentwicklung Backend (m/w/d)", "Berlin", True),
    ("Werkstudent Data Science", "Werkstudent Marketing", "Berlin", False),
    ("Werkstudent Data Science", "Senior Data Scientist", "Berlin", False),
    ("Werkstudent Data Science", "Werkstudent Data Science", "München", False),                                # another city
    ("Werkstudent (m/w/d)", "Werkstudent (m/w/d)", "Berlin", True),
    ("Werkstudent (m/w/d)", "Werkstudent Vertrieb (m/w/d)", "Berlin", False),                                   # a bare title names no job
])
def test_what_is_the_same_job(title, offer, city, is_it):
    offers = [{"title": offer, "url": "https://x.example/1", "location": city, "employment": "", "student": "tudent" in offer, "text": ""}]
    assert bool(careers.candidates(lead(title=title, location="Berlin" if city != "Potsdam" else "Potsdam"), offers)) is is_it


def test_at_most_three_candidates_best_first():
    offers = [{"title": f"Werkstudent Data Science {word} (m/w/d)", "url": f"https://x.example/{n}", "location": "Berlin", "employment": "",
               "student": True, "text": ""} for n, word in enumerate(["", "Team A", "Team B Analytics", "Platform Reporting Tools", "x y z w v"])]
    found = careers.candidates(lead(title="Werkstudent Data Science (m/w/d)"), offers)
    assert len(found) == 3 and found[0]["url"] == "https://x.example/0"


# ---- the search: one GET per host, robots.txt, a day's cache, never LinkedIn -------------------------------------------



def test_a_board_found_by_the_companys_name_gives_the_job(deps):
    web = Boards(PERSONIO)
    found = careers.search(lead(), deps.store, web, NOW)
    assert found["state"] == "found" and found["eligible"] is True and found["source"] is None       # a guess is no source yet
    assert [(c["title"], c["url"], c["board"]) for c in found["candidates"]][0] == (
        CONTENTBIRD, "https://contentbird.jobs.personio.de/job/2902984", "Personio")
    assert found["boards"] == [{"kind": "personio", "name": "Personio", "url": "https://contentbird.jobs.personio.de/", "jobs": 4}]
    assert web.asked == ["https://contentbird.jobs.personio.de/robots.txt", "https://contentbird.jobs.personio.de/xml"]     # found: nothing else is asked
    assert found["requests"] == 2


def test_every_host_is_asked_once_and_the_answers_are_kept_for_a_day(deps):
    web = Boards()
    none = careers.search(lead(), deps.store, web, NOW)
    assert none["state"] == "none" and none["candidates"] == [] and "Paste the company's careers page" in none["message"]
    hosts = [httpx.URL(u).host for u in web.boards()]
    assert len(hosts) == len(set(hosts)) == 8                                 # one GET per host — and each host's robots.txt before it
    assert sorted(set(hosts)) == ["api.ashbyhq.com", "api.lever.co", "api.smartrecruiters.com", "boards-api.greenhouse.io",
                                  "contentbird-gmbh.jobs.personio.de", "contentbird.jobs.personio.de", "contentbird.recruitee.com", "join.com"]
    assert all("linkedin" not in u for u in web.asked) and len(web.asked) == 16
    again = Boards(PERSONIO)
    assert careers.search(lead(), deps.store, again, NOW + timedelta(hours=23))["state"] == "none" and again.asked == []      # remembered
    later = careers.search(lead(), deps.store, again, NOW + timedelta(hours=25))
    assert later["state"] == "found" and again.asked[:2] == ["https://contentbird.jobs.personio.de/robots.txt", "https://contentbird.jobs.personio.de/xml"]


def test_without_a_click_nothing_is_requested(deps):
    assert careers.search(lead(), deps.store, None, NOW)["state"] == "unknown"
    careers.search(lead(), deps.store, Boards(PERSONIO), NOW)
    shown = careers.search(lead(), deps.store, None, NOW + timedelta(hours=1))     # what the page shows afterwards: from the cache
    assert shown["state"] == "found" and shown["requests"] == 0 and shown["candidates"][0]["title"] == CONTENTBIRD


def test_robots_txt_is_respected(deps):
    web = Boards({**PERSONIO, "https://contentbird.jobs.personio.de/robots.txt": (200, "text/plain", "User-agent: *\nDisallow: /xml\n")})
    found = careers.search(lead(), deps.store, web, NOW)
    assert "https://contentbird.jobs.personio.de/xml" not in web.asked and found["state"] == "none"
    allowed = Boards({**PERSONIO, "https://contentbird.jobs.personio.de/robots.txt": (200, "text/plain", "User-agent: *\nAllow: /\n")})
    assert careers.search(lead(company="contentbird"), deps.store, allowed, NOW + timedelta(days=2))["state"] == "found"
    broken = Boards({**PERSONIO, "https://contentbird.jobs.personio.de/robots.txt": (503, "", "")})      # a server error allows nothing
    assert careers.search(lead(), deps.store, broken, NOW + timedelta(days=4))["state"] == "none"
    assert "https://contentbird.jobs.personio.de/xml" not in broken.asked


def test_a_site_that_does_not_answer_is_not_remembered_as_no_board(deps):
    web = Boards({"https://contentbird.jobs.personio.de/xml": PostingBlocked("the site did not answer (ConnectTimeout)")})
    assert careers.search(lead(), deps.store, web, NOW)["state"] == "none"
    assert careers.search(lead(), deps.store, Boards(PERSONIO), NOW + timedelta(minutes=5))["state"] == "found"      # asked again


def test_a_known_board_is_asked_alone_and_an_empty_one_says_possibly_gone(deps):
    deps.store.set_company_source("contentbird", "personio", "contentbird", "https://contentbird.jobs.personio.de/", "leads", "2026-11-28T12:00:00+00:00")
    web = Boards(PERSONIO)
    gone = careers.search(lead(title="Werkstudent Controlling (m/w/d)"), deps.store, web, NOW)
    assert web.boards() == ["https://contentbird.jobs.personio.de/xml"]
    assert gone["state"] == "possibly_gone" and gone["candidates"] == [] and gone["source"]["origin"] == "leads"
    assert gone["message"] == ("contentbird.jobs.personio.de lists 4 jobs and none looks like this one — the job is possibly gone (LinkedIn shows "
                               "a posting longer than the company does), or it is listed somewhere else.")
    empty = Boards({"https://contentbird.jobs.personio.de/xml": (200, "text/xml", '<?xml version="1.0"?>\n<workzag-jobs>\n</workzag-jobs>')})
    assert careers.search(lead(), deps.store, empty, NOW + timedelta(days=2))["message"].startswith("contentbird.jobs.personio.de lists no open job right now — the job is possibly gone")
    assert careers.search(lead(), deps.store, Boards(PERSONIO), NOW + timedelta(days=4))["state"] == "found"


def test_a_redirect_to_another_host_is_no_board(deps):
    class Elsewhere(Boards):
        def __call__(self, url):
            page = super().__call__(url)
            return Page(200, "text/html", "<html>Personio — HR software</html>", "https://www.personio.de/") if url.endswith(".personio.de/xml") else page
    assert careers.search(lead(), deps.store, Elsewhere(), NOW)["state"] == "none"


# ---- the careers source of a company -------------------------------------------------------------------------------

def test_sources_are_seeded_from_the_links_of_other_leads(client, deps):
    add_job(client, "Komma Energy GmbH", title="Werkstudent Data", url="https://kommaenergy.jobs.personio.de/job/2376808")
    add_job(client, "Komma Energy", title="Werkstudent BI", url=LINKEDIN + "1")
    add_job(client, "Siemens Energy", title="Werkstudent Data", url="https://jobs.siemens-energy.com/job/1")
    add_job(client, "Portal Only GmbH", title="Werkstudent Data", url="https://www.stepstone.de/stellenangebote--1")
    add_job(client, "Alert Only GmbH", title="Werkstudent Data", url=LINKEDIN + "2")
    careers.seed_sources(deps.store, "2026-11-28T12:00:00+00:00")
    sources = {s["company"]: (s["kind"], s["slug"], s["url"], s["origin"]) for s in deps.store.list_company_sources()}
    assert sources["kommaenergy"] == ("personio", "kommaenergy", "https://kommaenergy.jobs.personio.de/", "leads")
    assert sources["siemensenergy"] == ("site", "", "https://jobs.siemens-energy.com/job/1", "leads")
    assert "portalonly" not in sources and "alertonly" not in sources                         # a job portal, LinkedIn: no source
    assert careers.seed_sources(deps.store, "2026-11-29T12:00:00+00:00") == 0                 # once


def test_what_the_user_gave_is_never_replaced_by_a_seed(client, deps):
    add_job(client, "Komma Energy GmbH", title="Werkstudent Data", url="https://kommaenergy.jobs.personio.de/job/2376808")
    mine = careers.remember_source(deps.store, "Komma Energy", "https://jobs.ashbyhq.com/komma", "2026-11-28T12:00:00+00:00")
    assert (mine["kind"], mine["slug"], mine["origin"]) == ("ashby", "komma", "user")
    careers.seed_sources(deps.store, "2026-11-29T12:00:00+00:00")
    assert deps.store.get_company_source("kommaenergy")["kind"] == "ashby"
    site = careers.remember_source(deps.store, "Komma Energy AG", "https://www.komma.example/karriere#jobs", "2026-11-30T12:00:00+00:00")
    assert (site["kind"], site["url"]) == ("site", "https://www.komma.example/karriere")
    for bad in ("", "ftp://x.example", LINKEDIN, "komma.example/karriere"):
        with pytest.raises(ValueError):
            careers.remember_source(deps.store, "Komma Energy", bad, "2026-11-30T12:00:00+00:00")


def test_a_company_whose_site_is_known_is_told_where_to_look(deps):
    deps.store.set_company_source("siemensenergy", "site", "", "https://jobs.siemens-energy.com/job/1", "leads", "2026-11-28T12:00:00+00:00")
    web = Boards()
    told = careers.search(lead(company="Siemens Energy", title="Werkstudent (w/m/d) Data Science"), deps.store, web, NOW)
    assert told["state"] == "site" and "jobs.siemens-energy.com" in told["message"] and told["source"]["name"] == "the company's site"
    assert len(web.boards()) == 9                                                             # the boards are still tried by name: the site lists nothing the app can read


# ---- the guarded request ---------------------------------------------------------------------------------------------

def test_a_listing_is_requested_like_a_posting_under_the_same_rules():
    web = MockWeb({"https://contentbird.jobs.personio.de/xml": httpx.Response(200, text="<workzag-jobs></workzag-jobs>", headers={"content-type": "text/xml"}),
                   "https://moved.example/a": httpx.Response(302, headers={"location": "https://www.linkedin.com/jobs/view/1"}),
                   "https://big.example/a": httpx.Response(200, content=b"x" * 2_100_000, headers={"content-type": "application/json"}),
                   "https://image.example/a": httpx.Response(200, content=b"\x89PNG", headers={"content-type": "image/png"})},
                  hosts={"inside.example": "10.0.0.5"})
    page = fetch_page("https://contentbird.jobs.personio.de/xml", http=web.client, resolve=web.resolve)
    assert (page.status, page.kind, page.text, page.url) == (200, "text/xml", "<workzag-jobs></workzag-jobs>", "https://contentbird.jobs.personio.de/xml")
    request = web.requests[0]
    assert "cookie" not in request.headers and "authorization" not in request.headers and "application/json" in request.headers["accept"]
    missing = fetch_page("https://nobody.jobs.personio.de/xml", http=web.client, resolve=web.resolve)
    assert (missing.status, missing.text) == (404, "")                                          # an answer: there is no such board
    for url in ("https://www.linkedin.com/jobs/view/1", "https://de.linkedin.com/company/x", "https://moved.example/a",     # LinkedIn — also behind a redirect
                "https://inside.example/api", "http://127.0.0.1:8765/api/leads", "file:///etc/passwd", "https://image.example/a"):
        with pytest.raises(PostingBlocked):
            fetch_page(url, http=web.client, resolve=web.resolve)
    assert all("linkedin" not in str(r.url) for r in web.requests)
    from jobhunt.posting import PostingTooLarge
    with pytest.raises(PostingTooLarge):
        fetch_page("https://big.example/a", http=web.client, resolve=web.resolve)


# ---- the routes: a click searches, a click says "this is the job" ------------------------------------------------------

@pytest.fixture
def app(paths, clock):
    """(client, the pretend boards, the job pages that can be fetched)."""
    web, pages = Boards(PERSONIO), {}

    def fetch(url):
        if url not in pages:
            raise PostingBlocked("the page shows no posting text (a login wall, or it needs JavaScript)")
        return PostingText(text=pages[url], url=url)
    deps = make_deps(paths, clock, fetch_posting=fetch, fetch_page=web)
    return make_client(deps), web, pages, deps




def test_nothing_is_requested_until_the_search_is_clicked(app):
    client, web, pages, deps = app
    job = linkedin_job(client)
    shown = client.get(f"/api/leads/{job['id']}/company-posting").json()
    assert shown["eligible"] is True and shown["state"] == "unknown" and shown["candidates"] == [] and web.asked == []
    found = client.post(f"/api/leads/{job['id']}/company-posting/search", json={}).json()
    assert found["state"] == "found" and found["candidates"][0]["url"] == "https://contentbird.jobs.personio.de/job/2902984"
    assert found["requests"] == 2 and len(web.asked) == 2
    assert client.get(f"/api/leads/{job['id']}").json()["posting"] is None                      # a search stores nothing about the job
    assert client.get(f"/api/leads/{job['id']}/company-posting").json()["candidates"] == found["candidates"] and len(web.asked) == 2
    assert client.post("/api/leads/99999/company-posting/search", json={}).status_code == 404


def test_this_is_the_job_stores_the_link_and_fetches_the_posting(app):
    client, web, pages, deps = app
    job = linkedin_job(client)
    url = client.post(f"/api/leads/{job['id']}/company-posting/search", json={}).json()["candidates"][0]["url"]
    pages[url] = POSTING
    done = client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": url})
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["posting"]["text"] == POSTING and body["posting"]["source"] == "fetched" and body["posting"]["url"] == url
    assert body["problem"] is None and body["lead"]["platforms"][0] == {"name": "Company site", "url": url}
    assert body["company_posting"]["link"] == url and body["company_posting"]["eligible"] is False     # the app can read this job now
    assert body["company_posting"]["source"]["origin"] == "confirmed" and body["company_posting"]["source"]["kind"] == "personio"
    # the company's other LinkedIn-only job is asked on the confirmed board only
    other = linkedin_job(client, title="Werkstudent*in Digital B2B Marketing (m/w/d)", n=1)
    web.asked.clear()
    client.post(f"/api/leads/{other['id']}/company-posting/search", json={})
    assert web.asked == []                                                                    # … whose listing is a day's memory
    assert client.post(f"/api/leads/{job['id']}/posting/fetch", json={}).json()["posting"]["url"] == url       # "Fetch from job link" works now


def test_a_new_alert_for_the_job_does_not_take_the_link_away(app):
    client, web, pages, deps = app
    job = linkedin_job(client)
    url = "https://contentbird.jobs.personio.de/job/2902984"
    client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": url})
    lead = deps.store.get_lead(job["id"])
    deps.store.record_alert({**{f: lead[f] for f in ("company", "title", "url", "category", "label", "location", "remote", "posted_date",
                                                    "date_approx", "came_in")}, "platforms": [{"name": "LinkedIn", "url": lead["url"]}]},
                            [f"url:{lead['url']}"], "2026-11-29T12:00:00+00:00")
    assert [p["name"] for p in deps.store.get_lead(job["id"])["platforms"]][0] == "Company site"


def test_a_page_that_needs_javascript_falls_back_to_the_listings_description(app):
    client, web, pages, deps = app
    job = linkedin_job(client)
    url = client.post(f"/api/leads/{job['id']}/company-posting/search", json={}).json()["candidates"][0]["url"]
    body = client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": url}).json()      # its page can not be read
    assert body["posting"]["source"] == "fetched" and body["posting"]["url"] == url and body["posting"]["text"].startswith("Intro\n")
    assert body["problem"] is None


def test_a_job_page_that_gives_nothing_keeps_the_link_and_asks_for_a_paste(app):
    client, web, pages, deps = app
    job = linkedin_job(client, company="Siemens Energy", title="Werkstudent (w/m/d) Data Science")
    body = client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": "https://jobs.siemens-energy.com/job/563156"}).json()
    assert body["posting"] is None and "paste" in body["problem"].lower() and body["company_posting"]["link"] == "https://jobs.siemens-energy.com/job/563156"
    assert body["company_posting"]["source"] is None                                           # one job's page is not the company's careers page
    for bad in (LINKEDIN, "ftp://x.example/job", "x", ""):
        r = client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": bad})
        assert r.status_code == 422, bad
    assert client.get(f"/api/leads/{job['id']}").json()["lead"]["platforms"][0]["url"] == "https://jobs.siemens-energy.com/job/563156"


def test_a_pasted_careers_page_is_remembered_for_the_company(app):
    client, web, pages, deps = app
    one = linkedin_job(client, company="Bird Labs GmbH", title=CONTENTBIRD)
    two = linkedin_job(client, company="Bird Labs", title="Werkstudent*in Digital B2B Marketing, Lead Generation & Brand Building (m/w/d)", n=1)
    assert client.post(f"/api/leads/{one['id']}/company-posting/search", json={}).json()["state"] == "none"
    r = client.put(f"/api/leads/{one['id']}/company-posting/source", json={"url": "https://contentbird.jobs.personio.de/job/1"})
    assert r.status_code == 200 and r.json()["source"] == {"kind": "personio", "name": "Personio", "url": "https://contentbird.jobs.personio.de/",
                                                           "host": "contentbird.jobs.personio.de", "origin": "user"}
    assert client.post(f"/api/leads/{one['id']}/company-posting/search", json={}).json()["candidates"][0]["title"] == CONTENTBIRD
    assert client.post(f"/api/leads/{two['id']}/company-posting/search", json={}).json()["state"] == "found"     # the company's other job: the same board
    assert client.put(f"/api/leads/{one['id']}/company-posting/source", json={"url": LINKEDIN}).status_code == 422
    site = client.put(f"/api/leads/{one['id']}/company-posting/source", json={"url": "https://birdlabs.example/karriere"}).json()
    assert site["source"]["kind"] == "site" and site["state"] in ("site", "unknown")


def test_tests_never_reach_the_boards_by_default(client):
    job = linkedin_job(client)
    found = client.post(f"/api/leads/{job['id']}/company-posting/search", json={}).json()
    assert found["candidates"] == [] and found["message"] == "The job boards did not answer — try again later."


def test_a_new_job_seeds_the_sources(client, deps):
    """A company whose job links to its own board has that board as its source as soon as the job comes in."""
    assert deps.store.get_company_source("kommaenergy") is None
    add_job(client, "Komma Energy GmbH", title="Werkstudent Data", url="https://kommaenergy.jobs.personio.de/job/2376808")
    assert deps.store.get_company_source("kommaenergy")["kind"] == "personio"


def test_a_site_under_the_companys_initials_is_its_own(client, deps):
    add_job(client, "Deutsche Bahn", title="Werkstudent Data", url="https://db.jobs/de-de/Suche/Werkstudent-Data-1")
    add_job(client, "Kleine Datenbank GmbH", title="Werkstudent Data", url="https://www.workingstudentjobs.de/jobs/kd-1")
    careers.seed_sources(deps.store, "2026-11-28T12:00:00+00:00")
    assert deps.store.get_company_source("deutschebahn")["url"] == "https://db.jobs/de-de/Suche/Werkstudent-Data-1"
    assert deps.store.get_company_source("kleinedatenbank") is None


def test_with_fetching_switched_off_no_request_is_counted_and_the_search_says_so(paths, clock):
    """JOBHUNT_NO_FETCH (offline, the scripts): the search asks nobody — and does not say that boards "did not answer"."""
    from dataclasses import replace
    deps = make_deps(replace(paths, no_fetch=True), clock, fetch_page=None, fetch_posting=None)
    client = make_client(deps)
    job = linkedin_job(client)
    found = client.post(f"/api/leads/{job['id']}/company-posting/search", json={}).json()
    assert found["requests"] == 0 and found["candidates"] == [] and found["state"] == "unknown"
    assert found["message"] == "The app is set not to request other sites (JOBHUNT_NO_FETCH) — paste the company's careers page or the posting."


def test_a_name_too_long_for_a_host_is_not_tried_and_never_an_error():
    long = "Gesellschaft für angewandte Informationsverarbeitung und Systementwicklung im Gesundheitswesen Berlin Brandenburg mbH"
    assert all(len(s) <= 63 for s in careers.slug_variants(long))
    with pytest.raises(PostingBlocked):                         # a host no DNS can carry is refused like any name that does not resolve
        fetch_page(f"https://{'a' * 70}.jobs.personio.de/xml")


# ---- which pages are read, and how long a stranger's text may take -------------------------------------------------

@pytest.mark.parametrize("url", ["https://www.linkedin.com./jobs/view/1", "https://www.linkedin.com.:443/a", "https://LinkedIn.com./x"])
def test_linkedin_with_a_trailing_dot_is_never_requested(url):
    web = MockWeb({url: "<html><body>" + "x " * 400 + "</body></html>"})
    for fetch in (fetch_posting, fetch_page):
        with pytest.raises(PostingBlocked):
            fetch(url, http=web.client, resolve=web.resolve)
    assert web.requests == [] and careers._never(url)
    assert careers.eligible({"url": url, "platforms": []}) is True


def test_a_listing_nested_beyond_reading_is_no_board():
    with pytest.raises(ValueError):
        careers.parse_offers("greenhouse", "x", "[" * 200_000)


@pytest.mark.parametrize("kind, text", [
    ("personio", "<workzag-jobs>" + "<position>" * 40_000),
    ("personio", "<workzag-jobs><position>" + "<jobDescription>" * 40_000 + "</position></workzag-jobs>"),
    ("join", '<script id="__NEXT_DATA__">' * 40_000),
])
def test_a_hostile_listing_is_read_in_linear_time(kind, text):
    started = time.perf_counter()
    try:
        careers.parse_offers(kind, "x", text)
    except ValueError:
        pass
    assert time.perf_counter() - started < 2.0


def test_too_many_requests_on_robots_txt_is_not_an_allowance(deps):
    web = Boards({**PERSONIO, "https://contentbird.jobs.personio.de/robots.txt": (429, "", "")})
    assert careers.search(lead(), deps.store, web, NOW)["candidates"] == [] and "https://contentbird.jobs.personio.de/xml" not in web.asked
    assert careers.search(lead(), deps.store, Boards(PERSONIO), NOW + timedelta(minutes=5))["state"] == "found"


def test_a_wildcard_rule_of_robots_txt_is_obeyed(deps):
    rules = "User-agent: *\nDisallow: /*/boards/\n"
    web = Boards({"https://boards-api.greenhouse.io/robots.txt": (200, "text/plain", rules),
                  "https://boards-api.greenhouse.io/v1/boards/contentbird/jobs": '{"jobs": []}'})
    careers.search(lead(), deps.store, web, NOW)
    assert "https://boards-api.greenhouse.io/v1/boards/contentbird/jobs" not in web.asked


# ---- which offer is the job ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("mine, theirs, is_it", [
    ("München", "Munich", True), ("Munich, Bavaria, Germany", "München", True), ("Köln", "Cologne", True),
    ("Germany", "Berlin", True), ("Deutschland (Remote)", "Berlin", True), ("Hamburg", "Berlin, Hamburg", True),
    ("Berlin", "Berlin, Berlin, Germany", True), ("Berlin", "München", False), ("Hamburg", "Berlin, Germany", False),
])
def test_the_city_of_an_offer(mine, theirs, is_it):
    offers = [{"title": "Werkstudent Data Science", "url": "https://x.example/1", "location": theirs, "employment": "", "student": True, "text": ""}]
    assert bool(careers.candidates(lead(title="Werkstudent Data Science", location=mine), offers)) is is_it


@pytest.mark.parametrize("title, offer", [("Werkstudent Marketing", "Werkstudent Marketplace Operations"),
                                          ("Werkstudent International Sales", "Intern Sales")])
def test_words_that_only_begin_alike(title, offer):
    offers = [{"title": offer, "url": "https://x.example/1", "location": "Berlin", "employment": "", "student": True, "text": ""}]
    assert careers.candidates(lead(title=title), offers) == []


# ---- what the search says is what happened -------------------------------------------------------------------------

def test_a_known_board_that_is_not_there_is_not_an_empty_one(deps):
    deps.store.set_company_source("contentbird", "personio", "contentbird", "https://contentbird.jobs.personio.de/", "leads", "2026-11-28T12:00:00+00:00")
    found = careers.search(lead(), deps.store, Boards(), NOW)                     # the board answers 404
    assert found["state"] == "none" and "possibly gone" not in found["message"]
    assert found["message"].startswith("contentbird.jobs.personio.de did not show a job list")


def test_a_listing_that_was_cut_does_not_say_possibly_gone(deps):
    import json
    deps.store.set_company_source("scalable", "smartrecruiters", "ScalableGmbH", "https://jobs.smartrecruiters.com/ScalableGmbH", "leads", "2026-11-28T12:00:00+00:00")
    listing = json.dumps({"offset": 0, "limit": 100, "totalFound": 450, "content": [
        {"id": str(n), "name": f"Account Executive {n}", "company": {"identifier": "ScalableGmbH"}, "location": {"city": "Berlin"},
         "typeOfEmployment": {"label": "Full-time"}} for n in range(100)]})
    web = Boards({"https://api.smartrecruiters.com/v1/companies/ScalableGmbH/postings?limit=100": listing})
    found = careers.search(lead(company="Scalable GmbH", title="Werkstudent Data Science"), deps.store, web, NOW)
    assert found["state"] == "none" and "possibly gone" not in found["message"] and "only the first 100" in found["message"]


def test_boards_that_did_not_answer_are_not_called_searched(deps):
    web = Boards({"https://contentbird.jobs.personio.de/xml": PostingBlocked("the site did not answer (ConnectTimeout)"),
                  "https://join.com/companies/contentbird": PostingBlocked("the site did not answer (ConnectTimeout)")})
    found = careers.search(lead(), deps.store, web, NOW)
    assert "Personio and join.com did not answer" in found["message"] and "tried Personio" not in found["message"]


def test_a_company_without_a_name_says_so(deps):
    found = careers.search(lead(company="°°°"), deps.store, Boards(), NOW)
    assert found["requests"] == 0 and "no name the app could look for" in found["message"]


# ---- picking the company's page by hand ----------------------------------------------------------------------------

def test_this_is_the_job_fetches_the_page_that_was_picked(paths, clock):
    """Also for a job that has another link the app may read: the picked page is the one that is read."""
    from jobhunt.posting import PostingText
    from tests.conftest import make_client, make_deps
    from tests.helpers import add_job
    asked = []

    def fetch(url):
        asked.append(url)
        return PostingText(text="Werkstudent Data, 16–20 Stunden pro Woche in Berlin. " * 12, url=url)
    deps = make_deps(paths, clock, fetch_posting=fetch)
    client = make_client(deps)
    job = add_job(client, "Own Page Ltd", url="https://ownpage.example/jobs/1", location="Berlin")
    r = client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": "https://ownpage.jobs.personio.de/job/7"})
    assert r.status_code == 200 and asked == ["https://ownpage.jobs.personio.de/job/7"] and r.json()["posting"]["url"] == "https://ownpage.jobs.personio.de/job/7"
    for bad in ("https://user:pw@x.example/job", "http://127.0.0.1:8765/api", "http://localhost/x", "https://10.0.0.5/job"):
        assert client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": bad}).status_code == 422, bad


def test_a_wrong_pick_can_be_taken_back(paths, clock):
    from tests.conftest import make_client, make_deps
    deps = make_deps(paths, clock)
    client = make_client(deps)
    job = linkedin_job(client)
    client.post(f"/api/leads/{job['id']}/company-posting/choose", json={"url": "https://contentbird.jobs.personio.de/job/1"})
    assert client.get(f"/api/leads/{job['id']}").json()["company_posting"]["link"] == "https://contentbird.jobs.personio.de/job/1"
    back = client.delete(f"/api/leads/{job['id']}/company-posting/link")
    assert back.status_code == 200 and back.json()["company_posting"]["link"] is None and back.json()["company_posting"]["eligible"] is True
    assert [p["name"] for p in back.json()["lead"]["platforms"]] == ["Link"]

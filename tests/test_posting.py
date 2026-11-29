"""S10 — `posting.fetch_posting` on an httpx MockTransport (no network, no DNS) and
`working_student_check`; S2 — the fetch route and the automatic attempt of a CV run."""
import json

import httpx
import pytest

from jobhunt.posting import (PostingBlocked, PostingTooLarge, PostingText, fetch_for_lead, fetch_posting,
                             working_student_check)
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv, with_provider
from tests.test_api_leads import lead_of

PUBLIC_IP = "93.184.216.34"
BODY = ("We are looking for a Werkstudent (m/w/d) for our platform team. You will build internal tools with Python "
        "and SQL, automate reporting, and support the migration of our data pipelines to the cloud. You study "
        "computer science or a similar subject, you have first experience with Python, and you enjoy working "
        "with people from operations and finance. We offer 16–20 h/Woche, flexible hours during exams, a "
        "hybrid office in Berlin and a team that reviews every pull request.")
assert len(BODY) > 400


def page(*, head: str = "", body: str = "") -> str:
    return f"<!doctype html><html><head><title>Job</title>{head}</head><body>{body}</body></html>"


def json_ld(data) -> str:
    # as real pages do it: "</" inside the JSON is written "<\\/" so it cannot end the script element
    return f'<script type="application/ld+json">{json.dumps(data).replace("</", "<\\/")}</script>'


class Web:
    """A pretend internet: url → response (or a handler); remembers what was requested."""

    def __init__(self, pages: dict | None = None, hosts: dict[str, str] | None = None):
        self.pages, self.hosts = dict(pages or {}), dict(hosts or {})
        self.requests: list[httpx.Request] = []
        self.client = httpx.Client(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.pages.get(str(request.url))
        if answer is None:
            return httpx.Response(404, text="not found")
        if isinstance(answer, httpx.Response):
            return answer
        return httpx.Response(200, text=answer, headers={"content-type": "text/html; charset=utf-8"})

    def resolve(self, host: str) -> list[str]:
        return [self.hosts.get(host, PUBLIC_IP)]

    def fetch(self, url: str) -> PostingText:
        return fetch_posting(url, http=self.client, resolve=self.resolve)

    @property
    def urls(self) -> list[str]:
        return [str(r.url) for r in self.requests]


# ---- extraction ---------------------------------------------------------------------------------

def test_json_ld_job_posting_description_is_preferred_and_stripped_of_html():
    description = (f"<p>{BODY}</p><ul><li>Python &amp; SQL</li><li>Pay: 15&nbsp;€/h</li></ul>"
                   "<script>alert(1)</script><p>Apply <b>now</b>.</p>")
    web = Web({"https://jobs.example/1": page(
        head=json_ld({"@context": "https://schema.org", "@type": "JobPosting", "title": "Werkstudent",
                      "description": description}),
        body="<nav>Home · Careers · Login</nav><main><h1>Werkstudent</h1><p>Short teaser only.</p></main>")})
    posting = web.fetch("https://jobs.example/1")
    assert posting.url == "https://jobs.example/1"
    assert posting.text.startswith("We are looking for a Werkstudent (m/w/d)")
    assert posting.text.endswith("- Python & SQL\n- Pay: 15 €/h\n\nApply now.")
    assert "<" not in posting.text and "alert" not in posting.text and "Careers" not in posting.text


def test_json_ld_inside_a_graph_or_a_list_is_found():
    for data in ({"@graph": [{"@type": "Organization", "name": "X"}, {"@type": "JobPosting", "description": BODY}]},
                 [{"@type": "BreadcrumbList"}, {"@type": ["JobPosting"], "description": BODY}]):
        web = Web({"https://jobs.example/2": page(head=json_ld(data), body="<main>teaser</main>")})
        assert web.fetch("https://jobs.example/2").text == BODY


def test_html_fallback_takes_the_main_text_without_navigation_scripts_and_styles():
    html = page(head="<style>.x{color:red}</style>", body=f"""
        <header>ACME Careers</header><nav><a href="/">Home</a><a href="/login">Login</a></nav>
        <main><h1>Werkstudent Plattform</h1><p>{BODY}</p><script>track("view")</script>
        <ul><li>Python</li><li>SQL</li></ul><style>p{{margin:0}}</style></main>
        <aside>Similar jobs: Senior Manager</aside><footer>Imprint · Privacy</footer>""")
    web = Web({"https://acme.example/jobs/7": html})
    text = web.fetch("https://acme.example/jobs/7").text
    assert text.startswith("Werkstudent Plattform\n\nWe are looking for")
    assert text.endswith("- Python\n- SQL")
    for unwanted in ("Home", "Login", "track", "color", "margin", "Imprint", "ACME Careers", "Similar jobs"):
        assert unwanted not in text


def test_page_without_main_or_article_falls_back_to_the_body_text():
    web = Web({"https://acme.example/jobs/8": page(body=f"<div><h2>Role</h2><p>{BODY}</p></div><footer>Imprint</footer>")})
    assert web.fetch("https://acme.example/jobs/8").text == f"Role\n\n{BODY}"


def test_too_little_text_or_an_error_status_means_blocked():
    web = Web({"https://board.example/login-wall": page(body="<main>Please sign in to view this job.</main>"),
               "https://board.example/forbidden": httpx.Response(403, text="<main>" + BODY + "</main>"),
               "https://board.example/pdf": httpx.Response(200, content=b"%PDF-1.7 " + BODY.encode(),
                                                           headers={"content-type": "application/pdf"})})
    for url in ("https://board.example/login-wall", "https://board.example/forbidden", "https://board.example/pdf",
                "https://board.example/missing"):
        with pytest.raises(PostingBlocked):
            web.fetch(url)


def test_request_looks_like_a_browser_and_carries_nothing_personal():
    web = Web({"https://acme.example/jobs/7": page(body=f"<main>{BODY}</main>")})
    web.fetch("https://acme.example/jobs/7")
    headers = web.requests[0].headers
    assert headers["user-agent"].startswith("Mozilla/5.0") and "jobhunt" not in headers["user-agent"].lower()
    assert "cookie" not in headers and "authorization" not in headers and "referer" not in headers
    assert len(web.requests) == 1


# ---- SSRF ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("url", [
    "http://127.0.0.1/admin", "http://127.0.0.1:8765/api/settings", "http://localhost/", "http://169.254.169.254/latest/meta-data/",
    "http://[::1]/", "http://10.0.0.5/", "http://192.168.1.1/router", "http://0.0.0.0/", "http://[fe80::1]/",
    "file:///etc/passwd", "ftp://files.example/job.txt", "javascript:alert(1)", "//acme.example/jobs/7", "not a url", "",
    "http://user:secret@acme.example/jobs/7",
])
def test_non_public_or_non_http_urls_are_refused_before_any_request(url):
    web = Web()
    with pytest.raises(PostingBlocked):
        web.fetch(url)
    assert web.requests == []


def test_public_name_that_resolves_to_a_private_address_is_refused():
    web = Web({"http://intranet.example/jobs": page(body=f"<main>{BODY}</main>")}, hosts={"intranet.example": "10.1.2.3"})
    with pytest.raises(PostingBlocked):
        web.fetch("http://intranet.example/jobs")
    assert web.requests == []


def test_redirect_is_followed_by_hand_and_checked_again():
    web = Web({"https://short.example/j/1": httpx.Response(302, headers={"location": "/jobs/7?utm=x"}),
               "https://short.example/jobs/7?utm=x": httpx.Response(301, headers={"location": "https://acme.example/jobs/7"}),
               "https://acme.example/jobs/7": page(body=f"<main>{BODY}</main>")})
    posting = web.fetch("https://short.example/j/1")
    assert posting.url == "https://acme.example/jobs/7" and posting.text == BODY
    assert web.urls == ["https://short.example/j/1", "https://short.example/jobs/7?utm=x", "https://acme.example/jobs/7"]


@pytest.mark.parametrize("target", ["http://127.0.0.1:8765/api/settings", "http://169.254.169.254/", "http://metadata.internal/",
                                    "file:///etc/passwd"])
def test_redirect_to_a_private_address_is_refused(target):
    web = Web({"https://evil.example/job": httpx.Response(302, headers={"location": target}),
               target: page(body=f"<main>{BODY}</main>")}, hosts={"metadata.internal": "169.254.169.254"})
    with pytest.raises(PostingBlocked):
        web.fetch("https://evil.example/job")
    assert web.urls == ["https://evil.example/job"]


def test_more_than_three_redirects_are_refused():
    pages = {f"https://loop.example/{i}": httpx.Response(302, headers={"location": f"/{i + 1}"}) for i in range(6)}
    web = Web(pages)
    with pytest.raises(PostingBlocked):
        web.fetch("https://loop.example/0")
    assert len(web.requests) == 4                                 # the first request and three redirects


def test_three_megabyte_body_is_refused():
    web = Web({"https://big.example/job": page(body="<main>" + "x" * 3_000_000 + "</main>")})
    with pytest.raises(PostingTooLarge):
        web.fetch("https://big.example/job")


def test_network_failure_is_blocked_not_a_crash():
    def boom(request):
        raise httpx.ConnectTimeout("timed out")
    client = httpx.Client(transport=httpx.MockTransport(boom))
    with pytest.raises(PostingBlocked):
        fetch_posting("https://slow.example/job", http=client, resolve=lambda host: [PUBLIC_IP])


def test_page_that_declares_an_unknown_charset_is_still_read():
    # review finding: `charset=x-bogus` raised LookupError (a 500 on the fetch route)
    body = page(body="<main>" + "Werkstudent Datenanalyse für größere Projekte. " * 12 + "</main>").encode("utf-8")
    web = Web({"https://odd.example/job": httpx.Response(200, content=body, headers={"content-type": "text/html; charset=x-bogus"})})
    assert "größere Projekte" in web.fetch("https://odd.example/job").text


def test_name_that_does_not_resolve_is_blocked():
    def nowhere(host):
        raise OSError("no such host")
    with pytest.raises(PostingBlocked):
        fetch_posting("https://nowhere.example/job", http=Web().client, resolve=nowhere)


# ---- found on real postings (T24, docs/VERIFICATION.md) --------------------------------------------

def test_description_that_is_partly_escaped_twice_leaves_no_tags_in_the_text():
    # db.jobs: "description": "&lt;p&gt;<p>Zum nächstmöglichen Zeitpunkt …</p>" — the text began with a literal "<p>"
    web = Web({"https://db.example/job": page(
        head=json_ld({"@type": "JobPosting", "description": f"&lt;p&gt;<p>{BODY}</p>&lt;/p&gt;<ul><li>Python</li></ul>"}),
        body="<main>teaser</main>")})
    assert web.fetch("https://db.example/job").text == f"{BODY}\n\n- Python"


def test_text_about_code_keeps_its_angle_brackets():
    body = BODY + " You know generics like List<String> and write a < b without thinking."
    web = Web({"https://acme.example/jobs/9": page(body=f"<main><p>{body.replace('<', '&lt;')}</p></main>")})
    assert web.fetch("https://acme.example/jobs/9").text == body


def pdf_with(lines: list[str]) -> bytes:
    import io
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    sheet = writer.add_blank_page(595, 842)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    sheet[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject(
        {NameObject("/F1"): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(("BT /F1 11 Tf 14 TL 40 800 Td " + " ".join(
        "(" + line.replace("\\", "").replace("(", "\\(").replace(")", "\\)") + ") Tj T*" for line in lines)
        + " ET").encode("latin-1", "replace"))
    sheet[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_posting_that_is_a_pdf_is_read():
    # onboarding-trier.de/…/Wikom_Studentischer_Nebenjob.pdf: "not a web page (application/pdf)"
    lines = ["Studentischer Nebenjob Softwareentwicklung", *[BODY[i:i + 80] for i in range(0, len(BODY), 80)]]
    web = Web({"https://acme.example/job.pdf": httpx.Response(200, content=pdf_with(lines),
                                                             headers={"content-type": "application/pdf"})})
    text = web.fetch("https://acme.example/job.pdf").text
    assert text.startswith("Studentischer Nebenjob Softwareentwicklung") and "review" in text and len(text) > 400


def test_pdf_without_text_is_blocked():
    web = Web({"https://acme.example/scan.pdf": httpx.Response(200, content=pdf_with(["scan"]),
                                                              headers={"content-type": "application/pdf"})})
    with pytest.raises(PostingBlocked, match="PDF"):
        web.fetch("https://acme.example/scan.pdf")


def test_enrolled_student_with_twenty_hours_is_not_a_full_time_role_because_the_benefits_say_full_time():
    # 1KOMMA5° (Personio): never says "working student" in the text, but: enrolled, 15-20 hours per week
    text = ("You are enrolled at a university for at least two more semesters and can support us 15-20 hours per week "
            "during the semester, with up to 40 hours per week during semester breaks. "
            "You will enjoy the best chances of entering full-time in one of Europe's most thriving scaleups.")
    check = working_student_check(text)
    assert check.to_dict() == {"ok": True, "reasons": [], "hours": "15–20 h/week"}
    assert working_student_check("Du bist immatrikuliert. Übernahme in Vollzeit möglich.").ok is True


# ---- working-student check ----------------------------------------------------------------------

@pytest.mark.parametrize("text, hours", [
    ("Werkstudent, 16–20 h/Woche, Berlin", "16–20 h/week"),
    ("Working Student (m/f/d) Data — 20 hours per week during the semester", "20 h/week"),
    ("Werkstudent*in Backend. In den Semesterferien ist Vollzeit möglich. 15-20 Stunden pro Woche.", "15–20 h/week"),
    ("Studentische Hilfskraft im Controlling, max. 19 Std./Woche", "19 h/week"),
    ("Working student or intern (internship possible) in product, up to 20h / week", "20 h/week"),
    ("Werkstudent Marketing — wir sind 24 Stunden am Tag für Kunden da.", None),
    ("Join our team as a working student.", None),
    # review SPEC-4
    ("Werkstudent: 40 h/Woche in den Semesterferien, sonst 20 h/Woche", "20 h/week"),
    ("Working student, 20 hours weekly; up to 40 hours per week during the semester break.", "20 h/week"),
    ("Werkstudent Kommunikation. Du arbeitest intern und extern mit Teams, Teilzeit 15 h/Woche", "15 h/week"),
    ("Teilzeit (15 Stunden wöchentlich): Du betreust interne und externe Anfragen, sowohl intern als auch beim Kunden.", "15 h/week"),
])
def test_working_student_postings_are_ok(text, hours):
    check = working_student_check(text)
    assert check.ok is True and check.reasons == [] and check.hours == hours


@pytest.mark.parametrize("text, reason", [
    ("Softwareentwickler (m/w/d) in Vollzeit, unbefristet", "full-time"),
    ("Full-time Backend Engineer, permanent contract", "full-time"),
    ("Backend Engineer — fulltime position in Berlin", "full-time"),
    ("Wir bieten: 40 Stunden Woche, 30 Tage Urlaub", "40 h/week"),
    ("Wochenarbeitszeit: 38,5 Stunden", "38.5 h/week"),
    ("Werkstudent Vertrieb, 25 Stunden pro Woche", "25 h/week"),
    ("Working student, 24-30 hours/week", "30 h/week"),
    ("Praktikum im Bereich Data Science (6 Monate)", "internship"),
    ("Pflichtpraktikant (m/w/d) Softwareentwicklung", "internship"),
    ("Internship Product Management, 6 months", "internship"),
    ("Software Engineering Intern (m/f/d)", "internship"),
    # review SPEC-4
    ("Wir bieten eine 40-Stunden-Woche und flexible Arbeitszeiten", "40 h/week"),
    ("Werkstudent Vertrieb, 30 Stunden wöchentlich", "30 h/week"),
    ("Working student, 25 hours weekly", "25 h/week"),
    ("Assistenz, 39 Wochenstunden", "39 h/week"),
])
def test_unsuitable_postings_get_a_warning(text, reason):
    check = working_student_check(text)
    assert check.ok is False
    assert any(reason in r for r in check.reasons), check.reasons


def test_several_problems_are_all_listed_and_the_check_is_plain_data():
    check = working_student_check("Praktikum, Vollzeit, 40 Stunden pro Woche")
    assert len(check.reasons) == 3 and check.hours == "40 h/week"
    assert check.to_dict() == {"ok": False, "reasons": check.reasons, "hours": "40 h/week"}
    assert working_student_check("") .to_dict() == {"ok": True, "reasons": [], "hours": None}


def test_words_that_only_contain_intern_are_not_internships():
    assert working_student_check("Working student for internal tools in an international team").ok is True


# ---- which link of a lead -----------------------------------------------------------------------

LEAD = {"url": "https://www.linkedin.com/jobs/view/4000000002/",
        "platforms": [{"name": "LinkedIn", "url": "https://www.linkedin.com/jobs/view/4000000002/"},
                      {"name": "StepStone", "url": "https://www.stepstone.example/job/2"},
                      {"name": "Company site", "url": "https://contoso.example/careers/2"}]}


def test_company_site_is_tried_before_the_boards_and_linkedin_is_never_requested():
    web = Web({"https://www.stepstone.example/job/2": page(body=f"<main>{BODY} (StepStone)</main>"),
               "https://contoso.example/careers/2": page(body=f"<main>{BODY}</main>")})
    posting = fetch_for_lead(LEAD, web.fetch)
    assert posting.url == "https://contoso.example/careers/2" and web.urls == ["https://contoso.example/careers/2"]


def test_next_link_is_tried_when_one_is_blocked_and_all_blocked_names_what_was_tried():
    web = Web({"https://www.stepstone.example/job/2": page(body=f"<main>{BODY}</main>")})
    assert fetch_for_lead(LEAD, web.fetch).url == "https://www.stepstone.example/job/2"
    assert web.urls == ["https://contoso.example/careers/2", "https://www.stepstone.example/job/2"]
    with pytest.raises(PostingBlocked) as blocked:
        fetch_for_lead(LEAD, Web().fetch)
    assert "contoso.example" in str(blocked.value) and "LinkedIn" in str(blocked.value)
    with pytest.raises(PostingBlocked):
        fetch_for_lead({"url": "", "platforms": []}, Web().fetch)


# ---- routes -------------------------------------------------------------------------------------

@pytest.fixture
def web():
    return Web({"https://mueller-soehne.example/jobs/ki-agenten": page(body=f"<main>{BODY}</main>"),
                "https://fabrikam.example/careers/123": page(body="<main>Vollzeit. " + BODY.replace("Werkstudent (m/w/d)", "Entwickler") + "</main>")})


@pytest.fixture
def app(paths, clock, web):
    deps = make_deps(paths, clock, fetch_posting=web.fetch)
    return deps, make_client(deps)


def test_fetch_route_stores_the_posting_with_its_source_and_the_check(app, web):
    deps, client = app
    lead = lead_of(client, "Müller & Söhne GmbH")
    r = client.post(f"/api/leads/{lead['id']}/posting/fetch", json={})
    assert r.status_code == 200, r.text
    posting = r.json()["posting"]
    assert (posting["text"], posting["source"], posting["url"]) == (BODY, "fetched", "https://mueller-soehne.example/jobs/ki-agenten")
    assert posting["ws_check"] == {"ok": True, "reasons": [], "hours": "16–20 h/week"}
    assert client.get(f"/api/leads/{lead['id']}").json()["posting"] == posting
    assert lead_of(client, "Müller & Söhne GmbH")["posting_warning"] is False


def test_fetched_posting_that_looks_full_time_carries_the_warning_to_the_card(app):
    deps, client = app
    lead = lead_of(client, "Fabrikam")
    check = client.post(f"/api/leads/{lead['id']}/posting/fetch", json={}).json()["posting"]["ws_check"]
    assert check["ok"] is False and any("full-time" in r for r in check["reasons"])
    assert lead_of(client, "Fabrikam")["posting_warning"] is True
    assert lead_of(client, "Northwind AG")["posting_warning"] is False


def test_blocked_fetch_asks_to_paste_and_keeps_an_existing_posting(app, web):
    deps, client = app
    lead = lead_of(client, "Contoso Energy")                      # LinkedIn only
    client.put(f"/api/leads/{lead['id']}/posting", json={"text": "pasted earlier"})
    r = client.post(f"/api/leads/{lead['id']}/posting/fetch", json={})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "posting_blocked" and "paste" in r.json()["error"]["message"].lower()
    assert web.requests == []
    assert client.get(f"/api/leads/{lead['id']}").json()["posting"]["text"] == "pasted earlier"
    assert client.post("/api/leads/99999/posting/fetch", json={}).status_code == 404


def test_pasted_posting_gets_the_check_too(client):
    lead = lead_of(client, "Northwind AG")
    posting = client.put(f"/api/leads/{lead['id']}/posting", json={"text": "Praktikum, 40 Stunden pro Woche"}).json()["posting"]
    assert posting["source"] == "pasted" and posting["ws_check"]["ok"] is False and len(posting["ws_check"]["reasons"]) == 2
    assert lead_of(client, "Northwind AG")["posting_warning"] is True


def test_cv_run_without_a_posting_fetches_it_first(app, web):
    deps, client = app
    provider = with_provider(deps)
    lead = lead_of(client, "Müller & Söhne GmbH")
    make_cv(client, lead["id"])
    assert BODY in provider.requests[0].user
    assert client.get(f"/api/leads/{lead['id']}").json()["posting"]["source"] == "fetched"
    make_cv(client, lead["id"])
    assert len(web.requests) == 1                                 # a stored posting is not fetched again


def test_cv_run_goes_on_from_the_title_when_the_fetch_fails(app, web):
    deps, client = app
    provider = with_provider(deps)
    lead = lead_of(client, "Adatum SE")                           # its links answer 404 in this pretend web
    version = make_cv(client, lead["id"])
    assert version["n"] == 1 and "(no posting text" in provider.requests[0].user
    assert client.get(f"/api/leads/{lead['id']}").json()["posting"] is None


def test_tests_never_reach_the_network_by_default(client):
    lead = lead_of(client, "Müller & Söhne GmbH")
    assert client.post(f"/api/leads/{lead['id']}/posting/fetch", json={}).status_code == 409

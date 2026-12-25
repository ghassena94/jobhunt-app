"""Helpers shared by the test modules: fake jobs, CVs, letters, postings and small API shortcuts."""
from __future__ import annotations

import hashlib
import imaplib
import io
import json
import subprocess
import zipfile
from datetime import date, datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Literal

import httpx
import pytest
from pydantic import BaseModel, Field

from jobhunt.targets import FORMER_CATEGORIES
from jobhunt.ai.fake import FakeProvider
from jobhunt.cv.compile import FakeCompiler
from jobhunt.cv.pipeline import CvRequest, LeadInfo, generate_cv
from jobhunt.cvimport import read_source
from jobhunt.leads.keys import lead_keys
from jobhunt.mailalerts.service import fetch_new_jobs
from jobhunt.posting import Page, PostingText, fetch_posting
from jobhunt.store import Store
from tests.conftest import make_client, make_deps

# ---- profile ------------------------------------------------------------------------------

ACME = "work-working-student-web-support-acme-motors"
INITECH = "work-working-student-crm-project-assistant-initech-gmbh"
PM = "work-project-manager-example-university"
MSC = "education-example-university-m-sc-computer-science"
BSC = "education-example-university-b-sc-computer-science"
TRIAGE = "projects-helpdesk-triage-agent"
HABIT = "projects-habit-learning-assistant-plugin"


# ---- api leads ----------------------------------------------------------------------------

def lead_of(client, company: str) -> dict:
    """The job of that company, archived or not."""
    every = client.get("/api/leads").json()["leads"] + client.get("/api/leads", params={"archived": "any"}).json()["leads"]
    return next(l for l in every if l["company"] == company)


# ---- api cv -------------------------------------------------------------------------------

def start(client, lead_id, **body):
    """Starts a run."""
    r = client.post(f"/api/leads/{lead_id}/cv-runs", json=body)
    assert r.status_code == 202, r.text
    return r.json()["run_id"]
def make_cv(client, lead_id, **body) -> dict:
    run = client.get(f"/api/cv-runs/{start(client, lead_id, **body)}").json()
    assert run["status"] == "done", run
    return client.get(f"/api/cv-versions/{run['version_id']}").json()
def with_provider(deps) -> FakeProvider:
    provider = FakeProvider()
    deps.provider_factory = lambda: provider
    return provider


# ---- applications -------------------------------------------------------------------------

BERLIN = {"alert_places": ["Berlin", "Potsdam", "Teltow"], "alert_remote": True}       # a saved Profile: these cities, or remote in Germany
MUELLER = "Müller & Söhne GmbH"
def snapshot(folder: Path) -> dict[str, str]:
    """Every file of a folder → the hash of its bytes: two snapshots are equal when nothing was written."""
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


# ---- pipeline board -----------------------------------------------------------------------

def at(clock, year, month, day):
    clock.now = datetime(year, month, day, 12, 0, tzinfo=timezone.utc)
def board(client) -> dict:
    return {a["company"]: a for a in client.get("/api/applications").json()["applications"]}
def put(client, lead, **body) -> dict:
    r = client.put(f"/api/leads/{lead['id']}/application", json=body)
    assert r.status_code == 200, r.text
    return r.json()
def events(client, lead) -> list[tuple[str, str]]:
    return [(e["kind"], e["detail"]) for e in client.get(f"/api/leads/{lead['id']}").json()["events"]]


# ---- today --------------------------------------------------------------------------------

def today(client) -> dict:
    r = client.get("/api/today")
    assert r.status_code == 200, r.text
    return r.json()
def section(client, key) -> list[dict]:
    return next(s for s in today(client)["sections"] if s["key"] == key)["items"]
def line(client, key, company) -> dict | None:
    return next((i for i in section(client, key) if i["company"] == company), None)
def add_job(client, company, **more) -> dict:
    r = client.post("/api/leads", json={"company": company, "title": "Werkstudent Data", "category": "technical", **more})
    assert r.status_code == 201, r.text
    return r.json()["lead"]
def cv_and_letter(client, lead_id: int) -> None:
    """A CV (the fake provider) and a cover letter for the job — what makes it ready to send."""
    run = client.post(f"/api/leads/{lead_id}/cv-runs", json={}).json()
    assert client.get(f"/api/cv-runs/{run['run_id']}").json()["status"] == "done"
    assert client.post(f"/api/leads/{lead_id}/cover-letter", json={}).status_code == 200


# ---- start here ---------------------------------------------------------------------------

def fresh(client):
    """Hide the fixture's leads without pressing "Seen": the first day, with only the test's own jobs."""
    for lead in client.get("/api/leads").json()["leads"]:
        client.patch(f"/api/leads/{lead['id']}", json={"hidden": True})
def start_items(client) -> list[str]:
    return [f"{i['company']} | {i['title']}" for i in section(client, "start")]


# ---- api projects -------------------------------------------------------------------------

SAID = ("built an end-to-end pipeline that tests image sorting impact on ML models downstream, extending ORBIT, "
        "Python, scikit-learn")
NEW = "projects-end-to-end-pipeline"
def northwind(client) -> int:
    return lead_of(client, "Northwind AG")["id"]
def budget_used(deps) -> int:
    return deps.budget.usage()["used"]
def counted(deps) -> FakeProvider:
    """A fake provider the test can read, behind the daily budget like the app's own."""
    from jobhunt.budget import BudgetedProvider
    provider = FakeProvider()
    deps.provider_factory = lambda: BudgetedProvider(provider, deps.budget)
    return provider
def draft_of(client, lead_id, **body) -> dict:
    """A draft from "You said"."""
    r = client.post(f"/api/leads/{lead_id}/projects/drafts", json=body)
    assert r.status_code == 200, r.text
    return r.json()["draft"]
def bank_bytes(cv_repo) -> bytes:
    return (cv_repo / "master_cv.tex").read_bytes()


# ---- duplicate fact -----------------------------------------------------------------------

def version_of(client, version_id) -> dict:
    return client.get(f"/api/cv-versions/{version_id}").json()


# ---- replace project ----------------------------------------------------------------------

SECTION = {"target": "entry", "section": "AI Projects"}
GERMAN_PROJECT = {"title": "RAG Assistant for Library Catalogues", "subtitle": "Applied AI / RAG (Planned)",
          "bullets": ["Planned a **RAG assistant** in Python over open library catalogues, with an evaluation set and simple "
                      "monitoring, containerized with **Docker** and deployed on **Kubernetes**; not yet built."]}
CAR = {"title": "Recipe Recommendation and RAG Chatbot", "subtitle": "Data Science / RAG (Planned)",
       "bullets": ["Planned a **RAG chatbot** in Python that guides users of a cooking website and answers their questions "
                   "from recipe pages, with an evaluation set and monitoring; not yet built.",
                   "Designed a **recommendation model** that suggests the best-matching recipes for each user from preferences "
                   "and recipe data, covering data analysis, model training, and evaluation."]}
ASKED = "could you maybe suggest some projects that fulfill the requirements of this job position."
GERMAN_ID, CAR_ID = "projects-rag-assistant-for-library-catalogues", "projects-recipe-recommendation-and-rag-chatbot"
def project_from_chat(client, lead_id, chat: str, project: dict) -> dict:
    """What the project chat ends in: the user's message, the entry made from it, written into the bank."""
    draft = draft_of(client, lead_id, said=chat)
    r = client.put(f"/api/projects/drafts/{draft['id']}", json={"said": chat, **project})
    assert r.status_code == 200, r.text
    r = client.post(f"/api/projects/drafts/{draft['id']}/write", json=SECTION)
    assert r.status_code == 200, r.text
    return r.json()["draft"]
def use(client, draft, version, **body):
    return client.post(f"/api/projects/drafts/{draft['id']}/use", json={"version_id": version["id"], **body})
def used_version(client, draft, version, **body) -> dict:
    r = use(client, draft, version, **body)
    assert r.status_code == 200, r.text
    return version_of(client, r.json()["version_id"])


# ---- ai -----------------------------------------------------------------------------------

class Step(BaseModel):
    name: str = Field(max_length=40, pattern=r"^\w+$")
    minutes: int = Field(ge=1, le=600)
    kind: Literal["prep", "cook"] = "prep"
    note: str | None = None
class Recipe(BaseModel):
    title: str = Field(min_length=1)
    steps: list[Step]
    servings: int = 2
GOOD = {"title": "Soup", "steps": [{"name": "chop", "minutes": 5, "kind": "prep", "note": None}], "servings": 4}


# ---- api settings -------------------------------------------------------------------------

KEY = "sk-ant-api03-TESTKEY0123456789abcdefa1b2"
def cli_client(paths, clock, monkeypatch, tmp_path, mode="structured", answer=None):
    import dataclasses
    import json
    from pathlib import Path
    fake = str(Path(__file__).parent / "fake_bin" / "claude")
    monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
    monkeypatch.setenv("FAKE_CLAUDE_RECORD", str(tmp_path / "claude-record.json"))
    if answer is not None:
        monkeypatch.setenv("FAKE_CLAUDE_ANSWER", json.dumps(answer))
    client = make_client(make_deps(dataclasses.replace(paths, claude_bin=fake), clock, provider_override=None))
    assert client.put("/api/settings", json={"provider": "claude_cli", "model": "claude-opus-5-5"}).status_code == 200
    return client


def codex_client(paths, clock, monkeypatch, tmp_path, mode="structured", answer=None):
    """A client whose AI is "Use my ChatGPT subscription" through the fake `codex` executable."""
    import dataclasses
    import json
    from pathlib import Path
    fake = str(Path(__file__).parent / "fake_bin" / "codex")
    monkeypatch.setenv("FAKE_CODEX_MODE", mode)
    monkeypatch.setenv("FAKE_CODEX_RECORD", str(tmp_path / "codex-record.json"))
    if answer is not None:
        monkeypatch.setenv("FAKE_CODEX_ANSWER", json.dumps(answer))
    client = make_client(make_deps(dataclasses.replace(paths, codex_bin=fake), clock, provider_override=None))
    assert client.put("/api/settings", json={"provider": "codex_cli"}).status_code == 200
    return client


# ---- setup --------------------------------------------------------------------------------

def setup(client) -> dict:
    return client.get("/api/meta").json()["setup"]
def steps(client) -> dict:
    return {s["key"]: s for s in setup(client)["steps"]}


# ---- git pull -----------------------------------------------------------------------------

def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout
@pytest.fixture
def remote(tmp_path, cv_repo, monkeypatch) -> Path:
    """The fixture CV repo as a git repository whose `origin` is a bare repo in the temp dir."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")         # the developer's git config plays no part
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    git(cv_repo, "init", "-q", "-b", "main")
    git(cv_repo, "config", "user.name", "Alex Example")
    git(cv_repo, "config", "user.email", "alex@example.com")
    git(cv_repo, "add", "-A")
    git(cv_repo, "commit", "-q", "-m", "CV repo")
    git(cv_repo, "remote", "add", "origin", str(bare))
    git(cv_repo, "push", "-q", "-u", "origin", "main")
    return bare
class Recorder:
    """The real subprocess runner, remembering every git command line."""

    def __init__(self):
        self.commands: list[list[str]] = []

    def __call__(self, argv, **kw):
        self.commands.append([a for a in argv[1:] if not a.startswith("core.") and a != "-c"])
        return subprocess.run(argv, **kw)
@pytest.fixture
def recorder() -> Recorder:
    return Recorder()
@pytest.fixture
def app(paths, clock, cv_repo, remote, recorder):
    deps = make_deps(paths, clock)          # the app runs no git at all: the CV repo is a git repository only in this test
    return deps, make_client(deps)


# ---- api layout bank ----------------------------------------------------------------------

def scripted_provider(deps, **extras) -> FakeProvider:
    """The fake's own answer (the base draft) plus the given request fields."""
    plain = FakeProvider()

    def respond(req):
        answer = plain._default(req)
        return {**answer, **extras} if req.task == "cv_draft" else answer

    provider = FakeProvider(respond)
    deps.provider_factory = lambda: provider
    return provider


# ---- api letterpdf ------------------------------------------------------------------------

def write_letter(client, lead_id, language="en", comment=""):
    r = client.post(f"/api/leads/{lead_id}/cover-letter", json={"language": language, "comment": comment})
    assert r.status_code == 200, r.text
    return r.json()["cover_letter"]


# ---- letters ------------------------------------------------------------------------------

LETTER_LEAD = LeadInfo(company="Müller & Söhne GmbH", title="Werkstudent (m/w/d) KI/Agenten", label="AI Automation",
                location="Berlin, hybrid; 20 h")
OPENING = "I am applying for the Werkstudent KI/Agenten position at Müller & Söhne GmbH."
AGENTS = ("At Acme Motors I built AI agents with Claude Code that automate recurring invoice checks and "
          "reduced review effort by 50%.")
SALESFORCE = "At Initech GmbH I engineered a custom Salesforce module that reduced manual price updates by 90%."
MOTIVE = "I would like to bring this experience to your team. I am available for an interview at any time."
def letter(*paragraphs, greeting="Dear Müller & Söhne team,", closing="Kind regards,\nAlex Example", language="en"):
    return {"language": language, "greeting": greeting, "paragraphs": list(paragraphs), "closing": closing}


# ---- pipeline -----------------------------------------------------------------------------

PIPELINE_LEAD = LeadInfo(company="Müller & Söhne GmbH", title="Werkstudent (m/w/d) KI/Agenten", label="AI Automation",
                location="Berlin, hybrid; 20 h", url="https://mueller-soehne.example/jobs/ki-agenten")
def run(profile, provider=None, compiler=None, **request):
    provider = provider if provider is not None else FakeProvider()
    result = generate_cv(CvRequest(lead=request.pop("lead", PIPELINE_LEAD), **request), profile=profile,
                         provider=provider, compiler=compiler or FakeCompiler())
    return result, provider
def scripted_draft(profile, mutate) -> dict:
    draft = profile.base_draft.model_copy(deep=True)
    mutate(draft)
    return draft.model_dump()


# ---- ats ----------------------------------------------------------------------------------

TEX = r"""\documentclass{resume}
\usepackage[T1]{fontenc}
\name{\Large ALEX EXAMPLE}
\address{+49 30 0000000 \ \href{mailto:alex@example.com}{alex@example.com}}

\begin{document}

%----------------------------------------------------------------------
\begin{rSection}{Kurzprofil}
Masterstudent mit Erfahrung in \textbf{Python} und Qualitätssicherung.
\end{rSection}

\begin{rSection}{Berufserfahrung}

\begin{rSubsection}{Werkstudent}{Nov 2024 -- heute}{Acme Motors}{Berlin}
\item Prüfte die Größe der Datensätze für das ,,Händlerportal`` und automatisierte \textbf{Workflows} um 50\%.
\item Baute CI/CD-Pipelines und eine \textquotedbl{}saubere\textquotedbl{} Stra\ss{}enkarte.
\end{rSubsection}

\end{rSection}

\begin{rSection}{Kenntnisse}
\textbf{Programmierung:} Python, SQL \\
\textbf{Sprachen:} Deutsch (C1)
\end{rSection}

\end{document}
"""
# What a healthy PDF of that CV reads as: titles in capitals, a word broken at the line end, the
# dash and the quotes as the font prints them.
CLEAN = """ALEX EXAMPLE
+49 30 0000000 alex@example.com
KURZPROFIL
Masterstudent mit Erfahrung in Python und Qualitäts-
sicherung.
BERUFSERFAHRUNG
Werkstudent Nov 2024 – heute
Acme Motors Berlin
· Prüfte die Größe der Datensätze für das „Händlerportal“ und automatisierte Workflows um 50%.
· Baute CI/CD-Pipelines und eine "saubere" Straßenkarte.
KENNTNISSE
Programmierung: Python, SQL
Sprachen: Deutsch (C1)
"""


# ---- richtext -----------------------------------------------------------------------------

HOSTILE = [
    r"\input{/etc/passwd}",
    r"\write18{rm -rf ~}",
    "$$ x^2_1 $$",
    "100% & more # tags_here",
    "**a",
    "a ** b ** c **",
    "{}",
    "~^",
    "line one\nline two\ttabbed",
    "bell\x07 and escape\x1b[0m and null\x00",
    r"\\ \newpage \end{document}",
    r"**\textbf{nested}** and \href{http://x}{y}",
    "%% comment that would eat the line",
    "}{ \\def\\x{y} ^^M",
    "Müller & Söhne – „Qualität“ 50–90%",
    'the "Agenten" and "obere" systems, "sauber" — straße',
]


# ---- import source ------------------------------------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures" / "import"
REPO = Path(__file__).parent / "fixtures" / "cv_repo"
def source_of(rel: str):
    path = FIXTURES / rel

    def resolve(name: str):
        target = path.parent / name
        return target.read_text() if target.is_file() else None
    return read_source(path.name, path.read_bytes(), resolve)
def docx_of(paragraphs: list[tuple[str, bool]]) -> bytes:
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    body = "".join(f"<w:p>{'<w:pPr><w:numPr><w:ilvl w:val=\"0\"/></w:numPr></w:pPr>' if bullet else ''}"
                   f"<w:r><w:t>{text.split('|')[0]}</w:t></w:r>"
                   + "".join(f"<w:r><w:tab/><w:t>{part}</w:t></w:r>" for part in text.split("|")[1:]) + "</w:p>"
                   for text, bullet in paragraphs)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {w}><w:body>{body}</w:body></w:document>')
    return out.getvalue()


# ---- posting ------------------------------------------------------------------------------

PUBLIC_IP = "93.184.216.34"
BODY = ("We are looking for a Werkstudent (m/w/d) for our platform team. You will build internal tools with Python "
        "and SQL, automate reporting, and support the migration of our data pipelines to the cloud. You study "
        "computer science or a similar subject, you have first experience with Python, and you enjoy working "
        "with people from operations and finance. We offer 16–20 h/Woche, flexible hours during exams, a "
        "hybrid office in Berlin and a team that reviews every pull request.")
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


# ---- analysis -----------------------------------------------------------------------------

POSTING = ("Werkstudent (m/w/d) Plattform, 16–20 h/Woche. You build internal tools with Python and Airflow, run "
           "workloads on Kubernetes and write REST APIs. Functional programming is a plus.")
ANALYSIS = {
    "working_student": "yes", "working_student_evidence": "Werkstudent (m/w/d) Plattform, 16–20 h/Woche",
    "hours_per_week": "16–20", "languages_required": ["German", "English"],
    "must_have": ["Python", "REST APIs", "Kubernetes"], "nice_to_have": ["Functional programming"],
    "keywords": ["Python", "airflow", "Kubernetes", "REST API", "Compiler Design", "python"],
    "matched": ["Python", "REST APIs"], "gaps": ["Kubernetes"], "score": 140,
    "category_suggestion": "technical", "red_flags": [], "summary": "Good match on Python and APIs; no Kubernetes.",
}


# ---- history ------------------------------------------------------------------------------

def announce(store: Store, day: str, company: str = "Contoso Energy", title: str = "Werkstudent Softwareentwicklung",
             url: str = "https://example.com/jobs/1") -> int:
    """An alert announces the job on `day`."""
    lead = {"company": company, "title": title, "url": url, "category": "technical", "posted_date": day,
            "date_approx": False, "platforms": [{"name": "LinkedIn alert", "url": url}], "came_in": "alert"}
    lead_id, _ = store.record_alert(lead, lead_keys(company, title, [url]), f"{day}T{8:02d}:00:00+00:00")
    return lead_id


# ---- mailalerts ---------------------------------------------------------------------------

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
PLACES = ["Berlin", "Potsdam", "Teltow"]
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
def _fetch(store, box, *, home=None, places=PLACES, remote=True, today=date(2026, 12, 5), **kw):
    kw.setdefault("targets", FORMER_CATEGORIES)
    return fetch_new_jobs(store=store, address="me@gmail.com", password="abcdabcdabcdabcd", today=today,
                          now=f"{today.isoformat()}T{8:02d}:00:00Z", places=places, remote=remote, home=home, connect=box, **kw)
SS = "https://click.stepstone.de/f/a/"
STEPSTONE_TEXT = f"""Schau dir deine neusten Treffer an!
-------------------------------------------------

Hallo Alex,

wir haben neue Jobs gefunden, die zu deiner Suche passen: Werkstudent IT, Berlin. Kleiner Tipp: Warte nicht zu lange.

Werkstudent KI-Automatisierung & Prozessdig...
{SS}FAKEcard1~~/AAAfake~/t1~
Litware GmbH
Mitte Berlin

Studentenjobs, Werkstudent
Homeoffice möglich, Teilzeit

Neu

Werkstudent:in Data Engineering (m/w/d)
{SS}FAKEcard2~~/AAAfake~/t2~
Proseware AG
Berlin-Mitte

Studentenjobs, Werkstudent

Werkstudent Vertrieb
{SS}FAKEcard3~~/AAAfake~/t3~
Woodgrove
München

Andere Bewerber interessierten sich auch für diese Jobs

Werkstudent Softwareentwicklung (m/w/d)
{SS}FAKEreco1
meinestadt.de
Berlin
251-1000 Mitarbeiter
Feste Anstellung

Weitere passende Jobs anzeigen
{SS}FAKEmore

-------------------------------------------------

E-Mail-Einstellungen verwalten
{SS}FAKEsettings

Diese E-Mail abbestellen
{SS}FAKEunsubscribe

Nutzungsbedingungen
{SS}FAKEterms
Datenschutzerklärung
{SS}FAKEprivacy
"""
def _ss_card(n: str, title: str, company: str, place: str) -> str:
    return (f'<table><tr><td><a href="{SS}FAKElogo{n}" tabindex="-1"><img src="https://www.stepstone.de/upload_de/logo/x.png" alt="{company}"/></a></td></tr></table>'
            f'<div><a href="{SS}FAKEcard{n}~~/AAAfake~/t{n}~" target="_blank"><strong>{title}</strong></a></div>'
            f'<table><tr><td><span><img alt="company"/></span><span><span>&nbsp;&nbsp;</span>{company}<span>&nbsp;</span></span></td></tr></table>'
            f'<table><tr><td><span><img alt="location"/></span><span><span>&nbsp;&nbsp;</span>{place}</span></td></tr></table>'
            '<table><tr><td><span><img alt="contract type"/></span><span>Studentenjobs, Werkstudent</span></td></tr></table><div>Neu</div>')
STEPSTONE_HTML = ('<html><head><style>.x{color:red}</style></head><body>'
                  f'<a href="{SS}FAKEheader"><img alt="Stepstone logo"/></a><h1>Schau dir deine neusten Treffer an!</h1> Hallo Alex,<br/>wir haben neue Jobs gefunden'
                  + _ss_card("1", "Werkstudent KI-Automatisierung & Proz...", "Litware GmbH", "Mitte Berlin")
                  + _ss_card("2", "Werkstudent:in Data Engineering (m/w/d)", "Proseware AG", "Berlin-Mitte")
                  + _ss_card("3", "Werkstudent Vertrieb", "Woodgrove", "München")
                  + '<h2>Andere Bewerber interessierten sich auch für diese&nbsp;Jobs</h2>'
                  + _ss_card("9", "Werkstudent Softwareentwicklung (m/w/d)", "meinestadt.de", "Berlin")
                  + f'<a href="{SS}FAKEmore">Weitere passende Jobs anzeigen</a><a href="{SS}FAKEsettings">E-Mail-Einstellungen verwalten</a>'
                    f'<a href="{SS}FAKEunsubscribe">Diese E-Mail abbestellen</a><p>© 2026 The Stepstone Group</p>'
                    f'<a href="{SS}FAKEterms">Nutzungsbedingungen</a> - <a href="{SS}FAKEprivacy">Datenschutzerklärung</a><a href="{SS}FAKEfacebook"></a></body></html>')
SS_SENDER = "Lisa Stein von Stepstone <info@jobagent.stepstone.de>"
SS_IDS = {"FAKEcard1": "14812436", "FAKEcard2": "14812437", "FAKEcard3": "14812438", "FAKEreco1": "666", "FAKElogo1": "14812436"}
class FakeStepstone:
    """click.stepstone.de as the app may use it: one GET, the Location header, nothing followed. Records every link asked."""

    def __init__(self, ids: dict = SS_IDS, broken: tuple = ()):
        self.ids, self.broken, self.asked = ids, broken, []

    def __call__(self, link: str) -> str | None:
        self.asked.append(link)
        token = next((t for t in self.ids if t in link), None)
        if token is None or token in self.broken:
            return None
        return ("https://www.stepstone.de/v2/magiclink/exchange?magicLink=eyFAKE.LOGIN.JWT&returnUrl=%2Fstellenangebote----"
                f"{self.ids[token]}-inline.html%3FCID%3Dx%26noti_subscription_id%3DJA-1&offer_position=5")

    @property
    def tokens(self) -> list[str]:
        return [link.removeprefix(SS).split("~")[0] for link in self.asked]
def _resolver(site: FakeStepstone):
    from functools import partial

    from jobhunt.mailalerts.stepstone import resolve_click
    return partial(resolve_click, get=site)
def _ss_mail(ident: str, day: str = "Mon, 30 Nov 2026 07:00:00 +0100", text: str = STEPSTONE_TEXT, html: str = STEPSTONE_HTML) -> bytes:
    return _raw(SS_SENDER, "Litware GmbH und 2 andere Firmen suchen Kandidaten wie Dich", day, text=text, html=html, ident=ident)


# ---- language -----------------------------------------------------------------------------

# real-looking: the German posting of the first real run, shortened; English words in a German text
GERMAN_POSTING = """Werkstudent Data Quality Management (w/m/d)
Über die Aufgabe: Du unterstützt unser Team bei der Sicherstellung der Datenqualität in SAP und Power BI.
Du analysierst Stammdaten, erstellst Dashboards und Reports und arbeitest eng mit den Fachbereichen zusammen.
Dein Profil: Du bist eingeschriebener Student der Wirtschaftsinformatik oder eines vergleichbaren Studiengangs.
Sehr gute Deutsch- und Englischkenntnisse sind für diese Stelle erforderlich. Wir bieten flexible Arbeitszeiten
und die Möglichkeit, mobil zu arbeiten. Wir freuen uns auf deine Bewerbung."""
ENGLISH = """Working Student AI Automation (m/f/d)
About the role: You will support our team in building AI agents for support teams with Python.
You analyse workflows, build dashboards and work closely with our product managers.
Your profile: You are enrolled at a university in computer science or a similar field.
Very good English skills are required for this position. We offer flexible working hours
and the option to work remotely. We are looking forward to your application."""
def paste(client, lead_id, text):
    r = client.put(f"/api/leads/{lead_id}/posting", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()["posting"]
def asked_languages(provider) -> dict:
    """task → the <language> every request of that task carried."""
    out: dict = {}
    for req in provider.requests:
        if "<language>" in req.user:
            out.setdefault(req.task, set()).add(req.user.split("<language>")[1].split("</language>")[0])
    return out


# ---- careers ------------------------------------------------------------------------------

ATS = Path(__file__).parent / "fixtures" / "ats"
read = lambda name: (ATS / name).read_text(encoding="utf-8")
LINKEDIN = "https://de.linkedin.com/jobs/view/werkstudent-in-forward-deployment-content-agents-m-w-d-at-contentbird-gmbh-4493005303"
CONTENTBIRD = "Werkstudent*in Forward Deployment Content Agents (m/w/d)"
class Boards:
    """A pretend internet of job boards: url → (status, content type, body) — everything else answers 404. Remembers
    every address that was asked for."""

    def __init__(self, pages: dict | None = None):
        self.pages, self.asked = dict(pages or {}), []

    def __call__(self, url: str) -> Page:
        self.asked.append(url)
        if "linkedin." in url:
            raise AssertionError("LinkedIn is never requested")
        answer = self.pages.get(url)
        if isinstance(answer, Exception):
            raise answer
        if answer is None:
            return Page(404, "", "", url)
        status, kind, text = answer if isinstance(answer, tuple) else (200, "application/json", answer)
        return Page(status, kind, text, url)

    def boards(self) -> list[str]:
        return [u for u in self.asked if not u.endswith("/robots.txt")]
PERSONIO = {"https://contentbird.jobs.personio.de/xml": (200, "text/xml", read("personio_contentbird.xml"))}
def lead(title=CONTENTBIRD, company="contentbird GmbH", location="Berlin, hybrid; 16-20 h/week", **more):
    return {"id": 1, "company": company, "title": title, "location": location, "url": LINKEDIN,
            "platforms": [{"name": "LinkedIn", "url": LINKEDIN}], **more}
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
def linkedin_job(client, company="contentbird GmbH", title=CONTENTBIRD, n=0, **more):
    return add_job(client, company, title=title, url=f"{LINKEDIN}{n}", location="Berlin", **more)


# ---- projects -----------------------------------------------------------------------------

UNSUPPORTED = {"$ref", "$defs", "minLength", "maxLength", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
               "pattern", "format", "minItems", "maxItems", "multipleOf", "default", "title", "oneOf", "allOf", "not", "if"}
SUPPORTED = {"type", "properties", "required", "additionalProperties", "items", "enum", "anyOf", "description"}
def _schemas(node: dict):
    """Every schema of a schema (the name of a property is not a keyword)."""
    yield node
    for sub in node.get("properties", {}).values():
        yield from _schemas(sub)
    if isinstance(node.get("items"), dict):
        yield from _schemas(node["items"])
    for sub in node.get("anyOf", []):
        yield from _schemas(sub)


# ---- real run v7 --------------------------------------------------------------------------

V7 = ("change the section name from AI-projects to projects, and add an end to end pipeline to test the image sorting on "
      "machine learning models. and search for some data quality projects that could fit here and add them.")
PIPELINE = ("built an end-to-end pipeline that tests image sorting impact on ML models downstream, extending ORBIT, "
            "Python, scikit-learn")
TARGET = {"target": "entry", "section": "AI Projects"}


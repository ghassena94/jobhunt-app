"""T93 — read any CV: the text that counts as the truth, and an outline where the class says what is what."""
import io
import zipfile
from pathlib import Path

import pytest

from jobhunt.cv.compile import text_pdf
from jobhunt.cvimport import SourceError, read_source
from jobhunt.cvimport.tex import parse, plain

FIXTURES = Path(__file__).parent / "fixtures" / "import"
REPO = Path(__file__).parent / "fixtures" / "cv_repo"


def source_of(rel: str):
    path = FIXTURES / rel

    def resolve(name: str):
        target = path.parent / name
        return target.read_text() if target.is_file() else None
    return read_source(path.name, path.read_bytes(), resolve)


def test_moderncv_text_holds_every_fact():
    source = source_of("moderncv.tex")
    assert (source.kind, source.tex_class) == ("tex", "moderncv")
    for fact in ["Jane Doe", "Hauptstraße 12", "80331 München", "+49 170 1234567", "jane.doe@example.org", "jane-doe-data",
                 "2021–Present", "Senior Data Engineer", "Northwind Retail GmbH", "140 nightly ETL jobs", "Apache Airflow", "35%",
                 "Kafka & Spark", "2 million events", "Contoso AG", "eight hours per week", "M.Sc. Data Science", "Grade 1.4",
                 "AWS (S3, EMR, Lambda)", "English", "C1", "Cambridge Certificate", "five years of experience"]:
        assert fact in source.text, fact
    assert "comment" not in source.text and "moderncvstyle" not in source.text and "classic" not in source.text


def test_moderncv_outline():
    o = source_of("moderncv.tex").outline
    assert o.name == "Jane Doe"
    assert "jane.doe@example.org" in o.contact and any("München" in c for c in o.contact)
    assert o.summary.startswith("Data engineer with five years")
    work, education = o.sections
    assert (work.kind, work.title, education.kind) == ("work", "Experience", "education")
    senior = work.entries[0]
    assert (senior.title, senior.dates, senior.subtitle, senior.place) == ("Senior Data Engineer", "2021–Present", "Northwind Retail GmbH", "Munich")
    assert len(senior.bullets) == 3 and senior.bullets[0].startswith("Migrated 140 nightly ETL jobs") and senior.bullets[0].endswith("35%.")
    assert work.entries[1].bullets == ["Automated the weekly sales report in Python and SQL, saving eight hours per week."]
    msc = education.entries[0]
    assert msc.title == "M.Sc. Data Science" and msc.bullets == ["Grade 1.4", "Thesis on anomaly detection in time series."]
    assert education.entries[1].bullets == []
    labels = {g.label: g.items for g in o.skills}
    assert labels["Programming"] == ["Python", "SQL", "Scala", "Bash"]
    assert labels["Cloud"] == ["AWS (S3, EMR, Lambda)", "Docker", "Terraform"]
    assert labels["Languages"] == ["German (Native)", "English (C1, Cambridge Certificate)"]


def test_awesome_cv_reads_the_files_it_inputs():
    source = source_of("awesome/resume.tex")
    assert source.tex_class == "awesome-cv"
    for fact in ["Omar Haddad", "Lindenallee 5, 20259 Hamburg", "(+49) 151 5550123", "omar@haddad.example", "Fabrikam Logistics",
                 "12,000 requests per minute", "p99 of 80 ms", "22%", "Mar. 2022 - Present", "Kiel University",
                 "Consistent hashing", "Kubernetes, Terraform, Prometheus, Grafana, AWS"]:
        assert fact in source.text, fact
    assert "Job title" not in source.text
    o = source.outline
    assert o.name == "Omar Haddad" and "omar@haddad.example" in o.contact
    work, education = o.sections
    first = work.entries[0]
    assert (first.title, first.subtitle, first.place, first.dates) == ("Backend Engineer", "Fabrikam Logistics", "Hamburg, Germany", "Mar. 2022 - Present")
    assert len(first.bullets) == 3 and first.bullets[1].startswith("Reduced cloud costs by 22%")
    assert (education.entries[0].title, education.entries[0].subtitle) == ("Kiel University", "B.Sc. in Computer Science")
    assert [g.label for g in o.skills] == ["Languages", "Infrastructure"] and o.skills[0].items == ["Go", "Java", "Python", "SQL"]


def test_plain_article_has_the_text_and_no_outline():
    source = source_of("article.tex")
    assert source.tex_class == "article" and source.outline is None            # its macros do not say what is what
    for fact in ["Mei Tanaka", "Köln, Germany", "mei.tanaka@example.net", "+49 221 5557788", "github.com/meitanaka",
                 "Frontend Developer", "06/2021 – today", "Tailspin Toys GmbH", "2.1% to 2.9%", "48 components", "Düsseldorf",
                 "TH Köln", "Frontend: React, TypeScript, Vue.js, CSS, Storybook"]:
        assert fact in source.text, fact
    assert "leftmargin" not in source.text and "newcommand" not in source.text and "noindent" not in source.text


def test_the_apps_own_format_is_read_exactly():
    main = REPO / "main.tex"
    source = read_source("main.tex", main.read_bytes())
    o = source.outline
    assert source.tex_class == "resume" and o.name == "ALEX EXAMPLE"
    assert "alex@example.com" in " ".join(o.contact) and o.summary.startswith("**Computer Science Master student**")
    assert [s.kind for s in o.sections][:2] == ["education", "work"]
    acme = next(e for s in o.sections for e in s.entries if e.subtitle == "Acme Motors")
    assert acme.title == "Working Student Engineering Support" and acme.dates == "Nov 2024 – Present" and acme.bullets
    assert o.skills_title == "Technical Skills" and o.skills[0].label == "Programming"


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


def test_docx():
    data = docx_of([("Lena Fischer", False), ("Marketing Manager|2020 – 2024", False), ("Grew newsletter subscribers from 4,000 to 19,000.", True),
                    ("Skills: SEO, Google Analytics, HubSpot", False)])
    source = read_source("Lebenslauf.docx", data)
    assert source.kind == "docx" and source.outline is None
    assert source.text.splitlines() == ["Lena Fischer", "Marketing Manager\t2020 – 2024", "- Grew newsletter subscribers from 4,000 to 19,000.",
                                        "Skills: SEO, Google Analytics, HubSpot"]


def test_pdf():
    data = text_pdf([["Lena Fischer", "Marketing Manager at Proseware", "Rolled out a workflow for campaign sign-off; 12 markets.",
                      "Skills: SEO, Google Analytics, HubSpot, Figma"]])
    source = read_source("cv.pdf", data)
    assert source.kind == "pdf" and "workflow for campaign sign-off; 12 markets." in source.text


@pytest.mark.parametrize("name, data, said", [
    ("cv.doc", b"\xd0\xcf\x11\xe0 old word", "save it as .docx"),
    ("cv.pages", b"x" * 500, "Upload your CV as"),
    ("cv.tex", b"", "empty"),
    ("cv.tex", b"\\documentclass{article}\\begin{document}Hi\\end{document}", "hardly any text"),
    ("cv.docx", b"not a zip at all" * 20, "not a Word document"),
    ("cv.pdf", b"%PDF-1.4 broken" * 20, "could not be read"),
    ("cv.txt", b"word " * 20_000, "far more text than a CV"),
    ("cv.pdf", text_pdf([[]]), "no text in it"),
])
def test_what_is_refused(name, data, said):
    with pytest.raises(SourceError) as err:
        read_source(name, data)
    assert said in str(err.value)


def test_a_docx_with_entities_is_refused():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("word/document.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><w:document/>')
    with pytest.raises(SourceError):
        read_source("cv.docx", out.getvalue())


@pytest.mark.parametrize("tex, text", [
    (r"Caf\'e in Z\"urich, Stra\ss e, Fran\c{c}ois, \~{n}", "Café in Zürich, Straße, François, ñ"),
    (r"R\&D budget of \$2M --- 50\,\% more; C\# and \LaTeX{} skills", "R&D budget of $2M — 50 % more; C# and LaTeX skills"),
    (r"\textbf{Python} \emph{and} {\itshape Go}~1.22", "Python and Go 1.22"),
    (r"See \href{https://example.com/me}{my site} or \url{https://x.example}", "See my site (example.com/me) or https://x.example"),
    (r"A \unknownmacro{kept text} here % not this", "A kept text here"),
    (r"Team of $\sim$10; 3 $\times$ faster", "Team of ~10; 3 × faster"),
    ("{" * 500 + "deep" + "}" * 500, "deep"),
])
def test_tex_to_plain(tex, text):
    got = plain(parse(tex))
    assert text in got if text == "deep" else got == text

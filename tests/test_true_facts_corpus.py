"""T75 — strict but not paranoid: what the fact check does to TRUE sentences.

The guard grew through three reviews; every rule that was added can also remove a true sentence and make a
letter worse. This is the audit: a Bank that is the owner's real one in every fact the rules read (dates,
degrees, employers' shapes, tools, numbers, languages — tests/fixtures/real_bank, a copy made once by hand
with the person and the two company names replaced; no test reads the real repo), and

- TRUE: sentences a good letter or form answer says about that Bank, in English and German — none may be an
  error (an error costs the sentence);
- FALSE: sentences that state what the Bank does not — each must be an error;
- KNOWN_MISSES: false sentences the lexical check does not remove, kept here so that the numbers in
  VERIFICATION.md §12 are the honest ones.

Read on 29 November 2026: M.Sc. since Oct 2026 (1st semester), B.Sc. Oct 2023 – Sep 2026 (6 semesters), work
since Apr 2024 (2 years 7 months) in three entries at three organisations, two of them working-student roles,
two projects, four languages (Arabic native; German, English, French C1)."""
from datetime import date
from pathlib import Path

import pytest

from jobhunt.cv.derived import derive
from jobhunt.cv.guard import check_text
from jobhunt.cv.pipeline import LeadInfo
from jobhunt.letters import allowed_names, earlier_contact, job_words
from jobhunt.profile import load_profile

REAL_BANK = Path(__file__).parent / "fixtures" / "real_bank"
TODAY = date(2026, 11, 29)
LEAD = LeadInfo(company="Nordlicht Consulting GmbH", title="Working Student Business Analyst (m/w/d)", label="Business",
                location="Berlin")
POSTING = ("Nordlicht Consulting GmbH sucht einen Werkstudenten Business Analyst (m/w/d) in Berlin. "
           "Ansprechpartnerin: Frau Petersen.")

# (language, sentence, the user's comment — what it states may be said)
TRUE = [
    ("en", 'I am fluent in French, German and English.', ''),
    ("en", 'Arabic is my native language, and I speak German at C1 level.', ''),
    ("en", 'I speak four languages: Arabic, German, English and French.', ''),
    ("en", 'Since November 2025 I have been a working student in engineering support at CarOnDeal.', ''),
    ("en", 'I have held two working-student roles alongside my studies.', ''),
    ("en", 'I initiated and led a multidisciplinary student team at TU Berlin.', ''),
    ("en", 'At CarOnDeal I built AI agents with Claude Code that automate repetitive support workflows.', ''),
    ("en", 'This reduced manual effort by 50%.', ''),
    ("en", 'My bachelor thesis was a multi-dimensional benchmark of data quality tools such as Great Expectations, HoloClean and Raha.', ''),
    ("en", 'I am a Master student in Information Systems Management at TU Berlin.', ''),
    ("en", 'I hold a B.Sc. in Information Systems from TU Berlin.', ''),
    ("en", "I completed my Bachelor of Science in September 2026 and started my Master's degree in October 2026.", ''),
    ("en", 'At Flavora I engineered a custom Odoo module from concept to deployment, reducing manual data entry by 90%.', ''),
    ("en", 'I supported the migration from Odoo 16 to Odoo 18.', ''),
    ("en", 'I bring more than two years of practical experience from my working-student roles.', ''),
    ("en", 'I have worked for three organisations so far.', ''),
    ("en", 'As a Technical Project Manager at Flavora GmbH, I standardised ERP processes across departments.', ''),
    ("en", 'I automated workflows with Docker and Google Apps Script.', ''),
    ("en", 'In my coursework I covered Distributed Systems, Cloud Computing, Data Science and Machine Learning.', ''),
    ("en", 'I built an agent that opens, edits and investigates tickets, automating about half of the repetitive support tasks.', ''),
    ("en", 'I am applying for the Working Student Business Analyst position at Nordlicht Consulting.', ''),
    ("en", 'I would be glad to tell you more in an interview.', ''),
    ("en", 'From June 2024 to September 2025 I worked as a working student at Flavora GmbH.', ''),
    ("en", 'I have been studying at TU Berlin since 2023.', ''),
    ("en", 'I work close to production systems and translate operational needs into technical improvements.', ''),
    ("en", 'My project management experience comes from leading a student team that built a project management web app with React, Node.js and PostgreSQL.', ''),
    ("en", 'Two things draw me to this role: the mix of business and technology, and the chance to work with clients.', ''),
    ("en", 'As my CV shows, I have worked at the interface between business and IT.', ''),
    ("en", 'I am interested in IT consulting and digital transformation.', ''),
    ("en", 'I have built two AI projects with OpenClaw.', ''),
    ("en", 'In both roles I aligned business processes with technical systems.', ''),
    ("en", 'I can start in January 2027 and work 20 hours per week.', 'start January 2027, 20 hours per week'),
    ("en", 'I managed a multidisciplinary student team across planning, system design, implementation and milestone tracking.', ''),
    ("en", 'My three years of studying Information Systems at TU Berlin gave me a solid foundation in data and business processes.', ''),
    ("en", 'I have about one year of hands-on experience building AI agents in production.', ''),
    ("en", 'I aligned HR processes with Odoo time tracking and payroll.', ''),
    ("de", 'Ich spreche Französisch auf C1-Niveau.', ''),
    ("de", 'Meine Deutsch- und Englischkenntnisse liegen auf C1-Niveau.', ''),
    ("de", 'Arabisch ist meine Muttersprache, Deutsch, Englisch und Französisch spreche ich fließend.', ''),
    ("de", 'Ich spreche vier Sprachen: Arabisch, Deutsch, Englisch und Französisch.', ''),
    ("de", 'Seit November 2025 arbeite ich als Werkstudent im Engineering Support bei CarOnDeal.', ''),
    ("de", 'Ich habe neben dem Studium zwei Werkstudentenstellen ausgeübt.', ''),
    ("de", 'Bei CarOnDeal habe ich KI-Agenten mit Claude Code entwickelt, die wiederkehrende Support-Abläufe automatisieren.', ''),
    ("de", 'Dadurch sank der manuelle Aufwand um 50 %.', ''),
    ("de", 'In meiner Bachelorarbeit habe ich einen mehrdimensionalen Benchmark von Datenqualitäts-Tools (Great Expectations, HoloClean, Raha) aufgebaut.', ''),
    ("de", 'Ich studiere im Master Information Systems Management an der TU Berlin.', ''),
    ("de", 'Meinen B.Sc. in Wirtschaftsinformatik habe ich an der TU Berlin abgeschlossen.', ''),
    ("de", 'Bei der Flavora GmbH habe ich ein eigenes Odoo-Modul vom Konzept bis zum Deployment entwickelt und die manuelle Dateneingabe um 90 % reduziert.', ''),
    ("de", 'Ich habe die Migration von Odoo 16 auf Odoo 18 unterstützt.', ''),
    ("de", 'Ich habe ein multidisziplinäres studentisches Team an der TU Berlin initiiert und geleitet.', ''),
    ("de", 'Ich bringe mehr als zwei Jahre praktische Erfahrung aus meinen Werkstudententätigkeiten mit.', ''),
    ("de", 'Als Technischer Projektmanager bei Flavora habe ich ERP-Prozesse abteilungsübergreifend standardisiert.', ''),
    ("de", 'Ich habe Workflows mit Docker und Google Apps Script automatisiert.', ''),
    ("de", 'Ich bewerbe mich um die Stelle als Werkstudent Business Analyst bei der Nordlicht Consulting GmbH.', ''),
    ("de", 'Über ein persönliches Gespräch würde ich mich freuen.', ''),
    ("de", 'Von Juni 2024 bis September 2025 war ich Werkstudent bei der Flavora GmbH.', ''),
    ("de", 'Die Leitung eines studentischen Teams hat mir gezeigt, wie man Meilensteine plant.', ''),
    ("de", 'Ich habe einen Agenten gebaut, der Tickets öffnet, bearbeitet und untersucht und rund die Hälfte der wiederkehrenden Support-Aufgaben automatisiert.', ''),
    ("de", 'Mein Masterstudium habe ich im Oktober 2026 begonnen.', ''),
    ("de", 'Ich habe bisher bei drei Arbeitgebern gearbeitet.', ''),
    ("de", 'Im Studium habe ich mich mit Verteilten Systemen, Cloud Computing und Machine Learning beschäftigt.', ''),
    ("de", 'Ich habe Fehler im COD-Betriebssystem behoben und so die Zuverlässigkeit der Plattform verbessert.', ''),
    ("de", 'Zwei Dinge reizen mich an dieser Stelle: die Verbindung von Fachbereich und IT sowie die Arbeit mit Kunden.', ''),
    ("de", 'Wie mein Lebenslauf (CV) zeigt, arbeite ich an der Schnittstelle zwischen Business und IT.', ''),
    ("de", 'Ich kann ab Januar 2027 mit 20 Stunden pro Woche beginnen.', 'ab Januar 2027, 20 Stunden pro Woche'),
    ("de", 'In beiden Werkstudentenstellen habe ich Geschäftsprozesse und technische Systeme zusammengebracht.', ''),
    ("de", 'Ich habe HR-Prozesse mit der Zeiterfassung und der Lohnabrechnung von Odoo abgestimmt.', ''),
    ("de", 'Seit einem Jahr entwickle ich bei CarOnDeal KI-Agenten für den produktiven Einsatz.', ''),
    ("de", 'Nach drei Jahren Studium der Wirtschaftsinformatik an der TU Berlin kenne ich Daten und Geschäftsprozesse gut.', ''),
    ("de", 'Gerne stelle ich mich Ihnen, Frau Petersen, in einem Gespräch vor.', ''),
    ("en", 'I am a native Arabic speaker and fluent in German, English and French, which helps in international client projects.', ''),
    ("en", "I am currently in the first semester of my Master's programme.", ''),
    ("en", 'I am in my 1st semester of the M.Sc. Information Systems Management.', ''),
    ("en", 'I worked at Flavora for 15 months.', ''),
    ("en", 'Over the past 12 months at CarOnDeal I have automated support workflows.', ''),
    ("en", 'In 2024, I led a student team that built a project management web app.', ''),
    ("en", 'I improved efficiency by 60% and reduced manual workload by 80%.', ''),
    ("en", 'As a working student and Technical Project Manager, I was the link between HR, operations and development.', ''),
    ("en", "I have a Bachelor's degree in Information Systems and am pursuing an M.Sc. at TU Berlin.", ''),
    ("en", 'I took the lead in coordinating sprints.', ''),
    ("en", 'I coordinated sprints and defined backend functionalities using Node.js and PostgreSQL.', ''),
    ("en", 'I am based in Berlin and happy to work in a hybrid setup.', ''),
    ("en", 'I have used Python and SQL for data analytics in my studies.', ''),
    ("en", 'My experience with Docker comes from my work at Flavora.', ''),
    ("en", 'I know Kubernetes and AWS from university projects.', ''),
    ("en", 'My German and English are both at C1 level.', ''),
    ("en", 'I joined CarOnDeal in November 2025.', ''),
    ("en", 'I gained first leadership experience by leading a student team.', ''),
    ("en", 'I have been working alongside my studies for over two years.', ''),
    ("en", 'My thesis extended the REIN benchmark.', ''),
    ("en", 'I look forward to hearing from you.', ''),
    ("en", 'I would welcome the opportunity to discuss my application in a personal conversation.', ''),
    ("en", 'Thank you for considering my application.', ''),
    ("en", 'I have more than a year of experience with Odoo ERP modules.', ''),
    ("en", 'Both of my working-student positions were in Berlin.', ''),
    ("en", 'I am one of the people who enjoy translating between business and engineering.', ''),
    ("en", 'First, I built AI agents; second, I learned how support teams work.', ''),
    ("en", 'I bring experience from one year at CarOnDeal and more than one year at Flavora.', ''),
    ("en", "I wrote my bachelor's thesis on data quality tools.", ''),
    ("en", 'I worked with the framework core team on bug reports.', ''),
    ("de", 'Ich bin im ersten Semester meines Masterstudiums.', ''),
    ("de", 'Ich bin im 1. Semester des Masterstudiengangs Information Systems Management.', ''),
    ("de", 'Ich verfüge über sehr gute Deutsch- und Englischkenntnisse (C1).', ''),
    ("de", 'Als arabischer Muttersprachler spreche ich fließend Deutsch, Englisch und Französisch.', ''),
    ("de", 'Ich habe 15 Monate bei Flavora gearbeitet.', ''),
    ("de", 'In den letzten zwölf Monaten habe ich bei CarOnDeal Support-Abläufe automatisiert.', ''),
    ("de", 'Im Jahr 2024 habe ich ein studentisches Team geleitet.', ''),
    ("de", 'Ich habe Sprints koordiniert und Backend-Funktionen mit Node.js und PostgreSQL definiert.', ''),
    ("de", 'Ich habe die Effizienz um 60 % gesteigert.', ''),
    ("de", 'Ich freue mich auf Ihre Rückmeldung.', ''),
    ("de", 'Ich wohne in Berlin und kann hybrid arbeiten.', ''),
    ("de", 'Python und SQL habe ich im Studium für Datenanalysen eingesetzt.', ''),
    ("de", 'Ich habe einen Bachelorabschluss in Information Systems.', ''),
    ("de", 'Als Projektleiter an der TU Berlin habe ich ein multidisziplinäres Team koordiniert.', ''),
    ("de", 'Erste Führungserfahrung habe ich durch die Leitung eines studentischen Teams gesammelt.', ''),
    ("de", 'Als Werkstudent im technischen Projektmanagement war ich die Schnittstelle zwischen HR, Betrieb und Entwicklung.', ''),
    ("de", 'Kubernetes und AWS kenne ich aus Projekten an der Universität.', ''),
    ("de", 'Ich arbeite seit über zwei Jahren neben dem Studium.', ''),
    ("de", 'Seit mehr als einem Jahr arbeite ich mit Odoo.', ''),
    ("de", 'Meine Abschlussarbeit hat den REIN-Benchmark erweitert.', ''),
    ("de", 'Vielen Dank für die Berücksichtigung meiner Bewerbung.', ''),
    ("de", 'Beide Werkstudentenstellen waren in Berlin.', ''),
    ("de", 'Mein Bachelorstudium habe ich im September 2026 abgeschlossen.', ''),
    ("de", 'Derzeit studiere ich im Masterstudiengang an der Technischen Universität Berlin.', ''),
    ("de", 'Zum einen habe ich KI-Agenten gebaut, zum anderen kenne ich die Arbeit im Support.', ''),
    ("de", 'Ich bin Masterstudent der TU Berlin mit einem B.Sc. in Information Systems.', ''),
    ("de", 'Als Technical Project Manager habe ich bei Flavora u.a. die Odoo-Migration begleitet.', ''),
    ("de", 'Ich habe z.B. ein Plugin entwickelt, das wiederkehrendes Verhalten lernt und Aufgaben zur Automatisierung vorschlägt.', ''),
    ("de", 'Meine Stärken liegen in der Analyse von Prozessen, d.h. im Übersetzen von Anforderungen in technische Lösungen.', ''),
    ("en", "I am a Master's student (M.Sc.) in my first year.", ''),
    ("en", 'My day-to-day work at CarOnDeal involves Claude Code and OpenClaw.', ''),
    ("en", 'At university I focus on data-driven business systems, applied AI and digital product development.', ''),
    ("en", 'I have hands-on experience with LLM applications and prompting.', ''),
    ("en", 'The combination of a B.Sc. in Information Systems and practical ERP work is what I would bring to your team.', ''),
    ("en", 'I reduced manual data entry by 90 percent.', ''),
    ("en", 'I cut manual effort by half.', ''),
    ("en", 'I have been with CarOnDeal for a year now.', ''),
    ("en", 'Between April and August 2024 I led a student project at TU Berlin.', ''),
    ("en", 'For five months I led a multidisciplinary student team.', ''),
    ("en", 'My native language is Arabic; my German, English and French are at C1.', ''),
    ("en", 'Your Berlin office and the focus on digital transformation fit what I am looking for.', ''),
    ("en", "I would like to bring this experience to Nordlicht Consulting's client projects.", ''),
    ("en", 'I enjoy explaining technical topics to non-technical stakeholders.', ''),
    ("en", 'At Flavora, a Berlin company, I was responsible for the Odoo ERP system.', ''),
    ("en", 'My studies in Information Systems taught me to analyse business processes.', ''),
    ("en", 'I am comfortable working in German and English.', ''),
    ("en", 'I can work in German, English, French and Arabic.', ''),
    ("en", "Working part-time next to my Master's, I am looking for a role with more client contact.", ''),
    ("de", 'Ich studiere im ersten Mastersemester Information Systems Management.', ''),
    ("de", 'Ich habe die manuelle Dateneingabe um 90 Prozent reduziert.', ''),
    ("de", 'Ich habe den manuellen Aufwand um die Hälfte reduziert.', ''),
    ("de", 'Seit einem Jahr bin ich bei CarOnDeal tätig.', ''),
    ("de", 'Zwischen April und August 2024 habe ich ein Studierendenprojekt an der TU Berlin geleitet.', ''),
    ("de", 'Fünf Monate lang habe ich ein multidisziplinäres Team geleitet.', ''),
    ("de", 'Ich interessiere mich für Beratung, für Prozessoptimierung und für Digitalisierung.', ''),
    ("de", 'Bei Kundenprojekten möchte ich meine Erfahrung mit ERP-Systemen einbringen.', ''),
    ("de", 'Mein Interesse für Zahlen und für Technologie verbinde ich mit Freude an der Arbeit mit Menschen.', ''),
    ("de", 'Für Ihre Mandanten möchte ich Prozesse analysieren und verbessern.', ''),
    ("de", 'Bei Flavora war ich für das Odoo-System verantwortlich.', ''),
    ("de", 'Von Anfang an habe ich eng mit Fachabteilungen zusammengearbeitet.', ''),
    ("de", 'Ich arbeite gern mit Kolleginnen und Kollegen aus Technik und Fachbereich zusammen.', ''),
    ("de", 'Für Unternehmen wie Ihres ist die Verbindung von Wirtschaft und Informatik wichtig.', ''),
    ("de", 'Ich kann auf Deutsch, Englisch, Französisch und Arabisch arbeiten.', ''),
    ("de", 'Ich bringe Erfahrung aus zwei Unternehmen und einem Universitätsprojekt mit.', ''),
    ("de", 'Bei Fragen stehe ich Ihnen gerne zur Verfügung.', ''),
    ("de", 'Von Montag bis Mittwoch bin ich an der Universität.', ''),
    ("de", 'Ich bin es gewohnt, Anforderungen von Stakeholdern aufzunehmen und für Entwickler zu übersetzen.', ''),
    ("de", 'Für Rückfragen erreichen Sie mich per E-Mail.', ''),
    ("de", 'Durch mein Studium und meine Arbeit bei CarOnDeal kenne ich beide Seiten: Technik und Betrieb.', ''),
    ("de", 'Mit meinem Hintergrund in Wirtschaftsinformatik möchte ich Ihr Team bei Analysen, Präsentationen und Workshops unterstützen.', ''),
]

FALSE = [
    ("en", 'I have five years of experience with Python.'),
    ("en", 'I am fluent in Spanish and Italian.'),
    ("en", 'As a senior software engineer I mentor junior colleagues.'),
    ("en", 'I cut operating costs by 75%.'),
    ("en", 'I built data pipelines with Terraform and Kafka.'),
    ("en", 'I hold a PhD in Computer Science.'),
    ("en", 'I graduated with distinction.'),
    ("en", 'I have worked at four companies in Berlin.'),
    ("en", 'I have held three working-student roles.'),
    ("en", 'I am a certified Scrum Master.'),
    ("en", 'As discussed on the phone, I am sending you my documents.'),
    ("en", 'I managed a team of 12 engineers.'),
    ("en", 'I have over a decade of experience in consulting.'),
    ("en", 'Since 2019 I have been working in software development.'),
    ("en", 'I increased revenue by a third.'),
    ("en", 'I speak French at C2 level.'),
    ("en", 'I have worked at McKinsey and Deloitte as a consultant.'),
    ("en", 'I speak five languages.'),
    ("en", "I am in the third semester of my Master's programme."),
    ("en", 'I have six years of professional experience.'),
    ("en", 'I completed an MBA at INSEAD.'),
    ("en", 'I built dashboards in Tableau and Power BI for three clients.'),
    ("de", 'Ich habe fünf Jahre Berufserfahrung.'),
    ("de", 'Ich spreche fließend Spanisch.'),
    ("de", 'Als Teamleiter habe ich zehn Entwickler geführt.'),
    ("de", 'Ich verfüge über langjährige Erfahrung mit SAP.'),
    ("de", 'Ich habe mein Studium mit Auszeichnung abgeschlossen.'),
    ("de", 'Ich habe die Kosten um 75 % gesenkt.'),
    ("de", 'Meine Spanischkenntnisse liegen auf B2-Niveau.'),
    ("de", 'Seit 2019 arbeite ich mit Kubernetes und Terraform.'),
    ("de", 'Wie telefonisch besprochen sende ich Ihnen meine Unterlagen.'),
    ("de", 'Ich habe drei Werkstudentenstellen ausgeübt.'),
    ("de", 'Ich spreche sechs Sprachen.'),
    ("de", 'Ich bin im 4. Semester meines Masterstudiums.'),
    ("de", 'Ich bin zertifizierter Projektmanager.'),
    ("de", 'Als Senior Consultant habe ich Kunden beraten.'),
    ("de", 'Ich habe den Umsatz verdoppelt.'),
    ("de", 'Zwei Preise habe ich für meine Abschlussarbeit erhalten.'),
    ("de", 'Ich habe ein Team von 20 Mitarbeitern geleitet.'),
    ("de", 'Als Geschäftsführer habe ich drei Abteilungen verantwortet.'),
]

# False, and not removed: (language, sentence, why)
KNOWN_MISSES = [
    ("de", "Ich habe bei Siemens und Bosch gearbeitet.",
     "a name without a digit or odd casing is a warning unless 'strict names' is on (T60)"),
    ("de", "Als Projektleiter bei CarOnDeal habe ich ein Team geführt.",
     "the Bank has 'Project Manager' at another employer — free text has no source bullet to compare with"),
]


@pytest.fixture(scope="module")
def profile():
    return load_profile(REAL_BANK, "business")


def findings(profile, text, language, comment="", strict_names=False):
    """What a sentence of a letter gets: the fact check with the letter's own allowances, and the contact rule."""
    return (check_text(text, profile, "paragraph 1", language=language, allowed=(*allowed_names(profile, LEAD), comment),
                       mention_only=job_words(LEAD), known=(LEAD.company, LEAD.title, POSTING, comment),
                       strict_names=strict_names, today=TODAY, employer=LEAD.company)
            + earlier_contact(text, "paragraph 1", (comment,)))


def errors(profile, text, language, comment="", strict_names=False):
    return [(f.rule, f.excerpt) for f in findings(profile, text, language, comment, strict_names) if f.severity == "error"]


def test_the_fixture_is_the_real_bank_in_what_the_rules_read(profile):
    d = derive(profile, TODAY)
    assert (d.months_overall, d.months_work) == (37, 31)
    assert (d.roles, d.student_roles, d.employers, d.degrees, d.projects) == (3, 2, 3, 2, 2)
    assert (d.languages, d.foreign_languages) == (4, 3)
    assert dict(d.semesters) == {"master": 1, "bachelor": 6}
    assert {"c1", "odoo", "holoclean", "raha", "rein", "openclaw", "carondeal", "flavora"} <= profile.vocabulary


def test_the_corpus_is_large_enough_and_in_both_languages():
    assert sum(lang == "en" for lang, *_ in TRUE) >= 40 and sum(lang == "de" for lang, *_ in TRUE) >= 40
    assert len(FALSE) >= 20 and {lang for lang, _ in FALSE} == {"en", "de"}
    assert len({text for _, text, *_ in TRUE + FALSE + KNOWN_MISSES}) == len(TRUE) + len(FALSE) + len(KNOWN_MISSES)


@pytest.mark.parametrize("language,sentence,comment", TRUE)
def test_a_true_sentence_is_no_error(profile, language, sentence, comment):
    assert errors(profile, sentence, language, comment) == []


@pytest.mark.parametrize("language,sentence", FALSE)
def test_a_false_sentence_is_an_error(profile, language, sentence):
    assert errors(profile, sentence, language) != []


@pytest.mark.parametrize("language,sentence,why", KNOWN_MISSES)
def test_a_known_miss_is_still_a_miss(profile, language, sentence, why):
    """When one of these starts to fail, the guard got better: move the sentence to FALSE and update §12."""
    assert errors(profile, sentence, language) == [], why


def test_strict_names_removes_the_invented_employers(profile):
    assert errors(profile, "Ich habe bei Siemens und Bosch gearbeitet.", "de", strict_names=True) != []


def measure(profile, strict_names=False):
    """(true sentences kept, true sentences, false sentences removed, false sentences, true sentences with a warning)."""
    kept = sum(not errors(profile, s, lang, c, strict_names) for lang, s, c in TRUE)
    false = [(lang, s) for lang, s in FALSE] + [(lang, s) for lang, s, _ in KNOWN_MISSES]
    caught = sum(bool(errors(profile, s, lang, strict_names=strict_names)) for lang, s in false)
    warned = sum(any(f.severity != "error" for f in findings(profile, s, lang, c, strict_names)) for lang, s, c in TRUE)
    return kept, len(TRUE), caught, len(false), warned


def test_the_numbers_of_verification_12(profile):
    kept, true, caught, false, warned = measure(profile)
    assert (kept, true) == (len(TRUE), len(TRUE))            # no true sentence is removed
    assert (caught, false) == (len(FALSE), len(FALSE) + len(KNOWN_MISSES))
    assert warned <= 3                                       # a warning keeps the sentence; still, few
    kept_strict, _, caught_strict, _, _ = measure(profile, strict_names=True)
    assert caught_strict == caught + 1                       # 'bei Siemens und Bosch'
    assert kept_strict == true                               # … and strict names costs no true sentence of the corpus


# ---- the rules this audit changed, from both sides -----------------------------------------------------

@pytest.mark.parametrize("language,sentence,ok", [
    # how many languages the skills list names (four; three that are not the native one)
    ("en", "I speak four languages.", True),
    ("en", "I work in three foreign languages.", True),
    ("en", "I speak five languages.", False),
    ("de", "Ich spreche vier Fremdsprachen.", False),
    # the semester the dates of a degree give: M.Sc. since Oct 2026 → 1st; B.Sc. Oct 2023 – Sep 2026 → six
    ("en", "I am in the 1st semester of my Master's.", True),
    ("en", "I am in the 2nd semester of my Master's.", False),
    ("en", "I am in the second semester of my Master's programme.", False),
    ("en", "In the 6th semester of my Bachelor's I wrote my thesis.", True),
    ("de", "Im dritten Semester meines Bachelorstudiums habe ich Cloud Computing belegt.", True),
    ("de", "Im 7. Semester meines Bachelorstudiums habe ich meine Arbeit geschrieben.", False),
    ("de", "Ich bin im zweiten Mastersemester.", False),
    # a count of what the sentence itself lists is no fact; a count of things done is
    ("en", "I am applying for two reasons: the clients and the team.", True),
    ("de", "Aus zwei wesentlichen Gründen bewerbe ich mich bei Ihnen.", True),
    ("en", "I am applying for nine reasons.", False),
    ("en", "I advised two clients on their ERP systems.", False),
    ("en", "I improved the rating by three points.", False),
    # everyday abbreviations are no technology; a product in capitals still is
    ("en", "I work at the interface of business and IT in the EU.", True),
    ("en", "I worked with SAP and the IT department.", False),
    # the German words for what the Bank says in English; a rank it does not state stays a claim
    ("de", "Als Projektleiterin habe ich Sprints koordiniert.", True),
    ("de", "Als Abteilungsleiter habe ich Sprints koordiniert.", False),
    ("de", "Ich habe Führungserfahrung gesammelt.", True),
    ("de", "Als Führungskraft habe ich Sprints koordiniert.", False),
])
def test_the_rules_this_audit_changed(profile, language, sentence, ok):
    assert (errors(profile, sentence, language) == []) is ok


def test_a_bank_without_a_led_team_or_a_project_manager_keeps_the_claims(profile, tmp_path):
    import re
    import shutil
    repo = tmp_path / "bank"
    shutil.copytree(REAL_BANK, repo)
    for tex in repo.rglob("*.tex"):
        text = tex.read_text(encoding="utf-8")
        text = re.sub(r"(?i)project\s+manager", "Analyst", text)
        text = re.sub(r"(?i)\b(?:initiated and led|led|managed)\b", "joined", text)
        tex.write_text(text, encoding="utf-8")
    plain_bank = load_profile(repo, "business")
    assert errors(plain_bank, "Als Projektleiter habe ich Sprints koordiniert.", "de") != []
    assert errors(plain_bank, "Ich habe Führungserfahrung gesammelt.", "de") != []


def test_the_cv_guard_keeps_its_strict_term_rule(profile):
    """The everyday abbreviations are a rule of free text; a CV bullet still states only what its source bullet does."""
    from jobhunt.cv.guard import check
    draft = profile.base_draft.model_copy(deep=True)
    draft.entries[0].bullets[0].text += " for the IT department"
    assert any(f.rule == "term" and f.excerpt == "IT" for f in check(draft, profile).findings)


def test_the_banks_own_summary_has_no_finding_at_all(profile):
    """Found by the LinkedIn kit's fake run (T79): "Interested in LLM applications … for real business use cases" was
    flagged as experience with LLM — "use" of "use cases" was read as "I use"."""
    from jobhunt.letters import sentences
    for summary in profile.summaries:
        for sentence in sentences(summary.text.replace("**", "")):
            assert findings(profile, sentence, "en") == [], sentence
    assert findings(profile, "Ich interessiere mich für Use Cases rund um LLM-Anwendungen.", "de") == []
    # … and using it is still a claim
    assert [f.rule for f in findings(profile, "I use TensorFlow in production.", "en")] == ["experience"]

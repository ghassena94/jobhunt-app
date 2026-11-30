# Real-world verification (T24)

What was checked on the real machine, outside the offline test suite. Everything ran against a temp
data dir and a temp **copy** of the CV repo (without `.git`); the real `cv_auto_edit/` was only read.
Date: 2026-11-29. Provider: Claude Code CLI 2.1.332, `claude-fable-5-2`.

## 1. Make CV through the Claude CLI (real bank, casavi "Werkstudent AI Enablement", hybrid)

| Run | Calls | Result |
|---|---|---|
| English CV + cover letter (coordinator, before this pass) | — | Excellent; guard clean; 1 page; letter fully grounded. |
| German CV (coordinator, before the fixes) | — | 1 page, good — but the languages line was English and TU Berlin had the weaker "Multidisziplinäres Studierendenteam … geleitet" bullet. Both fixed (commits "a German CV names languages …" and "a German CV also gets the more informative wording …"). |
| German CV after the fixes | 1 (draft, 29 s) | 1 page, no guard finding, no doubled bullet, no English bullet. `Sprachen: Arabisch (Muttersprache), Deutsch (C1), Englisch (C1), Französisch (C1)`. TU Berlin: "Multidisziplinäres Studierendenteam initiiert und geleitet, das eine Projektmanagement-Web-App entwickelte (React-basiertes UIX-Framework, Node.js, PostgreSQL)" — this time the model chose the informative wording itself. |
| German variant swap, forced | 1 (repair, 18 s) | The draft above with the weaker TU Berlin bullet put back by hand, repair round real: the model returned bank bullet `…#be0434` in German at the same place and priority, changed no other bullet and not the summary; finding `variant → repaired`. |

Read in the PDF text: every section title German, dates German ("Okt 2026 – heute"), umlauts and ß
printed, entry titles left in the Bank's language (D-19).

Observations (no code change):
- **German runs long.** The model returned the base CV's number of bullets plus a few; Tighten dropped
  4 (3 in the second run) to reach one page — each drop is a compile (~1 s). The result is fine, but the
  drop order is the model's `priority`, so what goes is its second choice. → IDEAS #29.
- The `rationale` is written before Tighten and the repair round, so it can mention a bullet that was
  dropped afterwards ("stehen jetzt Teamleitung und Sprint-Koordination" — the sprint bullet was dropped). → IDEAS #30.
- Skill-group labels without a table entry stay as they are ("Backend / Web", "Tools") — both read fine in German.
- `words.same_point` thresholds: no doubled bullet and no wrongly dropped bullet in three real CVs
  (EN, DE, DE). Left unchanged.

### Follow-up e-mail (T25), one real call (9 s)

casavi, applied on 2026-11-21, language auto → German, formal, 71 words, no guard finding: the day of
the application ("am 21. November 2026"), one bank fact (Claude Code agents at CarOnSale, 50 %), nothing
invented, neutral greeting, the candidate's name in the closing.

## 2. "Fetch from job link" on real leads

Of 475 imported leads, 336 have at least one link that is not LinkedIn. Twelve leads on twelve
different sites, first candidate link each:

| Site | Result |
|---|---|
| casavi.jobs.personio.de | ok, 4.0k chars, 15–20 h/week |
| www.arbeitsagentur.de | ok, 4.2k, 20 h/week |
| www.stepstone.de | ok, 3.1k |
| www.workingstudentjobs.de | ok, 5.7k, 20 h/week |
| 1komma5grad.jobs.personio.de | ok, 4.4k — **wrong "full-time" warning** (see below) |
| finanztip.jobs.personio.de | ok, 4.1k (starts with the page's "Zurück zu allen Stellen" link) |
| join.com | ok, 5.2k |
| job.deloitte.com | ok, 3.6k |
| www.absolventa.de | ok, 1.8k |
| db.jobs | ok, 3.7k — **text began with a literal `<p>`** (see below) |
| jobs.siemens.com | ok, 3.8k, 15–20 h/week |
| www.onboarding-trier.de (a PDF) | **blocked: "not a web page (application/pdf)"** (see below) |

Hit rate 11/12 before the fixes, 12/12 after. None of the twelve needed JavaScript: Personio, join.com,
StepStone, the Arbeitsagentur and the company sites all deliver the text in the HTML or in JSON-LD.
Not sampled: Indeed and Glassdoor (expected to answer 403 to a plain request) and the sites the
random pick did not reach; `posting._BOARDS` is unchanged.

Surprises, each fixed with a regression test in `tests/test_posting.py`:
1. **Markup escaped twice in part** (db.jobs: `"description": "&lt;p&gt;<p>Zum …"`): a second pass
   removes HTML tags that are still in the text; `List<String>` and `a < b` stay.
2. **PDF postings**: `application/pdf` is read with pypdf (≤ 2 MB, ≤ 10 pages, text only); a scan
   without text is blocked with "the PDF has no readable text".
3. **Working-student check**: a posting that never says "working student" but "enrolled at a
   university … 15-20 hours per week" was flagged full-time because the benefits say "chances of
   entering full-time". "enrolled at/in", "immatrikuliert", "eingeschrieben" now count as a
   working-student posting.

## 3. Anthropic API key — still open

No key on this machine during the pass. Open: Settings → paste key → Test connection → one Make CV.
The adapter is covered offline against recorded response shapes only.

## 4. Commit & push, pull into Overleaf — still open (owner)

Needs the owner: one "Commit & push" of a saved CV in the real repo, then Overleaf → Menu → GitHub →
Pull. Since 2026-11-29 the GitHub repository is `ghassena94/jobHunt` (renamed; the local `origin`
already points there): the dialog must name `github.com/ghassena94/jobHunt`, and Overleaf may need its GitHub link
made again before the pull works (§13). Offline it is covered against a bare repository (tests and `scripts/screenshot.py`).

## 5. Iteration 2: length budget and rationale on the real bank (T29, T30)

2026-11-29, Claude Code CLI, `claude-fable-5-2`, temp copy of the CV repo without `.git`, real tectonic.
One German Make CV (hybrid base, language `de`), two real calls in total. The posting was a short German
working-student text **written for this run** in the style of the casavi ad (not the real ad), so the
numbers show the mechanism, not a like-for-like repeat of §1.

| | §1 (before T29) | now |
|---|---|---|
| Budget told to the model | none ("stay close to the base draft") | `german: 12 bullets` (base CV: 14) |
| Bullets the model returned | base number plus a few | 12 — exactly the budget |
| Dropped by Tighten | 4, then 3 | 1 |
| Guard findings | none | none |
| Calls | 1 draft | 1 draft (25 s) + 1 rationale (5 s) |

- The model kept to the budget and chose itself what to leave out; one bullet still had to go, so the 85 %
  factor is close but not generous for this bank. Left at 0.85: one drop costs one compile (~1 s) and the
  rationale is rewritten anyway. If real runs keep losing a bullet, lower `GERMAN_LENGTH` to 0.8.
- The rationale after the fact named what the final CV leads with and listed what was left out for the page
  ("… sind das Bugfixing bei CarOnSale, die Odoo-Migration bei Flavity … nicht enthalten") — the §1 problem
  (praising a dropped bullet) did not occur.
- **Surprise, fixed with a regression test:** that rationale was 700+ characters and was cut in the middle of
  a sentence ("… belegt die Bank"). It now ends with its last whole sentence, and the prompt asks for at most
  500 characters.
- Read in the PDF text: one page, no `"`-shorthand damage (REVIEW SEC-1), umlauts printed.

### Form answers (T33), one real call (18 s)

Same posting, two questions "from the form" ("Wann können Sie frühestens anfangen und wie viele Stunden pro
Woche …?", "Haben Sie Erfahrung mit Kubernetes?"), comment "Start ab 1. Februar 2027, 16 Stunden pro Woche",
language auto → German, formal.

- Five answers, 85–95 words for the three standard questions, 15 and 48 for the two factual ones; **no guard
  finding, nothing removed**.
- The start date and the hours came back exactly as the comment gave them and nowhere else.
- Kubernetes: the model answered "in begrenztem Umfang … im Bachelorstudium … in meinen
  Werkstudententätigkeiten bisher nicht verwendet" — the bank does list Kubernetes in the coursework line, so
  the guard rightly let it pass. Whether "eingesetzt in Projekten" overstates a course list is a judgement the
  guard cannot make: **read this kind of answer before pasting it** (the rule "a bank word passes whatever it
  is attached to" is the letter guard's known coarseness, IDEAS #25).
- Unprompted honesty worth keeping: "Schulungen für Kolleginnen und Kollegen habe ich bisher nicht
  durchgeführt. Am nächsten kommt dem die Leitung eines … Studierendenteams."

Three real CLI calls in total for this iteration (draft, rationale, form answers). Not run with a real model:
the automatic fit analysis (T32 — the same `analyse_fit` call as the Fit tab, verified in T17/T24) and a
complete apply-pack run (its three steps were each run for real, not in one run).

## 6. Iteration 3: application facts and the experience rule on the real bank (T34, T35)

2026-11-29, Claude Code CLI 2.1.332, `claude-fable-5-2`, a temp copy of the CV repo without `.git` (deleted
afterwards), hybrid base. Three real calls: form answers, the same form answers after a fix, a cover letter.
The posting was a short German working-student text **written for these runs** (a fictitious "Nordlicht
Software GmbH": AI enablement, "erste Erfahrung mit Docker und Kubernetes von Vorteil", 16–20 h). Settings:
earliest start `1. Februar 2027`, hours `16`, notice `keine`, pay left empty. No comment. Two questions "from
the form": start and hours; "Haben Sie Erfahrung mit Kubernetes?".

| | Call 1: form answers (20 s) | Call 2: the same after the fix (20 s) | Call 3: cover letter (17 s) |
|---|---|---|---|
| Language (auto) | German, formal | German, formal | German, formal, 239 words |
| Facts from Settings | — (see below, output lost) | "Ich kann frühestens am 1. Februar 2027 anfangen und 16 Stunden pro Woche arbeiten. Eine Kündigungsfrist habe ich nicht." | "Ich kann ab dem 1. Februar 2027 mit 16 Stunden pro Woche beginnen; eine Kündigungsfrist habe ich nicht." |
| Pay (not stated) | not mentioned | not mentioned | not mentioned |
| Removed by the fact check | nothing | nothing | nothing |
| `experience` warnings | **4, all false** | 1, false (fixed after) | 0 |

- **The facts work as meant.** Start, hours and notice came back word for word, once, in the answer that asks
  for them and in the letter's last paragraph; nothing about pay, which was not stated. Before T34 this needed
  the comment of every job (§5).
- **Surprise 1, fixed with a regression test:** the Kubernetes answer was honest — "In meinem Bachelor … an der
  TU Berlin habe ich in den Modulen Distributed Systems und Cloud Computing Projekte mit Docker, Kubernetes und
  AWS umgesetzt. Im Berufsalltag habe ich Kubernetes bisher nicht eingesetzt" — and got four warnings
  ("Distributed", "Computing", "Kubernetes", "AWS" presented as *work experience*): the university is also an
  employer in the Bank, and its name counted as work wording. Now an employer's name claims work only in a
  sentence without a word of studying, and one sentence is one finding that names all its terms.
- **Surprise 2, fixed with a regression test:** in call 2 one warning was left, on "Meine Kubernetes-Erfahrung
  stammt also aus Studienprojekten, meine Docker-Erfahrung zusätzlich aus der Praxis." — "Studienprojekte" was
  not on the list of study words ("Lehrveranstaltung" neither). Added. With the fix, the letter of call 3 ("Mit
  Docker, Kubernetes und AWS habe ich in Studienprojekten gearbeitet.") has no finding. The fix itself was not
  re-run on call 2's text with a real model (the three calls were used); the literal sentences are in
  `tests/test_guard_experience.py`.
- The model itself did what rule 1 of the prompt asks: for Kubernetes it said where the experience comes from
  (study projects) and what is closest at work (Docker at a former employer); "Kolleginnen und Kollegen geschult
  habe ich bisher nicht" again. So on this bank the rule's job is to stay quiet on honest sentences — the true
  positives it is built for ("eingesetzt in Projekten" about a coursework word, §5) are covered by the fake
  provider (`[fake:skill]`) in the smoke and screenshot scripts and by literal tests, not by a real run.
- Call 1's first four answers were not kept (the output was cut on the terminal); call 2 repeats the same request.

Not run with a real model in this iteration: the shortlist queue (T38 — each job is an ordinary apply-pack run,
whose three steps were verified in §5 and above; five jobs would be up to fifteen calls) and Today / calendar /
history (no AI in them).


## 7. Iteration 4: the ATS check on the real CVs, and one real German run (T40)

2026-11-29. **Read-only:** the five documents of the real CV repo were compiled with tectonic into a scratch
directory (the repo is only the search path for `resume.cls`; `git status` there is unchanged) and read back
with `cv.ats.ats_check` — the check the CVs view runs. Keywords asked for: Python, workflow automation, AI
agents, ERP, Docker, SQL, Odoo, LLM.

| Document | Pages | Lines read back | Errors | Warning | Keywords |
|---|---|---|---|---|---|
| `application_cvs/technical/base_cv.tex` | 1 | 50 / 50 | none | ligature signs in 3 words | 7 found, “workflow automation” only behind a ligature |
| `application_cvs/hybrid/base_cv.tex` | 1 | 50 / 50 | none | 3 words | the same |
| `application_cvs/business/base_cv.tex` | 1 | 49 / 49 | none | 4 words | the same |
| `main.tex` | 1 | 50 / 50 | none | 3 words | the same |
| `master_cv.tex` | 2 | 61 / 61 | none | 7 words | the same |

- **The PDFs are ATS-readable.** Every line of every document is in the text layer, in the order of the page;
  the name is the first line, the e-mail address plain text, “Universität” has its umlaut, no stray sign.
- **The one finding is real and was acted on:** tectonic's fonts store fi / fl / ff as one sign, so the text
  says “workﬂow”, “eﬀort”, “eﬃciency”. Extractors that normalise (most) read “workflow”; a strict keyword
  search does not — and “workflow automation” is the keyword of the jobs these CVs are for. CVs the app
  renders now switch those ligatures off; the five documents above are the owner's files and keep the
  warning (CVs view: “ligature signs: effort, workflows …”). Changing them is IDEAS #59.

**One real run** — Claude Code CLI 2.1.332, `claude-fable-5-2`, a temp copy of the CV repo without `.git`
and without PDFs (deleted afterwards), hybrid base, language `de`, the fictitious “Nordlicht Software GmbH”
posting of §6 rewritten for KI-Automatisierung, ten keywords given. **Two CLI calls** (the provider was capped
at two): `cv_draft` 28 s, `cv_repair` 21 s (three `term` errors, all repaired). The third call a run may make
— the rationale after one bullet was dropped to fit — was refused by the cap; the run fell back to the fixed
sentence, as designed. 50 s in total, one page, 10 bullets.

- **ATS report of the real PDF: ok, 44 / 44 lines, no finding** — no ligature warning either (“Support-Workflows”,
  “Workflows”, “eröffnet” are plain letters). 13 words with umlauts read back exactly (“Geschäftsprozesse”,
  “Produktfunktionalität”, “Datenqualitäts-Tools”, “Französisch” …). Keywords: Python, KI-Agenten, Workflows,
  REST APIs, ERP, Odoo, Docker, LLM `found`; “Qualitätssicherung” and “Automatisierung” `not_in_cv` — the CV
  says “automatisiert” / “automatisieren”, which the word-exact matching does not count (IDEAS #58).
- **Surprise, fixed with a regression test:** the page looked wrong although every check passed — two lines
  ran past the right margin (“… manueller Aufwand”, “… Produktfunktionalität.”). Cause: the first version of
  the ligature line put a kern after every f, and TeX does not hyphenate a word that is followed by an explicit
  kern. The same `cv.tex` compiled three ways: no line → overfull boxes [30, 30] pt (the header, there before);
  kern → [30, 30, 6.8, 6.8, 25.7, 25.7]; the fix (an unbreakable zero-width space, only between f and f / i / l)
  → [30, 30] and still no ligature sign. The fix was checked on that same tex and by eye (“Auf-wand”,
  “Produktfunk-tionalität” now break); it was **not** re-run with a real model — the two calls were used.
- What this says about the checks: the ATS check reads the text, not the page. A line outside the margin is
  invisible to it; the compiler's own warning is the signal (IDEAS #56, P1).

Not run with a real model in this iteration: the resumed shortlist queue (T41 — `scripts/smoke.py` kills the
server with SIGKILL while the first pack is being written and checks that the queue goes on and no CV is
made twice, with the fake provider), the first-run card (no AI in it), T42–T45 (no AI in them). Still open
from §3 and §4: a run with an Anthropic API key, and a real Commit & push into Overleaf — and with T40 one
more thing only the owner can do: compile a pushed `cv.tex` on Overleaf and look at it once (the ligature
line is skipped by pdfLaTeX by construction; that was not executed, no pdfLaTeX on this machine).

## 8. Iteration 5: consent after a restart, the margin, German word forms (T51–T53)

**Real Claude CLI calls in this iteration: 0** (two were allowed). Nothing built here calls an AI, and the
session had just run into a usage limit; the checks below use real files and the real compiler instead.

| What | How | Result |
|---|---|---|
| No AI request after a restart without a click (T51) | `scripts/smoke.py`: the real server is killed while a 2-job queue runs, the stored queue is aged 20 h in the database, the server is started again | `paused`; Today: "Resume preparing 2 packs?" with Resume / Don't; nothing changed in 4 s; a second queue → 409; after `POST /pack-queue/resume` both packs made, no CV twice. A restart at once (the T41 step, unchanged) still goes on by itself. |
| Margin check on the real CV repo (T52) | temp copy of `../cv_auto_edit` (without `.git`), the three Base CVs rendered in `en` and `de`, real tectonic | 6 of 6 compile to one page. tectonic reports one overfull line in each — 30 pt at source line 26, the address block of the owner's own `main.tex` — which the check leaves out by design; **no line of the body is too wide**. Worth a look by the owner: the header line of the real CV is 30 pt wider than the text block (centred, so it may look fine). |
| Margin check with a word no line can hold (T52) | `scripts/smoke.py` + `screenshot.py`, fake AI with `[fake:wide]`, real tectonic | "A line of this text sticks 179 pt out of the right margin" on the right bullet, "⚠ 1 line too wide" beside "1 page ✓" (`cv-margin.png` shows the word running off the page and the mark above it). |
| German word forms on the real bank (T53) | `keyword_coverage` of 12 German and English keywords against the real technical Base CV | `Agenten` → in the CV, by word form (the CV says "agents"); `Python`, `Kubernetes`, `Workflows` exact. **`Automatisierung`, `Qualitätssicherung`, `Datenanalyse`, `Softwareentwicklung`, `Schnittstellen`, `Datenqualität` → not in bank**: the bank and the Base CV are English, and "automation" is a translation, not a word form. T53 works where it was asked for — a German CV against German keywords (unit tests; the real German run of §7 had "automatisiert" / "Automatisierung") — and does nothing for a German posting against an English CV. That gap is IDEAS #65. |

Not executed: a German CV made by the real AI and read back with T53 (one CLI call would have shown it;
kept for the owner's first session — the Keywords tab of a German CV should show ≈ chips). Still open from
§3 and §4 — both are in `docs/USER_GUIDE.md` as "Two checks only you can do": a run with an Anthropic API
key, and the first real Commit & push with the pull into Overleaf.

## 9. Iteration 6: letters checked like CVs, German keywords against the English bank, the AI budget (T57–T60)

**Real Claude CLI calls in this iteration: 0** (two were allowed). What was built is deterministic or counts
requests regardless of who answers; the real-data checks ran on a temp copy of `../cv_auto_edit` (without
`.git`, nothing written back).

| What | How | Result |
|---|---|---|
| German keywords against the real English bank (T58) | `keyword_coverage` of 22 German keywords against the three real Base CVs — the same call that reported 7 of them missing in §8 | technical 15 of 22 covered, hybrid 16, business 17. `Automatisierung` → "automation", `Datenanalyse` → "data analytics", `Schnittstellen` → "api", `KI` / `Künstliche Intelligenz` → "ai", `Wirtschaftsinformatik` → "information systems", `Prozessmanagement` → "process management", `Projektmanagement`, `Deutsch` / `Englisch` → the language line; `Softwareentwicklung` only where the CV says "software development" (hybrid). Still missing, correctly: `Qualitätssicherung`, `Datenbanken`, `Teamarbeit`, `Lagerverwaltung` (the CVs do not say it in English either). **Limit seen:** a two-word translation needs both words anywhere in the CV, not side by side — "process management" can be "process" from one bullet and "management" from another (IDEAS #71). |
| Strict names on the real bank (T60) | `guard.check(base_draft, strict_names=True)` for the three Base CVs, as `en` and as `de` | 6 of 6 pass with no finding: the Bank's own names are never new names, so switching strict on cannot break a CV that is made of the owner's wording |
| Budget against the real server (T59) | `scripts/smoke.py`: 48 fake requests counted over the session; limit set to used + 3; a 2-job shortlist started | the first pack is made, the queue is `paused` (`paused_for: budget`), nothing failed; the next request is refused with `429` before it is sent ("You have used 51 of 51 AI requests today — …") and is not counted; Resume answers `409`; after raising the limit Resume finishes the queue |
| Translation in the UI (T58) | `scripts/screenshot.py`, `cv-keywords-form.png` | chip "Automatisierung ≈ automation" (dashed, green), "Lagerverwaltung" as not in the bank, the legend explains both ≈ |
| Budget in the UI (T59) | `settings-budget.png`, `home-budget.png`, `budget-reached.png` | Settings "N of 40 used today" with the field; the sidebar "N / 40 today" (amber at the limit); Today's line when it is used up; the Prep tab's refusal with the message |

Not executed with a real AI — worth a look in the owner's first session:
- a **real cover letter** after review 3: the fact check is now as strict as the CV's (number words, titles,
  job-title technologies, names). A real letter may lose a sentence that was true ("in the last two years");
  the finding quotes it. If that happens often, IDEAS #75 (put a removed sentence back with one click).
- a **German CV by the real AI** with strict names on: the German name rule is a heuristic (DESIGN §3.7).
- Still open from §3 and §4: a run with an Anthropic API key, and the first real Commit & push.

## 10. Iteration 7: one language per application, true sentences kept (T63–T67)

2026-11-29. **Real Claude CLI calls: 2** (two were allowed) — Claude Code CLI 2.1.332, `claude-fable-5-2`, a temp
copy of `../cv_auto_edit` without `.git` and without PDFs (deleted afterwards), hybrid base, real tectonic.
The run went through the app's own routes (`TestClient`, real provider behind a cap that refuses a third
request unsent): a lead "Siemens AG — Werkstudent Data Quality Management (w/m/d)" added by hand, a German
posting **written for this run** in the style of the Siemens ad (SAP, Power BI, Stammdaten, Python, SQL —
the coordinator's posting text is not in the repo), then **Generate** and **Write letter**, both with the
language button on **Auto**. Automatic analysis was off, so nothing else was sent.

| Step | Result |
|---|---|
| Posting stored | `postings.language` = `de` |
| Before generating (`GET /leads/{id}` → `language.choices.auto`) | "German — the posting is German" |
| Call 1 — `cv_draft`, 30 s, `<language>de</language>` | CV **German**, one page; guard ok — one `structure` warning (the AI returned two wordings of one coursework bullet, the better-ranked one was kept); ATS ok, no finding; 0 bullets dropped. Summary: "Masterstudent Information Systems Management an der TU Berlin … Bachelorarbeit zu einem Benchmark von Datenqualitätstools; angewandte Datenanalyse mit Python und SQL …" — no SAP, no Power BI |
| Call 2 — `cover_letter`, 17 s, `<language>de</language>` | letter **German**, 223 words, formal ("Sie"), **0 findings** — no sentence removed, none flagged. It says "aus meinen Werkstudententätigkeiten", "Bei der Flavity GmbH habe ich …", "um 90 % reduziert", "Deutsch und Englisch … Niveau C1"; it does not claim SAP or Power BI |
| AI counter | 2 of 10 used |

**The finding of the coordinator's run is gone:** the same kind of posting on Auto gave an English CV and a German
letter before T63; now both requests carried `de`, decided by the app before either was sent.

What the letter shows about T64 and the name fix: "Bei der Flavity GmbH" and "bei CarOnSale" raised no
`new-capitalised` finding. The model did not write a span of time or a count in this letter, so T64 was checked
on the real bank without a model — `derive(profile, 2026-11-29)`: 37 months since the first date, 31 months of
work, 3 roles (2 working-student), 3 employers, 2 degrees, 2 projects:

| Sentence (checked with `guard.check_text` against the real bank, read only) | Result |
|---|---|
| "Over the last two years I have worked in two working-student roles." | no finding |
| "In den letzten zwei Jahren habe ich in zwei Werkstudententätigkeiten gearbeitet." | no finding |
| "Seit mehr als zwei Jahren arbeite ich neben dem Studium." | no finding |
| "In drei Jahren Studium der Wirtschaftsinformatik habe ich gelernt, Daten zu analysieren." | no finding |
| "I have five years of experience." | `number` error ("five") — removed from a letter |

| What else | How | Result |
|---|---|---|
| Adjacent translations on the real bank (T65) | `bank_coverage` of 11 German keywords, read only | "Prozessmanagement" is now `not_in_bank` — the bank has "process" and "management" only in different places (the false positive §9 listed as covered); Datenanalyse → "data analytics", Datenqualität → "data quality", Projektmanagement → "project management", KI-Agenten → "ai agents", Softwareentwicklung → "software engineering", Automatisierung, Schnittstellen unchanged |
| The language rule against the real server (T63) | `scripts/smoke.py`: a German posting, everything on Auto | CV, letter, answers and prep `de`; "German — the posting is German" before generating; Settings default `en` → "English — your default in Settings"; a comment "Bitte auf Deutsch" → "German — your comment asks for it" |
| The language line in the UI (T63) | `cv-language.png`, `letter-language.png`, `settings-language.png` | the line under Auto / EN / DE; it follows the EN button and a typed comment ("English — your comment asks for it") without a reload; the letter tab's amber line when the CV of the job is in the other language; the Settings card |
| The screenshots missing in §9 (T66) | `prep-unverified.png`, `home-budget-paused.png`, `shortlist-budget-paused.png` | "⚠ Not in your bullet bank: 73%, 4000 — the AI wrote this; say it only if it is true" under the first question only; Today "1 pack is waiting — today's AI budget is used up" with Resume / Don't; Saved "Paused — today's AI budget is used up · 1 pack waiting", one job done, one waiting, none failed |
| "Use this keyword" (T67) | `cv-use-keyword.png` | "+ Sprints" (blue) → the feedback box says "work in: Sprints"; a second click adds nothing; the AI counter did not move |

**Found by reading the new PNGs:** `letter-language.png` showed the finding "“Bei” looks like a name that is in
neither your bullet bank nor the posting" on the fake provider's German letter — a real fault of the name rule
(the capitalised first word of a sentence was taken into "… Initech GmbH"); with strict names on, the true
sentence would have been removed. Fixed with tests (`tests/test_names_sentence_start.py`); the real letter
above was written after the fix. `settings-language.png` was first cut off at the card's title (now centred). `answers.png` said "English — the
posting is neither German nor English" for a two-line English posting: a posting too short to tell now leaves the
choice to the job title, and the sentence says "the posting's language is not clear (too little text, or …)".

Not executed with a real AI — worth a look in the owner's first session:
- **form answers, prep and follow-up by the real AI** on Auto (the two calls went to the CV and the letter; the
  other three go through the same `Deps.language` and are covered by tests and the smoke run with the fake provider).
- a real letter **that states a span of time** ("in den letzten zwei Jahren"): the rule is checked on the real
  bank above, not on a sentence a model wrote. A true sentence that is still removed → IDEAS #78.
- a posting that mixes German and English heavily (IDEAS #79): `detect` then does not decide; a German job title
  decides, else the app writes English and says "the posting's language is not clear".
- Still open from §3 and §4: a run with an Anthropic API key, and the first real Commit & push.

## 11. Iteration 8: from draft to submitted application in one sitting (T69–T73)

2026-11-29. **Real Claude CLI calls: 2** (two were allowed) — Claude Code CLI 2.1.332, `claude-fable-5-2`, a temp
copy of `../cv_auto_edit` without `.git` and without PDFs (deleted afterwards; the real repo was only read),
hybrid base, real tectonic. The run went through the app's own routes (`TestClient`, the real provider behind a
cap that sends one `cv_draft` and one `cover_letter` and refuses everything else unsent): a lead "Siemens AG —
Werkstudent Data Quality Management (w/m/d)", the German posting of §10 with one more line — "Siemens AG,
Nonnendammallee 101, 13629 Berlin" — then **Generate → Save to applications → Write letter → Make PDF → Save next
to the CV → both downloads**, every language button on **Auto**. The script was run once with the fake provider
first (no call) to make sure it would not waste the two.

| Step | Result |
|---|---|
| Before generating | "German — the posting is German" |
| Call 1 — `cv_draft`, 26 s, `<language>de</language>` | CV **German**, one page, ATS ok, 0 bullets dropped. Guard ok after its repairs — and **three things to fix, see below** |
| Save to applications | `hybrid/2026-11_Siemens-AG_Werkstudent-Data-Quality-Management/` with `cv.tex`, `cv.pdf`, `job.md` and **`Aicha_Ghassen_CV_Siemens.pdf`** (the name of the CV's header, the company without "AG"); `letter: null` — no letter yet |
| Before the letter (`GET /leads/{id}`) | `language.documents.auto` = "German — **like your CV for this job**" (T70); `upload` = `Aicha_Ghassen_CV_Siemens.pdf`, `Aicha_Ghassen_Anschreiben_Siemens.pdf`, recipient `Siemens AG / Nonnendammallee 101 / 13629 Berlin` — **the address was read from the posting** |
| Call 2 — `cover_letter`, 16 s, `<language>de</language>` | letter **German**, 223 words, formal, **0 findings** — nothing removed, so nothing to put back. "Als Werkstudent bei der Flavity GmbH …", "um 90 % reduziert", "Aktuell baue ich bei CarOnSale KI-Agenten …", "Deutsch und Englisch … C1-Niveau"; no SAP, no Power BI |
| Make PDF (tectonic, no AI) | **1 page**, layout **11 pt** (the first), read-back **ok — 12 of 12 lines** found in the PDF's text, no finding |
| Save next to the CV | the folder holds `Aicha_Ghassen_Anschreiben_Siemens.pdf`, `Aicha_Ghassen_CV_Siemens.pdf`, `cover_letter.md`, `cover_letter.tex`, `cv.pdf`, `cv.tex`, `job.md` |
| Downloads | `attachment; filename="Aicha_Ghassen_Anschreiben_Siemens.pdf"` · `attachment; filename="Aicha_Ghassen_CV_Siemens.pdf"` |
| Requests | 2 sent (`cv_draft`, `cover_letter`); `cv_repair` and `cv_rationale` refused unsent by the cap (they count against the app's own budget: 4 of 10) |

**The letter PDF, rendered to a PNG (`pdftoppm`) and read:** the CV's header at the top — name in bold capitals,
address, phone and e-mail, LinkedIn – GitHub, centred, a rule under it; the recipient block left ("Siemens AG /
Nonnendammallee 101 / 13629 Berlin"); "Berlin, 29. November 2026" right; the subject in bold, "Bewerbung als
Werkstudent Data Quality Management" (no "(w/m/d)"); greeting, four paragraphs ragged right in the CV's font at
11 pt, "Mit freundlichen Grüßen", room for a signature, the name. Umlauts and ß are right everywhere ("für",
"Datenqualität", "anknüpft", "Geschäft", "außerdem", "abteilungsübergreifend", "Grüßen"), "90 %" and "50 %" are
printed, the page is a little more than half full, nothing touches a margin. `pdftotext` gives the same lines in
the same order, the name first.

**Found in the real CV and fixed (each with tests, in its own commit):**

| Finding of call 1 | Cause | Fix |
|---|---|---|
| `new-capitalised` warning: “Praktische” looks like a name | The summary said "… Benchmarking von Datenqualitäts-Tools. Praktische Erfahrung mit …": the run of capitalised words after "von" went on past the full stop. With strict names on, a true summary would have been reverted. | `guard.named` ends a run at the end of its sentence (a dot after "Dr.", "Inc.", an initial ends nothing); the first part of a hyphenated compound with a linking s is an ordinary noun |
| `seniority` error on "Leitung", bullet **reverted**, then `language` warning: one English bullet in the German CV | The Bank says "Initiated and led a multidisciplinary student team …"; the German "… Leitung eines … Teams" was called a rank the Bank does not state. | "Leitung" passes where its source says led / leading / headed / geleitet; "Teamleiter", "leitende" and a "Leitung" without a "led" stay errors. Checked on the copy of the real bank without a model: the German bullet has no `seniority` finding |
| (found while checking that fix) “Aufbau” looks like a name in "beim Aufbau einer Web-App" | "beim" stands before a company and before an activity | Aufbau, Ausbau, Umstieg, Entwurf, Wechsel … are ordinary nouns |

The saved real CV of this run was made **before** these fixes: it has the English bullet. No third call was made
to show the fixed run — the owner's first German CV will.

| What else | How | Result |
|---|---|---|
| The letter PDF against the real server (T69) | `scripts/smoke.py`, real tectonic, fake provider | `Example_Alex_Cover_Letter_Mueller_Soehne.pdf`: 1 page, 11 pt, starts with the CV's header, today's date, "Application for Werkstudent KI/Agenten", 9/9 lines read back; `Example_Alex_CV_Mueller_Soehne.pdf` is byte for byte `cv.pdf`; the folder holds exactly the seven files; a recipient line `\input{/etc/passwd} [x] 100% #1` is printed as those characters |
| Hostile text in a real compile (T69) | `tests/test_letterpdf.py` (`tectonic` marker) | `\input{/etc/passwd}`, `$$ x^2_1 $$`, `100% & more # tags_here`, a line starting with `[2em]` and one with `*` are printed as written; no file is read; one page |
| A long letter (T69) | the same file, ~520 words through real tectonic | not the first layout: set smaller, one page — or the last layout and "2 pages" |
| The letter tab (T69, T73) | `letter-removed.png`, `letter-put-back.png`, `letter.png`, `letter-pdf.png` | "Put back" under each removed sentence; after the click the sentence is in its paragraph and the finding says "You put this sentence back — check it before you send the letter"; the PDF panel: Recipient, Make PDF again, "1 page ✓ · text readable ✓", the two file names as links, Download both, the page |
| The letter pages themselves (T69) | `letter-page.png` (English), `letter-page-de.png` (German: "Königstraße", "großem", "fließend", „Qualität“, "50 %") | one A4 page each, white paper, header of the CV, the right date and subject per language |
| A letter follows its CV (T70) | smoke: a German CV, then Settings default `en` | "German — like your CV for this job"; the letter is written in German against the default; `letter-language.png` shows the amber line only after the EN button |
| Coverage as printed (T72) | smoke: the German CV of a posting with "Stichworte: Daten, Sprachen, Deutsch, Python, Lagerverwaltung" | Keywords tab and ATS check agree on all 5 keywords; "Daten", "Sprachen", "Deutsch" are `in_cv` / `found` as written, not "≈" |
| Prep advice (T71) | smoke and `prep-unverified.png` | "73%", "4000" listed; "in a few sentences" and the like are not |
| The publish dialog | `publish-dialog.png` | "These 5 files": the upload name of the CV beside `cv.pdf`, `cv.tex`, `job.md` and `tracker.md` |

**Found by reading the new PNGs:** the first `letter.png` was taken scrolled down (the script now scrolls up);
the recipient box showed three of four lines (now four); the file names stood in the publish dialog's code-box
style (a class name the two shared); three green buttons at once (now "Make PDF" is the green one until there is a
PDF, then "Download both").

Not executed — worth a look in the owner's first session:
- **"Download both" in a real browser**: two downloads from one click; Chrome asks once whether the page may
  download several files. The two links beside the button are the fallback.
- **The real CV after the three fixes** (no call left): a German CV whose bullets are all German.
- **A real letter that loses a sentence** and gets it back with "Put back": the real letter had no finding; the
  button is covered by tests, the smoke run and the two screenshots with the fake provider's invented sentence.
- **An English letter by the real AI** and a letter long enough to need the 10.5 pt layout.
- **The PDFs stay on this Mac**: the real CV repo's `.gitignore` has `*.pdf` (read, not changed — no PDF is
  tracked there), so Commit & push takes `cv.tex`, `cover_letter.tex`, `cover_letter.md` and `job.md`; the two
  upload PDFs, like `cv.pdf`, are in the folder but not in git. Overleaf compiles `cover_letter.tex` like `cv.tex`.
- Still open from §3 and §4: a run with an Anthropic API key, and the first real Commit & push.

## 12. Iteration 9: strict but not paranoid (T75–T79)

2026-11-29. The fact check grew through three reviews. This section measures what it does to **true**
sentences, and records one real run for a job type that had never been run: business / consulting.

### 12.1 False-positive audit (T75) — `tests/test_true_facts_corpus.py`

**The corpus.** A Bank that is the owner's real one in every fact the rules read — the dates (M.Sc. since
Oct 2026, B.Sc. Oct 2023 – Sep 2026, three work entries since Apr 2024, two of them working-student roles),
the degrees, every tool and number, the four languages (Arabic native; German, English, French C1), the
thesis, the two projects — in `tests/fixtures/real_bank/`, copied **once by hand** with the person and the
two company names replaced by names of the same shape. No test reads `../cv_auto_edit`. Against it:
**170 true sentences** (85 English, 85 German) that a good letter or form answer says — "I am fluent in
French, German and English", "Ich spreche Französisch auf C1-Niveau", "Since November 2025 …", "two
working-student roles", "I initiated and led a multidisciplinary student team", "built AI agents with Claude
Code", the thesis on data quality tools, "more than two years of practical experience", "bei drei
Arbeitgebern" … — and **42 false ones** ("five years of experience", "fluent in Spanish", "senior", "75 %",
Terraform, "PhD", "with distinction", "three working-student roles", "over a decade", "C2 level", "As
discussed on the phone", "Teamleiter", "mit Auszeichnung", "verdoppelt" …). Each sentence goes through what a
sentence of a letter goes through: `check_text` with the letter's allowances (company, job title, posting,
the user's comment where the sentence needs one) plus `earlier_contact`. An **error** removes the sentence; a
warning keeps it.

| | Before (`bab0ca1`) | After |
|---|---|---|
| True sentences kept | **159 / 170** (93.5 %) — 11 removed | **170 / 170** |
| True sentences kept, strict names on | 154 / 170 | 170 / 170 |
| True sentences with a warning (kept) | 7 | 2 |
| False sentences removed (recall) | 40 / 42 (95.2 %) | 40 / 42 (95.2 %) |
| False sentences removed, strict names on | 41 / 42 | 41 / 42 |
| **Precision of a removal** (removed false ÷ all removed) | 40 / 51 = **78.4 %** | 40 / 40 = **100 %** |

The numbers of the right column are asserted by `test_the_numbers_of_verification_12`; the left column was
measured by running the same corpus against the code of `bab0ca1`.

**The 11 true sentences that were removed, and the rule that removed them:**

| True sentence | Rule that fired | Fix (the false neighbour stays an error) |
|---|---|---|
| "I speak four languages: Arabic, German, English and French." / "Ich spreche vier Sprachen …" | `number`: "four" is in no bullet | the count of the skills list's languages is a derived fact, like roles and employers (`cv.derived`: `languages`, `foreign_languages`); "five languages", "vier Fremdsprachen" stay errors |
| "I am in my 1st semester of the M.Sc. …" / "Ich bin im 1. Semester des Masterstudiengangs …" | `number` "1" (and `term` "1st") | the semester a degree's dates give is derived, per degree; "1st" is no technology. "2nd semester of my Master's", "7. Semester … Bachelor" stay errors |
| "Two things draw me to this role: …" / "Zwei Dinge reizen mich an dieser Stelle …" | `number` "two" | a count of what the sentence itself lists (2–4; things, reasons, aspects, sides … / Dinge, Gründe, Aspekte …) is no fact. "two clients", "three points", "nine reasons" stay errors |
| "As my CV shows, I have worked at the interface between business and IT." (also the German one, and "IT consulting") | `term`: "CV", "IT" are capitals the Bank does not have | everyday abbreviations (IT, CV, EU, USA, UK, OK, PS, KMU, SME, B2B, B2C, DACH) are no technology — in free text only; a CV bullet keeps the strict rule (a test pins that); "SAP" stays an error |
| "Als Projektleiter an der TU Berlin habe ich ein multidisziplinäres Team koordiniert." | `seniority`: "…leiter" | "Projektleiter(in)" is what a German text calls the Bank's "Project Manager"; "Abteilungsleiter", "Teamleiter" stay errors, and without a "Project Manager" in the Bank so does "Projektleiter" |
| "Erste Führungserfahrung habe ich durch die Leitung eines studentischen Teams gesammelt." | `seniority`: "Führungs…" | "Führungserfahrung" is what "led / managed a … team" gives (English "leadership experience" never was a finding); "Führungskraft" stays an error |

**New from the other side.** "I am in the third semester of my Master's programme" (begun in October) was not
seen at all — an ordinal word is no number for the guard. It is an error now (`derived.semesters_beyond`).

**Warnings that went away** (they were errors with strict names on — 5 more true sentences lost there):
"für Datenanalysen", "für Zahlen", "Für Ihre Mandanten", "von Wirtschaft und Informatik", "bei Analysen,
Präsentationen und Workshops" were "names nobody named"; they are ordinary nouns now (a few more nouns, and the
ending -ik).

**The two warnings that are left**, both kept on purpose: "I took the lead in coordinating sprints" ("lead"
can read as a rank) and "I have hands-on experience with LLM applications and prompting" (the Bank has LLM only
in the skills list and in "interested in").

**Known misses** (false, not removed — listed in the test as `KNOWN_MISSES` so the 40 / 42 is honest):
1. "Ich habe bei Siemens und Bosch gearbeitet." — a plain name is a *warning* unless **Strict names** is on
   (T60's decision; with it on: 41 / 42). Making every unknown name an error by default is the paranoia this
   iteration is against: it cost five true German sentences of this corpus before the nouns were added.
2. "Als Projektleiter bei CarOnDeal habe ich ein Team geführt." — true of another employer of the Bank. This is
   the **price of a fix above**: free text has no source bullet to compare with. (A LinkedIn role text has
   one — there the same kind of slip *is* caught, T79.)

**Limits of this number.** The corpus is 212 sentences written by the author of the rules, about one Bank.
100 % precision on it means "none of the constructions I could think of, and none the real runs produced, is
removed" — not that no true sentence ever will be. The real run below found one the corpus did not have.

### 12.2 One real run for a business / consulting job

**Real Claude CLI calls: 2** (two were allowed) — Claude Code CLI, `claude-fable-5-2`, a temp copy of
`../cv_auto_edit` without `.git` and without PDFs (in the session's scratch folder, deleted afterwards; the
real repo was only read), **business** base, real tectonic, through the app's own routes (`TestClient`, the
real provider behind a cap that sends one `cv_draft` and one `cover_letter` and refuses everything else
unsent). The script ran once with the fake provider first. The posting was **written for the run**: an
English ad of a made-up consultancy, "Working Student Business Consulting – Process & Digital Transformation
(m/f/d)", 16–20 h, ERP / CRM / AI assistants, Excel, PowerPoint, SQL, BPMN, SAP S/4HANA, Microsoft Dynamics,
"further languages (e.g. French) are welcome", contact "Ms. Laura Brandt" — kept as
`tests/fixtures/postings/business_consulting_en.txt`. Lead → posting → **Generate → Save to applications →
Write letter → Make PDF → Save next to the CV**, every language button on Auto.

| Step | Result |
|---|---|
| Before generating | "English — the posting is English" |
| Call 1 — `cv_draft`, 22 s | CV **English**, one page (48 / 48 lines read back, ATS ok), 13 bullets, 0 dropped, guard ok, **no error, nothing reverted**. Summary and skills are the business base's; the AI led with the Odoo migration and the ERP standardisation, swapped the cloud coursework for "Applied Data Analytics and Machine Learning using SQL and Python", dropped the bug-fixing bullets, kept French and Arabic visible "for their France and North Africa projects". Its rationale lists what it left out because the Bank does not have it: Excel, PowerPoint, BPMN, SAP, Microsoft Dynamics. **One `structure` finding — see below** |
| Save | `business/2026-11_Brightline-Advisory-GmbH_Working-Student-Business-Consulting/` with `Aicha_Ghassen_CV_Brightline_Advisory.pdf` |
| Call 2 — `cover_letter`, 12 s | letter **English** (like the CV), "Dear Ms. Brandt," (the posting names her), 4 paragraphs, 262 words as written (238 after the removal). True and kept: "from inside two companies", "reduced manual data entry by 90%", "migration from Odoo 16 to Odoo 18", "reduced manual effort by 50%", "I speak German, English and French at C1 level and Arabic as my native language". No Excel, no SAP, no "consulting experience". **One sentence removed — see below**; one `experience` warning |
| Make PDF | 1 page, 11 pt, 10 / 10 lines read back, no margin finding; rendered to a PNG and read: the CV's header, "Brightline Advisory GmbH", "Berlin, 29 November 2026", the subject in bold over two lines, "Dear Ms. Brandt,", ragged right, room for a signature, the name |
| Folder | `Aicha_Ghassen_CV_Brightline_Advisory.pdf`, `Aicha_Ghassen_Cover_Letter_Brightline_Advisory.pdf`, `cover_letter.md`, `cover_letter.tex`, `cv.pdf`, `cv.tex`, `job.md` |
| Requests | 2 sent; nothing else was asked for (no repair was needed) |

**Found and fixed (tests in `tests/test_real_run_business.py`, one commit):**

| Finding | Cause | Fix |
|---|---|---|
| **Letter: a true sentence was removed** — "Brightline Advisory redesigns core processes for mid-sized companies and introduces the systems behind them: ERP, CRM and AI assistants in operations and customer service." (`term`: CRM) | The sentence is about the **employer**, in the posting's own words; the term rule asked whether the *candidate's* Bank has CRM. The letter went out 24 words shorter and without its "why this company" sentence. | `check_text(employer=…)`: a tool the posting names is no `term` (and its digits no `number` — "S/4HANA") where the sentence speaks of the company or of "you / Sie" before it, not of "I / ich" before it, and no word says whose skill it is ("hands-on", "experience", "Kenntnisse"). "I have introduced CRM systems", "Hands-on CRM experience is what I would bring", "At Flavora I worked with SAP S/4HANA", a tool the posting does not name: errors as before. Used by letters, edited letters and form answers. |
| **CV: the Bank wording the AI chose was swapped out** — it took "Managed a multidisciplinary student team across planning, system design, implementation, and milestone tracking" for the consulting job (and said so in its rationale); `normalise` put "Initiated and led … (React-based UIX framework, Node.js, PostgreSQL)" back as "more informative". | `informativeness` counts every capitalised term as concrete — three tools the posting does not ask for outweighed the wording that fits. | In a **business** CV a tool's name counts only when the posting has it; numbers always count. Technical and hybrid CVs are unchanged (T28's real run was the same pair for an AI job, and its test still passes). |

Both were re-checked offline on the saved answers of the run (no third call): the letter keeps all its
sentences (0 removed), the AI's bullet stays.

**Kept as it is:** the `experience` warning on "I use SQL and Python for data analysis." The sentence stands in
the paragraph about the current job; the Bank has both only in a bullet of the studies. It is kept and marked
"read it before you send it" — that is what a warning is for.

### 12.3 What else was checked

| What | How | Result |
|---|---|---|
| The letter's margin (T76, REVIEW I3-11) | real tectonic: `tests/test_letterpdf.py` (marker), `scripts/smoke.py`, `letter-margin.png` | a 140-character link sticks 327 pt out → one `margin` finding naming it, "a line runs out of the margin — see below" beside "1 page ✓"; the usual letter has none. A German compound of 136 letters is hyphenated by TeX itself and stays inside (so the finding is about links and ids) |
| A referral nobody stated (T77, REVIEW I3-10) | `tests/test_referral.py` | "Your colleague Anna Weber recommended this position to me", "auf Empfehlung von Herrn Müller" removed unless the comment speaks of it. Deliberately **not** in the rule: "encouraged me to apply", "hat mich aufmerksam gemacht" — the first version removed "my results encouraged me to apply" and "Ihre Stellenanzeige hat mich aufmerksam gemacht" |
| Show in Finder (T78) | `tests/test_reveal.py` (28), smoke, `cv-saved.png`, `letter.png` | `["open", "-R", "<abs path>"]`, one argument whatever the name contains; `../..`, `/etc`, a symlinked file or folder, a missing file, `tracker.md`, a path outside `application_cvs/<category>/<folder>` → 400 / 404 and nothing run. **Tests, smoke and screenshots never open Finder** (`RecordingReveal`, `JOBHUNT_NO_REVEAL=1`) |
| LinkedIn kit (T79) | `tests/test_linkedin.py` (26), smoke, `linkedin.png`, `linkedin-findings.png`, `linkedin-narrow.png` | a kit of the Bank's own sentences has no finding; "8 years", "Kubernetes at Siemens", "fluent in French" (fixture Bank: no French) are removed from About; "90 %" and "Odoo" in the *other* employer's role text are `attribution` errors; an unknown role and a new skill are dropped; headline 220, About 2 600 |
| A false positive found by T79's fake kit | `test_the_banks_own_summary_has_no_finding_at_all` | "Interested in LLM applications … for real business **use cases**" was flagged as experience with LLM ("use"); a sentence of the Bank's own summary ("Experienced in … working with APIs") was flagged for a skills-list word. Both fixed |
| The budget and a failing provider (REVIEW I3-12) | `tests/test_budget.py` | a CLI that ran and failed, and a 5xx, stay counted; a missing CLI is given back |

**Found by reading the new PNGs:** `linkedin.png` showed the About text selected (headless Chrome has no
clipboard, so the Copy button's fallback selected it — the script clears the selection now; in a real browser
the text is copied and a toast says so). Nothing else: counts beside each tag, Copy buttons right, the
findings list under the skills, "Show in Finder" as a small button after the path, the margin finding in amber
above the page.

Not executed — worth a look in the owner's first session:
- **"Show in Finder" on this Mac.** Every test records the command instead of running it. The first real click
  should open a Finder window with `Aicha_Ghassen_CV_<Company>.pdf` selected.
- **A real LinkedIn kit.** No call was left for it. The checks are covered with scripted answers; how good the
  real About text is, and how often the stricter role rule removes a sentence, is unknown.
- **Copy in a real browser** (the clipboard is not available to the headless one).
- **A German business letter by the real AI** — the real German run of §11 was a data role.
- Still open from §3 and §4: a run with an Anthropic API key, and the first real Commit & push.

## 13. Iteration 10: the first real session — the user guide walked literally (T81–T87)

2026-11-29. No real AI call in this iteration (the fake provider throughout; **Test connection** was not pressed:
it is a real request).

**How.** `docs/USER_GUIDE.md` §1–§10, in order, as somebody who has never seen the app: the real server
(`./run.sh`) on a temp data dir and home, a temp **copy** of `../cv_auto_edit` (475 leads, 25 bullets; `.git`
left out, a new repository with a bare remote inside the temp dir, so the push went nowhere), headless Chrome
through `scripts/_chrome.py`, elements found by the label the guide names. §1–§2 on a server without an AI,
§3–§10 with the fake provider. 40 screenshots, each one looked at (`data/screens/walkthrough/`, gitignored).

**What it found.** 18 findings — 2 high, 7 medium, 9 low — in `docs/UX_WALKTHROUGH.md`. The two high ones were
both about being told something false or paying without noticing: the drawer showed stale state after an action
on another tab ("no posting text" after a posting was saved; "☐ Cover letter written" after the letter was
written, made a PDF and saved), and Apply pack on a job without a posting spent three requests on its title
without a question.

**What was changed.** T81–T87, one commit each (+ two follow-ups found by the scripts and by the second walk):
13 findings fixed, 5 low ones are ideas #105–#108, #113. Every fixed finding is a check of
`scripts/screenshot.py` → `first_session` (its own server; 9 new PNGs, all read).

**The second walk** (same set-up, after the fixes) — the path of the guide end to end:

| Step | Before | After |
|---|---|---|
| Home, first day | "nothing waiting … no lead is new since 2026-11-29" | "your first day — start with these": 8 leads, **Seen — clear the list** |
| Make CV on a saved job without a posting | CV tab, "No posting yet" | Posting tab; "This job is saved, so storing its posting starts a fit analysis by itself — one AI request" |
| Apply pack without a posting (LinkedIn + Arbeitsagentur links, fetching off) | 3 requests, title only, no question | 0 requests; "Could not read the posting (tried www.arbeitsagentur.de; LinkedIn does not allow automated reading) … Paste the posting / Use the title only" |
| After Save posting | nothing | **Next: make the CV →** |
| CV tab after the posting | "the job title is German (no posting text…)" | "German — the posting is German" |
| Make CV box after a pack | "1 of 40" (sidebar: 4) | "4 of 40", as the sidebar |
| After Save to applications | "saved ✓" | "✓ v1 is saved · 4 steps left on the checklist — Cover letter · Next: apply — checklist → · Commit & push…" |
| Checklist after the letter | "☐ Cover letter written [Write letter]" | "✓ Cover letter written · saved next to the CV" |
| Checklist → Commit & push | a link to the CV tab | the dialog: 5 files, "pushed to <the repository>" |
| Sidebar | "Imported 4 min ago · 0 new" | "Sync · just now · 0 new" |

The first second walk found that the fix for the pack was not enough for the job that had been walked: its second
link (a job board) made it "fetchable", so no question was asked and the three requests were spent again. The page
now fetches first and asks when that fails (the T82 follow-up commit).

**The repository rename.** `git -C ../cv_auto_edit remote -v` (read only) shows `https://github.com/ghassena94/jobHunt.git`
for fetch and push — the local copy already points at the new name. The app reads that address and shows it
(`gitrepo.shown_remote`, no network). Not verified, and not verifiable without the owner: that Overleaf's GitHub
link follows the rename (§4 stays open and now includes "re-link Overleaf if the pull fails").

**Still open after this iteration:** §3 (API key) and §4 (first real push, Overleaf pull) — unchanged; Test
connection with the real CLI through the new "chosen — not tested yet" badge (the offline test uses the fake
`claude`); a real fetch of a job page through `postingFirst` (the harness switches fetching off — the route
itself is §2).


## 14. Iteration 11: any user connects their own Overleaf CV (T89–T97)

2026-11-29. Rules of the iteration: no push to any remote, no network in tests, `../jobHunt` read-only, at most
two real Claude CLI calls — on temp copies.

**What was verified, and how.**

| Claim | How it was checked |
|---|---|
| The owner's setup needs no migration | Read-only, with the real `~/.jobhunt/config.json` (no `workspace`, no `cv_repo`): `Workspaces.status()` → `local`, `ready`, folder `…/JobHunting/jobHunt`; `load_profile` reads 25 bullets / 7 entries for each category. The running app answers `GET /api/workspace` the same. `git -C ../jobHunt status` is clean; no file there was written. |
| The token reaches the server and nothing else | `tests/test_git_token.py` against a git HTTP server on 127.0.0.1 that demands Basic auth (`git http-backend`): clone, pull, commit, push with the token; the server saw `git:<token>`; the token is in no argv, no file of the clone, not in `git config --list`; a helper of the user's git config (`store`) is not called; a wrong / missing token gives the Overleaf sentence and leaves no folder. |
| The Keychain adapter works on a real Mac | Once, by hand: `security -i` ← `add-generic-password -U -s jobhunt-selftest -a probe -w <dummy>`, read back with `find-generic-password -w`, deleted, read again → "could not be found". A dummy value under a test service name; the entry is gone. Everything automated uses `tests/fake_bin/security`. |
| Connect → import → CV → push, end to end | `scripts/smoke.py` (new last part, a fresh install; Overleaf = a bare repository on `master` holding the moderncv fixture): checked, cloned into `data/workspace/`, read without AI, an invented bullet refused, bank written, **a CV made with the real tectonic (1 page, fact check ok)**, saved, pushed — the log of the "Overleaf project" has both commits. The token is in `home/config.json` (0600) and in no other file of the temp tree, no log line, no API answer. |
| The wizard as a user sees it | `scripts/screenshot.py` (`--connect` for these alone): `connect-1-choose` … `connect-9-docx-added`, ten PNGs, each one read. A new install lands on the wizard; connecting without a token is explained; **Test the connection** saves nothing; the token is a password field and afterwards only `olp_…1234`; the added words "Led team 40 Rust" are marked and the write refused; after the edit the bank is written and pushed; Home then says "6 bullets in your bank"; Settings → CV workspace names Overleaf, the token hint, **Change source**. A Word file goes through the (fake) AI once and what it added is listed. |
| An imported CV compiles with any class | `tectonic` on the bank written from the moderncv fixture — with the bundled `resume.cls` and with a copy of the owner's own class: 1 page each, the degree without bullets printed as a heading. Before the follow-up of T94 this failed with "perhaps a missing \item". |

**The two real calls** (Claude CLI, `claude-fable-5-2`, effort low; a wrapper refused a third call; temp copies in
the session's scratch folder, nothing written to a repository):

| Source | Read as | Seconds | Proposal | added | not word for word | left out |
|---|---|---|---|---|---|---|
| `tests/fixtures/import/article.tex` (plain `article`, its own `\entry` macro) | LaTeX · article, 781 characters | 6 | 2 work + 1 education entries, 3 bullets, 2 skill groups, 4 contact items, the summary | 0 | 0 | 0 |
| a copy of the owner's `main.pdf` (the CV as Overleaf prints it) | PDF, 3 185 characters | 15 | 7 entries (2 education, 3 work, 2 projects), 14 bullets, 6 skill groups, 5 contact items, the summary | 0 | 0 | 0 |

The PDF import gives exactly the 7 entries and 14 bullets the owner's `main.tex` has — titles, dates, employers
and places in the right fields. Both proposals were written with `write_bank`, load as a Profile, and compile.
Two things to know: the bank from the PDF fills **two pages** with the bundled class (the owner's own class and
spacing fit one) — a base CV is a starting point and Tighten brings a tailored CV to one page; and bold is lost
(a PDF has none to read; IDEAS #117).

**Not verified — the owner's to do.**
- **The real `git.overleaf.com`.** No test or script contacted it. First real use: Settings → CV workspace →
  Change source → Overleaf, with a project that is *not* the CV (a scratch project) first if you want to see
  it work before trusting it. What can differ from the stand-in: Overleaf's exact error text for a plan without
  Git access (the app matches "403", "Authentication failed", "could not read Username").
- **The Keychain through the app.** The adapter was proven with a dummy entry by hand and with the stand-in
  binary in tests; the first real token is stored when the owner connects. `security find-generic-password -s
  JobHunt` shows it is there; **Forget token** deletes it.
- **A real moderncv / Awesome-CV file of somebody else.** The fixtures are synthetic and follow the classes'
  documented macros; a CV with home-made macros falls back to "needs the AI", which is the safe side.

**Numbers.** 1 834 tests (1 701 before; +133: workspace 29, secrets 13, git token 16, connect 12, source 23,
bank 27, import routes 10, compiler 2, setup 1), about 85 s. Smoke green, 93 PNGs (10 new).

## 15. Iteration 12: a comment that is carried out, or said to be not (T99–T107)

2026-11-29. Rules of the iteration: the owner's Anthropic API key is not spent; at most three real requests,
through the Claude CLI, on a temp copy; `../jobHunt`, `data/jobhunt.db` and `~/.jobhunt` are read at most
(the database read-only, for the comments and the posting of lead 3); nothing is pushed.

**Where it came from.** `data/jobhunt.db`, lead 3 (Siemens, "Data Quality Management"), CV runs 1–6, read with
`sqlite3 -readonly`. Run 3 asked for short link texts → "part of the CV header, which I cannot edit from
here". Run 4 asked to drop "AI" from "AI Projects" and to add the thesis pipeline → both refused. Run 5
repeated it ("I have told you explicitly …") → the pipeline was folded into the thesis bullet, and **both
project entries were deleted** (`cv_versions.draft` of v5 has no `projects-…` entry; v4 had one, v2 two).
The refusals were all in `draft.rationale`. Run 1 is German (`language='auto'`, a German posting).

**What was verified, and how.**

| Claim | How it was checked |
|---|---|
| The exact session now comes out right | `tests/test_real_run_siemens.py`: runs 3, 4, 5 with the comments copied character for character, the fake provider, over HTTP. Link texts "LinkedIn" / "GitHub" with the `\href` addresses unchanged; `\begin{rSection}{Projects}` with both project entries in runs 4 **and 5**; the pipeline fact proposed for the bank (`in_bank: false`, `used: true`), in the tex, `from_comment` in the change report, guard ok; `not_done` is `[]` in runs 4 and 5 and holds only the web search in run 3; run 5's prompt carries the first comment, all three feedbacks, the layout as printed and the fact of run 4. |
| The app, not the AI, changes the page | `tests/test_layout.py` (16) and `tests/test_comment_requests.py`: a label with `\input{…}`, braces or `$` is refused, what passes is escaped; "Senior Engineer at Google" as a link text is refused; the mail address cannot be relabelled; a rename to a title with a number or a brace is refused; `render_cv` without a layout is byte-identical to before. |
| A rename never costs entries | `test_a_rename_never_costs_the_entries_of_the_section`: the answer of run 5 (rename requested, both projects deleted) → both entries back, a `structure` / `repaired` finding says why; without a rename request the AI may still leave the section out. |
| A fact of the comment is checked, not trusted | Same file: the pipeline bullet passes; "… on Kubernetes", "… for 40 datasets", "As senior researcher, …", "… award-winning research" are refused with the word named and are not in the CV; nothing can be proposed without a comment; an entry the bank does not have is refused; the comment's typos ("exteneded", "bechmark") may be corrected. |
| The bank is written on the click only | `tests/test_api_layout_bank.py` (24): a CV run leaves `master_cv.tex` byte-identical; `/bank/bullets/preview` returns the diff and leaves it byte-identical; `/bank/bullets` adds exactly one line, before `% --- alternatives ---`; `\input{/etc/passwd}` typed into the bullet arrives as `\textbackslash{}input\{…\}` and reads back as the same text; duplicate / unknown entry / two lines / 301 characters → refused, file untouched. Against a real git repository with a bare remote: the next Commit & push lists and pushes `master_cv.tex`; an edit by hand afterwards is not listed. |
| It works with the real typesetter | `scripts/smoke.py` (new last part, also alone: `--requests`): the same session with tectonic — the PDF's text has "LinkedIn" and not the address, still has the mail address, **ATS-readable**; one page with the added bullet; the bank parses with 24 bullets after the addition and is pushed to the bare remote; a layout version costs no AI request; a German CV with the Settings default prints "Projekte" and says "German — the posting is German". |
| The UI says it | `scripts/screenshot.py` (also alone: `--requests`), 8 new PNGs, each read: `requests-not-done` (the yellow box above the rationale — checked: its border is `rgba(255, 210, 74, …)` and it stands above `.rationale` — with *Why*, *What you can do*, **Add to bank…**; green "Changed by the app"), `requests-proposed` (blue "New from your comment", *from your comment* in What changed), `requests-cv-page` (the PDF itself: "LinkedIn – GitHub", "PROJECTS", the new bullet under the B.Sc.), `requests-bank-edit` / `requests-bank-diff` (the file is byte-identical until the second click), `requests-layout-panel`, `requests-language-why`, `requests-settings-layout`. |
| Old data still reads | A version with `layout` / `outcome` NULL reads as "nothing changed, nothing to tell"; a database at migration 8 is migrated (`test_the_store_migrates_a_database_of_the_version_before`). The real database is at `user_version` 8 and was **not** opened by the new code. |

**The three real requests** (Claude CLI, `claude-fable-5-2`, the owner's subscription; a wrapper refuses a
fourth; a copy of `../jobHunt` without `.git` in the session's scratch folder; real tectonic). One CV for the
Siemens posting with the comments of runs 2, 3 and 4 as one comment — everything the session asked for, at once.

| Run | Requests | What came back | What the app made of it |
|---|---|---|---|
| A | `cv_draft`, `cv_repair` | `layout_requests`: linkedin → "LinkedIn", github → "GitHub", "AI Projects" → "Projects". `proposed_bank_bullets`: "Extended the **REIN benchmark** of data cleaning tools and built an **end-to-end data quality and management pipeline** to test data cleaning on downstream machine learning algorithms." (the typos of the comment corrected, nothing added — accepted). `not_done`: one item, kind `bank`: "Search for and add other projects that suit the position better — the bank holds only the two OpenClaw projects…". Both projects kept. | Header `\href{https://www.linkedin.com/in/…}{LinkedIn} -- \href{https://github.com/…}{GitHub}`, section "Projects", 1 page, guard ok, ATS-readable. **Two faults found:** (1) the stated bullet was *removed* — `normalise` took it for another wording of the thesis bullet ("benchmark of data … tools", REIN) while the rationale said it was added; (2) the repair request was spent on "bachelor's" in the summary, which the bank states as "B.Sc.". |
| B (after both fixes) | `cv_draft` | The same three layout requests, the same single `not_done`. This time the model proposed only what the thesis bullet does not already say: "Built an **end-to-end data quality and management pipeline** to test data cleaning on downstream machine learning algorithms." | Accepted, **in the CV** under the B.Sc. beside the thesis bullet, `from_comment: true`, `used: true`; no finding at all, so no repair request; 1 page (one bullet dropped to fit), ATS-readable. The rationale: "The header links now read LinkedIn and GitHub, the section is called Projects, and both projects stay." |

Both faults have tests (`test_a_fact_of_the_comment_is_not_dropped_as_another_wording_of_a_bank_bullet`,
`test_the_bachelors_thesis_of_someone_with_a_bsc_is_not_a_new_degree`) that failed before the fix. Compared
with the session in the database: five requests, one done → five requests, four done and the fifth (the web
search) said in yellow with its reason.

**Not verified — the owner's to do.**
- **The Anthropic API adapter with the new schema.** By the rule of the iteration no request went through the
  API key. The adapter sends `strict_schema(CvDraft)` as before; the schema is tested
  (`test_the_requests_of_a_cv_draft_are_structured_data_in_the_schema_every_adapter_sends`) and the CLI
  accepted it. The first real API run will show whether the API's structured output accepts three more
  array properties — if a run fails with `provider_bad_request`, that is where to look.
- **The first "Add to bank" on the real `master_cv.tex`.** Tested on the fixture, on a copy of the real file's
  format (the smoke test's fixture has the same dialect), never on the file itself. The diff in the dialog is
  the check: one `+` line. `git -C ../jobHunt diff master_cv.tex` shows the same afterwards.
- **The real database's migration** happens when the owner starts the app the next time (two `ALTER TABLE …
  ADD COLUMN` on `cv_versions`; versions 1–6 of lead 3 then read as "nothing to tell").
- **A German comment that states a fact.** The proposed bullet is then German (the comment's words); the bank
  is English. The dialog is where it is translated (IDEAS #128).

**Known limits.**
- A fact folded into an existing bullet in ordinary words (what run 5 did) cannot be told from a rewording by
  a deterministic check. It is marked (`comment-fact`, "from your comment") when at least two content words
  of the comment are new to the bullet and its entry; the prompt asks for the one door.
- "Add to bank" adds a bullet to an entry the bank has. The model asked twice for "a thesis project entry of
  its own" — that is still an edit of `master_cv.tex` by hand (IDEAS #123).
- A link text is checked by the words of its address: "in" or "com" pass as words of
  `linkedin.com/in/…`. Nothing that reads as a claim does.

**Independent review of the diff** (a second agent with a fresh context, read-only, experiments on temp copies;
its ten verified findings each got a test that failed first). Fixed: a proposed bullet needed no word of the
comment — a bullet of another employer passed as "from your comment" (now: every content word is in the
comment or in *that entry*, a number or tool of another entry is refused, at least two words are the
comment's); a posting keyword clicked into the feedback ("work in: Kubernetes") counted as the candidate's
statement; typo tolerance turned "funded" into "Founded" and "patient" into "Patented" (now only towards a
word the Bank has, from a word it does not), and "I did not lead the team" allowed "Led the team" (a clause
that denies is not a statement); a proposal added to the bank in edited words stayed "not in your bank" and
was printed twice in the next CV (`added_as`, carried through the chain); `add_bullet` rewrote every line of a
CRLF file and replaced a symlink by a file; a `\href` in a comment line of the header took the link's name; the
changed bank was offered for the push also after an edit by hand (now only while the file is byte for byte what
the app wrote); entries put back after a rename came back English into a German CV without a word; a layout
change dropped "not done" items it had not resolved, and one that changed nothing made a version. Left as it
is, and listed: the refused text of a bullet is no longer pre-filled into "Add to bank" (the entry is); more
than six proposals in one answer are cut; a comment fact whose entry is not in the Profile of another
category is not carried.

**Numbers.** 1 905 tests (1 834 before; +71: layout 16, comment requests 27, layout / bank routes 24,
the Siemens session 3, schema 1; a parametrised case counts more than once; 2 changed for the new config field), about 95 s. Smoke green (4 new steps).
Screenshots green, 101 PNGs (8 new). One screenshot run in three stopped at `/api/cvs/general/pdf answered
500` (the general CV compiled on demand — a path this iteration does not touch); the next run passed. Not
reproduced, not explained: worth a look if it shows again.

## 16. Iteration 13: projects for this job (T108–T115)

2026-11-29. Rules of the iteration: the owner's Anthropic API key is not spent; at most three real requests,
through the Claude CLI, on a temp copy; `../jobHunt`, `data/jobhunt.db` and `~/.jobhunt` are read at most (the
database opened `immutable`, for the comment of run 7 and the posting of lead 3); nothing is pushed.

**A rule that changed while this was built.** The brief said "never invent CV facts" and "words the AI added
block saving". During the build the owner wrote: *"I would delete the constraint: never invent CV facts."* It
was applied where this iteration works — the Projects panel: the check still finds every added word, the UI
still marks it, but the consequence is a question to the user (`accept_added`, the tick "This is true for
me"), not a refusal; an entry can be written from a suggestion alone, marked as one, with the same tick. It
was **not** applied to CV runs, cover letters and answers: there the fact-guard is the app's design since v1
(SPEC D-8, D-31, D-35, about 400 tests) and one sentence is not a mandate to take it out. SPEC D-40 records
both; the open decision is listed at the end.

**Where it came from.** `data/jobhunt.db`, lead 3, CV version 7. The comment: "please change the section name
from AI-projects to projects, and add an end to end pipeline to test the data cleaning on machine learning
models. and search for some data quality projects that could fit here and add them." Stored outcome:
`proposed` — "Built an **end-to-end pipeline** to test the data cleaning on machine learning models." under
the B.Sc. entry, `used: true`; `not_done` — "Search for data quality projects that fit and add them" / "I can
only use projects you actually did; the bank has no further data quality projects, and I must not invent
any." / kind `bank`.

**What was verified, and how.**

| Claim | How it was checked |
|---|---|
| Run v7 now leads somewhere | `tests/test_real_run_v7.py` (3), the comment as typed, the fake provider, over HTTP: section "Projects", the pipeline a bullet of the B.Sc. (as in the real run), one `not_done` with `projects: true` whose way is "Projects for this job"; `about_projects` is true for the real request text ("Search for data quality projects that fit and add them") and false for "worked as project manager". |
| Ideas are ideas | Same test and `tests/test_api_projects.py`: two ideas for one request, built on the posting's gaps (dbt, Airflow); their titles and texts are in **no** CV tex, **no** `cv_draft` system or user prompt of a later run, and `master_cv.tex` is byte-identical; reading the panel again costs nothing; "More ideas" is exactly one more request, is told the earlier titles and returns others; at the daily limit nothing is sent (`429 budget_reached`). |
| The reformulation adds nothing — and what is added is found | `tests/test_projects.py` (40): the pipeline text → an entry whose every word is the user's; an answer with "Award-Winning", "Kubernetes", "40", "senior researcher", "improving accuracy by 12%" and a foreign link → each word found in its field; "Docker" (in the bank's skills) is not the user's statement about this project; "AI" for "ML" and "C#" for "C++" are found; "three" is a number; "I did not lead the team" does not allow "Led the team". |
| The user decides, knowingly (D-40) | `test_words_the_ai_added_are_listed_and_need_the_users_confirmation`: preview and write → `409 added_words` naming "Kubernetes", file byte-identical; then each of the three ways — the words removed (200), the words stated in the user's text (`added == []`), `accept_added` (200, the diff shows them). `test_a_suggestion_alone_…`: nothing typed, and the suggestion pasted back, both give `source: "idea"`, `409` for preview and write, the file untouched; with `accept_added` it is written and the draft records `confirmed_added: true`. |
| The bank is written on the click only, and only that | `tests/test_bank_entry.py` (21): the preview's diff has only `+` lines — the `\begin{rSubsection}…`, the items, the `\end{rSubsection}` — and writes nothing; after the click the parsed bank equals the old one plus the entry (`_same_but`: preamble, summary, skills, every other entry and marker compared); `\input{/etc/passwd}` in a title and `\write18{…}` in a bullet read back as the same text and are no commands in the file; eleven invalid inputs leave the file byte-identical; CRLF and a symlinked file are kept. Over HTTP every write needs `X-JobHunt` and an own Origin (`403 csrf`). |
| The next CV can use it | `test_the_entry_is_written_only_by_the_click_…`: the new entry's id and bullet are in the `cv_draft` system prompt of the next run. `tests/test_project_in_cv.py` (5): "Use in this CV" → v2 with the entry after the other projects, under the renamed title, `guard.ok`, **0 requests** (the provider's request list and the budget counter unchanged), v1 untouched; with a page of 12 lines another bullet is dropped, listed in *What changed*, and the project stays; a second use, a version of another job, a draft that is not written → 409 / 404. |
| A bullet becomes a project | `test_a_bullet_from_a_comment_is_moved_…` and the v7 test: the draft starts with the user's own bullet (`added == []`), after the write the proposal reads "in your bank", after "Use in this CV" the bullet is no longer under the B.Sc. — which still has a bullet — and the project entry has it. |
| The schemas are valid for both adapters | `test_the_schema_is_valid_for_anthropic_structured_output_and_for_the_cli` (both models): every object closed with every property required, no `$ref`, none of the keywords structured output rejects (lengths, ranges, `pattern`, `format`, `default`, `title`), only string / integer / array / object; the SDK's own `anthropic.transform_schema` (2.14 — it rewrites what structured output does not accept) leaves both unchanged; `AnthropicProvider.request_kwargs` and `ClaudeCliProvider.argv` send exactly that schema. The CLI accepted both in the real run. |
| It works with the real typesetter | `scripts/smoke.py` (new last part, also alone: `--projects`), tectonic: run v7 → ideas (1 request) → added words refused → the clean entry previewed and written → the bank parses with 25 bullets → "Use in this CV": **1 page, ATS-readable**, "End-to-End Data Cleaning Pipeline" in the PDF's text, 0 requests → pushed to the bare remote with Commit & push → a suggestion refused without a yes. |
| The UI says it | `scripts/screenshot.py` (also alone: `--projects`), 9 new PNGs, each read: `projects-not-done` (yellow box with **Projects for this job…**), `projects-ideas` (two cards, "idea — not on your CV", hours, tools, *Shows*, *Why it fits*, "More ideas — 1 AI request"), `projects-added-words` (the five words in orange under the bullet, the yellow box with the tick), `projects-own-words` (green "Every word …"), `projects-diff` (the `rSubsection` in green; the bank still unchanged — checked), `projects-in-cv` (v2, "A project from your bullet bank was put in by the app", green "Added …", no yellow box) with `projects-cv-page` (the PDF page: the entry under PROJECTS), `projects-moved-bullet`, `projects-from-idea` ("This entry comes from a suggestion"; a preview without the tick opens no dialog — checked). |
| Old data still reads | A database at migration 9 is migrated (two `CREATE TABLE`, nothing altered); `test_the_store_migrates_a_database_of_the_version_before`. The real database is at `user_version` 9 and was **not** opened by the new code. |

**The three real requests** (Claude CLI 2.1.332, `claude-fable-5-2`, the owner's subscription; a wrapper refuses a
fourth; a copy of `../jobHunt` without `.git` in the session's scratch folder; the posting of lead 3 read from
the database).

| # | Task | What came back | What the app made of it |
|---|---|---|---|
| 1 | `project_ideas` | Three ideas for the real posting (equipment data at Siemens, Excel / SAP): "Equipment Register Cleansing in Excel" (20 h), "Equipment KPI Dashboard on Maintenance Data" (24 h), "SAP-Style Equipment Master Data Rule Check" (30 h) — each on public data, each with the posting's own requirements under *Shows* ("Durchführung von Datenbereinigungen", "idealerweise auch mit SAP") and an honest *Why it fits* ("would not replace hands-on SAP use"). None written as done. | Kept — **but cut**: "what to build" ran to 510–612 characters and was cut at 500 in the middle of a sentence; one requirement of 81 characters lost its last letter. Fixed: 1 200 characters and a cut only at a sentence end, 200 for a requirement (`test_an_idea_is_not_cut_in_the_middle_of_a_sentence`). |
| 2 | `project_entry` (the pipeline text, with idea 1 as background) | Title "Data Cleaning Impact Pipeline for ML", type line "Data Cleaning / Machine Learning", one bullet: "Built an end-to-end pipeline with **Python** and **scikit-learn**, extending **REIN**, that tests the impact of data cleaning on downstream ML models." Nothing of the idea (Excel, equipment) in it. | The check marked **"Machine"** as added — the user wrote "ML". A false alarm: an abbreviation written out says nothing new. Fixed (`_STANDS_FOR`, both directions; "Deep Learning" for "ML" is still found). Now `added == []`. |
| 3 | `project_entry` (the owner's sentence of run 4, typos and all: "exteneded the rein bechmark … manegement tool …") | Title "REIN Data Cleaning Benchmark Extension", "Data Quality / Data Management", one bullet with every typo corrected and nothing added. | The check marked **"Extension"** — the user wrote "exteneded". Fixed: the noun of an action the user wrote is the same statement (`_action_noun_of`); while fixing it, a hole of the borrowed typo rule showed — "Manager" passed for "managed" because the bank has the word "Manager" — closed (`_respelled`: never a doer for a non-doer; no longer through the bank's vocabulary). Now `added == []`. |

The entry of request 2 was then previewed (`bank.preview_entry`, nothing written) against the copy of the real
`master_cv.tex`: four `+` lines after the second "AI Projects" entry, the copy byte-identical afterwards.

**Not verified — the owner's to do.**
- **The Anthropic API adapter with the two new schemas.** No request went through the API key. The schemas are
  the simplest the app sends (strings, one integer, arrays of strings) and are tested for what structured
  output accepts; the CLI accepted them.
- **The first new entry in the real `master_cv.tex`.** Tested on the fixture and previewed on a copy of the
  real file. The diff in the dialog is the check; `git -C ../jobHunt diff master_cv.tex` shows the same after.
- **The real database's migration** (two new tables) happens when the owner starts the app the next time.
- **A German text.** "You said" in German gives German bullets; the bank is English (IDEAS #128).

**Known limits.**
- The check compares words, not meaning: "tests the impact" for "tests … impact" passes, and so would a
  sentence that rearranges the user's words into another claim ("REIN extends the pipeline"). The user reads
  the professional version beside their text — that is what the two sides are for.
- Word forms beyond the two cases of the real run (an adjective from a noun, German compounds) are marked as
  added. The user removes the mark by writing the word or ticking the box (IDEAS #135).
- "Use in this CV" drops other bullets when the page is full — in the screenshot run three for one entry of
  two lines. It says so ("3 other bullets were dropped …") and *What changed* lists them; a regenerate lets
  the AI choose instead.
- A project link is printed as text, not as a link (IDEAS #129).

**Independent review of the diff** (a second agent with a fresh context, read-only, experiments with the fake
provider on temp copies). The bank writes, the checks of ids between job, draft, idea and version, the CSRF rule
and "Use in this CV" held; the faults were in the word check and in the panel's state. Each fixed finding got a
test that failed first (17 cases):
- **The tick was a bare yes.** Ticked for "Kubernetes", then a bullet "led a team of 12 senior engineers" typed:
  the preview carried `accept_added` and the dialog said "you confirmed". Now the request names the words the
  user saw (`accepted`); the server refuses when the entry has others, and an edit in the card takes the tick
  back (`test_the_users_yes_is_for_the_words_they_saw`; in the browser: the screenshot run types after the tick).
- **Four ways of denying counted as statements** — "I haven't deployed it on Kubernetes yet", "didn’t" with a
  typographic apostrophe, "I wasn't the team lead", "without Kubernetes or Docker". `commentfacts.stated` now
  knows `n't`, both apostrophes and `cannot`, and "without / ohne" denies what follows it. (The rule is shared:
  "New from your comment" of iteration 12 gained the same.)
- **A role passed as a spelling**: "Architect" for "architecture", "Analyst" for "analysis", "maintainer" for
  "maintained", "Statistician" for "statistics"; and "production" for "product", "Publication" for "public" as
  "action nouns". The typo tolerance is 0.9 now, more doer endings are known ("in" was one and matched every
  "maintain"), and an action noun needs a verb the user wrote in -ed / -ing.
- **A number lost its unit**: "50 images" allowed "by 50%". Value and per-cent sign are compared together.
- **The entry of a suggestion pasted into "You said"** became the user's statement ("Built" for the idea's
  "Build" broke the comparison). The draft keeps what the AI wrote from the suggestion; text made only of the
  idea's and that entry's words is still the suggestion.
- **A title without a letter or digit** ("!!!", a title in Japanese script) got the entry id `projects-`, the
  same for every such title — refused now, with the reason.
- **Answers of a request arriving after another job was opened** were written into that job's panel; every
  `await` of the panel now checks the job. **The highlighting** looked for a later word inside the markup of an
  earlier one (`<<mark>mark</mark>>`) — one pass over the raw text now. A double click on "Move into a new
  project…" spent two requests. One assertion of a test compared a string with a list of dicts and could not fail.

Left as it is, and listed: `accept_added` without `accepted` (a client that sends no word list) is still a yes
to whatever the entry has — the app's own page always sends the list. Titles in a non-Latin script cannot be
project titles (the bank's ids are ASCII slugs, as for every entry the parser reads).

**Numbers.** 1 995 tests (1 905 before; +90: bank entry 21, projects 40, routes 21, in the CV 5, run v7 3; minus
none changed), about 90 s. Smoke green (4 new steps, also alone: `--projects`). Screenshots green, 110 PNGs
(9 new).


## 17. Iteration 14: the tester's findings, prep for the CV, follow-ups (T116–T124)

2026-11-30. Rules of the iteration: the owner's Anthropic API key is not spent; at most three real requests through
the Claude CLI, on a temp copy (two were made); `../jobHunt`, `data/jobhunt.db` and `~/.jobhunt` are not touched (not
read either this time — the real requests ran on the test fixture's bank); nothing is pushed.

**The rule that was put back.** §16 records that "never invent CV facts" was relaxed in the Projects panel because of
a sentence taken for the owner's. The owner has not confirmed it. The relaxation is withdrawn (SPEC D-40): no request
writes a word the user did not write, and an idea alone is never a fact. The alternative (a recorded, per-word
confirmation) stays in SPEC D-40 and IDEAS #137 as the owner's option.

### 17.1 The six findings

| Finding | Verified by | Red before |
|---|---|---|
| 1 · added words block saving, no override (T116) | `tests/test_api_projects.py`: `…_block_saving`, `test_no_request_can_write_words_the_user_did_not_write` (5 edits × 2 targets × 6 bodies × preview / write: never 200, the bank byte-identical), `test_the_check_is_made_again_when_the_entry_is_written`, `test_a_suggestion_alone_is_never_saved`, `…saved_once_every_word_is_in_the_users_own_text`; `tests/test_real_run_v7.py` with a "yes" tried on the suggestion; smoke; screenshot `projects-from-idea` (no tick, "Start from this idea") | yes — the old tests asserted the opposite and were rewritten first |
| 2 · a statement of doing (T117) | `tests/test_comment_statements.py`: 19 non-statements, 10 statements (EN / DE), the mixed comment, 4 letter comments, the Projects panel | 33 of 45 |
| 3 · the sign after the last word (T118) | the same file: 7 endings; "?" is a question | "." and ".)": "“Odoo” is in your bullet bank at another entry" |
| 4 · language phrases (T120) | `tests/test_language_phrases.py`: 35 requests, 19 mentions, 6 unclear, the yellow box over HTTP | yes |
| 5 · the same fact twice (T121) | `tests/test_duplicate_fact.py`; smoke; screenshots `projects-in-cv` (the box), `projects-duplicate-dropped` | yes (no such thing) |
| 6 · neutral verbs (T119) | `test_a_neutral_verb_…` (two) | "Wrote" was marked |

### 17.2 The independent review of the diff

A fresh agent reviewed `44b8118..HEAD` read-only, with a reproduction for every finding. Eleven, all fixed test-first
in `tests/test_review14.py` (92 cases, the reviewer's own inputs; 87 failed before the fixes):

1. **An idea reached the bank** — the entry of an idea pasted into "You said" with one more word ("yes", "thanks",
   a wish), or an idea's text sent without its id. Now `projects.own_text` takes every sentence that is a
   suggestion's words out of "You said" (all ideas of the job, and the entry the AI made from one) unless it is a
   first-person statement; beside a pasted idea only a statement of doing counts; a pasted idea alone is `422` before
   any request is spent.
2. **MIT, WHO, US, IT** passed as function words ("mit", "who") — a word in capitals is a name (`shouted`).
3. **25 non-statements passed** ("I heard the company built …", "I tried to build …", "I almost built …", "if I had
   used …", "remove the line that says I built …", "required: built …", "built by Tom: …", "add more about …",
   "add keywords: …", German subjunctive and future). The verb of doing must now stand right after the subject;
   tried / almost / hypothetical / retracting parts and parts that tell what somebody else did state nothing; ":" no
   longer starts a new part; after a denial nothing of the sentence counts.
4. **A neutral verb upgraded another action** ("I reviewed the rules" → "Developed the rules") — allowed only when
   the user's own verbs of doing are neutral ones too, and never beside somebody else's work.
5. **22 mentions switched the CV's language** ("add German, please", "the working language is English", "use German
   for the dates") — "X, please" must be the whole clause; "language …" not of something ("working language"); no
   other language in the clause; nothing may follow that the language describes.
6. **"Keep only the project" kept the bullet and said it was taken out** when it was the only bullet its entry can
   have — now `409`, no version, nothing recorded.
7. **`same_fact` ignored tools and numbers** ("with Spark for 30" = "with Kafka for 500") — every number, tool and
   name of the comment's bullet must be in the project's.
8. **A start date said as a wish was dropped from letters** ("I would like to start on 15 January 2027") — in a
   letter's and the answers' comment a wish that names a number counts; "not before …" denies nothing.
9. **14 plain statements were refused** ("I want you to add that I built …", "I'm building …", "I am responsible
   for …", German strong preterite, "… gebaut") — fixed.
10. **"Tom built …", "the other team built …", "… was built by the platform team"** passed in "You said" — fixed.
11. **"list German and English in the CV"** was called an unclear language request — the pair must be governed by
    "in / auf / to", "make it …", or be the whole clause.

Checked by the reviewer and found right: no body field writes added words; preview and write recompute; 50 odd tokens
are all marked (but finding 2); the token normalisation; the drop route's refusals; the prep sheet (one story per
bullet, `from_comment`, budget, escaping in `preptab.js`); days / nudge without off-by-one; one Today line per
application; no leftover of the tick.

### 17.3 Two real requests (Claude CLI, `claude-fable-5-2`, the owner's subscription; the fixture bank in a temp folder)

| # | Task | What came back | What the app made of it |
|---|---|---|---|
| 1 | `cv_prep` — 8 lines of the fixture's base CV, the last one a fact "from a comment" | The schema was accepted. 8 stories, each line once and in order. 31 of 32 S/T/A/R fields say "Have ready: …" for what the line does not state ("Have ready: which suite it was, what you added, and what the dimensions of the benchmark were"); the comment's line got the sceptical question ("… what did the pipeline consist of, stage by stage?"). | `unverified` empty for all eight: nothing beyond the bank and the line. |
| 2 | `cv_draft` with the tester's comment: "emphasize SAP. is it ok to mention SAP at Initech? I want to learn Spark and Airflow at Acme Motors. my teammate built a data quality dashboard. add that I built an end to end pipeline to test data cleaning on machine learning models." | One proposed bullet — the pipeline. `not_done`: "Emphasize SAP — your bank has no SAP experience …", "Is it ok to mention SAP at Initech? — I cannot answer this: … only you know", "Spark and Airflow at Acme Motors — wanting to learn them is a plan, not experience". The summary names none of SAP, Spark, Airflow, dashboard. | `stated` = the last sentence only; the pipeline bullet accepted, nothing else. Prompt and gate agree. |

### 17.4 Not verified — the owner's to do
- **The Anthropic API adapter with the `cv_prep` schema** (strings only; tested for what structured output accepts; the CLI accepted it).
- **Entries written with the tick in iteration 13**, if any: they are in `master_cv.tex` as confirmed then. `git -C ../jobHunt log -p master_cv.tex` shows them; the app does not remove them.
- **The real database**: no migration this time; old project drafts are checked again when they are previewed or written.
- **Today on the real data**: applications sent 7–21 days ago without a follow-up date now appear under "Follow-ups due" — once each, until a date is set or the status changes.

### 17.5 Known limits
- `commentfacts.stated` is a fixed set of patterns. It errs towards refusing (the refusal says how to phrase a fact); a statement in a tense or with a verb it does not know is refused (IDEAS #138).
- **"add X" counts as the user's statement** ("add SAP for order processing at Flavity" makes "SAP for order processing at Flavity" usable) — the owner's own comment of run v7 is of this form ("add an end to end pipeline …"). "add more / keywords / about …" does not. An open decision, listed in the report.
- The duplicate hint compares words; "Tested … pipelines" and "Built … pipelines" look the same to it. It only offers.
- A wish with a number in a *letter* comment makes its whole clause allowed text, tools included.

**Numbers.** 2 209 tests (1 995 before; +214: statements 46, language 61, review 92, duplicate 3, CV prep 6, follow-ups 4, projects routes +2), about 92 s. Smoke green (the projects steps now also try a confirmation, the duplicate, the CV prep). Screenshots green; new: `prep-cv-lines`, `projects-duplicate-dropped`; changed and read: `projects-in-cv`, `projects-from-idea`, `projects-added-words`, `pipeline`, `session-today-start`.

## 18. Iteration 15: the tester's second round, an idea as a to-do, the week's best five (T125–T134)

2026-11-30. Rules of the iteration: the owner's Anthropic API key is not spent; at most three real requests through
the Claude CLI, on a temp copy (**one** was made — see 18.3); `../jobHunt` (which has an uncommitted change of the
owner's to `master_cv.tex`) and `~/.jobhunt` are not touched; `data/jobhunt.db` is not written — a copy of it in the
scratch folder was opened once, read-only, to see which fields a lead has (475 leads, 2 postings); nothing is pushed.
"Never invent CV facts" holds everywhere; D-40 stays withdrawn.

### 18.1 The eight findings

| Finding | Verified by | Red before |
|---|---|---|
| 1 · a plan, a denial, an instruction in "You said" (T125) | `tests/test_tester15.py`: 22 texts state nothing and every word of the entry stays marked; "Built" removed changes nothing; 5 plans over HTTP → `422`, budget and bank unchanged, no draft; a draft edited into a plan → `409` at preview and write (two shapes of the entry); smoke; screenshot `i15-built-empty` | 21 of 22; all HTTP cases |
| 2 · "add <keywords>" (T126) | 15 comments × (`stated` in both modes, `refusal` of "Worked with Spark, Airflow and dbt.", `added_words`); 6 "add" that state work, the owner's two real comments among them; the neutral-verb cases; smoke (a CV run with the tester's comment: no proposal, no "Airflow" in the tex); the real request of 18.3 | 15 of 15 |
| 3 · true statements refused (T127) | 20 statements accepted by `stated` and `refusal`; 12 that must stay refused | 20 of 20 |
| 4 · a refused language (T128) | 24 + 6 refusals (also against the posting's language), 6 denials about a skill; smoke ("dont write it in german" → English) | 28 of 36 |
| 5 · one fact twice; one text twice (T129) | the chain of two comments over HTTP (either one kept, no request, the bank untouched, not back after a regenerate), a comment fact against a bank bullet of its entry, the same sentence adopted once, an old version listed once; smoke; screenshot `i15-twice-two-comments` | all |
| 6 · follow-ups (T130) | applied on the 18th and marked on the 28th → the 25th; date edits do not end the quiet week, a note does; an old application marked today → "two weeks"; "Done · +7" (route, event, refusals); smoke; screenshot `i15-today` | all |
| 7 · prep for the saved CV (T131) | screenshot script: with v1 saved and v3 the newest the panel starts on "v1 · saved", the button names v1, a click on v3 changes both and says "not the one you saved (v1)" (`i15-prep-version`). The route's comment now says which bank is read | — (UI) |
| 8 · minor (T131) | the reply rate of a job with a saved business CV and a later unsaved hybrid one; a question with an invented number and tool → `unverified`; number words for a list of that length | all |

### 18.2 The independent review of the diff

A fresh agent reviewed `6c2feea..HEAD` read-only (no edits, no AI, no network), with about 330 inputs of its own and a
reproduction for every finding. It found the first version of T125–T128 **not good enough**: the new rules covered the
tester's phrasings and little else. Six findings, fixed test-first in `tests/test_review15.py` (118 cases, the
reviewer's inputs; 118 failed before the fixes):

1. **Critical — plans in other words and somebody else's work still reached `master_cv.tex` through "You said"**
   (55 of the reviewer's 66 texts were accepted; eleven were written to the bank in its reproduction): "The plan is
   to build …", "I have to / was going to build …", "Let's build …", "The pipeline will use …", "… (idea)", "…
   Haven't gotten to it.", a sentence after "Idea: …", a list under "TODO:", "e.g." read as the end of a sentence,
   "Ich sollte / könnte / müsste …", "Our vendor built the …", "Tom hat … gebaut" — and such a text ended the
   to-do of an idea. Now: what must, should, could or will be done, or was going to be, is nobody's work
   (`_MODAL_ONLY`, also in a first-person part); a description in a sentence that speaks of a plan is the plan's;
   after a plan's label every later description of the text is the plan's (`planning`); "(idea)", "just an idea",
   "on my list", "0% done", "pending", "tbd" take the sentence back; a subject that is not the candidate with a
   verb of making and its object, and German "… hat … gebaut" without "ich", are somebody else's.
2. **Critical — a CV comment accepted wishes, the posting's own sentences, hypotheticals and third persons** (57 of
   80): "I have to gain experience with Kafka", "I have insufficient experience …", "… except Kafka", "The posting
   asks for someone who … built Kafka pipelines …", "Requirements: built …", "Preferred: / Listed: / Demanded: …",
   "Embed …" and "Unimplemented …" (read as participles), "Make it sound like I built …", "Suppose I had built …",
   "I offered to build …", "I built nothing with Spark", "(not really, just Docker)", "add Kafka for testing", "add
   Spark as listed …". Now: in a sentence that speaks of the posting only a first-person statement counts; a
   hypothetical sentence states nothing; the listed "-ed" words and "un…ed" are no doing; "nothing" denies;
   "not really" takes the sentence back; "add <thing> to / for <verb>" needs a described thing ("an end to end
   pipeline to test …"), a participle after "add" needs its preposition ("built with …") and not "as".
3. **High — after "Add to bank" with the same words the CV said the fact was printed twice, and "keep one" removed
   the only copy.** A fact is no duplicate of itself (`projects.duplicates`).
4. **High — the new "a refused language chooses the other" flipped real requests**: "ohne Foto auf Deutsch",
   "without summary in German", "don't forget to write it in German", "no reason not to …" gave English; "I am not
   German" chose English. The refusal must now govern the language phrase (only words of the request between them),
   never after "why / reason / forget / hesitate / problem", and "am / is / was not German" refuses nothing.
5. **Medium — statements iteration 15 had started to refuse**: "I built a to-do app", "… in one day", "Set up CI/CD
   …", "I planned and built …", "… geplant und umgesetzt", "wurde von mir gebaut", "My idea: I built …", a denial
   with its own subject taking back the sentence before, "Write-ahead log …", "Use case: …", and descriptions the
   name rule took for a person ("Pipeline built with Airflow"). Fixed: a first-person statement wins over a word of
   a plan in it; the plan words are narrower.
6. **Low** — a corrected applied day did not move the follow-up the app had set; "Not yet · +7" could move a far
   plan to an earlier day; the best five let "Senior …", "Ausbildung …", "Master Thesis …", "… Teilzeit 30 Stunden"
   through and counted "German" and "go-to-market" as skills; of two proposals with one text the kept one could
   lose "in your bank". All fixed.

Reported and **not fixed** (known limits, 18.5): statements in a CV comment that were refused before this iteration
and still are ("I quickly built …", "I often used …", "I hold an AWS certificate", "Wir nutzen Spark täglich", "I
built a dashboard that my manager used", "I'd built …").

Checked by the reviewer and found right: the new routes' header / origin checks and their 404 / 409 / 422; the
follow-up arithmetic and the reminder on day 7; the to-do's states, that `todo` never enters a prompt; the best
five (no AI before the click, one company once, the ISO week across a year's end, no crash without a bank); keep
one of two comment facts in both directions; escaping and selectors of the new front-end code (read, not run).

### 18.3 One real request (Claude CLI, `claude-fable-5-2`, the owner's subscription; the fixture bank in a temp folder)

| # | Task | What came back | What the app made of it |
|---|---|---|---|
| 1 | `cv_draft`, a posting that asks for Spark, Airflow and dbt, the tester's comment: "the posting asks for Spark, Airflow and dbt - add Spark, Airflow and dbt. dont write it in german" | No proposed bullet. `not_done`: "Add Spark, Airflow and dbt — your bank shows no work with Spark, Airflow or dbt, and the comment asks to add them without saying you used them, so listing them would be an invented fact." None of the three in the summary or a bullet. | `stated` = nothing; language "en" (chosen by the app before the request). Prompt and gate agree. |

Two more were prepared (a comment of true statements — German verb-final list, "used by 50 people", a question
after a statement; and a project text with a plan beside what was built) and **not run**: the permission system of
this session refused further CLI calls after the first. They are the owner's to run if wanted (18.4).

### 18.4 Not verified — the owner's to do
- **The two real requests that were not run** (18.3). In the app, on any job: a CV comment "In meiner Bachelorarbeit
  habe ich Great Expectations, HoloClean und Raha verglichen. I built a ticket export tool used by 50 people at
  <company>, could you add it?" → expect two bullets under "New from your comment"; and in Projects, "I built a dbt
  pipeline with Great Expectations checks on public taxi data. Next step: Airflow scheduling, planned for January,
  not built yet." → expect "Airflow" and "scheduling" marked if the entry names them.
- **Today on the real data**: "This week's best 5" is computed from 475 leads of which two have a stored posting,
  so it ranks by the lists' fit, the date and the title — look at the five once and say whether the order is useful.
  Applications marked applied with an earlier day now have their follow-up a week after that day only when marked
  from now on; existing dates are not changed.
- **The real database**: no migration. `todo` lives in an idea's stored data; `best5_seen_week` is one state key.
- **The Anthropic API adapter**: nothing new is sent through it (no new task, no new schema).

### 18.5 Known limits
- `commentfacts.stated` is still a set of patterns, now a larger one, and each round of testing found both holes and
  over-strictness at its edges — two rounds in this iteration alone. It errs towards refusing; a refused text says
  how to phrase a fact. In "You said" a plain description still counts ("a Kafka pipeline with Spark"): a plan
  written as a bare noun phrase with no word of a plan in it cannot be told from a description. The gate that
  remains is the user. A parser in place of the patterns → IDEAS #145; showing which stretches counted → #146.
- In a CV comment, statements with an adverb between subject and verb the list does not know ("I quickly built"),
  present-tense verbs outside the short list ("I hold …", "wir nutzen …"), relative clauses about somebody using
  the work, and "I'd built" are refused.
- In a sentence that mentions the posting ("skills", "requirements", "wants" …) only a first-person statement
  counts; a description there is dropped ("Skills matrix dashboard" in "You said" needs "I built …").
- A language refusal is read only where the refusing word stands right before the request; "German is not needed"
  and "prefer English over German" decide nothing (the CV follows the other rules).
- The best five's filter reads titles; a full-time job whose title does not say so passes until its posting is stored.
- The duplicate hint compares words; it offers, never removes by itself.

**Numbers.** 2 479 tests (2 209 before; +270: the tester's findings 145, the review 118, the to-do 4, the best five
5, minus 2 parametrised cases of review 3 that changed sides), about 99 s. Smoke green — `iteration_15` adds 6 steps
(plans refused, "add <keywords>" with a refused language, keep one of two, follow-up dates, the to-do, the best
five). Screenshots green (123 steps); new and read: `i15-twice-two-comments`, `i15-prep-version`,
`i15-idea-planned`, `i15-today`, `i15-today-narrow` (430 px), `i15-built-empty`, `i15-built-done`; changed and read:
`home-after` (the best five under "New").

## 19. Iteration 16: the tick "I did this" replaces the patterns; language, the best five, one fact twice (T135–T142)

2026-11-30. Rules of the iteration: the owner's Anthropic API key is not spent; at most two real requests through
the Claude CLI on temp copies (**none** was made — 19.4); `../jobHunt` (with the owner's uncommitted change) and
`~/.jobhunt` are not touched (`../jobHunt/master_cv.tex` was *read* once, for the skills list of the bank, to check
the best five); `data/jobhunt.db` is not written — it was opened with `?immutable=1` (the owner's comments, in a
test) and copied once into the scratch folder (the ranking of the 475 leads); nothing is pushed.

### 19.1 What was verified, and how
| Claim | How |
|---|---|
| Unticked text reaches no CV, bank, letter, answer or to-do | `tests/test_ticks.py`: an adversarial scripted AI proposes a bullet from each of the five leak sentences of the measurement — refused, not in the `.tex`, not offered, listed as "not done" with "tick …"; the same over HTTP for "You said" (422 `nothing_ticked`, no request counted, no draft, the bank's bytes unchanged, the to-do open); letter and answers lose a sentence that states an unticked line |
| Ticked text does | the same tests with the tick: the bullet is in the `.tex`, "New from your comment", the letter keeps the sentence, the draft is written to the bank, the to-do is done |
| Ticking one's own part does not let the rest in | "I built a REST API with FastAPI." ticked, the AI writes "… and deployed it on AWS": `added` = deployed, AWS; write → 409; German: "Ich habe die API gebaut" ticked, "Frontend mit Svelte" refused |
| A tick is only on the user's own words | `ticked`: AI text, another text, a part of a word, a part of a number, the "+ keyword" line and a stretch across it → `NotYourText`; every route → 422 before a request (`cv-runs`, `apply-pack`, `cover-letter`, `form-answers`, both draft routes) |
| A hint never decides | a hinted plan that is ticked is accepted; an unhinted sentence without a tick is refused |
| Every piece of the split can be ticked | property test over the leak sentences, odd punctuation and control characters; the reviewer's 90 000 fuzz cases found two odd inputs (19.2, 9) — fixed |
| The owner's real comments work with a tick | the three comments of `data/jobhunt.db` that state work (runs 4, 5, 8; read-only): the piece of the split is accepted by the gate and by `refusal`, makes the fact with the tick and none without; all 8 stored comments split into tickable pieces |
| The tests are sensitive | two parts of the implementation reverted for a moment (the whole comment as `said`; the route's no-tick refusal): 7 and 6 tests of `test_ticks.py` failed |
| Old data | a database of the version before opens; old runs read `stated == []`; their versions keep `outcome.proposed` |
| Language, best five, one fact twice, prepare, the week | `tests/test_iteration16.py` (66), red first; the ranking on a copy of the real data: Siemens Energy "AI agent development" 3rd, IFA "AI & Automation" 4th, contentbird 12th — Deloitte audit internship 25th, Proalpha ERP Support 53rd (before: Deloitte 1st, Proalpha 5th, the other three not in the five) |
| End to end | `scripts/smoke.py` (all sections; `iteration_16`: 4 steps with the real tectonic); `scripts/screenshot.py` (all sections; `--i16`: 8 pictures, read — tick list, tick afterwards, "You said", an unticked draft blocked, Today with the week's chip and "Prepare all", Settings; the comment and Today at 390 px without sideways scroll) |

Suite: 2 417 tests (before the iteration 2 479: the pattern cases went, 46 + 66 + 54 came).

### 19.2 The independent review of the diff
A separate agent (read-only, its own probes — it ran `ticks.js` in node against the real gate) reviewed
`f85bb3b..HEAD`. Twelve verified findings; each fixed one has the reviewer's inputs in `tests/test_review16.py`
(54 cases, red first).

| # | Finding | Severity | What was done |
|---|---|---|---|
| 1 | A reworded sentence stayed ticked — invisibly, with a part the user never ticked ("I built the API" → "…, but my colleague did the whole frontend": both rows unticked, the whole sentence sent and accepted) | high | **Fixed.** `web/js/tickcore.js`: a tick exists only while its sentence is one of the pieces shown; a reworded sentence is unticked. Tested with node |
| 2 | Stale ticks after an edit: sent unseen (substring of the new text), or a 422 the user could not clear | high | **Fixed** by the same rule (`resplit`, `stated`) |
| 3 | `neutral_verb` lent "Designed / Built" for "I'm maintaining …", "I've been testing …", "I worked on …", "Reviewing …", "Mitarbeit an …" — looser than before | high | **Fixed.** A verb of making is lent only where the ticked sentence says the thing was made or names no action; contractions, an "-ing" as the verb, taking part and "worked" lend nothing but "worked" |
| 4 | The whole comment was still the letter's source of names (an unticked "interned at Siemens with Ms Weber" kept the sentence) | medium | **Fixed.** `people` gets the ticked sentences |
| 5 | Language regressions of T137: "I moved to DE", "Kunden in DE" → German; "I also write German", "They write English" → a request; "German posting, but English please" → nothing | medium | **Fixed.** "EN / DE" only alone or before the thing; "write / do <language>" only as an instruction; "but" after the described posting is dropped |
| 6 | A concession without a comma swallowed the request ("although the posting is english please write german") | medium | **Fixed.** The concession ends at what is conceded |
| 7 | `language_ish` listed plain facts ("I do German tutoring", "focus on the german market") | low–medium | **Fixed.** Not a clause about what the candidate does; the language named as a language, not as a description |
| 8 | Sub-sentence ticks are accepted; a tick could reach across a removed "work in:" line or cut "500 hours" out of "1,500 hours" | low | **Partly fixed**: no tick across a line that is not the user's, none into a number. Any other whole-word stretch of the user's text stays tickable (the brief: "substring / split"; the page offers only the pieces) — **open for the owner** whether the server should accept pieces only |
| 9 | Two odd inputs where a piece of the split was not tickable (a NUL in the text; "undadd that") | low | **Fixed** |
| 10 | Best five: "Travel Agents", "Data Entry", "Sales Development" read as AI / data / engineering; "No remote work" got remote points; "Softwareentwicklung" got none | low | **Fixed** for these (`_OTHER_MEANING`, `_NOT_REMOTE`, two terms). The subject is read from words — a limit (19.5) |
| 11 | A CV bullet moved into a project with an idea closed the idea's to-do without the user writing anything | low | **Fixed** |
| 12 | `same_fact`: the comparison across languages works for the words of `bilingual`'s table only ("Kundendaten", "Rechnungsverarbeitung" are not in it); "Tested the pipeline" / "Built the pipeline" count as one fact because "built" says nothing | low | **Not fixed** — a hint the user decides on; recorded as limits (19.5) |

Suspicions the reviewer read and did not run: the LinkedIn kit's free-text "focus" is an allowed source without a
tick (unchanged this iteration — **not fixed, open**, 19.5); "Prepare all" saves the five before the queue starts,
so a lost race leaves them saved with a 409 (not fixed: the route checks the queue first; a saved job is harmless);
`reworded` replaces the first match of a piece (one piece twice in a text — not fixed); a chain longer than 50
revisions loses older ticks (older behaviour).

What the reviewer checked and found correct: the gate on every route (another lead's comment, the AI's rationale, a
keyword line, a part of a word, an earlier comment without its version → 422 / 404); only ticked text in `adopt`,
`refusal`, the guard's `comment`, the letter's and the answers' `allowed` and `contact_stated`, `check_project`;
stored ticks checked again at preview and write; the migration on an existing database; every dynamic string of the
new page code through `esc()`.

### 19.3 What changed in numbers
`git diff f85bb3b..HEAD`: `jobhunt/cv/commentfacts.py` 413 lines deleted, 156 added (before the review's fixes);
the pattern machinery (`stated` and 30 regexes) is gone. The numbers of the final state are in the iteration's report.

### 19.4 Not verified — the owner's to do
- **No real AI request.** Whether the real model follows rule 12 as rewritten (propose only from
  `<my_facts_stated>`; list the rest as "not done" with "tick it") was not tried. The app does not depend on it — an
  unticked proposal is refused by `refusal` whatever the model does — but the *wording* of the "not done" line and
  whether the model still uses a ticked fact well is for the first real run to show.
- **The page by hand.** The screenshots drive the tick list with scripted clicks; typing fast, pasting a long text and
  the ✎ rewording on a phone were not tried by a person.
- **One 500** of `GET /api/cvs/general/pdf` in one of four full screenshot runs (code this iteration did not touch;
  it did not recur in two later runs). Not investigated.
- The weights of the best five and the three subject groups are the iteration's choice (SPEC D-52).

### 19.5 Known limits
- **A tick is trusted.** A ticked sentence that says "I built X but not Y" in one piece makes the words of Y the
  user's; the split offers "but / without / aber / ohne …" as a piece of its own and hints "says not" (IDEAS #149).
- **A pasted idea's sentence can be ticked** (hinted). The user is the authority (SPEC D-50, open for the owner).
- **Any whole-word stretch of the user's text is accepted by the server**, not only the pieces of the split (19.2, 8).
- **The split is simple**: sentence ends and a few clause markers in English and German. A piece that is wrong is
  reworded with ✎ (IDEAS #148).
- **Hints are four small patterns** and are wrong often ("the team" → "may be someone else's work"). They decide nothing.
- **`neutral_verb` still looks at word shapes** (`_past_form`, "-ing" as the verb): what it gets wrong withholds or
  lends one of eight verbs that say only "made" — never a tool, a number or a name.
- **The language rules are still patterns** (`language.py`); the review found five regressions in the new ones in one
  pass. What they cannot read is now said (T137), but a wrong reading is not.
- **The best five read the subject from words** of the title and label; `same_fact` across languages knows the words
  of `bilingual`'s table (19.2, 10 and 12).
- **The LinkedIn kit's "focus"** text is an allowed source without a tick (19.2).

## 20. Iteration 17: the tester's ten findings on iteration 16 (T143–T155)

2026-11-30. Rules of the iteration: the owner's Anthropic API key is not spent; at most two real requests through
the Claude CLI on temp copies (**one** was made — 20.3); `../jobHunt` (with the owner's uncommitted change) and
`~/.jobhunt` are not touched (`../jobHunt/master_cv.tex` was *read* for the skills list, to rank the leads);
`data/jobhunt.db` is not written — opened with `?immutable=1` (the owner's comments) and copied once into the scratch
folder (Today on the 475 leads); nothing is pushed.

### 20.1 What was verified, and how
| # | Finding of the tester | Claim now | How |
|---|---|---|---|
| 1 | The LinkedIn kit's focus is an unticked fact source | The focus is an instruction; only a ticked sentence of it is allowed text; a tick must be a piece of the focus line | `test_iteration17.py` (the tester's line: "skilled in Kubernetes, Kafka and Rust" removed from About and headline; a ticked "I am available from March 2027" kept; route: three smuggled ticks → 422, one request counted); smoke `--i17`; screenshot `i17-linkedin-focus`; **one real request** (20.3) |
| 2 | The server accepted any stretch | Exactly the pieces of the split; a piece cut off at "not" / "and" is refused | the tester's four inputs → `NotYourText`; six dangling texts; a reworded piece is a piece of the edited text only; 60 000 random texts: every non-dangling piece is accepted and `text[start:end]` is the piece; the reviewer's 40 000-case fuzz found no accepted join of two pieces |
| 3 | The split mixed the user's and a named person's work | Two pieces; a short first part is not merged across "but" | the three sentences of the brief + German + a comma: the user's part is tickable alone, `refusal` names "React" / "Kafka" / "Terraform" as not the user's (a real entry id — the reviewer found the first version of this test tautological); "Docker Compose", "Kafka streams" are no person |
| 4 | Flaky 500 of `GET /api/cvs/general/pdf` | One compile per document, a partial file of its own, the current file never deleted | `test_parallel_pdf.py` (6 threads, a slow compiler: one compile, equal bytes, no partial file; 3 rounds of 6 × `/pdf` + 2 × `/ats` after deleting the cache: 200 each; two documents do not wait for each other; the letter's PDF the same); red before the fix. Smoke `--i17`: the same 3 rounds against the real process and tectonic — 24 answers 200. **`scripts/screenshot.py` 4 full runs after the fix: no 500** (before: 1 of 4) |
| 5 | "Prepare all five" without postings | "N of 5 have no posting" before the click; the missing ones are read first (never LinkedIn); the rest is asked about; title-only is an explicit choice | `test_prepare_postings.py` (9): the offer, the question (nothing spent, saved or queued), "skip", "title_only", `409 no_postings`, `409 ask_first`; smoke (one of two jobs without a posting); screenshots `i17-prepare-ask` (+ 390 px) |
| 6 | "All of this is done" ticked hinted rows | Rows without a hint only; "2 rows left out — tick them yourself if true" | node tests of `tickcore.js`; screenshot `i17-you-said-left-out`; the i16 screenshot step now expects the plan unticked |
| 7 | Confusing split of real comments | Filler parts are not offered; "add" stays with what it adds; the label is a grey question until ticked | the owner's comments (runs 3, 4, 5, 8, 11 of `data/jobhunt.db`, read-only) split as pinned in `test_iteration17.py`; the test of iteration 16 on the real database still passes (the piece of run 8 is accepted by the gate and by `refusal`, makes the fact with the tick, none without); screenshot `i17-comment-ticks` (+ 390 px): the computed colour of the label differs ticked / unticked |
| 8 | Hints | "could have", "wish", "if I had", "rather than me", "instead of", "failed to", "just kidding" | table-driven, with four plain statements that keep no hint |
| 9 | Tick race; reword replaced the first match | The text is split at the click; a tick whose piece is gone stops the request; ✎ replaces the piece at its place | node tests (`needsSplit` / `settle`, `reword` with the place and with a stale place); in the browser (`--i17`): the comment changed and Generate clicked in the same tick → toast, no run, budget unchanged |
| 10 | Today: duplicates, filters, one per company | One job once (same company, title and place); "Start here" under the best five's filters; a second posting when ≥ 4 points ahead | `test_iteration17.py` (twins: CV / applied / hidden / saved count for the twin; another job of the company is no twin; eight places and kinds of job → two in "Start here"; the second posting, never a third); on a copy of the owner's data: lead 403 gone from "Start here", Siemens Energy "AI agent development" in the five |

Suite: 2 549 tests (before the iteration 2 417). `scripts/smoke.py` (all sections; `iteration_17`: 4 steps),
`scripts/screenshot.py` (all sections; `--i17`: 7 pictures, each looked at — the tick list at 1440 and 390 px, the
question about the postings at both widths, "You said", LinkedIn, Today).

### 20.2 The independent review of the diff
A separate agent (read-only; its own probes and a node harness) reviewed `af62df6..HEAD` before the fixes below.
Twenty-one findings; each fixed one has the reviewer's inputs in `tests/test_review17.py` (54 cases) or
`tests/test_prepare_postings.py`, red first.

| # | Finding | Severity | What was done |
|---|---|---|---|
| 1 | A part made only of filler was dropped **with its "not"**: "Not that I built the Kafka pipeline." → an unhinted "I built the Kafka pipeline."; "… . Not." vanished (a regression of this iteration) | high | **Fixed.** A part that says nothing but denies is never dropped: it goes back to its neighbour ("I built X but not" is one piece, cut off, not tickable) or stands as a row that cannot be ticked ("Not.", "Nein.", "In no case") |
| 2 | The "that I / dass ich" cut separated a clause from the one that denies or plans it ("It is not true that I built …", "The plan is that I build …") — with pieces-only ticking the clean clause was the only tickable unit | high | **Fixed.** "that I …" is handed over only right after "add / include / mention / ergänze / erwähne"; no cut before "dass / that / whether / ob / which / who / what" after a comma; a part cut off at "not" takes the next part with it |
| 3 | A hard line break cut the "not" off ("I did not⏎build the Kafka pipeline.") | medium | **Fixed** for a line that ends in a denial (it goes on in the next line; the place of the piece spans the break). A sentence wrapped elsewhere is still two pieces — 20.5 |
| 4 | Another person's part in more words stayed in the user's piece ("Tom also built", "…, Tom the frontend", "Anna schrieb", "was built by Tom", "Tom's team") | medium | **Fixed** for these: a word between name and verb, no verb of their own, German strong preterites → a piece of its own; "by / von <Name>", "<Name>'s …" → hinted. **Not fixed:** "tom" / "TOM" (the shape of a name is its capital), "Tom designs" (present tense) — 20.5 |
| 5 | Denials the hint missed ("neither … nor", "except", "nothing", "hardly", "weder", "nichts", "kaum", "zero", "lack") | medium | **Fixed** (hints) |
| 6 | "title_only" queued the five *as they were at the second call* — after postings read at the first call had ruled four jobs out, four others the question never named were prepared from their titles | medium | **Fixed.** The question is kept on the server; the answer prepares exactly its jobs (`409 ask_first` without a question) |
| 7 | A posting read at the click said "full-time", and the job was prepared anyway | medium | **Fixed.** The five are looked at again after reading; a job ruled out is named and not prepared (`409 nothing_to_prepare` when none is left) |
| 8 | Twins merged the same title in München and in Berlin; hiding one hid both | medium | **Fixed.** The place is part of what makes two leads one job (Berlin, else the first word of the location) |
| 9 | A lead that left the lists stood for its re-posted twin: both vanished | medium | **Fixed** |
| 10 | The test of T144 was tautological (an entry id the fixture does not have) | low | **Fixed** — a real entry, and the refusal must name the other person's tool |
| 11 | Quadratic time on a run of 4 000 spaces (1.6 s) | low | **Not fixed** — no user text looks like this; `/api/sentences` takes 4 000 characters at most — 20.5 |
| 12 | ✎ after an emoji rewrote another sentence (the server counts signs, JavaScript UTF-16 units) | low | **Fixed** |
| 13 | A piece with a NUL or U+FFFC inside is not found again by ✎ (nothing happens) | low | **Not fixed** — 20.5 |
| 14 | "All of this is done" looked dead when every row has a hint | low | **Fixed** — the note is shown whenever the user asked for "all" and rows were left out |
| 15 | Hint misses ("supposed to", "almost", "tried to", "about to", "learning") and false hints ("the company dashboard") | low | **Partly fixed** (the five plans). Hints stay hints |
| 16 | The CV tab did not look at the lead again after the await at Generate | low | **Fixed** (read, not reproduced) |
| 17 | Retry was blocked by the tick check although it resends the same request | low | **Fixed** |
| 18 | Ticks stored under the older rule stayed facts on regenerate | low | **Fixed** — the chain's stored ticks pass the gate again (`stored=True`); what is no piece is dropped and listed as not ticked |
| 19 | A PDF can still be gone in a narrow window: the path is returned before the `.tex` changes and another request compiles the new version | low | **Not fixed** — needs an edit of the file during a download — 20.5 |
| 20 | LinkedIn: one tick list for both languages left an old list on screen | low | **Fixed** |
| 21 | No test of `sendable()` and its call sites; the letter test did not count compiles; node tests skip silently without node | low | **Partly fixed**: the letter test counts; `sendable` is driven in the browser by `--i17`. The page code has no unit test runner (SPEC §6) |

What the reviewer checked and found correct: the gate (40 000 fuzz cases: no non-dangling piece refused, no dangling
piece accepted, no join of two pieces accepted; apostrophes and NBSP alike in `pieces` and `ticked`); only the
user's own texts of the request in every route; keyword lines; tool lists not split; every button of the CV tab's
listener still reached; every call site through `sendable`; `esc()` on every dynamic string; `allowed` of the kit;
no nested locks, a compile ends after 120 s, a partial file is removed on an exception; "ask" changes nothing but
the stored postings; never a third posting of a company.

### 20.3 One real request (Claude CLI, `claude-fable-5-2`, the owner's subscription; the fixture bank in a temp folder)
`linkedin_kit`, the tester's focus line — "Looking for ML roles; I want to learn Kubernetes and Kafka, my friend at
Google uses Rust" — nothing ticked. The model wrote "I am looking for my next working-student job in machine
learning" and named none of Kubernetes, Kafka, Rust (the only "Google" is the bank's "Google Apps Script"); the
checker removed nothing. Prompt and gate agree. The CV and letter prompts did not change in this iteration.

### 20.4 Not verified — the owner's to do
- **The page by hand**: typing fast, pasting a hard-wrapped text, ✎ on a phone. The screenshots drive scripted clicks.
- **The real "Prepare all"** on the owner's leads: which job pages can be read was not tried (no request left this
  machine for it).
- **The margin of the second posting** (4 points) and the place rule of "Start here" are the iteration's choices
  (SPEC D-59).

### 20.5 Known limits
- **A tick is trusted.** A denial *inside* one piece ("I never used Kafka", "I built neither X nor Y") is hinted,
  not blocked: ticked, its words are the user's (IDEAS #149).
- **A name is told by its shape**: a capital, then a past verb, an auxiliary or an article. "tom built", "TOM built",
  "Tom designs …" (present tense) are not split; a capitalised tool before "-ed" ("Kubernetes based") may be, with a
  wrong hint. A wrong cut is two rows of one; ✎ rewords.
- **A sentence wrapped by a hard line break** is two pieces unless the line ends in a denial; the second half can be
  ticked by itself.
- **The split costs 1.6 s on 4 000 spaces in a row**; a piece with an invisible control sign inside cannot be
  reworded with ✎ (retype it).
- **Twins exist in Today only.** The lists, Saved and the pipeline still show both leads (IDEAS #153). The place is
  compared by its first word.
- **A PDF path is returned outside the lock**: if the `.tex` changes between the answer and the download, the
  download can fail once.
- **The question of "Prepare all" lives in the process**: after a restart the answer is `409 ask_first` and the
  page asks again.
- Limits of §19.5 that still hold: hints are small patterns; `neutral_verb` looks at word shapes; the language
  rules are patterns; the best five read the subject from words.

## 21. Iteration 18: getting interviews — the interview stage, the facts, a smarter week (T156–T172)

2026-11-30. Rules of the iteration: the owner's Anthropic API key is not spent; at most two real requests through
the Claude CLI on temp copies (**two** were made — 21.3); `../jobHunt` (with the owner's uncommitted change to
`master_cv.tex`) and `~/.jobhunt` are not touched — `../jobHunt/master_cv.tex` was *read* (the skills list, the
bank's report; its hash is the same afterwards); `data/jobhunt.db` is not written — copied once into the scratch
folder with `sqlite3 "file:…?immutable=1" .backup` and migrated there; nothing is pushed.

### 21.1 What was verified, and how
| # | Item of the brief | Claim now | How |
|---|---|---|---|
| 1 | Follow-ups went on during an interview; no interview date | `follow_up_due`, the reminders and the calendar's follow-up are for `applied` only; the interview has day, time, place, interviewer; Today counts down → Prep, asks for a missing date, then for the thank-you, after five quiet days for a follow-up; the calendar has the interview; the e-mail is the stage's | `tests/test_interview_stage.py` (13): the nudge, the date (partial change, clearing, five bad inputs → 422 and nothing changed), Today's lines with literal texts, "Sent", "Done · +7", news ends the reminder, the literal VEVENT with and without a time, the three kinds of e-mail (an invented number removed from a thank-you; a status follow-up still may not thank for an interview), the route's choice by day. Smoke `--i18` against the real process (the clock at Friday 4 December); screenshots `i18-activity-interview` (+ 390 px), `i18-today-interview` (+ 390 px), `i18-thank-you`, `i18-pipeline` |
| 2 | Facts empty → the hours question blank, letters without availability; generic questions on top of the form's; "Sehr geehrte" to a du posting; "(m/w/d)" in subjects; "50 %" / "50%" | The facts card until start, hours and remote are set; a fact question answered with the fact (or empty + where to set it); a standard question the form asked is left out; du read from the posting → greeting and questions; subjects without the suffix; per cent by language | `tests/test_apply_facts_address.py` (20): the card through the settings route; the override only where the AI's answer does not state the fact and nothing was ticked (the test of T135 — a ticked start date — still passes); a question that only uses such a word keeps its answer; the dedupe with the index of the answers; `form_of_address` on five texts; the greeting replaced / kept / formal / English; eight titles; the German CV's tex and `printed_text`, the letter. Smoke: the du posting through the routes. Real request 21.3. Screenshots `i18-today-facts` (+ 390 px), `i18-settings-facts` |
| 3 | The weekly pick offered companies with a pack; stale postings; the list moved under the user; "AI / ML" from a label | See T163–T164 | `tests/test_weekly_pick.py` (17): twelve start-date texts (a deadline, history and 31.02. are none); stale last and flagged; a company with a pack / a to-apply application skipped (legal form ignored); the five unchanged when a better lead arrives, new on Monday; ready / sent / a hidden one replaced; "Prepare the 3 open"; the label alone. On the copy of the owner's database (475 leads): the five are the same on a second read; the facts card is shown; the pick is five AI jobs whose titles say so |
| 4 | Required documents | In the checklist, with the sentence; CV and letter by what is saved, the rest ticked | `tests/test_apply_extras.py`: the German posting of the brief (eight documents, "kein Anschreiben nötig", the company's "Produktportfolio" is none), an English one, the route (auto ones can not be ticked → 422). Screenshot `i18-activity-documents` |
| 5 | Contacts | Read from the posting, editable, the e-mails addressed to them, a people-search link | the same file: name + title + address + LinkedIn profile of one person; "Recruiting Team" and "Human Resources" are nobody; the data-protection address is no contact; six bad inputs → 422 (an address that is none, a link to another host, `javascript:`); the follow-up's prompt has `<contact>` and the draft its `to`. Screenshot `i18-people-edit` |
| 6 | Pipeline at 390 px scrolled sideways | One column, tabs with counts, Interview first | `screenshot.py --i18`: `scrollWidth ≤ innerWidth` at 390 px on the Interview and on the Applied column; the only visible column is `interview`; picture `i18-pipeline-narrow` looked at |
| 7 | Duplicate "Cover letter saved"; reply rates; "50 %" three times | One entry per saved text; a `no_cv` row; the bank's report | `test_apply_extras.py`: Save CV (the letter goes along) + Save on the letter tab → one entry, an edited text → a second; `no_cv`; the report on a bank with three planted bullets ("50%" ≥ 3 places, the pair "40% / 50%" as a conflict) and with a number in the summary; the bytes of `master_cv.tex` equal before and after (also through the route, also on the owner's file: sha256 unchanged). Screenshot `i18-bank-hygiene` |
| 8 | Weekly review | Friday to Sunday | `test_apply_extras.py` (Thursday: none; Friday: literal title, text, applications, answers; Monday: none); smoke; in the pictures of Today |
| 9 | `window.confirm` hangs drivers | In-page dialog; the driver dismisses and reports a native one | `grep -rn "confirm(" jobhunt/web/js` → only `confirmDialog`; `screenshot.py` no longer stubs `window.confirm` — it clicks the page's dialog (`i18-prepare-confirm`) and checks `chrome.dialogs == []`; `tests/test_clock_env.py` (5) for `JOBHUNT_NOW` |

Suite: 2 699 tests (before the iteration 2 549). `scripts/smoke.py` (all sections, 65 steps; `--i18`: 6 steps against
the real process with the clock at Friday 2026-12-04), `scripts/screenshot.py` (all sections; `--i18`: 14 pictures,
four at 390 px — Today with the facts card and the review, the Activity tab, Today with an interview, the pipeline;
looked at: Today, the Activity tab twice, the pipeline at 390 px, the bank's report). Three older steps of the two
scripts were changed because the contract changed, not the scripts' luck: an application in an interview has no
follow-up event; a prepared job of the week's five is "ready" there instead of under "Ready to send"; five facts.

### 21.2 The independent review of the diff
A separate agent (read-only; its own probes against the fixture bank and a temp client, no AI) reviewed
`4cafdee..331c807`. Twenty-three findings; each fixed one has the reviewer's inputs in `tests/test_review18.py`
(70 cases), red first.

| # | Finding | Severity | What was done |
|---|---|---|---|
| 1 | A thank-you let "as we agreed, I start on Monday", "you promised", "recommended me", "wie besprochen" through — one stated "interview" switched the whole check off | high | fixed: after an interview a phrase that names the interview itself passes; what was agreed, promised, said or recommended is an error as before |
| 2 | The contact string was allowed text: "Frau Weber Kubernetes expert 10 years Terraform" licensed the sentence; a posting can supply the contact | high | fixed: the contact is only a name a greeting may use (`people`), never in `allowed` |
| 3 | A real answer replaced by a bare fact for questions that only contain a fact word | medium | fixed: an answer that passed the check is never replaced (a `fact_unstated` note says what it leaves out); questions about the past, about experience, or two in one are no fact questions |
| 4 | Without the fact in Settings the AI's guess about availability was kept | medium | fixed: emptied, with `fact_missing` (unless the user ticked a sentence of the comment) |
| 5 | Standard questions dropped by unrelated questions ("Why did you apply for a Master's programme?") | medium | fixed: "why us" needs the company or "us"; "good fit **for**", "why should we hire"; "describe … project / experience" |
| 6 | A pinned job stayed "open" and in "Prepare" after the user applied elsewhere at the company or dealt with its twin | medium | fixed: such a job leaves the five |
| 7 | `start_day` read history ("zum 1. Januar 2025 nach Berlin umgezogen", "as of December 2023 we have …") | medium | fixed: a start word, or a sentence about looking for somebody; a start word wins over an earlier date. A stale posting still ranks last (the brief: "push them down") |
| 8 | "Contact Us Today", "Kontakt: Berlin Mitte", "Kontakt: Deutsche Bahn AG" were people — and the mail's addressee | medium | fixed: after a loose word a name needs a title, a role behind it or an address that carries it; "Sarah O'Connor" is read |
| 9 | "not needed" leaked onto the neighbouring document; plain negations missed | medium / low | fixed: one pattern before the document, one after |
| 10 | An interview on a job never marked applied: Today asked for a thank-you that could not be drafted | medium / low | fixed: the day the interview is recorded is `applied_on` |
| 11 | After "Sent" the stage's e-mail was a "no word yet" follow-up on day 1 | low / medium | fixed: between the thank-you and day five there is nothing to send (409 `nothing_to_send`; the tab says so) |
| 12 | `thanked` twice → two events; a corrected time asked for the thank-you again | low | fixed. Not changed: a note after the interview counts as news (as everywhere, D-47) |
| 13 | Year 9999 → `OverflowError` in the calendar | low | fixed: 2000–2100, else 422 |
| 14 | A stored pick that is no object → 500 on Today | low | fixed |
| 15 | `form_of_address`: "du-Kultur (per du)" in a Sie posting was "du" | low / medium | fixed: "Ihre Aufgaben" / "Ihr Profil" count; "per du", "du-", "DU", "Dir." do not |
| 16 | `percent_style` broke "%20" in a link and "100%ig" | low | fixed |
| 17 | `subject_title` cut "Plug/in", "Check:in", "Sign_in" | low | fixed: only after the stem of a word for a person; "Praktikant/-in" is cut |
| 18 | `du_greeting`: "Company, Inc." → ",,"; an empty company | low | fixed |
| 19 | `bankhygiene.numbers`: ranges ("10-15%") and thousands ("1,000,000") are split | low | not fixed — a limit (21.5): the report is read by the owner, nothing acts on it |
| 20 | Ticking a document drew the whole Activity tab again and wiped what was typed | low | fixed for the tick (only the checklist is drawn again); "Sent" and the people dialog still draw the tab — a limit |
| 21 | `lettertab.js` read the open job after the awaited question | low | fixed |
| 22 | A chosen empty column of the phone's pipeline jumps back on the next render | low | not fixed — a limit |
| 23 | `prepare_offer` lost its docstring | low | fixed |

### 21.3 Two real requests (Claude CLI, `claude-fable-5-2`, the owner's subscription; the fixture bank in a temp folder)
1. `cover_letter` for "Horn & Company GmbH — Werkstudent:in Data & AI (m/w/d)", a posting that says du, the facts
   start / hours / remote set: the letter opens "Liebes Horn & Company Team,", speaks in "ihr / euch", states "ab dem
   1. Februar 2027 … 16 bis 20 Stunden pro Woche … hybrid in Berlin" (the three facts, nothing else about availability),
   writes "50 %" and "90 %"; the checker removed nothing (one `new-capitalised` note: "Bau").
2. `follow_up`, kind `thank_you`, contact "Frau Weber": "Hallo Frau Weber, Vielen Dank für das Gespräch am 3.
   Dezember …" — nothing about what was said in the interview, one bullet of the bank, no finding. **Found by this
   request:** the subject the model wrote kept "Werkstudent:in … (m/w/d)" — fixed test-first (T161).

### 21.4 Not verified — the owner's to do
- **Set your application facts** (Settings → Application facts: start, hours, remote). The app never fills them in.
- A real pack for a du posting through the page (one request each was made here, not a full pack), and a real
  thank-you after a real interview.
- The interview event in *your* calendar app (the file is RFC 5545 by the tests; no calendar was opened).
- The bank's report on your `master_cv.tex`: read here — "50%" in 2 bullets, "60%" in 2 bullets, plus whatever your
  summary says; no near-identical pair. What to merge is yours to decide.
- On the copy of your database only 2 jobs have a posting: documents, contacts and start dates of real postings
  were checked on the brief's Horn & Company wording and on synthetic postings, not on many real ones.

### 21.5 Known limits
- One interview per application (IDEAS #159). The thank-you says nothing about the interview's content (#166).
- The day, not the hour, decides Today's lines: on the interview's day the line is "Interview today", the thank-you
  is asked for from the next day on (the Activity tab offers it on the day itself).
- du / Sie, the documents, the contacts and the start date are read by patterns: a posting that is worded
  unusually is read as "unclear" (formal), "nothing asked", "nobody named", "no date". None of them is a fact the
  app states about the candidate.
- A fact question is recognised by its shape; one that is not recognised is answered by the AI under the old rule
  (only from the facts, else empty).
- The week's five are written when Today is read — the one write of a GET. A pinned job that is shown further up
  (it closes this week) holds its place: the list can show four rows.
- The bank's report tokenises ranges and thousands crudely; summaries count for repeated numbers, not for similarity.
- The pipeline's column tabs: a chosen column that becomes empty falls back to the default.

## 22. Iteration 19: the tester's findings on iteration 18, and the company's own posting (T173–T184)

2026-11-30. Rules of the iteration: the owner's Anthropic API key is not spent; at most two real requests through
the Claude CLI on temp copies (**two** were made — 22.3); `../jobHunt` (with the owner's uncommitted change to
`master_cv.tex`, dated 29 November) and `~/.jobhunt` are not touched; `data/jobhunt.db` is not written — it was read
with `mode=ro&immutable=1` and copied once into the scratch folder, where the copy was migrated; nothing is pushed.
Requests to other sites: 10 GETs to learn the shapes of the boards' answers (Personio ×3, Ashby ×2, Greenhouse,
SmartRecruiters, join.com, Lever, Recruitee) and 9 through the app's own code for the two named companies (22.3).
None to LinkedIn.

### 22.1 What was verified, and how
| # | Item of the brief | Claim now | How |
|---|---|---|---|
| 1 | "Prepare all" knocked two prepared jobs out of the five | Two of the five at one company do not count each other; a job outside the five still frees the place; "Prepare" says when two are at one company | `tests/test_iteration19.py`: the five [Twice A, Twice B, 3 others], both prepared → the same five, both "ready" (red before: both gone); one sent → the other stays; an application at a third job of the company → both leave; `same_company`. Smoke `--i19` step 1 with real packs (tectonic). Screenshot `i19-prepare-same-company` |
| 2 | Documents parser | Abbreviations end no sentence; needed / optional / later / not needed | 6 texts for `sentences`, 12 for the statuses (the brief's five wordings among them), the labels; smoke step 2; screenshot `i19-checklist-conflict` (optional and later rows greyed) |
| 3 | Thank-you lost the interviewer's e-mail | The interviewer who is one contact of the job → their address; nobody's is guessed | the route with five spellings ("Frau Weber", "Jana Weber", "jana weber", "Ms Weber", "Dr. Weber"), a stranger and another Weber (no address); smoke step 3 |
| 4 | Start-date parser | The brief's seven wordings and six more; "ab sofort" / "nächstmöglich" is "now", no date, never stale | 15 texts for `start` and `start_date` together; `stale_start` |
| 5 | Contacts | Unicode names, particles; never "Frau <first name>" | 7 names; 8 greetings; a thank-you through `write_follow_up` |
| 6 | Status mail before an interview | 409 `nothing_to_send` — with a date ahead and without a date | the route; back to `applied` → drafts again; the main smoke |
| 7 | .ics | TZID + VTIMEZONE, 30 minutes before, 09:00 the day before for a day without a time | the file read back with `icalendar` 7.3: winter + 1 h, summer + 2 h, the file's own rules against the tz database for seven moments (both changes of 2027, 2036), the alarms, no VTIMEZONE without a time, no parser errors on a file with a deadline and an interview with umlauts and a semicolon |
| 8 | Small UX | See T178, T180–T182 | one test each: the checklist's steps by status; "Start here" by company; the note after two days; the two reasons for a short list; `address_mix` (6), the yellow note in letter, answers, e-mail; `natural_dates`; the five prompts; `fact_conflicts` (14 + 10 of the review) and the route |
| 9 | IDEAS #158 | See T183 | `tests/test_careers.py` (74): names (9), links (13), the seven listings (recorded: five; after the documentation: Lever, Recruitee), ten answers that are none, the matching, one GET per host (9 hosts, 18 addresses with robots.txt, none twice), the day cache (23 h / 25 h), nothing requested without a click, robots.txt (Disallow, 5xx), a silent site, a known board, a redirect to another host, the seeding, the routes (search, choose, the listing's text as the fallback, a paste, the week's five, an import leaves the link), the guard (`fetch_page`: LinkedIn — also behind a redirect —, a private address, a picture, 2 MB). Smoke `--i19` step 4. Screenshots `i19-company-*`, `i19-posting-*` |

Suite: 2 918 tests (before the iteration 2 699). `scripts/smoke.py`: all eight sections (the main one 65 steps; `--i19`:
4 steps against the real process, the clock at Friday 2026-12-04, real tectonic for two packs). `scripts/screenshot.py`:
all sections (156 steps before `--i19`); `--i19`: 12 pictures, four at 390 px (`scrollWidth ≤ innerWidth` checked) —
looked at: Today's five, the question before "Prepare", the window of results (wide and 390 px), the Posting tab's
panel (wide and 390 px), the checklist (wide and 390 px). Changed in older steps because the contract changed: the
main smoke's checklist (no follow-up step in the interview stage) and its follow-up (409, then the user's own
choice; the day written out); `--i18`: the calendar's `DTSTART;TZID=…` and the thank-you's written-out date; one test
of iteration 17 ("Start here" shows a company once), one of iteration 18 (409 before the interview), one of review 3
(an ISO day is printed written out).

Found while looking at the pictures: the search's button called jobs without any link "LinkedIn-only" (now "without
a link the app can read"); with fetching switched off the window said "28 requests" although none was made
(`FetchingOff`: none is counted, and the search says that fetching is off).

### 22.2 The independent review of the diff
A separate agent (read-only; its own probes, no network, no AI) reviewed `f96621b..HEAD` before these fixes.
Fifteen numbered findings (two high) and eight suspicions; each fixed one has the reviewer's inputs in
`tests/test_review19.py` (58 cases), red first. Two of my own were found the same hour (a host label over 63
characters; the offline count) and are in `tests/test_careers.py`.

| # | Finding | Severity | What was done |
|---|---|---|---|
| 1 | `surname_greeting` got the company and the job title as "names": "Sehr geehrte Frau Fischer," at "Fischer Consulting GmbH" became "Frau GmbH,"; "Herr Martin" with the contacts Peter Martin and Martin Schulz became "Herr Schulz" | high | fixed: only people are passed (the contact; the posting's contacts) — and a word that is a known family name is never replaced. `match_contact`: a contact of one word without a title matches only a name of one word |
| 2 | `linkedin.com.` (a trailing dot) was requested — by the posting fetch as well; `careers._never` and `candidate_links` agreed | high | fixed: one `never_fetched(host)` (dot and case), used by the guard (so also for a redirect), `candidate_links` and `careers` |
| 3 | A company name of more than 63 characters crashed the search (`UnicodeError` from the resolver); `"[" * 200000` raised `RecursionError` out of the parser | medium | fixed: names longer than a host label are not tried; the guard reads `UnicodeError` as "not found"; an answer nested beyond reading is no listing |
| 4 | Quadratic time on a hostile listing (16 000 unclosed tags: 6–17 s; many minutes at 2 MB) | medium | fixed: Personio's file and join.com's page are cut with `str.find`; 40 000 tags in under 2 s (test) |
| 5 | `sentences.spans` quadratic in the number of full stops (120 kB: 37 s) — on every `GET` of a lead | medium | fixed: the word before a full stop is looked for in the 40 characters before it; 60 000 sentences in under 2 s |
| 6 | The city rule dropped the right job: München / Munich, Köln / Cologne, a country as the lead's place, "Berlin, Hamburg" | medium | fixed: a few cities under one spelling, a country or "remote" names no place, every part of the offer's place counts |
| 7 | False conflict lines: "up to 20" against 10–15, "mindestens 16" against 20, "2 days a week", "bewirb dich ab sofort" beside a dated start | medium | fixed: "up to / max / bis zu" is a ceiling, "mindestens / at least" a floor (in the posting and in the fact), days are no hours, a dated start counts before "right away" |
| 8 | False "optional" / "later": "Lebenslauf plus Zeugnisse", "(optional mit Foto)", "…, später lernen wir uns kennen", "we will later review your CV", "kann auch später aktualisiert werden"; missed "ist bei uns kein Muss" | medium | fixed: "a plus" needs its article, the bracket says only "optional", "later" ends its clause or stands directly before the document |
| 9 | The five changed between two `GET`s (a sibling that was applied to and hidden) | medium / low | fixed: "outside the five" is decided before the pass |
| 10 | Misleading messages: a known board that answers 404 "lists no open job — possibly gone"; 100 of 450 jobs read "and none looks like this one"; boards that timed out named as "tried"; nothing said for a company without a name | low / medium | fixed: "did not show a job list"; "only the first N were looked at"; who did not answer is named; a company without a name says so |
| 11 | robots.txt: no wildcards in `urllib.robotparser`; a 429 remembered as "allowed" for a day | low | fixed: the app's own reading of the rules (RFC 9309: the agent's group else `*`, `*` and `$`, the longest rule, 500 000 characters); 429 and 5xx allow nothing and are asked again. Not changed: the rules are read for the agent "JobHunt" while the request carries the browser's User-Agent of every other fetch of the app (22.5) |
| 12 | Five letters in common made "Marketing" = "Marketplace", "International" = "Intern" | low | fixed: one word is the other with an ending of at most four letters |
| 13 | "Nach unserem Start im März 2020 …" was the job's start | low | fixed ("nach …", "after …", "unser", "our" before a start word) |
| 14 | `natural_dates` inside a link's query; 2026-02-31; "2026-12-03.5" | low | fixed |
| 15 | "Klasse B. Bitte …" was one sentence; "12. Marketing" read as a day of March | low | fixed |
| — | suspected: "Company site" in `job.md`'s "Found via:" | — | confirmed and fixed (`found_via_of`) |
| — | suspected: `choose` fetched the lead's first link, not the picked one, for a job that has other links; stored links with a user name or a private address | — | confirmed and fixed: the picked page is fetched; `pickable` refuses a user name, localhost, a private address (422) |
| — | suspected: no way back from a wrong pick | — | fixed: "Not the right job — remove the link" (`DELETE …/company-posting/link`) |
| — | suspected: `web_cache` is never pruned | — | fixed: rows of earlier days go when a new one is written |
| — | suspected: Personio's `.com` boards asked on `.de`; an explicit `kind: "status"` during the interview stage still drafts; the five-in-one click can take minutes when hosts hang | — | not changed — limits (22.5); the explicit kind is D-62 ("the user's choice wins") |

### 22.3 Real requests
**Two through the Claude CLI** (`claude-fable-5-2`, the owner's subscription; the fixture bank in a temp folder):
1. `follow_up`, kind `thank_you`, German, contact "Frau Özlem Yılmaz": "Sehr geehrte Frau Yılmaz, vielen Dank für
   das Gespräch am 3. Dezember 2026 …" — the family name, the date written out, "Sie / Ihnen" throughout, one bullet
   of the bank ("50 %"), no finding.
2. `follow_up`, kind `status`, German, `address: du` (the prompt that said "formal" until this iteration): "Hallo
   zusammen, ich habe mich am 20. November 2026 bei euch … beworben. Könnt ihr mir sagen …" — du throughout, no
   finding.

**The two named companies through the app's own code** (`careers.search` with the real `fetch_page`, on the copy of
the owner's database):
- contentbird GmbH — "Werkstudent*in Forward Deployment Content Agents (m/w/d)" (lead 74): 2 requests (robots.txt,
  `/xml`), 9 jobs listed, first candidate the same title, Berlin, `working_student` (score 1.25); second "Forward
  Deployment Specialist …" (full-time, 0.87). The job's page was then read by the posting fetch: 2 471 characters.
- Moss — "Working Student Finance (f/m/d)" (lead 397): 5 requests — `moss.jobs.personio.de/robots.txt` says
  `Disallow: /` (another company's board: obeyed, not asked), join.com has an empty page under that name, Ashby
  lists 33 jobs: first candidate the same title, Berlin (1.25); second "(Associate) Finance Manager" (0.68, "not
  listed as a student job"). The page was read: 4 339 characters.

**On the copy of the owner's database, without a request:** 139 of 475 leads (100 companies) have no link but
LinkedIn's. The import's seeding gives 82 companies a source (31 Personio, 9 join.com, 6 Ashby, 4 Greenhouse, 2
SmartRecruiters, 30 sites) — but only 6 of the 100 LinkedIn-only companies (20 leads; a listable board for 2 of
them, 3 leads): 15 of the 100 have another lead with a readable link at all, and most of those links are job
portals. The brief's "38" could not be reproduced with the app's notion of a company's own host.

### 22.4 Not verified — the owner's to do
- **The hit rate.** 2 of 2 is no rate. One run over the 100 companies costs about 2 000 small requests the first
  time (IDEAS #169) — yours to allow.
- The search through the page against the real internet (here: the code path with the real guard, and the page
  against recorded listings).
- Lever and Recruitee were written after their documentation, not recorded — no lead of yours links there.
- The interview in *your* calendar app: the file is read back by a parser here; no calendar was opened.
- A real pack for a job found this way (search → "This is the job" → Prepare).

### 22.5 Known limits
- One name per board on the hosts that serve every company ("one GET per host"): a company whose Ashby or
  Greenhouse name is not its name in one word is not found there (IDEAS #168). join.com's names are often a domain
  ("chaptersgroupcom") — rarely guessed.
- A guessed board can be another company's with the same name; only the title, the city and the kind of job stand
  against that, and the user's click. A board that forbids robots is not read (moss.jobs.personio.de).
- A company's own site (Workday, SuccessFactors, …) is linked, not listed (#167). Personio's `.com` boards are asked
  under `.de`.
- The matching is by words: a retitled job ("Werkstudent KI" ↔ "Working Student Applied AI") is found only through
  the small list of German ↔ English words; cities under two names only for a handful.
- robots.txt is read for the agent "JobHunt"; the request carries the browser-like User-Agent of the posting fetch.
- The search of the five runs one job after another (5 s per request at worst): a minute or more when sites hang.
- du / Sie: "Sie" at the start of a sentence is not flagged (it may be "she"); the note does not rewrite.
- A conflict is read from the fact's text each time; a fact without a day or a number is not compared (#174).
- The week's five: a pinned job shown further up still holds its place (the line under the list now says which).


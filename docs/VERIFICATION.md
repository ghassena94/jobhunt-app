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
Pull. Offline it is covered against a bare repository (tests and `scripts/screenshot.py`).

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

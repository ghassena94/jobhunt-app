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

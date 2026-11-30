# JobHunt — Spec

Companion to `DESIGN.md` (how) and `TICKETS.md` (order). Terms in **bold** on first use are defined in DESIGN §1.

## 1. Problem

The candidate (a Master student looking for a working-student job, ≤20 h/week, Berlin or remote in Germany) has ~500 **leads** in markdown files, a LaTeX **bank** of true CV bullets, three **base CVs**, and a static dashboard. Tailoring a CV for one posting today means: copy a prompt from the dashboard, paste it into Claude Code, wait, compile, check the page count, update the tracker by hand. It takes minutes of attention per job, state lives in the browser's localStorage and in markdown, and nothing checks that a tailored CV still contains only true facts.

## 2. Solution

A local web app (`./run.sh` → `http://127.0.0.1:8765`) that looks like the current dashboard and adds:

1. **Make CV** — click on a job, optionally type a **comment**, get a compiled, 1-page, fact-checked CV for that posting; review what changed; regenerate with **feedback**; save it into the existing `application_cvs/` workflow; publish to GitHub/Overleaf with one explicit click.
2. **Bring your own AI** — an Anthropic API key, or the user's Claude subscription through the locally installed Claude Code CLI.
3. **A real pipeline** — leads, saved jobs, applications with status and follow-up dates in SQLite, kept in sync with the markdown files.
4. **Better decisions** — posting fetch, working-student check, fit analysis, keyword coverage, cover letter, interview prep.

## 3. User stories

MVP = stories 1–24. Enhancements = 25–42. Iteration 2 = 43–47. Iteration 3 = 48–53.

**Start and browse**
1. As the candidate, I start the app with one command and it opens on my leads, so that I do not rebuild a static page.
2. As the candidate, I see all leads from `job_leads.md`, `job_leads_remote.md` and `job_leads_alerts.md` as cards with the dashboard's look, so that nothing I already collected is lost.
3. As the candidate, I search and filter by scope, category, freshness, fit, listing status, remote type and platform, and sort by newest/fit/company, so that I find the right jobs fast.
4. As the candidate, a job that appears in several lists is shown once with all its platform links, so that I do not apply twice.
5. As the candidate, I save (bookmark) and hide jobs and this survives restarts and browsers, so that my triage is not tied to localStorage.
6. As the candidate, restarting the app or re-importing never duplicates leads or resets my saved/hidden/application state.

**Connect AI**
7. As the candidate, I paste an Anthropic API key in Settings and choose a model (`claude-fable-5-2` default, `claude-opus-5-5`, `claude-sonnet-5-5`), so that the app can generate CVs.
8. As the candidate, I can instead choose "Use my Claude subscription", which uses my local Claude Code CLI, so that I need no API key and the app never sees my credentials.
9. As the candidate, after saving I only ever see a masked key, and the key is in no log, no response and no repo file.
10. As the candidate, I press "Test connection" and get a clear ok or an actionable error (bad key, CLI missing, not logged in).

**Make CV**
11. As the candidate, I click "Make CV" on a job card, optionally write a comment, and get a tailored PDF, so that tailoring costs one click.
12. As the candidate, I see progress stages while it runs and a clear, actionable message if it fails.
13. As the candidate, the CV is always exactly 1 page; if the draft is too long the app drops the least important bullets itself and tells me which.
14. As the candidate, Education and every employer are always in the CV, with titles, dates and places exactly as in my bank.
15. As the candidate, the CV never contains a number, tool, employer or date that is not in my bullet bank; anything the AI tried to add is removed and reported to me.
16. As the candidate, I see what changed against the base CV (reworded bullets with a word diff, swapped-in, removed, dropped-to-fit) and the AI's short rationale, so that I can review in a minute.
17. As the candidate, I paste the job posting text for a lead, so that the CV is tailored to the real requirements and not only to the title.
18. As the candidate, I regenerate with feedback ("shorter summary", "lead with the agent work") and get a new version while older versions stay viewable.
19. As the candidate, special characters in company names, postings or AI output (`& % $ # _ { } \ ~ ^`) can never break the PDF or run LaTeX commands.

**Save and track**
20. As the candidate, "Save to applications" writes `application_cvs/<category>/<YYYY-MM>_<Company>_<Role>/{job.md,cv.tex,cv.pdf}` in my CV repo, so that the Overleaf workflow keeps working.
21. As the candidate, saving adds the application to `tracker.md` with status `to-apply`, and "Mark applied" sets `applied` with today's date.
22. As the candidate, existing rows in `tracker.md` are imported, so that the app and the file agree.
23. As the candidate, nothing is committed or pushed unless I click a button for it.
24. As the maintainer, one command runs the test suite offline, and a smoke script proves Make CV works end-to-end with the fake provider and real tectonic.

**Enhancements**
25. As the candidate, I click "Commit & push", see the files that will be committed, confirm, and get a reminder to pull into Overleaf.
26. As the candidate, the app fetches the posting text from the job link when the site allows it, and asks me to paste when it does not.
27. As the candidate, I am warned when a posting looks full-time, internship-only or above 20 h/week, before I spend time on it.
28. As the candidate, I get a fit analysis (must-haves matched/missing, red flags, score, suggested category) for a posting.
29. As the candidate, I see keyword coverage for a CV version: which posting keywords are in the CV, which are in my bank but not used, and which I do not have (never to be claimed).
30. As the candidate, I manage applications on a kanban board with the six statuses, so that I see my pipeline at a glance.
31. As the candidate, each application has a next step, a follow-up date and notes; due follow-ups appear on Home.
32. As the candidate, an application with no news for 21 days is suggested as "ghosted".
33. As the candidate, each application has a timeline (CV saved, applied, status changes, notes).
34. As the candidate, I press Sync to pull the CV repo and re-import, and I see what was new, merged or gone and when alerts were last ingested.
35. As the candidate, freshness is computed from the posting date every day, so that "this week" is true today.
36. As the candidate, I add a job by hand (link + title + company) and it is exported to `job_leads_app.md` in the same table format.
37. As the candidate, I ask for a German CV (toggle or comment) and get German section titles and bullets with the same fact rules.
38. As the candidate, I generate a cover letter for a job from my bank and the posting, edit it, and save it next to the CV.
39. As the candidate, I get an interview-prep sheet: likely questions, which of my bullets answer them, questions to ask, gaps to prepare.
40. As the candidate, I browse my base CVs and all tailored CVs as PDF previews, and read my research report inside the app.
41. As the candidate, I override the category for a job before generating.
42. As the candidate, Settings shows whether my bullet bank parses cleanly and whether tectonic and the Claude CLI are installed.

**Iteration 2 — applying this week**
43. As the candidate, a German CV is written to the length a German page holds, so that the AI decides what to leave out and not the page-fitting step. (T29)
44. As the candidate, the "why" I read next to a CV describes the CV as it finally is, also after bullets were dropped or reverted. (T30)
45. As the candidate, I see on the card and on Home when a job I saved closes within a week. (T31)
46. As the candidate, a job I saved gets its fit score without a click once it has a posting, and my saved jobs are sorted by it. (T32)
47. As the candidate, one click gives me the CV, a cover letter and true answers to the application form's questions, and I can paste the form's own questions. (T33)

**Iteration 3 — the week of applying in one place**
48. As the candidate, I type my earliest start, hours per week, pay expectation and notice period once, and letters and form answers state them without my repeating them per job. (T34)
49. As the candidate, I am told when an answer, a letter or a CV bullet presents a course or a skill word as project or work experience, and a seniority word passes only when my bank has that very word. (T35)
50. As the candidate, Home starts with what to do today — follow-ups due, saved jobs closing this week, applications ready to send, new leads — each with one next action. (T36)
51. As the candidate, I download my deadlines and follow-up dates into my calendar, and the jobs I still have to apply to are in the order of their deadlines. (T37)
52. As the candidate, I have the documents for my best saved jobs prepared one after another with one click, and I can stop the rest. (T38)
53. As the candidate, I see when a job was posted again or came back to the lists, and when I already applied at the same company. (T39)

**Iteration 8 — from draft to submitted application in one sitting**
54. As the candidate, my cover letter is a one-page PDF that looks like my CV — my header, the date, the company's address when the posting has it, a subject line — and I upload it as it is. (T69)
55. As the candidate, the two PDFs are named the way a recruiter files them (`Aicha_Ghassen_CV_Siemens.pdf`, `Aicha_Ghassen_Anschreiben_Siemens.pdf`), Save puts them into the application folder, and one button downloads both. (T69)
56. As the candidate, the letter and the answers for a job are in the language of the CV I made for it, without my choosing it again. (T70)
57. As the candidate, a sentence the fact check wrongly removed from my letter comes back with one click, where it stood. (T73)

### Iteration 11 — any user connects their own Overleaf CV
- As a new user I paste my Overleaf project's Git address and a token, and the app works on my CV — without GitHub in between, and without my token ending up in a file of the project, a log or a URL.
- As a new user whose CV is not in the app's format I get my CV proposed as a bullet bank, see every word the proposal has that my CV does not, and nothing is written until I agree.
- As the owner my existing folder keeps working without a single setting changed.
- As a user I am told in plain words when Overleaf refuses: wrong token, a plan without Git access, wrong address, offline.

### Iteration 12 — a comment that is carried out, or said to be not
- As the candidate I write "show only LinkedIn and GitHub, keep the link" or "call the section Projects" and the page changes exactly so — without the AI touching my header, and without my projects disappearing. (T99, T100)
- As the candidate I set those link texts and titles once in Settings, or for one job in the CV studio, and no AI request is spent. (T103, T106)
- As the candidate I write "add that I built …" and it is in this CV, marked as mine, and offered for my bullet bank — where it only goes when I have read it and clicked. (T101, T104)
- As the candidate I see, in yellow on top of the result, what I asked for and did not get, why, and the button that gets it. (T102, T106)
- As the candidate I do not have to repeat myself: what I asked two revisions ago still holds. (T102, T103)
- As the candidate I am told why a CV came out German, and can switch. (T103, T106)

### Iteration 13 — projects for this job
- As the candidate I ask "search for projects that fit and add them" and am not just refused: I get two or three projects I could build for this posting, clearly as ideas — none of them on my CV. (T109, T113)
- As the candidate I write in one sentence what I built and get a project entry — title, type line, bullets — that says what I said and shows me every word it added. (T110, T111)
- As the candidate I add that project to my bullet bank as a new entry after seeing the diff, and never otherwise. (T108, T111)
- As the candidate I put the new project into the CV I am looking at without spending a request, and the page still fits. (T112)
- As the candidate I move a bullet that landed under my degree into a project of its own. (T112)
- As the candidate I can trust that a project entry says nothing I did not write: a word the AI added blocks saving until I remove it or write it myself; an idea is never a fact. (T111, T116, D-40)

## 4. Implementation decisions

(Full detail in DESIGN; ids match.)

- **D-1** Python + FastAPI + stdlib sqlite3 + Pydantic; `uv`; `./run.sh`. No ORM, no task queue.
- **D-2** Vanilla JS SPA without a build step, ported from `dashboard/template.html`; no runtime CDN.
- **D-3** One local process on `127.0.0.1`; background thread pool; polling for progress.
- **D-4** `create_app(Deps)` composition root; modules take dependencies as arguments.
- **D-5** Facts never pass through the AI: headers, dates, employers come from the parsed **profile**.
- **D-6** The AI returns a **CV draft** (structured; each bullet names its bank `source_id`); the app renders LaTeX with strict escaping. The AI never writes LaTeX.
- **D-7** One inline format, **rich text** (`**bold**` only), between TeX, AI and renderer.
- **D-8** The **fact-guard** is deterministic. Errors trigger one AI repair round, then a deterministic revert to the bank bullet. A stored **CV version** always has zero guard errors and exactly 1 page.
- **D-9** One AI seam `AIProvider.complete_json` + `ask()`; adapters `anthropic`, `claude_cli`, `fake`. No claude.ai OAuth in the app.
- **D-10** Anthropic adapter: streaming `beta.messages.stream`, `output_config.format` JSON schema, adaptive thinking (no `budget_tokens`), no sampling params, no prefill, `stop_reason == "refusal"` handled, `fallbacks="default"` with beta `server-side-fallback-2026-07-01`, system prompt cached.
- **D-11** CLI adapter: `claude -p --output-format json --json-schema …` with tools disabled, settings/MCP ignored, empty cwd, API-key env vars removed.
- **D-12** Secrets in `~/.jobhunt/config.json` (0600). Data in `jobhunt-app/data/` (gitignored).
- **D-13** SQLite is the source of truth for state. Lead-list markdown files are import sources owned by the existing workflow; the app writes only `tracker.md`, `job_leads_app.md` and application folders.
- **D-14** Import is idempotent and merges duplicates by a set of keys (LinkedIn job id, normalised URL, company+title). Nothing is deleted; vanished leads are marked `gone`.
- **D-15** Compile with tectonic behind a `Compiler` seam; page count with `pypdf`; **tighten** by dropping the highest `priority` number first.
- **D-16** Saving follows the existing folder convention; git only on an explicit action, explicit paths, `pull --ff-only` first, no force.
- **D-17** Posting text is untrusted: delimited in prompts, escaped in LaTeX and HTML; fetch has SSRF guards.
- **D-18** No personal data in the app repo; tests use a synthetic persona fixture.
- **D-19** One language per application (since T63; before: default English, German via toggle or comment): the EN / DE button, else a comment that asks for a language, else the Settings default, else the posting's language (German title or English without a posting). The app decides and says so before generating; the AI is told. Entry titles are not translated. Since T70 what goes out with a CV — letter, answers, prep sheet, follow-up — is on Auto in the language of the CV the job already has (after the button and a comment, before the Settings default).
- **D-20** Cover letter and interview prep are markdown/structured text, not LaTeX/PDF. **Changed by T69 for the letter:** the letter is still written, checked and edited as plain text (`cover_letter.md` is the source), and the app sets that text as a one-page PDF in the CV's design for the upload — the CV's own preamble and header, everything escaped like a CV, read back like a CV. The prep sheet stays text.
- **D-21** Upload files (T69): the two PDFs of an application are saved and downloaded under the names a recruiter files them by — `<Last>_<First>_CV_<Company>.pdf`, `<Last>_<First>_Anschreiben_<Company>.pdf` (German) / `_Cover_Letter_` (English). The name comes from the CV header, never from the app; parts are ASCII letters and digits only. `cv.pdf` / `cv.tex` stay beside them (Overleaf, tracker). One Save of the CV takes an existing letter along.
- **D-22** Strict but not paranoid (iteration 9): a rule of the fact check is judged by what it removes that is **true** as well as by what it catches. `tests/test_true_facts_corpus.py` holds true and false sentences about a copy of the real bank (no personal data: person and companies renamed); no true sentence may be an error, and the numbers of `VERIFICATION.md` §12 are asserted. A new rule adds its true neighbours to that corpus first. False sentences the lexical check can not remove without removing true ones are listed there as known misses, not hidden.
- **D-23** The app may open Finder and nothing else on the user's desktop: "Show in Finder" (T78) runs macOS `open -R` with one absolute path as an argument list, only for an Application folder of the CV repo or a file directly in it, never through a link. Tests, smoke and screenshots never run it (`Deps.reveal` is injected; `JOBHUNT_NO_REVEAL=1`).
- **D-24** LinkedIn profile kit (T79): text to copy by hand — the app never talks to LinkedIn. The AI words it; title, organisation and dates of a role, and the list of skills, are the Bank's. Every sentence is fact-checked like a letter's, and a role text additionally against its own entry (`attribution`).
- **D-25** A request is not spent on a job title by accident (iteration 10, T82): without a posting, Generate and Apply pack first read the posting from the job's own link (no AI); when that is not possible the user chooses — paste it, or the title only. Nothing is refused: "Use the title only" stays one click away.
- **D-26** The app says where git goes (T85): the repository `origin` points to is shown before every pull and push and in Settings, as host and path — a user name, password or token in the URL is never part of any answer. The app does not change the remote; after a rename the user runs one git command the app names. (The GitHub repository is `ghassena94/jobHunt` since 2026-11-29; the local folder stays `cv_auto_edit`.)
- **D-27** "Connected" means a request went through (T86): a provider that is only chosen is shown as "chosen — not tested yet" until **Test connection** succeeded for it. The one AI request that follows no click on an AI button — the fit analysis of a saved job whose posting is stored (T32) — is announced on the Posting tab before the save.
- **D-28** The user guide is a test (iteration 10): before a session with the owner, `docs/USER_GUIDE.md` is walked literally in the real UI on a copy of the real CV repo, findings go to `docs/UX_WALKTHROUGH.md` with a severity, and each fixed finding becomes a check of `scripts/screenshot.py` (`first_session`).
- **D-29** The CV repo comes from a **CV workspace** (iteration 11, T89): one seam, three sources — an Overleaf project over Overleaf's own Git access (the default for a new setup), a GitHub repository, or a folder on this Mac. A config without a workspace is the folder it always was, so the owner's `../jobHunt` needs no migration. The rest of the app still sees one folder (`Deps.cv_repo()`).
- **D-30** The Overleaf token lives in one place (T90, T91): the macOS Keychain when it is there, else `~/.jobhunt/config.json` (0600). It reaches git through an environment variable of the one process that needs it and an inline credential helper — never a URL, `.git/config`, an argument, a log line or an answer of the API; the UI shows a hint (`olp_…x9Zk`). The Mac's own credential helpers are switched off for these calls so the token is not copied into a second store.
- **D-31** An imported CV is the source of truth, the AI only restructures (T94): every word and number of a proposed bullet bank must stand in the text that was read; what does not is shown and blocks the write. Only the user may add to it, knowingly — the same rule the fact guard applies to a tailored CV, one step earlier.
- **D-32** The app writes its own format and leaves the user's file alone (T94, T96): the bank and base CVs are written as `resume.cls` documents beside the user's `main.tex`, which is never changed. A tailored CV is typeset with the workspace's `resume.cls` when it has one, else with the app's bundled class — the look of a moderncv or awesome-cv original is not reproduced (out of scope for step 1).
- **D-34** **Layout is the app's, not the AI's** (T99, T100): the text of a header link and the title of a section are changed by `cv.layout` + `render_cv`, deterministically. The AI may *ask* (`layout_requests`, data validated by the app — never LaTeX); the user may set them without any AI (Settings default; per CV in the studio). The address of a link is never changed, the mail address never relabelled, a label may only name its link, and a rename never removes entries.
- **D-35** **One rule for a fact stated in a comment** (T101): a fact the candidate states about their own work in the comment or the feedback **may be used in this CV** — it is their statement, marked "from your comment" — **and is offered as a bullet for the Bank**; it enters the Bank only by D-36. The app, not the AI, decides whether a proposed bullet is such a fact: every number, tool, name, rank and content word must be in the comments of this chain or in the Bank. The posting is never a source of facts; a fact the candidate did not state is still refused and listed under "not done". Prompt (rule 12) and guard say the same, so two runs with the same request cannot diverge the way runs 4 and 5 did. **Amended in iteration 14 (T117): a fact needs a statement of doing.** Not every word of a comment is stated: only where the candidate says they did, built, used, led or achieved something — first person in the past or perfect ("I built", "we have used", "ich habe … gebaut"), a short list of present verbs ("I use"), a past-tense line ("built an …"), "my part was …", or what follows an "add …" / "hinzufügen". A request to emphasise ("emphasize SAP"), a question ("is it ok to mention SAP?"), a wish or a plan ("I want to learn Spark"), somebody else's work ("my teammate built …") and a denial state nothing; `commentfacts.stated` decides, deterministically, part by part of each sentence. The same holds for the comment of a cover letter and of the form answers and for "You said" of the Projects panel, where a plain description counts (the text is about the candidate's own work by its place) but those five do not. A small, fixed list of neutral verbs (`NEUTRAL_VERBS`: wrote, built, developed, implemented, designed, created, made, worked) is no added word where the candidate's text states the work as theirs (T119) — never a noun, a tool, a number or a rank.
- **D-36** **The app may write `master_cv.tex` — one bullet, one click** (T104; amends "the app never edits the Bank"): only `bank.add_bullet`, only from "Add to bank" after the user has seen the diff, only an `\item` into an existing entry, escaped, verified by parsing. Never from a CV run, never from an AI answer directly. Not committed; the next Commit & push offers the file.
- **D-37** **A refusal is data and is shown first** (T102): `not_done` items (`request`, `reason`, `how_to_fix`, `kind`) from the AI and from the app's own validation are stored with the version and shown above the rationale with the action that resolves them. The rationale stays prose about emphasis.
- **D-38** **Feedback adds up** (T102, T103): the Comment and every Feedback of a chain stay in force; a repeated request is carried out or listed; the layout of a job, the facts of earlier comments and what was left undone travel with the chain (and the layout also to a new CV of the job).
- **D-39** **The app may write a new project entry — one entry, one click** (T108; amends D-36, closes IDEA #123): `bank.add_entry` writes one `rSubsection` (title, type line, 1–3 bullets, an optional link as plain text) after the last entry of a project section of `master_cv.tex` (a new "Projects" section only when the bank has none), `bank.add_bullets` several bullets into an entry. Only from the write route after the diff; everything escaped; the new file must parse to the old bank plus exactly that entry — summary, skills, every other entry and marker compared — or nothing is written. A new job or degree is still the user's edit by hand.
- **D-40** **In the Projects panel, too, the app never invents CV facts — added words block saving** (T110, T111; restored in iteration 14, T116). `projects.check_project` finds every word of a project entry that is not in the user's own text — content words, numbers, short tool names, the link — and the UI marks them. An entry with such a word is **not written**: preview and write answer `409 added_words`, whatever the request carries, and the check is made again at that moment (the stored `added` is not trusted). The user has exactly two ways on: **remove** the word from the professional version, or **write it into "You said"** — their own text is the only source of a fact. An idea alone is never a fact: an entry derived from a suggestion can be saved only once every content word of it is backed by text the user typed; the button on an idea is "Start from this idea". **History:** iteration 13 relaxed this (a tick "This is true for me — add it as it is", `accept_added` / `accepted`, `confirmed_added` on the draft) on the strength of a sentence taken to be the owner's instruction ("delete the constraint *never invent CV facts*"). The owner has **not confirmed** that instruction, so the relaxation is **withdrawn pending the owner's decision**. **The alternative stays documented as an option the owner may choose later:** the check informs instead of forbids — the marked words are written after an explicit, per-word confirmation that is recorded with the draft (IDEAS: per-word confirmation log). It would be a change to this decision, made by the owner in the main chat, not by an iteration. **Scope:** a CV run, a cover letter and the answers keep the fact-guard as it was (D-8, D-31, D-35); entries written in iteration 13 with the tick are in `master_cv.tex` as the user confirmed them — the app does not remove them.
- **D-41** **An idea is advice** (T109): project ideas are stored with the job (`project_ideas`), shown as "idea — not on your CV", and reach neither a CV prompt, a CV, nor the bank by themselves. The only way from an idea to the bank is a draft the user asks for and confirms (D-40). The bank is no source for a new project either: a tool or a number of another entry is not the user's statement about this one.
- **D-42** **A project goes into a CV without the AI** (T112): `RunService.add_bullets` makes a new version from a stored one — the bank's bullets word for word, the fact-guard on the whole draft, Tighten for the one page (never dropping the new bullets), the job's layout kept. It refuses rather than repairs (`entry_refused`, `cannot_fit`): the AI route is a regenerate, where the project is a bank entry like any other.
- **D-43** **A fact printed twice is said; the user decides** (T121): when a CV version prints a fact of a comment and a project entry of the Bank that say the same thing (`projects.same_fact`: shared content words, no AI), the version says so and offers one click — "Keep only the project": a new version without the comment's bullet, made by the app. The app never removes it by itself (two bullets with the same words may be two things).
- **D-44** **Prep for a CV is advice, per version** (T122): `prep.cv_prep` — one request — gives, for every bullet a CV version prints, the question it invites and the STAR story to have ready; where the bullet does not say it the sheet says "Have ready: …" instead of inventing it, and what a story says beyond the Bank is listed. A bullet that is a fact of a comment is marked "be ready to explain" by the app (not by the AI). Stored with the job per version; reaches no CV, letter or bank.
- **D-45** **Reminders and reply rates are derived, not stored** (T123): days since an application, the one-week / two-week reminder in Today (status `applied`, no follow-up date, a quiet week) and the reply rate per CV category are computed at read time from the Application and its events.
- **D-46** **A language request that names both languages decides nothing** (T120): `language.unclear_request` — the CV follows the next rule of the order (D-28) and the request is listed as "not done" (kind `language`) with the way to say it.
- **D-33** One loopback exception to "tests never use the network" (T91): the token path is tested against a git HTTP server on 127.0.0.1 inside the test process; nothing leaves the machine.

## 5. Module interfaces

See DESIGN §3. The interfaces that other tickets depend on and must not change without updating DESIGN:
`cv.layout.Layout`/`resolve`, `cv.commentfacts.adopt`, `bank.add_bullet`, `ConfigStore`, `Store`, `parse_cv_tex`/`load_profile`, `tex_to_rich`/`rich_to_tex`, `AIProvider`/`ask`, `CvDraft`/`normalise`, `guard.check`, `render_cv`, `Compiler`, `generate_cv`, `RunService`, `import_all`/`export_tracker`, `save_version`/`set_status`/`GitRepo`.

## 6. Testing decisions

Rules (from `.claude/skills/tdd`): tests go only at the seams below, through the public interface, red before green, one vertical slice at a time. No mocking of our own modules; fakes exist only at the four real seams (AI provider, compiler, git, the process/SDK boundary). Expected values are literals written by hand, never recomputed by the code under test. The owner was AFK, so these seams are **agreed by the lead engineer** and are binding for implementers.

| # | Seam (interface under test) | Catches | Does not catch |
|---|---|---|---|
| S1 | `cv.pipeline.generate_cv` with `FakeProvider` + `FakeCompiler` (and one `@tectonic` test with the real compiler) | The whole promise: comment → draft → guard → repair/revert → 1 page → change report; invented facts never reach the result; tighten order and floors; error mapping | Real model quality; visual layout |
| S2 | HTTP API through `fastapi.testclient.TestClient(create_app(test_deps))` | Routes, status codes, error envelope, run lifecycle, key masking, Host/Origin/CSRF checks, PDF serving, persistence across app re-creation | Browser behaviour |
| S3 | `leads.importer.import_all` / `export_tracker`, observed through `Store` methods and the written files | Column parsing of all list formats, dedupe/merge, idempotency, state preservation, tracker round-trip | Future format changes in the hand-written lists |
| S4 | `richtext.rich_to_tex` / `tex_escape` and `cv.render.render_cv` (one `@tectonic` compile of hostile strings) | LaTeX injection, broken compiles, bold conversion, fixed section order | Typography taste |
| S5 | `profile.parse_cv_tex` / `load_profile` on the fixture repo | Entry/bullet/alternative/skills/summary parsing, stable ids, base-draft mapping, loud failure on unknown macros | TeX outside the supported dialect |
| S6 | `cv.guard.check` and `cv.draft.normalise` (pure, table-driven) | Each guard rule with a positive and a negative literal case; structural fixes | Subtle semantic exaggeration without numbers/terms (left to human review via the change report) |
| S7 | `AnthropicProvider.complete_json` with an injected fake client at the SDK boundary; `ClaudeCliProvider.complete_json` with the fake `claude` executable | Request shape (model, betas, fallbacks, output_config, no forbidden params), refusal/max_tokens/exception mapping; argv, stdin, stripped env, output parsing, exit/timeout mapping | That the live API/CLI still accepts that shape (covered by the manual check in T11/T12) |
| S8 | `ConfigStore` in a temp home | File mode 0600, atomic update, `public_view` never leaks the key, env fallback | — |
| S9 | `applications.save_version` / `set_status` with a temp CV repo and fake `GitRepo` | Folder naming, slug safety, file contents, `job.md` notes preserved, tracker rows, path confinement, git command sequence | Real GitHub/Overleaf |
| S10 | `posting.fetch_posting` with `httpx.MockTransport`; `working_student_check`; `analysis.keyword_coverage` (pure) | JSON-LD/HTML extraction, SSRF refusals, size cap, hour/contract warnings, coverage classes | Real sites' anti-bot behaviour |
| S11 | `scripts/smoke.py` — boots `./run.sh` on a free port with `JOBHUNT_PROVIDER=fake`, temp data dir, fixture CV repo, **real tectonic**; drives the HTTP API: import → Make CV → poll → PDF is 1 page → save → files exist → mark applied → working-student check, offline fetch refusal, fit analysis, keyword coverage → pipeline move and timeline → add a job by hand, Sync without duplicates → v2 → German v3 → cover letter (guard, edit, save) → interview prep → CVs list + bank PDF cached → report as data; since T29–T33: the rationale is the one written after fitting, a bookmarked job with a posting is analysed without a click (once), a deadline in the posting makes the job "closing soon", an apply-pack run leaves CV + letter + four answers and a second one keeps CV and letter; since T34–T39: facts from Settings answer a form question, a skill word claimed as project experience is kept and flagged, three saved jobs are queued by fit score with the second start refused and the rest cancelled, Today lists the deadline / the ready pack / the new lead and "Seen" clears it, `calendar.ics` has the deadline and the follow-up, a job dated 17 days apart on two lists and a job whose date moved are `reposted` once | Wiring of the real process end-to-end | Real providers; since T40–T49: every version's ATS report read back from the real tectonic PDF (no finding, no ligature sign; the Bank's own PDF with its ligature warning), the first-run steps before and after the first CV, `409 already_applied`, the job closing in two days first in the shortlist, the server killed with SIGKILL mid-queue and the queue resumed after the restart without a second CV, a closed saved job listed and removed from Saved |
| S12 | `scripts/screenshot.py` — headless Chrome against the smoke server: boots its own throwaway server and drives Chrome over the DevTools pipe (`scripts/_chrome.py`, stdlib only): clicks through Make CV, the DOM contains ≥10 `.card` and the brand, no page errors; screenshots of Home, Jobs, the CV tab (+ fact check, saved) and Settings are real 1440×900 PNGs whose top-right pixel is `#191919` (±4) — the top-left one is the sidebar (`#141414`); a 430 px shot checks the narrow layout; since T15–T19 also: Commit & push through the dialog against a local bare remote inside the temp dir (the commit is checked in that remote), Posting, Fit, Keywords, Activity, Pipeline (a card is moved), the Sync dialog with a pull, Add job; since T20–T23: a cover letter (invented sentence removed, saved next to the CV), interview prep, a German CV made with the DE toggle, the CVs view (five base documents compiled on demand) and a research report whose `<script>` and `javascript:` link must stay text; 430 px shots of Research and the letter tab; since T31–T33: the Saved view (fit score arrived by itself, sorted by it, deadline chip), Apply pack from the CV tab, the Answers tab, Home's "Closing soon", the sidebar still in place after scrolling, 430 px shots of the Answers and CV tabs; since T34–T39: the facts typed into Settings and used by the pack's answers ("from your settings"), a flagged experience claim, the shortlist queue (confirmation, two packs made), Today with its four actions and "Seen", the calendar download link, the "reposted" and "applied here" chips, 430 px shots of Home and Saved; saved to `data/screens/` | Blank page, broken JS, lost theme | Pixel-perfect layout; since T40–T49: the ATS tab ("ATS-readable ✓", the extracted text without ligature signs), ATS chips in the CVs view, the question before a second application at one company, "Closed or gone" with "Remove from Saved", Today's line about the finished shortlist, and — on a second server without an AI — the first-run card (wide and 430 px) |

Not tested (accepted): front-end unit tests (no JS test runner; covered by S2 + S12), live Anthropic/CLI calls in CI, Overleaf sync.

Conventions: `uv run pytest` runs S1–S10 offline (< 30 s); `-m tectonic` tests are included when the binary exists; `uv run python scripts/smoke.py && uv run python scripts/screenshot.py` run S11–S12. Test names read as behaviour ("invented number is reverted to the bank bullet").

## 7. Out of scope (v1)

- claude.ai OAuth / any in-app login to Anthropic; other AI vendors.
- Multi-user, remote hosting, authentication, mobile app.
- Automatic applying, filling a portal's form (the app writes answers to copy, T33), sending emails, LinkedIn automation or crawling job boards.
- Reading Gmail for alerts (the existing `alerts/ingest.py` routine keeps doing that; the app only imports its output and shows its status).
- Editing `master_cv.tex` beyond **adding one bullet or one project entry on a click** (D-36, D-39), base CVs or `resume.cls` from the app; a new job or degree entry; editing or removing what the bank has; a bilingual bullet bank; translating entry titles; searching the web for projects or facts (the app suggests projects to build from the posting and the bank — it looks nothing up).
- Rewriting `job_leads.md`, `job_leads_remote.md`, `job_leads_alerts.md`.
- Automatic commit/push; force-push; Overleaf API.
- Cover letters *written* as LaTeX (the text is the source; the PDF is made from it, D-20); salary data; company research scraping; calendar integration beyond the `.ics` download (T37: no subscription feed, no calendar API).
- In-browser LaTeX editing of the generated CV (edit in Overleaf after pushing).

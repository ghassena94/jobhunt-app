# Code review — whole codebase since `81c8416`

Date: 2026-11-29. Scope: `git diff 81c8416...HEAD` (T01–T28, 37 commits, 558 tests green before the review).
Method: `.claude/skills/code-review/SKILL.md` — two independent reviewers with fresh context, one per axis
(**Standards**: DESIGN / SPEC §6 / TICKETS rules / the tdd and codebase-design skills + the Fowler smell
baseline; **Spec**: SPEC stories and every ticket's acceptance criteria), plus a **Security** pass by the
lead engineer on the points the owner named. The axes are reported separately and not re-ranked against each
other. "Confirmed" = reproduced with a throwaway snippet; "read" = from reading the code only.

Not traced line by line: the JS of T03/T10, the adapters of T11/T12 and the T14 scripts were sampled.

**Status column:** `fixed` (commit subject in brackets) · `open` (why) · `accepted` (documented trade-off).

| Axis | High | Medium | Low |
|---|---|---|---|
| Security | 1 | 2 | 4 |
| Spec | 1 | 3 | 5 |
| Standards | 3 | 6 | 5 |

Worst per axis — Security: a straight `"` in a German CV silently changes the spelling of the next word in
the PDF. Spec: every import adds one more duplicate lead + application for some tracker rows.
Standards: prompt building is private to `cv.pipeline` but copied into three other modules, and the list of
protected delimiters did not cover the delimiters those modules added.

---

## Security

Checked and sound (no finding):

- **CSRF / Host on every write route.** One middleware in `app.py` in front of every route, the static mount
  included: `Host` must be `127.0.0.1:<port>` / `localhost:<port>` (400), every non-GET/HEAD/OPTIONS needs
  `X-JobHunt: 1` and, when the browser sends one, the app's own `Origin` (403). No route is registered outside
  it, no CORS header is ever sent, so a cross-site page can neither send the custom header (its preflight gets
  no allowance) nor read a GET. All 19 write routes are `POST/PUT/PATCH`; no GET changes user state (the PDF
  cache of `GET /cvs/{name}/pdf` lives in `data/`).
- **API key.** Written only by `ConfigStore.update` (0600, dir 0700, atomic); routers return `public_view()`
  only; `Config.__repr__` masks it; the log-record factory masks `sk-ant-…` for every logger; validation errors
  never echo input; provider error text goes through `redact()`; the CLI adapter removes
  `ANTHROPIC_API_KEY` / `ANTHROPIC_AUTH_TOKEN` from the child environment.
- **Subprocesses.** `claude`, `tectonic`, `git` — all `subprocess.run` with an argument list, no `shell=True`
  anywhere, `stdin` closed or fed explicitly, timeouts 300 s / 120 s / 60 s (15 s for `--version`). tectonic
  runs in a throwaway directory without shell-escape; `claude` in an empty temp dir with tools, MCP and
  settings off, the untrusted prompt on stdin.
- **Git limited to the app's files.** `status`, `add` and `commit` always carry `-- <paths>`; the paths are
  `tracker.md`, `job_leads_app.md` and Application folders that pass `_confined`; never `add -A`, never
  `--force`; a folder without its own `.git` is refused. Every path starts with `application_cvs/`, so git's
  pathspec magic (`:(…)`) cannot be reached through a file name.
- **Browser.** Every dynamic string goes through `esc()`, links through `safeUrl()` (http/https only), the
  report renderer escapes first; CSP without inline script.
- **Filesystem.** PDFs by id, reports and CVs by listed name, `_confined` for every write into the CV repo.

| # | Sev | Finding | Status |
|---|---|---|---|
| SEC-1 | **High** | **LaTeX escaping misses `"`.** `tex_escape` leaves a straight double quote alone. A German CV loads `[ngerman]{babel}`, where `"` starts a shorthand: `"a` → ä, `"o` → ö, `"s` → ß, `"A` → Ä. Confirmed with tectonic: `Baut "Agenten" und "obere" Systeme, "sauber"` printed **`Ägentenünd öbereSSysteme, ßauberünd`** — no error, one page, wrong words in the CV that is sent. Not command execution (no backslash can be produced), but it breaks story 19 ("special characters can never break the PDF") for the most likely character in model output. | fixed (`Fix: a straight double quote can not change letters in a German CV`) |
| SEC-2 | Medium | **Prompt delimiters of the letter prompts were not protected.** `_OUR_TAGS` listed the CV prompt's tags only; `<candidate>`, `<applied_on>` (letters, follow-up) and `<better_wordings>` (repair) could be opened by a lead's company name or a posting. DESIGN §3.10 / D-17 promise the opposite. Worst case stays "odd wording" (the guard still checks every fact), but the follow-up e-mail's allowed date and the candidate name are exactly what such a tag would overwrite. | fixed (`Fix: one prompts module; untrusted text can not open any prompt delimiter`) |
| SEC-3 | Medium | **Fetcher: an unknown `charset` crashes.** `body.decode(response.charset_encoding …)` raises `LookupError` for a charset Python does not know (`charset=x-bogus`) — a 500 on `POST …/posting/fetch` instead of `posting_blocked`/text; any site can trigger it. Confirmed. | fixed (`Fix: a page with an unknown charset is read as UTF-8`) |
| SEC-4 | Low | **SSRF check and request resolve the name separately** (DNS rebinding between the two). Already documented in DESIGN §7 as an accepted limit: the response only ever becomes posting text, redirects are re-checked, `trust_env` is off. | accepted |
| SEC-5 | Low | **Bookmarklet token is readable by the page it runs on.** A bookmarklet executes in the job page's own script world, so a hostile page can wrap `window.open` and keep the token; with it, a link can store *posting text* on a lead whose URL it knows. No read access, no other route; the text is untrusted input like any posting. | accepted — noted in DESIGN §7 |
| SEC-6 | Low | **`--system-prompt` on the `claude` command line** carries the Bank (personal CV text) in argv, visible to other local users in `ps` while a call runs. Single-user Mac; the CLI has no stdin/file option for the system prompt that keeps `--tools ""` semantics. | accepted |
| SEC-7 | Low | **`_confined` resolves the leaf folder only**: a symlinked `application_cvs/<category>` directory, or a symlink named `cv.tex` inside an Application folder, would be followed. Needs write access to the user's own private repo. | fixed by T48 — `_confined` refuses a symlinked `application_cvs/`, category or Application folder; no file of a save is written through a link (tests with real symlinks) |

## Spec

| # | Sev | Finding | Status |
|---|---|---|---|
| SPEC-1 | **High** | **Every import adds a duplicate lead + application for a tracker row whose company+title is "ambiguous".** Story 6 / T02 AC "running the import twice changes nothing". Two rows of one list with the same company and title get their `ct:` key forgotten (`_drop_ambiguous_keys`); `import_tracker` finds leads only by that key, so it creates a tracker-origin lead, whose key is forgotten again by the next import. Confirmed: leads 3 → 4 → 5 → 6 over three imports, at every start and every Sync. `export_tracker` keys applications by the same string, so those applications also collide and only one is written. | fixed (`Fix: a tracker row keeps its Application, whatever the lead keys say`) |
| SPEC-2 | Medium | **`export_tracker` writes a second row when the tracker's wording differs from the lead's.** T13 AC / story 22. Import matches a row through any key of a merged lead; export matched only `tracker_key(lead.company, lead.title)`. Confirmed: after `set_status` the file held the old `applied` row *and* a new `interview` row for one application; later imports let the two rows overwrite each other. | fixed (same commit) |
| SPEC-3 | Medium | **A tracker date that looks like a date but is none (`2026-02-30`) breaks the board.** The row is stored unvalidated; `pipeline_view` then raises in `date.fromisoformat` → `GET /api/applications` 500 until the file is fixed by hand (Pipeline, Home follow-ups). Confirmed at function level. | fixed (same commit: the row is imported, the date is not stored) |
| SPEC-4 | Medium | **Working-student check misses common ">20 h" wordings and has a false positive** (story 27, T16; T28's "≤ 20 h" filter inherits it). Missed: "40-Stunden-Woche", "30 Stunden wöchentlich", "25 hours weekly". Only the first weekly figure is read: "40 h/Woche in den Semesterferien, sonst 20 h/Woche" warns. `\binterns?\b` matches the German adjective "intern und extern". Confirmed. | fixed (`Fix: working-student check reads '40-Stunden-Woche' and 'wöchentlich', not 'intern und extern'`) |
| SPEC-5 | Low | **Merging two existing leads** — `Store.upsert_lead` takes `MIN(lead_id)` when a group's keys belong to two leads; the other one goes `gone` and keeps its saved flag / versions / application. Nothing is deleted (D-14 holds), but state is split. Read, untested. | open — needs a real merge of user state → IDEAS #37 |
| SPEC-6 | Low | **Tracker `Folder` cell with a trailing slash** is stored verbatim; `publish` then compares `path + "/"`, records no `pushed` event and falls back to "Update application tracker". | fixed (same commit as SPEC-1) |
| SPEC-7 | Low | **Un-applying keeps the dates**: `applied → to-apply` leaves `applied_on` and `follow_up_on`; the checklist shows "Follow-up date set" for a job not applied to. | open — the user may want the date back when re-applying; decide with the owner |
| SPEC-8 | Low | **Seniority rule compares by substring** (`guard.py`): "lead" passes when the Bank only says "leading". Fails towards *allowing* a word, and only one the Bank nearly has. Read. | fixed by T35 (whole words) |
| SPEC-9 | Low | `export_app_leads` is public, documented and never called by the app (only by a test). | open — delete or use with the next importer change |

Checked and sound: the D-8 invariant (a stored version has no standing guard error and one page), Tighten
order and floors, run lifecycle (`BEGIN IMMEDIATE` conflict check, `recover()`), the error envelope for
404/422/500, the inbox token compare. No scope creep that matters; T25–T28 extras are in their commits.

## Standards

Hard = breach of a documented standard; judgement = smell-baseline call.

| # | Sev | Kind | Finding | Status |
|---|---|---|---|---|
| STD-1 | **High** | hard | **Prompt helpers were private to `cv.pipeline` and imported by `letters`, `prep`, `analysis`** (`_untrusted`, `_dump`, `bank_json`, `MAX_POSTING_CHARS`) — DESIGN §3 "everything else is implementation". The `<job>` block was written five times, the `<bank>` wrapper five times, the "no posting" fallback three times (Duplicated Code). The apply pack would have been the fourth importer. | fixed — `jobhunt/prompts.py` (with SEC-2) |
| STD-2 | **High** | judgement | **Three unrelated sets of length limits, none language-aware**: prompt says 200/500, guard 200/550, `normalise` 300/700; the bullet budget is prose only ("stay close to the base draft"). | fixed for the budget by T29 (one number per language, in the user prompt); the three character limits are deliberate tiers (ask / warn / replace) — now said so in DESIGN §3.6 |
| STD-3 | **High** | judgement | **`rationale` goes stale and has no owner**: it survives repair, revert, Tighten and the base-draft fallback unchanged and is written into `job.md`. Also: `ai_result` of the draft call is overwritten by the repair call, so `fallback_used` of the draft is lost. | fixed by T30 |
| STD-4 | Medium | hard | **Fit analysis, letter, prep and follow-up call the AI inside the request**, while D-3 says long work runs in the executor. DESIGN §6 documents these routes as "synchronous, ≤ 120 s", so the two places disagree. | accepted — D-3 now names the exception; T32 adds the background path for the automatic analysis |
| STD-5 | Medium | hard | **Routers are not all thin**: letter upsert + language fallback in `api/docs.py`, inbox URL check and lead matching in `api/cv.py`, `seen.json` reading in `api/sync.py`, the once-only event rule and the counts in `api/leads.py`; `api/sync.py` imports domain functions from the composition root `app.py`. | mostly fixed by T48 — inbox hand-over → `posting.hand_over`, the `portal_opened` rule → `applications.record_portal_opened`, counts → `leads.view.counts`, `import_leads` / `pull_cv_repo` / the `seen.json` reading → `jobhunt/sync.py` (no router imports from `app.py` any more), calendar import at module level. Open: the letter upsert + language fallback in `api/docs.py`, `_profile_health` in `api/settings.py` |
| STD-6 | Medium | hard | **A CV file that is unreadable (not missing) is `internal`, not `profile_error`**: runs and the analysis route catch `ProfileError` only; `api/docs.py` also `OSError`. A missing file already is a `ProfileError`. | fixed by T48 — `profile._read` turns an unreadable file into a `ProfileError` |
| STD-7 | Medium | judgement | **Divergent Change in `posting.py`** (584 lines: SSRF fetch, HTML/PDF extraction, JSON-LD, working-student check, facts, persistence). | fixed by T47 — `jobhunt/posting/{fetch,extract,check,facts,store}.py`, the package's `__init__` is the interface |
| STD-8 | Medium | judgement | **Repost detection has no data**: `upsert_lead` silently resets `gone` and overwrites `posted_date`. | fixed by T39 (`lead_history`: `reposted`, `gone`, `relisted`) |
| STD-9 | Medium | judgement | **Primitive Obsession / Repeated Switches**: category, language and status literals in many places (`CATEGORIES` defined twice), "applied" = `not in (None, "to-apply")` in three places, month tables twice. | open |
| STD-10 | Medium | judgement | **Data clump around the clock**: `deps.clock().isoformat(timespec="seconds")` 16×, `.astimezone().date()` 8×, `_now`/`_today` helpers per module. | fixed by T46 — `jobhunt/clock.py` (`stamp`, `local_day`), `Deps.stamp()` / `Deps.today()` |
| STD-11 | Low | hard | **Interface drift from DESIGN**: `import_all(..., now=, pulled=)`, the two-argument `normalise` in the §3.6 code block, `apply_checklist` / `portal_opened` / `leads.view.present` not in DESIGN. | fixed — signatures in DESIGN §3.6 / §3.12 corrected; `apply_checklist`, the `portal_opened` event and `leads.view.present` are now named in §4.2 / §5 |
| STD-12 | Low | hard | **Global mutable state**: `app.state.import_error` / `last_pull` are written by a background thread and by routers; `gitrepo.py` reads `os.environ` directly (D-4). | open |
| STD-13 | Low | hard | **Two tests compute the expected value with the code under test** (`tests/test_pipeline.py` `result.tex == render_cv(...)`); `tests/test_variants.py` tested a non-interface helper (now the public `prompts.bank_json`). | open (first) · fixed (second) |
| STD-14 | Low | judgement | **Profile parsed repeatedly on reads** (`GET /leads/{id}` twice; `load_profile` + error mapping in eight places). | open — measure first; ~10 ms each on the real bank |
| STD-15 | Low | judgement | **Names**: `api/extras.py` holds the fit analysis; "doc" is both a stored letter/prep row and `library.CvDoc`; `UnknownLead`/`UnknownVersion` defined in two modules; the persona sentence is hard-coded in four prompts. | open |

## Summary

Security 7 findings (worst: SEC-1, `"` in a German CV), Spec 9 (worst: SPEC-1, duplicates on every import),
Standards 15 (worst: STD-1, private prompt helpers shared by four modules). Every High and every Medium that
is a defect is fixed test-first; what stays open is listed with its reason above.

## Found after the review, while building T29–T33

Not review findings — each was found by a real run or by the verification scripts and fixed with a check
that fails without the fix.

| What | Found by | Fix |
|---|---|---|
| The rewritten rationale was cut at 700 characters in the middle of a sentence | the real German run (VERIFICATION §5) | `Fix: a long rationale ends with its last whole sentence` |
| `GET /leads/{id}` could answer "analysis finished" without the analysis (data read before the background state) | `scripts/smoke.py`, one run in two | `Fix: lead detail never says 'analysis finished' without the analysis` |
| The sidebar scrolled away with the page on every long list — `body{height:100%}` ended the sticky box after one screen. In the app since T03; no screenshot had scrolled the page before | reading `home-closing.png` and `settings-bookmarklet.png` | `Verify: …` commit — `body{min-height:100%}`; `screenshot.py` now asserts the sidebar's position after scrolling |

## Found while building T34–T39

| What | Found by | Fix |
|---|---|---|
| Honest answers about coursework got `experience` warnings: the university is also an employer in the Bank, and "Studienprojekte" was no word of studying | the real form-answers runs (VERIFICATION §6) | `Fix: a university that is also an employer does not turn coursework into work experience` |
| "Seen" on Home could be undone a moment later: the re-read that Home starts when it is shown answered after the click and painted the old list again | `scripts/screenshot.py` (an intermittent failure) | `Verify: …` commit — `state.refreshToday` drops an answer that is older than the newest one |
| On a phone the job title in Today and in the shortlist ran under the action button | reading `home-narrow.png` / `saved-narrow.png` | `Verify: …` commit — the title column may shrink |
| A dead "Prepare my top 5" button stayed on the Saved view when every saved job was complete | reading `shortlist-done.png` | `Verify: …` commit — no button when nothing is left |

Still open from the review and not touched by this iteration: STD-5 (thin routers — the new routes call a module; `GET /calendar.ics` imports inside the route), STD-7, STD-9, STD-10 (the clock clump grew by the new modules), STD-12, SEC-7, SPEC-5, SPEC-7, SPEC-9.

## Iteration 4 (T40–T49): debt paid and what was found

Paid, behaviour-preserving unless a test says otherwise: STD-10 (T46), STD-7 (T47), STD-5 for five of its seven places, SEC-7 and STD-6 with tests (T48). 782 tests, smoke and screenshots green after each.

| What | Found by | Fix |
|---|---|---|
| tectonic stores fi / fl / ff as one sign: the PDF text of every CV said “workﬂows”, “eﬀort” — a strict keyword search for “workflow” finds nothing | the new ATS check (T40) on the real Base CVs | `ATS: tailored CVs are written without fi/fl/ff ligature signs` |
| the first version of that fix (a kern after every f) switched hyphenation off for those words: two lines of a real German CV ran 7 and 26 pt past the right margin | reading the PDF of the one real run (VERIFICATION §7) — no test and no check of the app saw it | `Fix: switching ligatures off no longer pushes German lines over the margin` (a `@tectonic` test compares overfull lines); the missing check is IDEAS #56 |
| a local variable named like the new `stamp()` in `library.cv_pdf` | reading the T46 diff | `T46: no local named like the clock's stamp()` |

Still open from the review: STD-9 (category / language / status types — the largest remaining smell, untouched), STD-12 (`app.state.import_error` / `last_pull` written by a thread and by routers; `gitrepo.py` reads `os.environ`), STD-13 (one test computes its expectation with the code under test), STD-14, STD-15, the rest of STD-5 (above), SPEC-5 (→ IDEAS #37), SPEC-7, SPEC-9. Not reviewed by a second pair of eyes: iteration 4 itself — the next review should start at `f4a2a50`.

---

# Second review — iterations 2–4 (`ac368fa...e8ef814`, T29–T49)

Date: 2026-11-29 (iteration 5, T50). Scope: `git diff ac368fa...HEAD -- jobhunt tests scripts` — 49 commits,
about 6 900 added lines, 782 tests green before it. The first review ended at `ac368fa`; nothing after it
had a second reader, so the fixed point is that commit and not `f4a2a50` as the last section suggested.

Method and its limit, said plainly: `.claude/skills/code-review` asks for two parallel sub-agents with fresh
context (Standards, Spec). They were started, together with a third for security, and all three were cut
off by a usage limit before reporting. The review below was then done by the lead engineer in one pass per
axis, reading the new modules in full (`cv/shortlist`, `today`, `analysis.AutoAnalyser`, `ics`, `cv/ats`,
`cv/compile`, `pack`, `setup`, `leads/view`, `api/docs`, `api/applications`, `api/today`, `api/cv` queue and
inbox routes, `posting/store`, `app.py`, `shortlist.js`, `views/home.js`) and sampling the rest
(`cv/guard` T35, `leads/importer` + `store` history of T39, `applications` T43/T45, `views/cvtab.js` ATS
part). **So this is not an independent second pair of eyes for the sampled parts** — the same person wrote
iterations 2–4. "Confirmed" = reproduced by a failing test before the fix; "read" = from the code only.

| Axis | High | Medium | Low |
|---|---|---|---|
| Security | 1 | 1 | 1 |
| Spec | 0 | 1 | 2 |
| Standards | 0 | 1 | 4 |

## Security

Checked and sound: every new route is registered on a router behind the one middleware (Host, `X-JobHunt`,
Origin); no `GET` changes state or starts AI work (`GET /calendar.ics`, `/today`, `/pack-queue`, `/meta` are
reads). `ics.escape` handles `\`, `;`, `,`, CR/LF and control characters, lines are folded by octets, the
file name is fixed, UIDs are built from integer ids. `<my_facts>` is in `prompts.TAGS` and its values pass
`untrusted()`; the facts reach LaTeX only through the AI's text and `rich_to_tex`. New JS (`shortlist.js`,
Today, setup card, ATS tab) puts every string through `esc()`; numbers interpolated raw are server-computed
integers. `ats.version_report` resolves the PDF path inside `data/`. pypdf only ever reads PDFs tectonic
or the fetcher (2 MB cap) produced. The setup card shows provider name and model, never a key.

| # | Sev | Finding | Status |
|---|---|---|---|
| SEC-8 | **High** | **Starting the app spends AI requests nobody asked for.** T41 made `PackQueue.resume()` go on with a stored queue at every start, however old: a queue of 5 jobs interrupted on Monday made up to 15 AI requests (CV, letter, answers per job) when the app was opened on Friday — on the owner's plan or key, without a click, for jobs that may be gone. Confirmed (the T41 tests asserted exactly this for "the next morning"). | fixed — `T51: No AI call after a restart without a click` (resumes within 10 minutes, else `paused` + a question on Today) |
| SEC-9 | Medium | **The bookmarklet token can be used to spend AI requests in a loop.** SEC-5 accepted that the job page can read the token because the hand-over only stores text. Since T32 a hand-over with new text for a saved job also starts a fit analysis; a page that kept the token can open `…/#/inbox/…` again and again with changed text — one AI request each time. Confirmed: 6 hand-overs → 6 requests. | fixed — `Fix: text handed over from the browser starts at most one automatic analysis per job in ten minutes` |
| SEC-10 | Low | **`AutoAnalyser.consider` runs `provider.check()` inside the request** — for the CLI provider a `claude --version` subprocess (timeout 15 s) on every bookmark click and every posting save. No injection (argument list, fixed binary), but a hung CLI blocks a worker thread per click. Read. | open — measure first; the answer of the route ("analysing…") depends on the check |

## Spec

| # | Sev | Finding | Status |
|---|---|---|---|
| SPEC-10 | Medium | **A queued pack is made for a job the user has dealt with meanwhile.** T38: "the saved jobs worth a pack: … not applied to". The queue chose at start and never looked again: a job applied to by hand, removed from Saved or hidden while it waited still got its three AI requests. Worse with T51, where the wait can be days. Confirmed. | fixed — `Fix: a queued pack is not made for a job the user applied to, unsaved or hid while it waited` (`skipped`, with the reason) |
| SPEC-11 | Low | **A resumed job can write its form answers twice.** `make_documents` writes answers "always new"; if the process ends after the answers were stored and before the queue item is marked done, the resumed run writes them again (one request; the CV and letter are kept). Read. | open — a window of milliseconds; making answers "only if missing" would change T33's regenerate |
| SPEC-12 | Low | **T49 step 2 says "N bullets in your bank" from the last category read** (`setup._repo_step` overwrites `bullets` in the loop). The three profiles share `master_cv.tex`, so the number is the same today. Read. | open — cosmetic |

Checked and sound: `today_view` lists a job once (follow-ups → deadlines → closed → ready → new); the "Seen"
mark compares stamps of one format; `closing()` survives a date that is none; `set_status` validates both
dates before storing (the board cannot be broken through the API, SPEC-3 stays fixed); T43's question is
asked on every path into a sent status; `calendar_file` skips passed deadlines; T44's order is urgency, then
score, then label; `ats.read_back` never raises for a bad PDF.

## Standards

| # | Sev | Kind | Finding | Status |
|---|---|---|---|---|
| STD-16 | Medium | hard | **A test suite that pinned the wrong behaviour**: `tests/test_shortlist_restart.py` asserted that a queue resumes "the next morning" and makes 6 requests — the acceptance criterion of T41 as written, and the opposite of what the owner wants. Not a code smell but a spec the tests made permanent; the review rule "tests describe behaviour the user wants" (tdd skill) caught it only because the owner said so. | fixed with T51 (tests rewritten: within 10 minutes / later) |
| STD-17 | Low | judgement | **Duplicated Code**: the fit-label order `{"high": 0, …}` was copied into `today`, `setup` and `cv.shortlist`. | fixed — `FIT_RANK` in `leads.view` (`Review: the fit-label order is written once …`) |
| STD-18 | Low | judgement | **Mysterious Name**: `today_view` used `applied` first for the companies applied to and then, inside the loop, for a line of text. Harmless only because of the order of the statements. | fixed (same commit) |
| STD-19 | Low | judgement | **Primitive Obsession, growing**: the queue's status (`idle / running / paused / done / cancelled`) and the item status are strings compared in Python and in `shortlist.js`; `notes[]` items are dicts with optional keys (`detail`, `actions`). Same family as STD-9. | open — with STD-9 |
| STD-20 | Low | hard | **DESIGN "routers are thin"**: the cover-letter upsert in `api/docs.py` (the open rest of STD-5). | fixed — `T54: Letter routes are thin` (`letters.keep_edit`) |

## Summary

Security 3 (worst: SEC-8, a restart spends AI requests), Spec 3 (worst: SPEC-10, packs for jobs already
dealt with), Standards 5 (worst: STD-16, tests that pinned the unwanted behaviour). Every High and Medium is
fixed test-first; the four open Lows say why.

Numbering note: two fix commits were made before this table was written and carry other numbers in their
subjects — `Fix: text handed over from the browser …` says SEC-8 and is **SEC-9** here; `Review: the fit-label
order …` says STD-16, STD-17 and is **STD-17, STD-18** here. The table is the reference; code comments use its numbers.

## Found while building T51–T54

| What | Found by | Fix |
|---|---|---|
| The fixture's own header (`main.tex` address line) is 30 pt overfull in every compile — a margin check that reported every warning would have flagged every CV | the first real tectonic probe for T52 | `cv.overflow.body_overfull` only counts lines read after the first section starts; a `@tectonic` test pins the Base CV at "nothing reported" |
| "Prozess" and "Prozesse" had different stems (the plural rule removed the second s of "-ss") | the T53 tests | in `T53` — no `-s` after `-ss` |

Still open after this review: STD-9 + STD-19 (status / category / language types), STD-12, STD-13, STD-14,
STD-15, SPEC-5 (→ IDEAS #37), SPEC-7, SPEC-9, SPEC-11, SPEC-12, SEC-10. STD-5 is closed. The sampled modules
named above deserve a reader who did not write them — the sub-agent review should be run again when the
usage limit allows (IDEAS #64).


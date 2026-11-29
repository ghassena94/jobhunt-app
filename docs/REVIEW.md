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

---

# Independent review 2

Date: 2026-11-29. Reviewer: a second reviewer who did not write the code and read this file only after
writing the findings below (to avoid anchoring). Scope: the whole app at `2278922`, with the owner's four
questions: security of a local app, can a fabricated fact reach a saved CV, data integrity, consent.
Method: every finding was reproduced first — with the fake provider, a real git repository with a local
bare remote, real tectonic, real threads, a listener on the loopback interface — then written as a failing
test (`tests/test_review2_*.py`, 69 tests), then fixed, one commit per fix (`Review2: …`). 828 tests before,
896 passed + 1 strict xfail after; `scripts/smoke.py` and `scripts/screenshot.py` pass.

| Area | High | Medium | Low |
|---|---|---|---|
| CV pipeline (facts) | 3 | 1 | 2 |
| Security | 0 | 3 | 2 |
| Data integrity | 0 | 4 | 0 |
| Consent | 0 | 0 | 0 |

**Worst:** R2-1 — a number written as a word passed the fact-guard without any finding. "…reducing manual
effort by ninety percent over five years for a dozen teams" was stored as a CV version with a green fact check,
although the source bullet says 50% and nothing else; so did "ten years of experience" in the summary (the
`seniority` rule only knew digits).

## CV pipeline — can a fabricated fact reach a saved CV?

Yes, in four ways before this review. Each was a draft the fake provider returned; `guard.ok` was true and
the text was in the stored tex and PDF.

| # | Sev | Finding | Status |
|---|---|---|---|
| R2-1 | **High** | **Numbers written as words are not numbers to the guard.** `_NUMBER` matches digits only: "ninety percent", "twenty hours a week", "five years", "a dozen teams", "doubling throughput", "hundreds of users", "tenfold", "¾", German "zwanzig Mitarbeiter", "fünfundzwanzig", "verdoppelt" — no finding. Also `_90%`: the look-behind treated `_` as a letter, so the number was skipped. | fixed — `guard.number_words` / `stated_values`: a word with a value passes when the source states that value (digits or words: "fifty percent" for 50%, "in half" for 50%), a quantity word when the source has one of its kind; the summary is checked against the whole Bank (`Review2: a number written as a word …`) |
| R2-2 | **High** | **A technology in lower case is not a technology.** `tech_shaped` asked for a capital letter on `KNOWN_TECH` names, so "on kubernetes and terraform" passed unless a fit analysis happened to list them as keywords. An existing test pinned this ("plain lower-case words"). | fixed — only names that are also ordinary words (rust, spring, react, flink … `_ALSO_A_WORD`) still need their capital; the old test now expects the error (`Review2: a well-known technology …`) |
| R2-3 | **High** | **Titles of rank and credentials pass.** The `seniority` list had senior / expert / lead / degrees; "As head of engineering", "engineering manager", "director", "co-founder", "certified solutions architect", "Teamleiter", "Leitung", "zertifizierter Entwickler" had no finding. | fixed — nouns only ("led", "managed" stay the user's verbs); a title the entry header states still passes (`Review2: titles of rank …`) |
| R2-4 | Medium | **What is in the PDF is not what the guard read.** (a) A non-breaking space — which models write between a number and "%" — printed as "ă" ("50ă%"), "×" as "Œ", "²" as "š", "·" as "ů": the CV's T1 font has other signs in those places (the same trap as ß, SEC-1). "→", "≥", "≤", "•", "−", a non-breaking hyphen were not printed at all ("≥ 5 teams" → "5 teams"), and on Overleaf (pdfLaTeX) several of them stop the compile. (b) A bullet starting with "[" was read as the optional argument of `\item`: "[Claude Code] Built …" lost its bullet sign and brackets. Confirmed with tectonic. | fixed — `richtext._ESCAPES` writes each sign so that it prints under tectonic and pdfLaTeX; `render.item_tex` (two commits: `Review2: signs the CV font …`, `Review2: a bullet that starts with "[" …`) |
| R2-5 | Low | **A new company or product name is only a warning** (`new-capitalised`), in English; in German there is no check at all — "für Globex und Siemens" stays in the CV. SPEC story 15 says "employer". A word that is anywhere in the Bank passes everywhere the `attribution` rule does not apply ("for Google": "Google Apps Script" is a skill). | **open** — DESIGN §3.7 chose a warning; an error would revert every bullet with a new capitalised word, in German every new noun. Needs the owner's decision (a list of known employers? an error in English only?). Pinned as a strict xfail in `test_review2_guard_titles.py` |
| R2-6 | Low | **Summary numbers are checked against the whole Bank, and a "%" may be dropped**: "2025 production deployments" (a year of a header) and "50 dealerships" (from "50%") pass. Documented in DESIGN §3.7. `check_text` (letters, answers) has neither the seniority rule nor the new number-word rule. | accepted — documented trade-off; the change report shows the sentence |

Can a saved CV exceed one page? Not found: `generate_cv` returns only when the compiler counts one page
(`CannotFitOnePage` otherwise), the margin repair is used only when the page count is unchanged, a version is
stored only from that result, and `save_version` copies that PDF. The count is tectonic's — Overleaf's
pdfLaTeX can break lines differently (out of scope, SPEC §7).

## Security

| # | Sev | Finding | Status |
|---|---|---|---|
| R2-7 | Medium | **Clickjacking.** No response forbade framing (`default-src` does not cover `frame-ancestors`). A site the user visits could show `http://127.0.0.1:8765/#/lead/5/cv` in an invisible frame and place its own button over "Make CV" (AI spend), "Save to applications" or the two clicks of "Commit & push" — the CSRF rule does not help, the request comes from the app's own page. | fixed — `frame-ancestors 'self'` (the app frames its own PDFs), `X-Frame-Options: SAMEORIGIN`, `form-action 'self'`, `Referrer-Policy: no-referrer` on every response, refusals included (`Review2: no other site may frame the app …`) |
| R2-8 | Medium | **SSRF through DNS rebinding** (SEC-4, accepted there). Reproduced: a name whose first answer is public and whose second is 127.0.0.1 made the fetcher GET a listener on the loopback interface and store its page as the posting. Lead links come from e-mail alerts, so the name is an outsider's. | fixed — `fetch.VettedBackend`: the name is looked up when the connection is made, every answer must be public, the socket goes to that address; TLS unchanged (checked once by hand against a public https site). DESIGN §7 no longer lists the limit (`Review2: the posting fetcher connects …`) |
| R2-9 | Medium | **Git wildcards from tracker.md.** The first review ruled out pathspec *magic*; wildcards were missed. A row whose folder is `hybrid/*` passes `_confined`, and `git status -- application_cvs/hybrid/*` then lists every changed file under `hybrid/` — an unfinished edit of `base_cv.tex`, a scratch file — which "Commit & push" commits and pushes. Reproduced with a real repository and bare remote. | fixed — `GIT_LITERAL_PATHSPECS=1` for every git command of the adapter (`Review2: git reads the app's paths literally …`) |
| R2-10 | Low | **A key in a traceback is logged.** The log-record factory masked `record.getMessage()` only; `log.exception("CV run crashed")` under an exception whose text holds the key printed it (the run service and the middleware both log tracebacks). | fixed — the traceback is written out, masked and kept as `exc_text`; stack info too (`Review2: an API key in the traceback …`) |
| R2-11 | Low | **Bookmarklet token** (SEC-5 / SEC-9): unchanged — a page the bookmarklet is used on can keep the token and later open `#/inbox/…` links that replace the stored posting of a lead it knows the link of, without a question. | accepted as before; a confirmation before a hand-over *replaces* an existing posting would close it (not built) |

Checked and sound: Host and CSRF on every route including the static mount; `Origin: null` is refused; no
CORS header; no GET spends AI or writes to the CV repo; redirects, `file:`, user-info, IPv4-mapped IPv6,
decimal hosts and mixed answers are refused by the fetcher; folder names from company / role
(`folder_slug`) cannot leave their directory and `_confined` refuses links; reports and CV documents are
addressed by listed names only; `claude`, `tectonic` and `git` get argument lists, the untrusted prompt goes
over stdin, tectonic runs without shell-escape in a throwaway directory; `config.json` and `inbox_token` are
0600 in a 0700 directory; `public_view()` never holds the key; the page escapes every dynamic string and CSP
forbids inline script.

## Data integrity

| # | Sev | Finding | Status |
|---|---|---|---|
| R2-12 | Medium | **One impossible date stops the import.** `2026-02-30` in a list (a typo, a slip of the alerts routine) matches the date pattern; `upsert_lead` then raises in `date.fromisoformat`, and `import_all` ends at that row: every job after it, the gone marks and tracker.md are not read ("Lead import failed: day is out of range for month"). | fixed — `parse_date` returns no date for it (`Review2: a date that is no day of the calendar …`) |
| R2-13 | Medium | **Import is not idempotent for a job without a key.** Company and title without a letter or digit ("???" / "—") and no link give no dedupe key: every import (every start) created a new lead and marked the previous one gone — the saved flag, notes and CVs stayed on a lead that is no longer shown; `POST /api/leads` twice added it twice. Violates SPEC story 6. | fixed — `lead_keys` is never empty (`raw:<hash>`) (`Review2: every job has a dedupe key …`) |
| R2-14 | Medium | **Two imports at once duplicate leads; two application changes at once lose a tracker write.** The start-up pull-then-import runs in the background while the user presses Sync or adds a job. `upsert_lead` looked up and inserted in two autocommit steps (8 threads × 100 leads: 127 rows), and `export_tracker` wrote through one fixed temporary file (`FileNotFoundError` on the second `replace`, a 500). | fixed — `BEGIN IMMEDIATE` in `upsert_lead` / `upsert_application`; `importer.one_at_a_time` around everything that reads or writes the lists and tracker.md (`Review2: imports and application changes run one at a time …`) |
| R2-15 | Medium | **A tracker row with another application's folder makes Save overwrite that application.** The folder is read from tracker.md; a row copied for a second job with the folder left as it was made the second job's `cv.tex`, `cv.pdf` and `job.md` replace the first one's (and the letter / answers files likewise). | fixed — `save_version` gives the job a folder of its own when another application uses the stored one; the letter and answers are refused until then (`Review2: a tracker row that names another application's folder …`) |

Checked and sound: CV runs — `create_run` is one `BEGIN IMMEDIATE` step, so a double click is one run; the
shortlist queue and a manual run on one lead end in `RunConflict`, not two versions; tracker.md round-trip
(pipes, line breaks, two applications with the same company and role, hand edits winning over the stored
row) — no loss found.

## Consent

No finding. Every AI call starts from a write route behind the CSRF rule, or from the two documented
automatic paths that have a switch and a limit (T32 `auto_analyse` for a job the user just saved or gave a
posting; T51 a queue interrupted less than 10 minutes ago). Starting the app only reads the CV repo; it
writes there on Save, on a status change, on "Add job" and on the letter / answers saves; git commits and
pushes only in `POST /git/commit-push`. `pull_on_start` (default on) runs `git pull --ff-only` at every
start — a documented setting, not a commit or push; worth a line in the first-run card. Before R2-7 was fixed,
"an explicit click" could have been a click the user did not see.

## Summary

15 findings: 3 High, 8 Medium, 4 Low. Fixed: 12 (all High and Medium), each test-first in its own commit.
Open: R2-5 (a new company name is only a warning — a design decision). Accepted: R2-6, R2-11.
Not reviewed line by line: `letters.py`, `prep.py`, `cv/ats.py`, `cv/changes.py`, the JS views beyond their
HTML sinks, `scripts/screenshot.py` (run after the CSP change of R2-7: every screen and the framed PDFs still pass).


# Review 3 — the modules nobody had read line by line (T57)

Date: 2026-11-29. Scope: what Independent review 2 named as not read — `letters.py`, `prep.py`, `cv/ats.py`,
`cv/changes.py` and the JS views beyond their HTML sinks — with the same questions: can an invented fact
reach a letter, a form answer or the prep sheet; is there a sink for outside text; does anything spend AI or
write without a click. Reviewer: the lead engineer (who did not write these modules in this session, but is
the same author as before — an independent pass is still IDEAS #64). Method as in review 2: every finding
reproduced first with the fake provider, written as a failing test (`tests/test_review3_*.py`, 41 tests; R3-8 in `tests/test_strict_names.py`),
then fixed. 896 tests + 1 strict xfail before the iteration; 1006 passed, no xfail after.

| Area | High | Medium | Low |
|---|---|---|---|
| Letters, answers, follow-ups (facts) | 3 | 3 | 0 |
| Interview prep (facts) | 0 | 1 | 0 |
| ATS check | 0 | 1 | 0 |
| JS views | 0 | 0 | 2 |
| Change report, XSS sinks, consent | 0 | 0 | 0 |

**Worst:** R3-3 — every word of the job title was allowed anywhere in a letter. A lead titled "Working Student
DevOps (Kubernetes, Terraform)" made "I have used Kubernetes and Terraform in production" pass the fact check
with a green box, for a Bank that has neither. Titles come from the lead lists, i.e. from outside.

## Letters, form answers, follow-up e-mails — can an invented fact reach a saved letter?

Yes, in six ways before this review. All of them go through `guard.check_text`, which review 2 had noted as
weaker than `check` (R2-6, accepted then). Each was a draft the fake provider returned and the stored text
contained it with no finding.

| # | Sev | Finding | Status |
|---|---|---|---|
| R3-1 | **High** | **Numbers written as words pass in free text.** "I bring ten years of experience", "doubled the throughput", "a dozen teams", "thousands of hours", "zwanzig Mitarbeiter" — review 2 fixed this for the CV (`number_words`) and not for letters, answers and follow-ups. | fixed — `check_text` applies `number_words` against every value the Bank states (and the comment, the application facts, the job fields); "in half" for a Bank that says 50% and "ninety percent" for 90% still pass |
| R3-2 | **High** | **Rank, credentials and degrees pass in free text.** "As a senior engineer", "certified", "head of", "Teamleiter", "I hold a doctorate" had no finding; only `PhD` was caught, by the shape of the word. Rule 1 of all three prompts promises a checker for "degree or level of seniority". | fixed — the CV's `_SENIORITY` list, checked against the whole Bank, the job fields, the comment and neutral phrases ("Hiring Manager"); "B.Sc." in the Bank covers "Bachelor". `lead`, `expert(s)`, `expertise` are a **warning** in prose ("your expertise", "which lead to" are not about the candidate): the sentence stays and is listed |
| R3-3 | **High** | **A technology of the job title is allowed as experience.** `allowed_names` put `lead.title` into the words every sentence may use. | fixed — the title is `mention_only`: naming the job is fine ("the DevOps (Kubernetes) position"), a sentence that says *used / built / in production / beruflich* with such a word is a `term` error and removed; when the same sentence is about the position ("I am applying for … because I have built …") it is kept with a warning; "I have not used Kubernetes yet" is no claim |
| R3-4 | Medium | **What the comment states was removed from the letter.** The prompt says start date and hours may come from the comment; `pack.py` allowed the comment, `letters.py` did not — "I can start on 15 January 2027" lost its sentence although the user wrote it into the box. | fixed — the comment is in `allowed`, as in the form answers |
| R3-5 | Medium | **A contact person nobody named.** "Dear Ms. Schneider," for a posting that names no one was stored as it came; rule 3 of the prompt ("only if the posting names one") had no check. A follow-up ("neutral, no name") likewise. | fixed — `letters.unknown_people`: a capitalised word of the greeting that is no greeting word and in neither company, job title, posting nor comment → the plain greeting and a `contact` finding; a follow-up never greets a person |
| R3-8 | Medium | **An employer or a person the Bank does not name.** "Previously I worked at Siemens and Deutsche Bank", "As discussed with Ms. Weber" — no finding at all (the free-text twin of R2-5). | fixed in T60 — `new-capitalised` by context (after at / for / from, bei / für / von, before GmbH / AG, after Ms. / Frau): a **warning** by default, an error that costs the sentence when Settings → "Strict: treat new company names as errors" is on. Names of the Bank, the company, the job title, the posting, the comment and the pasted questions are fine |

Still true and accepted (as R2-6): a Bank number passes whatever it is attached to ("50 dealerships"); an
invented event with no number, name or technology in it ("as discussed in our interview") cannot be found by a
deterministic rule. The letter is text the user reads before sending; the fact check says what it removed.

## Interview prep

| # | Sev | Finding | Status |
|---|---|---|---|
| R3-6 | Medium | **`talking_points` is AI text about the candidate that nothing checked.** "Mention your 7 years with Kubernetes as a senior engineer" was stored and shown as advice; the module's header says "advice for the user's eyes only" — but the user repeats it in the interview. | fixed — the talking points go through `check_text`; nothing is removed (it is advice), each question carries `unverified` (what the Bank does not state) and the Prep tab shows "⚠ Not in your bullet bank: 7, Kubernetes, senior". The AI's schema is unchanged (`AskedSheet`; a test pins it). `why`, `questions_to_ask` and `gaps` are about the employer and stay unchecked |

## ATS check

| # | Sev | Finding | Status |
|---|---|---|---|
| R3-7 | Medium | **The stored report never learns the keywords.** `version_report` returned the report stored with the version, made with the keywords of that day. The usual order for a first CV — Make CV, then the fit analysis — left the ATS tab saying "After a fit analysis this also checks …" for good; a re-analysis with other keywords was ignored too. | fixed — when the latest analysis has other keywords than the stored report, the keyword part is read again from the stored text (no PDF, nothing else changes) |

Read line by line and sound: `expected_text` leaves out what it does not understand instead of guessing;
`_squash` keeps ß; the PDF path is confined to the data dir; a PDF that cannot be read is a report, not an
exception. One edge left as it is: a compound whose first part lost its umlaut can still match by its parts
(`Qualita¨tssicherung` → `qualita` + `tssicherung` is not a match, `Qualita¨ts-sicherung` across a line end
is) — the `characters` rule reports the garbled word in that case, so the report is not green.

## Change report (`cv/changes.py`)

No finding. It raises `KeyError` for a bullet whose source is not in the Bank, but its only caller hands it a
draft that `normalise` has already cleaned (a `structure` finding removes such a bullet first).

## JS views

| # | Sev | Finding | Status |
|---|---|---|---|
| R3-9 | Low | **"Write again" replaced an edited letter without a question.** The confirmation covered unsaved edits only; a letter whose edits were kept (`edited: true`) was overwritten — the apply pack keeps an existing letter for exactly that reason. | fixed — the button asks for both |
| R3-10 | Low | **The fact-check boxes described every finding in the words of one rule.** The follow-up panel counted a kept warning as "removed"; the Letter tab said "your edit is kept" for a letter nobody had edited; the Answers tab called every warning "a course or skill word". | fixed — one `factCheckBox` for the three views: removed / kept for you to read / yours and flagged |

Read and sound: every `href` built from data is a `#/…` route made by the server (`today.py`, `setup.py`) or
passes `safeUrl` (http/https only) and carries `rel="noopener noreferrer"`; `md.js` escapes before it adds
its own tags; `data-path` / `data-method` of the Today notes are server constants; no `eval`, no `innerHTML`
without `esc`, no storage, no cookie; every `POST` / `PUT` / `DELETE` in the views is inside a click or change
handler (one exception by design: `portal-opened` rides on the click that opens the job page). No view starts
an AI request while it renders.

## Consent

No finding in these modules: `write_cover_letter`, `write_form_answers`, `write_follow_up` and `interview_prep`
are called from write routes and from the pack run only. New in this iteration (T59): every one of them now
goes through the daily budget.

## Summary

10 findings: 3 High, 5 Medium, 2 Low — all fixed (R3-8 with the switch of T60, by default as a warning).
R2-5 of review 2 is no longer open: it is the owner's setting, default off (a warning in English **and**
German), and the xfail is a test of both positions (`tests/test_strict_names.py`).
Not reviewed again: the modules review 2 read. Still wanted: a reviewer who is not the author (IDEAS #64).

## Iteration 8 (T69–T73) — not reviewed yet

No review pass was made on `87562ac..HEAD`; the author's own tests are the only reading. What a reviewer who is
not the author (IDEAS #64) should read first, by risk:

- `jobhunt/letterpdf.py` — untrusted text (the letter, the job title, the company, recipient lines that may come
  from the posting) into LaTeX: `_tex`, `_blocks`, `render_letter`. The claim to check: every body line is
  `tex_escape`d, the only commands are the fixed set `tests/test_letterpdf.py` pins, a line break is `\newline`.
  The preamble is copied as it is (the user's Base CV, as for a CV).
- `jobhunt/uploadnames.py` and `applications._extra_file` / `_drop_older_names` — file names from the CV header and
  the lead's company; writing and **deleting** files in an Application folder (only names `uploadnames` makes,
  never `cv.pdf`, never through a link).
- `api/docs.py`: `GET …/cover-letter/pdf` compiles on a GET (tectonic, about a second, cached by a hash of what is
  printed) — a page that can make the browser request it could keep one worker busy; the CSRF rule does not cover
  GETs. Same class as SEC-10.
- `letters.put_back` — text surgery on a stored document by index; the route validates the index, not that the
  findings still belong to the text (an edit replaces the findings, so a stale index answers 409 or puts back a
  sentence of the same letter).

---

# Independent review 3 (iterations 6–8, `9f2bf3d..e7ffd5d`) — by a reviewer who is not the author

Scope: letters / answers / prep / follow-up fact check, the AI budget, strict names, `language.py`, bilingual
keywords, the letter PDF and the recruiter file names, Put back, Use this keyword. Method: adversarial fake-provider
answers in German and English against `guard.check_text` and the four writers (about 150 sentences), hostile text
through a real tectonic compile of the letter, reading `budget.py` and every caller of the provider factory, the
file-name and delete paths of `applications.py`. A failing test first (`tests/test_review3_*.py`, the six files named
below), then the fix, one commit each (`Review3b: …`). This section was written before reading the sections above;
where it overlaps "Review 3" (the author's own pass, T57) the ids here are `I3-n`.

| id | Sev. | Finding | Status |
|---|---|---|---|
| I3-1 | **High** | **A span of time, a share, an honour or a language without a digit or a listed number word passed the fact check.** "I have over a decade of experience", "several / many years", "mehrjährige Berufserfahrung", "langjährige Erfahrung", "anderthalb Jahre", "by a third", "um ein Drittel", "graduated with distinction / top of my class", "mit Auszeichnung", "Stipendiat", "first prize", "fluent in French and Mandarin", "fließend Französisch" all reached a letter, an answer and a follow-up with no finding. | fixed — `guard.unstated_claims` (rules `seniority` / `number` / `term`; passes when the Bank, the comment or — for languages — the skills list states it; spans the Bank's dates give stay, T64). `test_review3_unstated_claims.py` |
| I3-2 | **High** | **A sign nobody sees hid a word from the guard.** "Kuber­netes" with a soft hyphen (U+00AD) or a zero-width space was two harmless words for the `term` rule; `tex_escape` drops the sign, so the PDF and every screen said "Kubernetes". The same for "se­nior" and "7​5%". Reachable by a posting that tells the model to write so (prompt injection) — and it applied to CV bullets too, since `guard.plain` is shared. | fixed — `guard.visible` (Unicode category Cf removed) inside `plain`; AI text of letters, answers and the prep sheet is stored without such signs. `test_review3_invisible_signs.py` |
| I3-3 | Medium | **A follow-up could invent an interview, a call, a count or a person.** The day of the application was allowed as loose strings, so its digits passed anywhere: "After 2 interviews …", "I applied 2 weeks ago", "Following our interview on 2.11." (applied on 2 Nov). "As discussed on the phone", "Thank you for the interview", "Nach unserem Gespräch" were no finding in any document; the subject was not checked for names ("… as discussed with Mr. Schmidt"). | fixed — the date is matched as a date and masked (`letters._day_written`), nothing of it is "allowed"; `letters.earlier_contact` (rule `contact`, error) for follow-up, letter and answers unless the user's comment speaks of a call or interview; a subject with a form of address falls back to the plain one. `test_review3_follow_up_contact.py` |
| I3-4 | Medium | **A closing carried what no sentence may.** "Kind regards,\nDr. Alex Example", "…\nData Engineer at Acme Motors", "…\nformerly at Siemens", a P.S. with an invented referral: kept whenever no single word was an error (warnings of greeting and closing were dropped unseen). | fixed — a closing is one closing line (≤ 45 characters, no finding of any severity) and the candidate's name; anything else → the plain closing and a finding. `test_review3_closing_and_prep.py` |
| I3-5 | Medium | **The gaps of a prep sheet were not checked.** `how_to_prepare` is where the prompt asks for "related experience to offer instead": "Mention your 8 years of Kubernetes at Siemens as a Senior Engineer" was shown without a mark. | fixed — `PrepGap.unverified` (the topic and the posting's words are no claims), shown in the Prep tab. `why` stays unchecked on purpose (T57: the employer's facts). same test file |
| I3-6 | Medium | **Save deleted files that were not an older name of the file saved.** `is_upload_name` took every `…_CV_….pdf` for the CV: the letter PDF of a company with "CV" in its name (`…_Cover_Letter_CV_Library.pdf`), and any PDF the user had put into the application folder (`My_CV_old.pdf`, `CV_English.pdf`; for the letter: `Anschreiben_Entwurf.pdf`) were unlinked by the next Save. | fixed — `uploadnames.replaces`: only this candidate's name prefix + the same kind. `test_review3_upload_names.py` |
| I3-7 | Medium | **Mixed-language letter PDF.** A letter typed by hand was stored as "en" whatever it said, and an edit never changed the stored language: a German text got "29 November 2026", "Application for …" and `…_Cover_Letter_….pdf` beside a German CV. | fixed — `keep_edit`: the text's own language when `detect` is sure, else the letter's, else the one rule's answer for the job. `test_review3_letter_language.py` |
| I3-8 | Medium | **A comment that mentions a language switched the document's language.** "mention that I am fluent in German", "my thesis was written in English", "I studied in German universities", "not in German please" were read as a request — above the CV's language in the order, so an English CV got a German letter. | fixed — `language.asked_in_comment` reads clause by clause; "in German" alone asks only where nothing it describes follows and the clause is not about a skill; a negated request is none. same test file |
| I3-9 | Low | `letters.sentences` cut "am 2. November" / "im 3. Semester" in two ("… am 2." + "November …") — harmless until a half was removed, then Put back and the finding showed half a sentence. | fixed with I3-3 |
| I3-10 | Low | Names where the guard has no context word are not even a warning: "Your colleague Anna Weber recommended this position", "I was referred by Thomas Müller"; a greeting made of posting words ("Dear Mr. Berlin"). Verbs stay the user's ("managed a team of engineers"), and "I have completed my M.Sc." passes while the Bank says it is running. | **partly fixed (T77)** — a referral is a `contact` error ("recommended this position to me", "referred by", "auf Empfehlung von", "wurde mir von … empfohlen") unless the comment speaks of one; `test_referral.py`. Still a limit: a name with no context word, a greeting made of posting words, the user's verbs, "encouraged me to apply" (left out on purpose — true letters say it of their own results) |
| I3-11 | Low | Letter PDF: a word too long to break runs out of the margin without a warning (the CV has the margin check of T52, the letter has only the read-back); a letter of more than a page after the third layout is saved under the recruiter's name with "2 pages" shown (as specified, D-21). Signs the CV font lacks (Polish, Greek, CJK in a recipient line) are not printed — the read-back reports them. | **partly fixed (T76)** — a line TeX can not break (a link, an id) is reported with the PDF (`pdf.margin`, shown beside "1 page ✓"); `test_letterpdf.py`, real tectonic. A long compound is hyphenated by TeX itself. The second and third case stay as specified (reported to the user) |
| I3-12 | Low | Budget: `give_back` also runs for failures that may have reached a model (`AIUnavailable` covers every non-zero exit of the CLI and every 5xx), so a failing provider is not counted. Each such request still needs a click. | **fixed (iteration 9)** — `AIUnavailable(maybe_sent=True)` for a CLI that ran and failed and for a 5xx stays counted; a missing CLI, a refused connection and rejected credentials are given back. `test_budget.py` |

**Looked for and not found.** LaTeX: `\input{…}`, `^^5c`, a lone `\`, `%`, `[`, `*`, `~`, `"`, `{`, glue words ("plus 3pt minus 2pt",
"height 5pt") as whole lines of letter and recipient, an emoji and `\end{document}` in the job title, 400-letter words,
200 lines — all compiled with real tectonic, printed as written, no file read. File names: `../../etc/passwd`, an
empty or CJK-only company, `CON`, 300 letters — ASCII words only, never a separator, never `cv.pdf` (also not as
`CV.pdf` on a case-insensitive disk), written only inside the application's own folder; two applications never share
a letter folder (`data/letters/<lead id>/`). Budget: one `AiBudget` behind one lock, counted before the provider is
called, every caller of the provider (routes, `RunService`, `AutoAnalyser`, the queue, Settings' test) goes through
the wrapped factory; no path spends without a click that did not exist before T59 (Put back, Use this keyword, the
letter PDF and the recipient make no AI call). The GET that compiles and the stale index of Put back are as the
author describes them above.

**Summary.** 12 findings: 2 High, 6 Medium, 4 Low — 9 fixed, 3 Low open. Worst: I3-1 (the commonest cover-letter
inventions — "mehrjährige Berufserfahrung", "over a decade", "fluent in French" — were not seen at all). Tests:
1228 → 1327, `scripts/smoke.py` OK. One older test changed: `test_strict_names.py` used "As discussed with Ms. Weber"
as its example of a name that is only a warning; that sentence is now an invented talk (I3-3), the example is another.

**After iteration 9.** The three Lows of this review were looked at again: I3-12 is fixed, I3-10 and I3-11 in
the part a rule can reach without removing true sentences. Iteration 9 then turned the question round — what
does the guard remove that is *true*? — and measured it on a copy of the real bank: 11 of 170 true sentences
were removed before, none after, with the same 40 of 42 false ones caught (`VERIFICATION.md` §12). The real run
of that iteration found one more of the same kind (a sentence about the employer) and a `normalise` rule that
overrode a good choice of the AI in a business CV; both are fixed there. The honest limit is in §12.1: the
corpus was written by the author of the rules.

# Iteration 10 (T81–T87) — not reviewed yet

No review pass was made on `fb1fdef..HEAD`; the author's tests, the two scripts and one walk through the user
guide (`docs/UX_WALKTHROUGH.md`) are the only reading. What a reviewer should read first, by risk:

- `jobhunt/gitrepo.py` `shown_remote` — the one new place where a secret could leak (a token inside the remote
  URL). Tested for `user:token@`, `token@` and scp-style addresses; not tested: a URL with the token in the
  **path** or the query (GitHub does not use that form), a remote named other than `origin`, `insteadOf` rewrites
  (git shows the rewritten URL only on use; `remote get-url` shows the configured one).
- `jobhunt/web/js/drawer.js` `refreshOnTabChange` and `reloadDetail` — ordering of answers. One race was found by
  `scripts/screenshot.py` and fixed (an older answer overwrote a prep sheet written meanwhile); the rule now is
  "use the answer only if nothing was touched since it was asked for". Not covered by a test: two tab changes
  within one round-trip.
- `jobhunt/web/js/views/cvtab.js` `postingFirst` — it calls the fetch route before the run; a saved job's fetched
  posting starts the automatic fit analysis (T32) as before. The run service still tries its own fetch when the
  user chose "Use the title only" (one more blocked request to the job site, no AI).
- `jobhunt/config.py` — `ai_tested` is cleared on a provider or key change inside `update`; a config file edited
  by hand can claim it. It is a label, nothing is gated by it.
- `jobhunt/today.py` — `start` reads `SEEN_KEY` directly: an existing data dir whose owner never pressed "Seen"
  shows "Start here" once more. Harmless, and "Seen" ends it.


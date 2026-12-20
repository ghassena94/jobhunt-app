# JobHunt — Tickets

Ordered task graph of vertical slices. Each ticket is sized for one implementer and is done when its acceptance criteria (AC) hold and its tests pass. Read `DESIGN.md` first (section numbers below refer to it); seams `S1…S12` and stories refer to `SPEC.md`.

Rules for every ticket:
- Work test-first at the named seam only (`.claude/skills/tdd`). Use the DESIGN §1 glossary for names.
- Do not change an interface listed in SPEC §5 without updating DESIGN in the same commit.
- Tests never touch the real CV repo, `~/.jobhunt`, the network, or a real AI provider. Use `tests/fixtures/cv_repo` copied to `tmp_path`.
- `uv run pytest` must stay green and offline.

## Graph

```
T01 ─┬─ T02 ── T03 ───────────────┬─ T10 ─┬─ T14 (MVP done)
     ├─ T04 ─┬─ T05 ─┐            │       │
     │       └─ T07 ─┼─ T08 ─ T09 ┘       │
     ├─ T06 ─────────┘     │              │
     │    └─ T11 ── T12    └─ T13 ────────┘
     │         (T11 also needs T03)
Enhancements:  T15←T13   T16←T10   T17←T16   T18←T13   T19←T03,T13
               T20←T10   T21←T13,T16   T22←T17   T23←T03,T05
Iteration 2:   T29←T20   T30←T08   T31←T28   T32←T17   T33←T21,T25,T30
Iteration 3:   T34←T33   T35←T07,T33   T36←T31,T18,T33   T37←T31,T18   T38←T32,T33,T34   T39←T02 (T36 shows it)
Iteration 4:   T40←T05,T08,T17   T41←T38   T42←T39   T43←T39   T44←T38,T31   T45←T36,T39
               T46, T47, T48: debt (behaviour-preserving)   T49←T11,T36
Iteration 5:   T50 (review of T29–T49)   T51←T41,T32   T52←T08,T40   T53←T17,T40   T54←T48   T55   T56 (gate)
Iteration 6:   T57 (review of the unread modules)   T58←T53,T40   T59←T51,T38   T60←T35   T61←T55   T62 (gate)
Iteration 7:   T63←T20,T21,T22,T25,T33   T64←T57   T65←T58   T66←T59,T57   T67←T17   T68 (gate)
Iteration 8:   T69←T21,T40,T13   T70←T63   T71←T57,T66   T72←T58,T20   T73←T57,T64   T74 (gate)
Iteration 9:   T75←T57,T64   T76←T69,T52   T77←T57   T78←T13,T69   T79←T57,T63   T80 (gate)
Iteration 10:  T81←T63,T25   T82←T16,T33   T83←T10,T25,T69   T84←T36   T85←T15,T19   T86←T11,T49   T87←T55   T88 (gate)
Iteration 18:  T156←T123,T130   T157←T156,T25   T158←T156   T159←T34   T160←T33,T63   T161←T69   T162←T63
               T163←T133,T154   T164←T163   T165←T25   T166←T157   T167   T168←T104   T169←T141   T170   T171   T172 (gate)
```

| Order | Ticket | Blocked by | Milestone | Status |
|---|---|---|---|---|
| 1 | T01 Skeleton, run.sh, fixtures | — | MVP | done |
| 2 | T02 Store + lead import + `GET /leads` | T01 | MVP | done |
| 3 | T03 Jobs UI on the API | T02 | MVP | done |
| 4 | T04 Rich text + profile parser | T01 | MVP | done |
| 5 | T05 Renderer + compiler | T04 | MVP | done |
| 6 | T06 AI seam + fake provider | T01 | MVP | done |
| 7 | T07 Draft normalise + fact-guard | T04 | MVP | done |
| 8 | T08 CV pipeline | T05, T06, T07 | MVP | done |
| 9 | T09 CV runs API + versions | T02, T08 | MVP | done |
| 10 | T10 CV studio UI | T03, T09 | MVP | done |
| 11 | T11 Settings + Anthropic adapter | T03, T06 | MVP | done |
| 12 | T12 Claude CLI adapter | T11 | MVP | done |
| 13 | T13 Save to applications + tracker | T09 | MVP | done |
| 14 | T14 Smoke + screenshot scripts | T10, T11, T13 | MVP | done |
| 15 | T15 Commit & push | T13 | E1 | done |
| 16 | T16 Posting fetch + working-student check | T10 | E1 | done |
| 17 | T17 Fit analysis + keyword coverage | T16 | E1 | done |
| 18 | T18 Pipeline kanban + follow-ups | T13 | E1 | done |
| 19 | T19 Sync panel, manual leads, freshness | T03, T13 | E2 | done |
| 20 | T20 German CV | T10 | E2 | done |
| 21 | T21 Cover letter | T13, T16 | E2 | done |
| 22 | T22 Interview prep | T17 | E2 | done |
| 23 | T23 CVs + Research views | T03, T05 | E2 | done |
| 24 | T24 Real-world verification pass | T12, T16 | E2 | done (1, 2) · API key and real push still open → `VERIFICATION.md` |
| 25 | T25 Apply checklist + follow-up draft | T18, T21 | E3 | done |
| 26 | T26 Posting from the browser (LinkedIn) | T16 | E3 | done |
| 27 | T27 Bank variants in Settings | T07 | E3 | done |
| 28 | T28 Posting facts as chips (hours, pay, start) | T16 | E3 | done |
| 29 | T29 Length budget per language | T20 | I2 | done (real run → `VERIFICATION.md` §5) |
| 30 | T30 Rationale after the fact | T08 | I2 | done |
| 31 | T31 Deadline reminder | T28 | I2 | done |
| 32 | T32 Auto-analyse saved jobs | T17 | I2 | done |
| 33 | T33 Apply pack (CV + letter + form answers) | T21, T25, T30 | I2 | done |
| 34 | T34 Application facts in Settings | T33 | I3 | done (real run → `VERIFICATION.md` §6) |
| 35 | T35 Guard: experience claims, whole-word seniority | T07, T33 | I3 | done (real run found two false positives, fixed → §6) |
| 36 | T36 Today view on Home | T18, T31, T33 | I3 | done |
| 37 | T37 Deadlines and follow-ups as a calendar file | T18, T31 | I3 | done |
| 38 | T38 Apply pack for the shortlist | T32, T33, T34 | I3 | done |
| 39 | T39 Lead history and repost detection | T02 | I3 | done |
| 40 | T40 ATS readability check | T05, T08, T17 | I4 | done (real Base CVs and one real German run → `VERIFICATION.md` §7; two follow-up commits: no ligature signs, margin fix) |
| 41 | T41 Shortlist queue survives a restart | T38 | I4 | done (smoke kills the server mid-queue) |
| 42 | T42 Freshness from the newest posting date | T39 | I4 | done |
| 43 | T43 Ask before applying twice | T39 | I4 | done |
| 44 | T44 Urgent deadlines first in the shortlist | T38, T31 | I4 | done |
| 45 | T45 Saved jobs that have closed or left the lists | T36, T39 | I4 | done |
| 46 | T46 One clock (REVIEW STD-10) | — | I4 | done |
| 47 | T47 `posting` as a package (REVIEW STD-7) | — | I4 | done |
| 48 | T48 Thin routers and confined paths (REVIEW STD-5, SEC-7, STD-6) | — | I4 | done (the cover-letter upsert stays in its route) |
| 49 | T49 First-run setup card | T11, T36 | I4 | done |
| 50 | T50 Second review of T29–T49, fixes test-first | T49 | I5 | done (11 findings; the sub-agent pass was cut off by a usage limit — one reader) |
| 51 | T51 No AI call after a restart without a click | T41, T32 | I5 | done (10 minutes) |
| 52 | T52 Lines that stick out of the margin | T08, T40 | I5 | done (repair without rewording; rest flagged) |
| 53 | T53 German word forms and compounds in keyword matching | T17, T40 | I5 | done |
| 54 | T54 Letter routes are thin (rest of REVIEW STD-5) | T48 | I5 | done |
| 55 | T55 User guide for the first real session | — | I5 | done |
| 56 | T56 Smoke, screenshots, statuses, ideas | T50–T55 | I5 | done (828 tests, smoke, 55 PNGs) |
| 57 | T57 Third review: letters, prep, ATS check, change report, JS views | — | I6 | done (10 findings: 3 High, 5 Medium, 2 Low — all fixed; `REVIEW.md` “Review 3”) |
| 58 | T58 German keyword, English CV (a fixed DE↔EN table) | T53, T40 | I6 | done (84 pairs; real bank → `VERIFICATION.md` §9) |
| 59 | T59 A daily budget for AI requests | T51, T38 | I6 | done (default 40; the queue pauses) |
| 60 | T60 "Strict: new company names are errors" (a setting); German warns like English | T35 | I6 | done (default off; no xfail left) |
| 61 | T61 First-session polish from the screenshots | T55 | I6 | done (5 things, listed below) |
| 62 | T62 Smoke, screenshots, statuses, ideas | T57–T61 | I6 | done (1006 tests, smoke, 58 PNGs) |
| 63 | T63 One language rule for CV, letter, answers, prep and follow-up | T20–T25, T33 | I7 | done (`language.py`; real run: CV and letter both German, `VERIFICATION.md` §10) |
| 64 | T64 A letter does not lose a true sentence (spans and counts from the Bank's dates) | T57 | I7 | done (`cv/derived.py`; plus the fix for "Bei Initech GmbH") |
| 65 | T65 A translated phrase stands together | T58 | I7 | done (real bank: "Prozessmanagement" no longer falsely covered) |
| 66 | T66 The two screenshots that were missing | T59, T57 | I7 | done (3 PNGs, read) |
| 67 | T67 "Use this keyword" | T17 | I7 | done (one click → feedback box, no request) |
| 68 | T68 Smoke, screenshots, statuses, ideas | T63–T67 | I7 | done (1095 tests, smoke, 65 PNGs, 2 real calls) |
| 69 | T69 Ready-to-upload files: the letter as a one-page PDF in the CV's design; both PDFs named for the recruiter | T21, T40, T13 | I8 | done (`uploadnames.py`, `letterpdf.py`; real run: `Aicha_Ghassen_Anschreiben_Siemens.pdf`, 1 page, 12/12 lines read back — `VERIFICATION.md` §11) |
| 70 | T70 A letter follows its CV | T63 | I8 | done (reason `cv`: "like your CV for this job") |
| 71 | T71 Prep advice is not a claim | T57, T66 | I8 | done (`check_text(advice=True)`, the prep sheet only) |
| 72 | T72 Keyword coverage reads the CV as it is printed | T58, T20 | I8 | done (`render.printed_text`; Keywords tab and ATS check agree line by line) |
| 73 | T73 Put a removed sentence back with one click | T57, T64 | I8 | done (`letters.put_back`; no AI request) |
| 74 | T74 Smoke, screenshots, statuses, ideas | T69–T73 | I8 | done (1228 tests, smoke, 70 PNGs — two are the letter PDF's page itself; 2 real calls; three faults of the German fact check found in the real run and fixed) |
| 75 | T75 False-positive audit: true sentences of the real bank are never removed | T57, T64 | I9 | done (170 true sentences: 159 → 170 kept; 42 false: 40 removed before and after — `VERIFICATION.md` §12) |
| 76 | T76 The letter PDF says when a line runs out of the margin (REVIEW I3-11) | T69, T52 | I9 | done (`pdf.margin`; real tectonic: a 140-character link, 327 pt) |
| 77 | T77 A referral nobody stated (REVIEW I3-10) | T57 | I9 | done (rule `contact`; "encouraged me to apply" deliberately not in it) |
| 78 | T78 Reveal in Finder (IDEAS #86) | T13, T69 | I9 | done (`reveal.py`, `open -R` as an argument list; not yet clicked on the real Mac) |
| 79 | T79 LinkedIn profile kit (IDEAS #85) | T57, T63 | I9 | done (`linkedin.py`, view "LinkedIn"; fake provider only — no real call was left) |
| 80 | T80 Real run (business role), smoke, screenshots, statuses, ideas | T75–T79 | I9 | done (1669 tests, smoke, 74 PNGs — 4 new, all read; 2 real calls: one true sentence lost and one Bank wording swapped — both fixed) |
| 81 | T81 The job drawer never shows stale state (UX W-01) | T63, T25 | I10 | done (re-read on tab change; one race found by the screenshot script and fixed) |
| 82 | T82 No request spent on a job without a posting unasked (UX W-02) | T16, T33 | I10 | done (`fetch_outlook`; fetch first, then a dialog with three answers — the walked case, LinkedIn + a job board, needed the second half) |
| 83 | T83 One step leads to the next: posting → CV → letter → checklist (UX W-03, W-07, W-08, W-09, W-17) | T10, T25, T69 | I10 | done (`#/lead/<id>/make`; the strip above the Make CV box) |
| 84 | T84 Today on the first day: "Start here" (UX W-04, W-13) | T36 | I10 | done (section `start`, not counted as "to do") |
| 85 | T85 "Sync" by name, and which GitHub repository (UX W-05, W-06; the rename to `ghassena94/jobHunt`) | T15, T19 | I10 | done (`gitrepo.shown_remote`; credentials never shown) |
| 86 | T86 Settings says what is true about the AI connection (UX W-10, W-11) | T11, T49 | I10 | done (`ai_tested` in the config; `meta.auto_analyse`) |
| 87 | T87 User guide and README after the walkthrough; the repo rename (UX W-08, W-11, W-12) | T55 | I10 | done |
| 88 | T88 Smoke, screenshots, statuses, ideas | T81–T87 | I10 | done (1701 tests, smoke, 83 PNGs — 9 new, all read; no real AI call; the guide walked twice on a copy of the real CV repo → `UX_WALKTHROUGH.md`, `VERIFICATION.md` §13) |
| 89 | T89 CV workspace: one seam, three sources | T15, T85 | I11 | done (`workspace.Workspaces`; no workspace in the config = the folder it always was) |
| 90 | T90 The Overleaf token: one place | T11 | I11 | done (`secrets.py`; Keychain over `security -i` stdin, else config.json 0600; the real Keychain probed once by hand with a dummy entry, deleted) |
| 91 | T91 git with a token at call time | T89, T90 | I11 | done (inline credential helper + env; tested against a Basic-auth git server on 127.0.0.1) |
| 92 | T92 Connect: validate, clone, remember | T91 | I11 | done (`/api/workspace` + `/check`, `/connect`, `DELETE /token`) |
| 93 | T93 Read any CV | T04 | I11 | done (`cvimport/tex.py`, `source.py`; resume / moderncv / awesome-cv outlines, article as text, PDF, .docx) |
| 94 | T94 Propose a bullet bank, prove nothing was added | T93, T06 | I11 | done (`propose`, `check`, `write`; + follow-up: entries without bullets) |
| 95 | T95 Import routes | T92, T94 | I11 | done (`cvimport/service.py`; read / propose / check / write / publish) |
| 96 | T96 The renderer works on any workspace | T05, T94 | I11 | done (search path: workspace, then `jobhunt/assets/`) |
| 97 | T97 The wizard | T92, T95 | I11 | done (`views/connect.js`; a new install opens it; Settings → CV workspace) |
| 98 | T98 Smoke, screenshots, real calls, guide, README | T89–T97 | I11 | done (1834 tests, smoke, 93 PNGs — 10 new, all read; 2 real Claude CLI calls on temp copies) |

The Status column is the source of truth for what is left; deviations from a ticket are in its commit message.

Parallel lanes after T01: {T02→T03}, {T04→T05, T07}, {T06}. T11/T12 can run beside T08–T10.

---

## MVP

### T01 — Skeleton, `run.sh`, fixtures
**Goal:** the app starts with one command and serves an empty shell in the dashboard look. (Story 1)
**Build:** `pyproject.toml` (deps per D-1; pytest config with `tectonic` marker), `run.sh`, `jobhunt/__main__.py`, `app.py` with `Deps` + `create_app`, `config.Paths` from env (§2 table), security middleware (Host check, `X-JobHunt` + Origin check on non-GET, CSP header — §7), error envelope handler, `GET /api/health`, static mount of `web/` with `index.html` (sidebar + empty main) and `app.css` copied from the `<style>` of `../dashboard/template.html`. `tests/conftest.py` with fixtures `cv_repo` (copy of `tests/fixtures/cv_repo` to tmp), `deps`, `client`. Create the synthetic fixture repo (§9): `resume.cls` copy, `master_cv.tex` (2 education, 3 work, 2 project entries, alternatives markers, alternative-summary comments, 6 skill lines — same dialect as the real one, invented persona), 3 `base_cv.tex`, the 3 lead lists (≥6 rows each, with the edge cases listed in §9), `tracker.md`, `_template/job.md`. `README.md` with start/test commands.
**AC:**
- `./run.sh` serves `http://127.0.0.1:8765/` with the dark sidebar shell; `JOBHUNT_PORT` changes the port; the server is not reachable on a non-loopback interface.
- `GET /api/health` → `200 {"ok": true, …}`.
- `POST` without `X-JobHunt: 1` → `403`; request with `Host: evil.example` → `400`; every response carries the CSP header.
- Unknown `/api/*` → JSON error envelope `{"error":{"code","message"}}`.
- `uv run pytest` passes offline.
**Tests (S2):** the four AC behaviours through `TestClient`.

### T02 — Store, lead import, `GET /api/leads`
**Goal:** leads from the three lists are in SQLite, deduplicated, and listed by the API. (Stories 2, 4, 6)
**Build:** `store.Store` with migrations and the tables of §5 (create all tables now; later tickets add methods), `leads/markdown.py` (row/links/date parsing), `leads/importer.import_all` for `job_leads.md`, `job_leads_remote.md`, `job_leads_alerts.md` with the rules of §4.3 (keys, merge precedence, `gone`, origins), import at startup, `GET /api/leads`, `GET /api/leads/{id}` (lead part), `PATCH /api/leads/{id}` (`saved`, `hidden`, `notes`, `category`), `GET /api/meta` (counts + last import). Freshness and scopes computed at read time with the injected clock.
**AC:**
- Importing the fixture repo yields the hand-counted number of unique leads; a job present in Berlin + remote + alerts lists is one lead with three origins and the union of platform links.
- Running the import twice changes nothing (same ids, same counts; `ImportStats.new == 0`).
- `saved`/`hidden`/`notes` set through PATCH survive a re-import and an app re-creation on the same data dir.
- A row removed from a list marks the lead `gone` and it disappears from `GET /api/leads`, unless it is saved.
- `≈2026-11-20` → `posted_date=2026-11-20, date_approx=true`; `—` → freshness `unknown`; freshness changes when the clock moves.
- Alert fit never overrides a curated list's fit.
- With the real CV repo (manual check, not a test): 233 Berlin + 167 remote rows import without error.
**Tests (S3, S2):** as above with literal expected values from the fixture.

### T03 — Jobs UI on the API
**Goal:** the dashboard's Home and Jobs views work against the API with persistent Save/Hide. (Stories 2, 3, 5)
**Build:** `web/js/` modules: `api.js` (fetch wrapper adding `X-JobHunt`, error toasts), `state.js`, `views/home.js`, `views/jobs.js`, `card.js`, hash router (`#/home`, `#/jobs/<scope>`, `#/saved`, `#/lead/<id>/<tab>`). Port cards, chips, filters, sorting, search, counts, responsive sidebar from `template.html`. Save/Hide call PATCH. "Make CV" and "Mark applied" buttons exist and open the (still empty) lead drawer. Sidebar footer shows last import; Settings link with connection dot (amber for now). No CDN requests.
**AC:**
- Home shows stat tiles and the rows "Fresh this week · strong fit", "New from your alerts", "Remote picks"; Jobs shows every lead with the same filters and sort options as the old dashboard, plus a "hide hidden/applied" toggle.
- Bookmarking a card persists across reload and across browsers (DB, not localStorage).
- All dynamic text is inserted escaped (a lead title `<img src=x onerror=alert(1)>` in the fixture renders as text).
- No request leaves 127.0.0.1 (check the Network panel).
- Visual check against the old dashboard: same colours, card layout, pill search.
**Tests:** S2 for any API addition; manual checklist above (automated screenshot arrives in T14).

### T04 — Rich text and profile parser
**Goal:** `master_cv.tex` and base CVs become a structured Profile. (Stories 14, 15, 42)
**Build:** `richtext.py` (§3.3), `profile.py` (§3.4) including ids, alternatives, alternative summaries, skills, `base_draft`, `vocabulary`, `ProfileError`.
**AC:**
- Parsing the fixture bank returns the hand-listed entries with exact titles/dates/places, bullets split into primary/alternative, 6 skill groups with ordered items.
- Bullet and entry ids are identical when the file's entries/bullets are reordered, and change when a bullet's text changes.
- `load_profile(repo, "technical").base_draft` references only existing bank bullet ids; a base bullet missing from the bank is added with `origin="base"`.
- `tex_to_rich(r"\textbf{50\%} of A \& B")` == `"**50%** of A & B"`; an unknown macro raises with file and line.
- `rich_to_tex` output for hostile inputs (`\input{/etc/passwd}`, `$$`, `%`, `**a`, `{}`, `~^`, newline, control chars) contains only the whitelisted sequences of §3.3.
- `parse → render-relevant fields → rich_to_tex → tex_to_rich` round-trips every fixture bullet.
- Manual check: the real `master_cv.tex` and three base CVs parse with zero errors.
**Tests (S5, S4).**

### T05 — Renderer and compiler
**Goal:** a CV draft becomes a compiled PDF with a known page count. (Stories 13, 19)
**Build:** `cv/draft.py` models only (no `normalise` yet), `cv/render.render_cv` (§3.8, English I18N table only), `cv/compile.py` with `Compiler`, `TectonicCompiler`, `FakeCompiler`, `CompileResult`, `CompileError`.
**AC:**
- `render_cv(profile, profile.base_draft)` contains every base bullet once, sections in the fixed order, entry headers equal to the profile's, and the base preamble verbatim.
- `@tectonic`: that output compiles with `search_path=<fixture repo>` to a 1-page PDF; a draft containing every hostile string from T04 in summary and bullets still compiles.
- `@tectonic`: a draft with all bank alternatives added reports `pages == 2`.
- `FakeCompiler` returns pages ≥2 above its configured threshold and a parsable PDF; `TectonicCompiler` with a missing binary raises `CompileError("tectonic not found…")`; a TeX error returns `ok=False` with a log tail.
- No file is left in `data/build/` after a compile.
**Tests (S4).**

### T06 — AI seam and fake provider
**Goal:** one function to ask any provider for validated structured output. (Story 24 groundwork)
**Build:** `ai/__init__.py` (`AIRequest`, `AIResult`, `AIProvider`, error classes with `code` + `user_message`, strict-schema builder, `ask` with one retry on invalid output), `ai/fake.py` (§3.5 c, including the `[fake:…]` directives), `provider_factory`.
**AC:**
- `ask(fake, …, Model)` returns a validated model instance and the `AIResult`; the fake records the request.
- Schema built for a nested Pydantic model has `additionalProperties: false` and all properties `required` at every level, and no `minLength/maxLength/minimum/maximum/pattern`.
- Invalid JSON shape once → retried → success; twice → `AIInvalidOutput`.
- Fake default for `cv_draft` returns the `<base_draft>` JSON from the prompt; `[fake:refuse]` raises `AIRefused`.
- `provider_factory` with no configured provider raises `AIUnavailable` with code `no_provider`; `JOBHUNT_PROVIDER=fake` yields the fake.
**Tests (S7-style, at `ask`).**

### T07 — Draft normalise and fact-guard
**Goal:** deterministic structure repair and fact checking of a draft. (Stories 14, 15)
**Build:** `cv/draft.normalise` (§3.6), `cv/guard.check` with all rules of §3.7, `Finding`, `GuardReport`.
**AC (each with a literal fixture case):**
- Bullet "…reducing manual effort by **70%**" whose source says 50% → `number` error; same number as the source → clean.
- Summary number present anywhere in the bank → clean; absent → error.
- Bullet containing `Kubernetes` when the fixture bank has no Kubernetes → `term` error; a lower-case posting keyword (`terraform`) passed in `posting_keywords` and absent from the bank → `term` error; a tech term that is in the bank → clean.
- Employer of entry A named inside entry B's bullet → `attribution` error.
- "Senior engineer with 5 years of experience" in the summary → `seniority` + `number` errors.
- A bullet rewritten beyond 0.3 overlap → `drift` warning only; `report.ok` stays true.
- `normalise`: unknown `source_id` dropped; bullet under the wrong entry dropped; duplicate dropped; missing education/work entry re-added from base; order restored; non-bank skill item removed; languages group restored; each fix yields one `structure` Finding.
- `check` is pure: same input → same report; it does not modify the draft.
**Tests (S6).**

### T08 — CV pipeline
**Goal:** `generate_cv` delivers the core promise with the fake provider. (Stories 11, 13–16, 18)
**Build:** `cv/pipeline.py` (§3.10, §4.1 steps 3–7: prompts with `<bank>`, `<job>`, `<posting>`, `<base_draft>`, `<comment>`, regenerate block; repair round; deterministic revert; tighten loop; stages via `on_stage`), `cv/changes.diff_against_base` (statuses kept/reworded/added/removed/dropped_for_fit/reverted with before/after text; summary and skills diffs).
**AC:**
- Fake default → result equals the base CV: 1 page, `guard.ok`, change report all `kept`.
- Scripted draft with one reworded bullet and one swapped-in alternative → change report shows exactly `reworded` (with before/after) and `added` + `removed`.
- `[fake:invent]` → the invented bullet is absent from `result.tex`; the guard report contains its findings with `action="reverted"` (or structure-removed); `guard.ok` is true.
- Repair round: first response has a wrong number, second (scripted) fixes it → finding `action="repaired"`, exactly 2 provider requests, the second containing the finding text.
- `[fake:long]` with `FakeCompiler` → bullets removed highest-`priority`-number first, ties from the bottom; education/work entries keep ≥1 bullet; `dropped_for_fit` lists them; `pages == 1`.
- Cannot fit after 8 rounds → `CannotFitOnePage`; compile failure → `CompileError`; provider errors propagate unchanged.
- The Comment text appears in the user prompt inside `<comment>`; the posting inside `<posting>`; the system prompt is byte-identical between two runs with different jobs (cacheable).
- `on_stage` receives `drafting, checking, compiling, fitting` in order.
- `@tectonic`: fake default with the real compiler → a real 1-page PDF.
**Tests (S1).**

### T09 — CV runs API and versions
**Goal:** Make CV over HTTP with progress, persistence and PDF download. (Stories 11, 12, 17, 18)
**Build:** `cv/runs.RunService` (§3.11), store methods for runs/versions/postings, routes `POST /api/leads/{id}/cv-runs`, `GET /api/cv-runs/{id}`, `GET /api/cv-versions/{id}`, `…/pdf`, `…/tex`, `PUT /api/leads/{id}/posting`, versions list in `GET /api/leads/{id}`; error-code mapping (§4.1); interrupted-run cleanup on boot. In tests the executor runs inline (injectable).
**AC:**
- `POST …/cv-runs {"comment":"emphasize Odoo"}` → `202 {run_id}`; polling ends in `done` with `version_id`; `GET …/pdf` returns `application/pdf` (inline) with 1 page; `GET /cv-versions/{id}` returns draft, guard, changes, dropped, model.
- A second run with `parent_version_id` + feedback creates `n = 2`; v1 is unchanged and still downloadable.
- Pasted posting is stored and reaches the prompt (seen in `FakeProvider.requests`).
- No provider configured → run `failed` with `error.code == "no_provider"`; `[fake:refuse]` → `provider_refused`; second run while one is active for the same lead → `409 run_conflict`.
- Unknown lead/version → `404` envelope; category override in the request selects that base CV.
- A run left `running` in the DB is `failed/interrupted` after `create_app`.
**Tests (S2).**

### T10 — CV studio UI
**Goal:** the user can do Make CV → review → regenerate entirely in the browser. (Stories 11, 12, 16–18, 41)
**Build:** lead drawer (§8) with tabs CV / Posting / Activity (Activity read-only for now); CV tab: comment box, language toggle (DE disabled until T20), category select, Generate, stage list with polling, PDF iframe, version switcher, sub-tabs What changed (word-level diff computed in JS from before/after) / Fact check, rationale, Feedback + Regenerate, error panel with action buttons; Posting tab: paste textarea + save; "no provider" call-to-action; "no posting" amber note; card chip "CV vN".
**AC:**
- With `JOBHUNT_PROVIDER=fake`: clicking Make CV on a card, typing a comment and pressing Generate shows the stages, then a PDF and a "What changed" list; `[fake:invent]` in the comment shows the reverted item in Fact check; `[fake:long]` shows dropped-to-fit bullets.
- Regenerate with feedback adds v2; switching back to v1 shows v1's PDF and reports.
- A failed run shows the mapped message and a Retry button; with no provider the drawer shows "Connect AI" linking to Settings.
- Reloading the page on `#/lead/<id>/cv` restores the drawer and the latest version; a run in progress resumes polling.
- All AI/posting text rendered escaped.
**Tests:** S2 unchanged; manual checklist; covered by S11/S12 in T14.

### T11 — Settings and Anthropic adapter
**Goal:** connect an API key and generate with a real Claude model. (Stories 7, 9, 10, 42)
**Build:** `config.ConfigStore` (§3.1), logging redaction filter, `ai/anthropic_api.AnthropicProvider` (§3.5 a — read `claude-api` skill docs first and confirm kwarg names), `GET/PUT /api/settings`, `POST /api/settings/test`, provider status in `/api/meta`, Settings view (AI connection card for the API key with model select, CV repo path + profile health + tectonic check).
**AC:**
- After `PUT /api/settings {"provider":"anthropic","anthropic_api_key":"sk-ant-…"}` the file `~/.jobhunt/config.json` (temp home in tests) has mode `0600`, its dir `0700`; `GET /api/settings` returns `has_key: true` and `key_hint` only — the full key appears in no response body and no captured log record of the whole test session.
- `anthropic_api_key: ""` deletes the key; with no saved key, `ANTHROPIC_API_KEY` from env is used and `key_source == "env"`.
- Adapter request (asserted on the fake client): `model` as configured; `output_config.format == {"type":"json_schema","schema":…}`; `betas` contains `server-side-fallback-2026-07-01` and `fallbacks == "default"` for `claude-fable-5-2`; no `temperature`, `top_p`, `top_k`, `budget_tokens`; messages contain no assistant turn; system block has `cache_control`.
- Mapping: `stop_reason="refusal"` → `AIRefused` (content not read); `"max_tokens"` → `AITruncated`; SDK `AuthenticationError` → `AIAuthError`; `RateLimitError` → `AIRateLimited` with retry-after; connection error → `AIUnavailable`; `usage.iterations` containing a `fallback_message` → `fallback_used=True`.
- Model select offers exactly `claude-fable-5-2` (default), `claude-opus-5-5`, `claude-sonnet-5-5`; an unknown model in PUT → `422`.
- Manual check with a real key: Test connection is green and one real Make CV succeeds; note the result in the PR.
**Tests (S8, S7, S2).**

### T12 — Claude CLI adapter ("Use my Claude subscription")
**Goal:** generate through the user's local Claude Code without any key. (Stories 8, 10)
**Build:** `ai/claude_cli.ClaudeCliProvider` (§3.5 b), `tests/fake_bin/claude`, Settings radio card with CLI status (found/version/not logged in hint), `provider: "claude_cli"` in settings, model passed with `--model`.
**AC (with the fake executable):**
- argv contains `-p`, `--output-format json`, `--json-schema <schema>`, `--model <model>`, `--system-prompt`, `--tools ""`, `--strict-mcp-config`, `--setting-sources ""`, `--no-session-persistence`; never `--bare` or `--dangerously-skip-permissions`; the user prompt arrives on stdin; cwd is an empty temp dir; the child env has no `ANTHROPIC_API_KEY`/`ANTHROPIC_AUTH_TOKEN` even when the parent has.
- `structured_output` is returned as `data`; when absent, `result` is parsed as JSON; neither → `AIInvalidOutput`.
- Binary missing → `AIUnavailable` (code `provider_unavailable`, message names Claude Code); `is_error` with 401 → `AIAuthError` whose message tells the user to run `claude` and `/login`; timeout → `AITimeout`.
- `check()` reports the CLI version without a model call.
- Manual check on this machine: Test connection is green and one real Make CV succeeds via the subscription.
**Tests (S7, S2).**

### T13 — Save to applications and tracker
**Goal:** a CV version lands in the CV repo's workflow and the tracker. (Stories 20–23)
**Build:** `applications.save_version`, `set_status`, `slug`, path confinement; `leads.importer` tracker import + `export_tracker`; store methods for applications/events; routes `POST /api/cv-versions/{id}/save`, `PUT /api/leads/{id}/application`, `GET /api/applications`; UI: "Save to applications" (shows folder path after), "Mark applied" on cards and drawer (toggle with date), status chip on cards, Activity tab editable (status, next step, notes).
**AC:**
- Saving v1 for lead "Müller & Söhne GmbH — Werkstudent (m/w/d) KI/Agenten" in category hybrid on 2026-11-28 creates `application_cvs/hybrid/2026-11_Mueller-Soehne-GmbH_Werkstudent-KI-Agenten/` with `cv.tex` (identical to the version's tex), `cv.pdf`, `job.md` following `_template/job.md` (link, location, platforms, pasted posting, highlights).
- Saving v2 of the same lead overwrites `cv.tex`/`cv.pdf` in the same folder and keeps a hand-written "Notes / interview log" section of `job.md`.
- A company named `../../etc` or `-rf` cannot produce a path outside `application_cvs/<category>/` (asserted).
- `tracker.md` keeps its text above the table and gains one row `| 2026-11-28 | … | to-apply | |`; Mark applied changes that row's status and date; existing fixture tracker rows are imported as applications and survive export.
- `cv.tex` in the saved folder compiles from the repo root with `tectonic -Z search-path=. …` (`@tectonic`).
- No git command is executed by saving (fake `GitRepo` records nothing).
**Tests (S9, S3, S2).**

### T14 — Smoke and screenshot scripts (MVP gate)
**Goal:** one command proves the MVP end-to-end. (Story 24)
**Build:** `scripts/smoke.py` (S11) and `scripts/screenshot.py` (S12) as specified in SPEC §6; both exit non-zero with a readable reason; Chrome located at `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` or `CHROME_BIN`; README section "Verify".
**AC:**
- On a clean checkout: `uv run python scripts/smoke.py` boots the real server (fake provider, temp data dir, fixture repo copy), imports leads, runs Make CV with a comment, gets a 1-page PDF, saves it, finds `cv.tex` + `job.md` + the tracker row, and shuts the server down — exit 0.
- `uv run python scripts/screenshot.py` writes `data/screens/jobs.png` and `data/screens/cv.png`; DOM dump contains ≥1 `.card`; top-left pixel is `#191919` ±4 — exit 0.
- Breaking the JS (syntax error) or the theme makes the screenshot script fail.
**Tests:** the scripts are the tests.

---

## Enhancements

### T15 — Commit & push
**Goal:** explicit publish to GitHub/Overleaf. (Story 25)
**Build:** real `GitRepo` (subprocess, arg lists, timeouts), `GET /api/git/status` (changed files under `application_cvs/` only), `POST /api/git/commit-push`, confirmation dialog listing files, result panel, Overleaf reminder toast, event `pushed`.
**AC:** sequence is exactly `pull --ff-only` → `add -- <explicit paths>` → `commit -m "Add CV: <Company> – <Role>"` → `push`; a failing pull stops before `add` and shows git's output; never `add -A`, never `--force`; nothing to commit → friendly message; paths outside `application_cvs/` are never staged. Tested against a temp git repo with a local bare remote.
**Tests (S9).**

### T16 — Posting fetch and working-student check
**Goal:** get the posting text with one click and warn on unsuitable roles. (Stories 26, 27)
**Build:** `posting.fetch_posting` (JSON-LD `JobPosting`, HTML text fallback, SSRF rules §7), `working_student_check`, `POST /api/leads/{id}/posting/fetch`, Posting tab button + banner, automatic fetch attempt when a run starts without a posting (failure is silent → title-only).
**AC:** JSON-LD description is preferred and HTML-stripped; HTML fallback drops nav/script/style; < 400 chars → `PostingBlocked` → UI asks to paste; `http://127.0.0.1`, `http://169.254.169.254`, `file://`, a redirect to a private IP, and a 3 MB body are refused; German and English postings with "Vollzeit", "40 Stunden", "Praktikum" (without Werkstudent) produce warnings; "Werkstudent, 16–20 h/Woche" is ok.
**Tests (S10, S2).**

### T17 — Fit analysis and keyword coverage
**Goal:** know whether and how a job fits before tailoring. (Stories 28, 29)
**Build:** `analysis.analyse_fit` (schema §4.4), `keyword_coverage`, `POST /api/leads/{id}/analysis`, Fit tab, Keywords sub-tab in the CV tab, analysis keywords passed to the pipeline (`posting_keywords` for the guard, keyword list in the prompt).
**AC:** analysis is stored and returned with the lead; coverage classifies literal fixture keywords into `in_cv` / `in_bank_not_in_cv` / `not_in_bank`; a keyword `not_in_bank` that the (scripted) draft uses is reverted by the guard; Fit tab shows score, matched/missing must-haves, red flags, category suggestion with a "use this category" button.
**Tests (S10, S1, S2).**

### T18 — Pipeline kanban and follow-ups
**Goal:** manage applications visually. (Stories 30–33)
**Build:** Pipeline view (six columns, drag and drop + status select), follow-up date and next step editing, default follow-up on `applied` (+7 days), Home row "Follow-ups due", "possibly ghosted" hint (applied > 21 days without events), event timeline in Activity.
**AC:** moving a card changes status, appends an event and rewrites `tracker.md`; due logic is correct with the injected clock at literal dates; timeline lists CV saved / applied / status changes / notes in order.
**Tests (S2, S9).**

### T19 — Sync panel, manual leads, freshness status
**Goal:** keep leads current and add own finds. (Stories 34–36)
**Build:** `POST /api/import {pull}` with `GitRepo.pull_ff`, `GET /api/import/status` (per-list stats, alerts "last update" date parsed from the `job_leads_alerts.md` header, `seen.json` count), Sync panel, `POST /api/leads` + "Add job" dialog, `export_app_leads` → `job_leads_app.md` (same columns as the Berlin list), import of that file, `pull_on_start` setting.
**AC:** Sync reports new/merged/gone per list; a failed pull is shown and the import still runs; a manually added job appears in the list, is written to `job_leads_app.md`, and re-imports without duplication; adding a job whose URL matches an existing lead merges instead of duplicating.
**Tests (S3, S2).**

### T20 — German CV
**Goal:** German output with the same guarantees. (Story 37)
**Build:** `I18N["de"]` (section titles, skill labels, month names, "heute"), babel swap, language toggle + `language: "auto"` honouring the draft's `language` when the comment asks for German, prompt instruction for translation, guard: `drift` and `new-capitalised` off for `de`, revert falls back to the English source with a warning.
**AC:** with a scripted German draft: PDF compiles 1 page with umlauts; headers read "Berufserfahrung", "Ausbildung", "Okt 2023 -- Sep 2026"; a German bullet with a changed number is still reverted; entry titles unchanged.
**Tests (S1, S4).**

### T21 — Cover letter
**Goal:** a truthful cover letter next to the CV. (Story 38)
**Build:** `letters.write_cover_letter` (structured: greeting, 3–4 paragraphs, closing; `number` and `term` guard against the bank; language en/de), `POST /api/leads/{id}/cover-letter`, Cover letter tab (generate with comment, edit, copy, save → `cover_letter.md` in the application folder).
**AC:** scripted letter with an invented number is flagged and the sentence removed; saved file lands in the application folder (requires a saved CV, else a clear message); edits persist.
**Tests (S1-style at `write_cover_letter`, S9, S2).**

### T22 — Interview prep
**Goal:** prepare from the same facts. (Story 39)
**Build:** `prep.interview_prep` (likely questions each linked to bank bullet ids, questions to ask, gaps), endpoint, Prep tab, stored in `docs`.
**AC:** returned bullet ids all exist in the profile (unknown ids dropped); sheet is stored and shown after reload.
**Tests (S2).**

### T23 — CVs and Research views
**Goal:** parity with the old dashboard. (Story 40)
**Build:** `GET /api/cvs` (general CV, bank, base CVs, saved tailored CVs; compiled on demand and cached by mtime in `data/cv/base/`), `GET /api/cvs/{name}/pdf`, `GET /api/reports`, CVs view (preview cards), Research view (markdown via vendored `marked` — built instead: own renderer `web/js/md.js`, see the commit — links open in a new tab, `http(s)` only).
**AC:** all five base documents and saved tailored CVs are listed with working previews; a changed `.tex` recompiles on next request; report markdown with a `<script>` tag does not execute (CSP + sanitised links).
**Tests (S2, one `@tectonic`).**

---

## Found while building T15–T19

### T24 — Real-world verification pass
**Goal:** know that what was built offline holds on the real machine. No new feature.
**Do:** (1) one Make CV through the Claude CLI on the real bank after the "same point" fix and read the PDF for doubled bullets and for a bullet that was dropped wrongly (the thresholds in `words.same_point` were tuned on the bank, not on model output); (2) "Fetch from job link" on ten real non-LinkedIn leads — note the hit rate and which sites need JavaScript; (3) Test connection + one Make CV with a real Anthropic key (still open from T11); (4) one real "Commit & push" by the owner and the pull into Overleaf.
**AC:** results written into IDEAS/TICKETS; thresholds or the board list (`posting._BOARDS`) adjusted with a regression test for every surprise.

### T25 — Apply checklist and follow-up draft
**Goal:** nothing is forgotten at the moment of applying, and following up costs one click. (IDEAS #12, #3)
**Build:** per lead a checklist derived from state (CV saved → pushed → cover letter → portal opened → marked applied → follow-up date set) in the Activity tab; "Follow-up due" opens a short e-mail draft (`ask`, task `follow_up`, number/term guard as for the cover letter) with copy button; "Done · +7 days" stays the way to record it.
**AC:** the checklist reads only stored facts (events, versions, application); the draft with an invented number is rejected by the guard. **Tests (S2, S1-style).**

### T26 — Posting from the browser
**Goal:** get LinkedIn (and other blocked) postings without copy-paste gymnastics, without the app scraping them.
**Build:** a "Paste from clipboard" button in the Posting tab (`navigator.clipboard.readText`), and a bookmarklet shown in Settings that sends the selected text of the page the user is looking at to `POST /api/postings/inbox {url, text}` (matched to a lead by the dedupe keys; unknown → offered as "Add job"). The request comes from another origin, so it needs its own narrow route with a per-install token instead of weakening the CSRF rule.
**AC:** a posted text for a known LinkedIn job id lands on that lead with the working-student check; without the token → 403; nothing is fetched by the app. **Tests (S2).**

### T27 — Bank variants in Settings
**Goal:** the owner can see which bullets the app treats as the same point, and overrule it.
**Build:** Settings → bullet bank health lists the detected variant groups per entry (`words.same_point`); optional explicit marker in `master_cv.tex` (`% variant-of: <first words>`) that wins over detection in both directions (`% not-a-variant`).
**AC:** fixture bank shows its three groups; a marked pair is treated as variants although the words differ; an unmarked look-alike can be declared distinct. **Tests (S5, S6).**

### T28 — Posting facts as chips
**Goal:** see hours, pay and start date without opening the posting. (IDEAS #10)
**Build:** keep JSON-LD `employmentType`, `datePosted`, `validThrough`, `baseSalary`, `jobLocationType` when fetching; extract €/h and start date from the text deterministically; chips on the card and filters "≤ 20 h" / "has pay"; a full-time `employmentType` feeds the working-student check.
**AC:** literal fixture postings give literal chips; nothing is guessed when the text does not say it. **Tests (S10, S2).**

---

## Iteration 2 — applying this week

Chosen from `IDEAS.md` by value for a working student who sends applications this week, per hour of
work: #29 and #30 make the CV that is sent better (both found in real runs, VERIFICATION §1), #36 keeps a
saved job from closing unnoticed, #15 puts the fit score where the decision is made, #2 takes the
remaining typing out of an application. Not chosen now: #7 repost detection (the importer overwrites the
data it needs — REVIEW STD-8 — and it changes which job to pick, not how fast an application goes out).
The code review before this iteration is in `REVIEW.md`; its fixes are separate `Fix:` commits.

### T29 — Length budget per language
**Goal:** the AI decides what a German CV leaves out, instead of Tighten dropping its leftovers. (IDEAS #29)
**Build:** `cv.pipeline.bullet_budget(profile, language)` — the Base CV's number of bullets for English, 85 % of it (rounded, never below one bullet per education/work entry of the Base CV) for German; a `<length_budget>` block in the user prompt of the draft and of the repair call (the system prompt stays Profile-only and cacheable); rule 6 of the system prompt points at it. Tighten stays the backstop and is unchanged.
**AC:** for the fixture's technical Base CV the prompt of an English run states its literal bullet count, a German run the literal German budget, an `auto` run both; the system prompt is byte-identical for both languages; a draft over the budget is still fitted by Tighten. One real German run through the Claude CLI: note the number of bullets returned and dropped in `VERIFICATION.md` (before: 3–4 dropped).
**Tests (S1).**

### T30 — Rationale after the fact
**Goal:** the "why" the user reads (and that is written into `job.md`) describes the CV that was made. (IDEAS #30, REVIEW STD-3)
**Build:** when Tighten dropped bullets or the fact-guard reverted something, one small call (`ask`, task `cv_rationale`, low effort) after fitting: the final draft, the dropped and reverted bullets, the first rationale → 2–4 sentences. The answer is one cleaned line (≤ 700 characters). If the call fails or returns nothing, the first rationale stays and a fixed sentence says how many bullets were dropped or reverted after it was written (in the CV's language). `CvResult.model` / `fallback_used` describe the draft call; a fallback in any call sets `fallback_used`.
**AC:** `[fake:long]` → the stored rationale is the scripted second one and the provider saw the dropped bullets' texts; no drop and no revert → exactly one provider request as before; a failing rationale call does not fail the run and the note names the literal count; the rationale never reaches `cv.tex`.
**Tests (S1).**

### T31 — Deadline reminder
**Goal:** a saved job does not close unnoticed. (IDEAS #36)
**Build:** `posting_facts` also reads an application deadline from the text when it stands next to a deadline word ("Bewerbungsfrist", "Bewerbungsschluss", "bewerben … bis", "apply by", "application deadline", "closing date") — literal, as T28; `leads.view.present` gives every lead `closes_on` (the text deadline, else JSON-LD `validThrough`), `closes_in_days` and `closing_soon` (saved or `to-apply`, not hidden, 0–7 days left); card chip "closes in 3 days" / "closes today" / "closed"; Home row "Closing soon", soonest first; postings stored before get the deadline at start.
**AC:** literal postings give literal deadlines, nothing is guessed (a date without a deadline word is no deadline); with the injected clock at literal dates: 7 days left is closing soon, 8 is not, yesterday is "closed" and not in the row; an applied job is never closing soon.
**Tests (S10, S2).**

### T32 — Auto-analyse saved jobs
**Goal:** every saved job with a posting has a fit score without a click, and Saved is sorted by it. (IDEAS #15)
**Build:** `analysis.run_fit_analysis` (what the route did inline) and `analysis.AutoAnalyser(store, cv_repo, provider_factory, clock, executor, enabled)`: `consider(lead_id)` queues one background analysis when the lead is saved, has a Posting and no analysis newer than that Posting; one at a time per lead; every failure is quiet (logged, shown as `auto_analysis.error` on the lead detail). Called after a posting is saved, fetched or handed over by the bookmarklet, and when a job is bookmarked. Setting `auto_analyse` (default on, toggle in Settings — it spends tokens / plan limits). Responses of those routes carry `auto_analysis: true` when one was queued; the UI then re-reads the lead until the score is there. Saved view: sort option "Best fit score", the default there.
**AC:** saving a posting for a saved lead stores one analysis (fake provider) and `GET /leads` shows its `fit_score`; the same posting saved again or a second trigger adds none; an unsaved lead, a lead without posting, the setting off, or no provider → no analysis and no error response; a provider failure leaves the route's answer unchanged.
**Tests (S2).**

### T33 — Apply pack
**Goal:** one click produces what an application portal asks for: CV, cover letter and answers to the form's questions. (IDEAS #2)
**Build:** `pack.write_form_answers(lead, posting, profile, questions, comment, language, provider)` — answers (60–110 words each) to three standard questions (why this company, why you, a relevant project) plus up to five questions the user pastes from the form; every sentence passes the letter's fact check (`guard.check_text`; a failing sentence is removed and reported); availability, hours and pay are never written by the AI unless the comment states them. Stored as doc `form_answers`; `POST /leads/{id}/form-answers`, `POST …/form-answers/save` → `form_answers.md` in the Application folder. `POST /leads/{id}/apply-pack {comment, language, category?, questions?}` starts a CV run marked `pack`: it makes the CV if the lead has none, then the cover letter if there is none, then the form answers (stages `letter`, `answers`); a failing letter or answers step does not fail the run — `pack_result` says what was made, kept or failed. UI: "Apply pack" button beside Generate, an **Answers** tab (questions box, answers with Copy, fact-check box, Save next to the CV).
**AC:** with the fake provider a pack run on a lead without anything ends `done` with a CV version, a stored cover letter and three answers; a second pack run keeps the CV and the (edited) letter and writes new answers; a scripted answer with an invented number loses that sentence and reports it; a pasted question appears with its answer, a sixth is ignored; `form_answers.md` lands next to `cv.pdf` (409 before a CV is saved); a provider failure in the letter step leaves the CV version stored, `pack_result.letter == "failed"` and the message in `pack_result.errors.letter`.
**Tests (S1-style at `write_form_answers`, S2, S9).**

---

## Iteration 3 — the week of applying in one place

Goal: a working student opens the app in the morning and sees what to do today, the app already knows
the facts every form asks for, and the documents for the best saved jobs are waiting. Chosen from
`IDEAS.md`: #45 (the daily list), #39 (the facts typed into every comment today), #44 + #38 (the two known
holes of the guard, both found by a real run / the review), #42 (deadlines where a student plans: the
calendar), #41 (the remaining cost per application is the click and the wait), #7 (only after the importer
keeps the history — REVIEW STD-8). Decisions taken while the owner was AFK are in the commits.

Order: T34 before T38 (a queued pack has no comment — the facts must come from Settings). T39 changes the
importer and the lead a route returns, so it is last; T36 is built before it and only gains a line from it.

### T34 — Application facts in Settings
**Goal:** earliest start, hours per week, pay expectation and notice period are typed once, not into the comment of every job. (IDEAS #39)
**Build:** `Config.application_facts` (`earliest_start`, `hours_per_week`, `pay`, `notice` — one line each, ≤ 120 characters, empty = not stated), `PUT /settings {application_facts}`, a Settings panel. `prompts.facts_block(facts)` → a `<my_facts>` block (tag added to `prompts.TAGS`) in the user prompt of form answers and cover letter; the rule of both prompts names it as the only other source of availability, hours and pay besides the comment. The guard allows the words and numbers of the stated facts (`check_text(allowed=…)`), exactly as it allows the comment. The stored answers / letter remember which facts were given (`facts`), the Answers and Letter tabs show them as "from your settings". An apply-pack run (T33) reads them too.
**AC:** a scripted answer that repeats the start date and hours from Settings keeps its sentence and the prompt carries them inside `<my_facts>`; the same answer without the setting loses the sentence (number); a fact value can not open a prompt delimiter; an over-long or multi-line fact, or an unknown fact name, is a 422 and nothing is written; `GET /settings` returns the facts; a pack run writes them into the answers' prompt; the system prompt is unchanged by the facts (Profile-only, cacheable).
**Tests (S1-style at `write_form_answers` / `write_cover_letter`, S8, S2).**

### T35 — Guard: experience claims and whole-word seniority
**Goal:** a word of the coursework line or the skills list does not become "used in projects", and "lead" does not pass because the Bank says "leading". (IDEAS #44, #38; REVIEW SPEC-8)
**Build:** (a) `seniority` compares whole words: the matched word or phrase must stand in the reference as words of its own. (b) `Profile` evidence per term, derived in the guard: `work` (a bullet or header of a work / projects entry names it), `study` (only an education entry does), `listed` (only the skills list or a summary). New rule `experience`, severity `warning`, never removes or reverts: in free text (`check_text`: letters, form answers, follow-up) a sentence that names a `listed` term together with usage wording ("used", "experience with", "in projects", "eingesetzt", "Erfahrung mit" …), or a `study` term with usage wording and no word of studying in the sentence, or a `study`/`listed` term with work wording ("at work", "in production", "beruflich", "als Werkstudent") — unless the sentence denies it ("not", "never", "nicht", "kein", "bisher nicht"). In a CV (`check`): a bullet that names a technology-shaped term which neither its source bullet nor any bullet or header of its own entry has, and which is in the Bank only as `listed`/`study` for that entry. The Answers, Letter and Fact check views show flagged findings apart from removed ones ("read this sentence").
**AC:** literal cases, positive and negative each: "lead" vs. a Bank that only has "leading"/"led"; "5 years" still an error; the fixture's `TensorFlow` (skills only) in "I used TensorFlow in several projects" is flagged and the sentence stays; "TensorFlow is on my skills list" and "I have not used TensorFlow at work" are not; `AWS` (coursework bullet) with "in my coursework projects" is not flagged, with "at work" it is; `Docker` (a work bullet has it) never; a CV bullet of a work entry that gains `TensorFlow` gets one `experience` warning and the version is still stored (`guard.ok`).
**Tests (S6, S1-style at `write_form_answers`).**

### T36 — Today view on Home
**Goal:** one list that says what to do today, each line with its one next action. (IDEAS #45)
**Build:** `today.today_view(store, today, since)` and `GET /api/today` → sections in this order: **Follow-ups due** (action "Draft e-mail" → Activity), **Closing this week** (saved or to-apply, 0–7 days left; action "Make CV" when the job has none, else "Apply" → Activity), **Ready to send** (not applied, not hidden, has a CV version, a cover letter and form answers; action "Review & send" → Activity), **New since your last visit** (first seen after the mark, not hidden / gone / applied / tracker-only; best fit first; at most 12 shown, `total` says how many; action "Review" → Posting). The mark is stored (`store` key `today_seen_at`), starts at the first import, and moves only when the user presses "Seen" (`POST /api/today/seen`) — a reload must not empty the list. Home shows the section above the stat tiles; nothing to do → one calm line.
**AC:** with the injected clock at literal dates: a lead first seen after the mark is listed, one before is not, a hidden / applied one is not; after `POST /today/seen` the new list is empty and a later import's lead appears again; a due follow-up, a deadline in 7 days (not 8), and a lead with CV + letter + answers appear under their sections with the literal action label and link; a job that is applied to is in none of the three "do" sections except follow-ups; every item has exactly one action.
**Tests (S2).**

### T37 — Deadlines and follow-ups as a calendar file
**Goal:** deadlines and follow-up dates are where the week is planned — in the calendar — and the to-apply column is in the order of urgency. (IDEAS #42)
**Build:** `ics.calendar_file(store, today, now, base_url)` (not `calendar.py`: the name of a stdlib module) → an iCalendar file (RFC 5545: CRLF, lines folded at 75 octets, text escaped, all-day `VEVENT`s with stable `UID`s so that a second import updates instead of duplicating): one event per deadline of a job that is saved or to-apply (not hidden, not applied, not past) and one per follow-up date of an open application. `GET /api/calendar.ics` (attachment `jobhunt.ics`). `pipeline_view` gives every application `closes_on` / `closes_in_days` and returns the `to-apply` ones soonest deadline first (no deadline after, a passed deadline last); the board shows the deadline chip. Links on the Pipeline and in Today.
**AC:** literal file for a literal store state (one deadline, one follow-up): `BEGIN:VCALENDAR` … `DTSTART;VALUE=DATE:20261204`, the `UID`s are the same on a second call; a company name with `,` `;` and a line break is escaped; a line longer than 75 octets is folded; an applied job has no deadline event; three to-apply applications come back in the literal order by deadline.
**Tests (S2).**

### T38 — Apply pack for the shortlist
**Goal:** "Prepare my top 5 saved jobs": the packs are made one after another while the user does something else. (IDEAS #41)
**Build:** `cv.shortlist.PackQueue(store, runs, executor, clock)`: `candidates(n)` — saved, not hidden, not applied, not already complete (CV + letter + answers), best fit score first (no score last, then the list's fit label); `start(n)` (1–10, default 5; `QueueBusy` while one is running) → the jobs run strictly one after another as ordinary apply-pack runs (T33: makes only what is missing; language auto; facts from Settings, T34); `cancel()` — the job that is running finishes, the rest become `cancelled`; `view()` — per job `queued | running | done | failed | skipped | cancelled` with its `pack_result` or error. A job that already has a run in progress is `skipped`. `RunService.run_now` runs one run in the caller's thread. Routes `GET /api/pack-queue?n=` (queue + candidates), `POST /api/pack-queue {n}`, `DELETE /api/pack-queue`. The queue lives in memory: after a restart it is gone, what it made is not (Today's "Ready to send" reads the stored documents). UI: Saved view "Prepare my top 5" with a confirmation that lists the jobs, progress with Cancel.
**AC:** with three saved jobs with scores 80 / 60 / none and one applied: `start(2)` makes packs for the 80 and the 60 job in that order and leaves the others alone; a second `start` while running is 409; with a held executor: after the first job, `cancel` leaves the second `cancelled` and without documents; a provider failure in one job marks it `failed` and the next one still runs; a job that is already complete is not a candidate.
**Tests (S2 with `InlineExecutor` / `HeldExecutor`).**

### T39 — Lead history and repost detection
**Goal:** see that a job was posted again or came back — a company that is still hiring — and never apply twice to one company unknowingly. (IDEAS #7, REVIEW STD-8)
**Build:** first the data: table `lead_history(lead_id, at, kind, detail)`; `Store.upsert_lead` records `reposted` (`<old> → <new>`) when an existing lead's posting date moves forward by 7 days or more, and `relisted` when a lead that was gone is in a list again; `mark_gone` records `gone`. Nothing is rewritten for the past: history starts with this version. `leads.view.present` gives every lead `reposts` (count), `first_posted` (the oldest known posting date), `relisted` (bool) — chip "🔁 reposted ×2" with the first date; `leads.view.same_company(leads)` adds `also_applied: {lead_id, title, status, applied_on}` when another lead of the same company (normalised name) has an application beyond `to-apply` — chip "applied at this company". Today's new-lead line mentions a repost.
**AC:** an import after the list moved a job's date from `2026-11-01` to `2026-11-20` records one `reposted` event and `GET /leads` shows `reposts: 1`, `first_posted: "2026-11-01"`; the same import again adds nothing; a date that moves by 3 days or backwards records nothing; a job that leaves the lists and returns is `relisted` with `gone` and `relisted` in its history; a second job of a company the user applied to carries `also_applied`, the applied job itself does not.
**Tests (S3, S2).**

### Built differently from the ticket text (iteration 3)
- **T35:** one finding per *sentence* (its excerpt names all terms), not per term; an employer's name counts as work wording only in a sentence without a word of studying — both from the real run (VERIFICATION §6).
- **T36:** a repost or a return since the mark is listed under "New since your last visit" as well (T39), and a new lead at a company already applied to says so.
- **T37:** the module is `jobhunt/ics.py` (`calendar` is a stdlib module); `pipeline_view` puts all `to-apply` applications first.
- **T38:** `cancel()` answers `cancelled` at once; a job that is running then still finishes and shows its own result.
- **T39:** `reposted` is also recorded when two lists date the same job 7 or more days apart (posted again on another platform) — the fixture's Adatum SE is one. The lead's `posted_date` keeps following list precedence (IDEAS #51).

---

## Iteration 4 — reliability and trust before the first real week

Goal: the owner starts using the app for real tomorrow. Nothing new to learn; what is there must be
trustworthy: the PDF that is sent can be read by a machine, a night's work survives a restart, the lists do
not lie about age or urgency, a double application needs a second click, and a first start explains itself.
Chosen from `IDEAS.md`: #55 (P1 — a CV that reads as garbage in an ATS is the costliest silent failure
left), #46, #51–#54 (each closes a hole a ticket of iteration 3 named itself), then the review debt that the
next change would otherwise pay for (`REVIEW.md`: STD-10, STD-7, STD-5, SEC-7, STD-6), and the first-run card.
Decisions taken while the owner was AFK are in the commits.

Order: T40 first (largest, and it changes what a CV version stores). T44 needs nothing of T41 but both
touch `cv/shortlist.py`, so T41 comes first. The debt tickets (T46–T48) are behaviour-preserving and come
after the features, so that a regression is the refactoring's and not a feature's. T49 last: it reads the
state everything else produces.

### T40 — ATS readability check
**Goal:** every CV PDF the app makes is read back the way an applicant-tracking system reads it, and the result is shown next to the PDF. (IDEAS #55)
**Build:** `cv.ats.ats_check(pdf, tex, keywords=()) -> AtsReport` — pure: the text layer is extracted with `pypdf` (already a dependency), the expectation is the `cv.tex` itself (section titles, entry headers, bullets, summary, skill lines through `tex_to_rich`). Rules: `text` (there is a text layer), `characters` (no replacement / private-use sign, no accent standing beside its letter; every expected word with an umlaut, ß or a quote is found), `content` (every expected line is found; line-break hyphenation and ligature signs do not count as a difference), `order` (name on top; section titles and lines come out in the order of the page), `contact` (the e-mail address is plain text), `ligature` (warning: words stored with an ﬁ/ﬂ/ﬀ sign), `keywords` (each posting keyword the CV contains is findable in the PDF text: `found` | `ligature` | `unreadable`; one the CV does not contain is `not_in_cv`). `ok` = no error. `generate_cv` runs it on the final PDF (`CvResult.ats`); the version stores it (`cv_versions.ats`); a version stored before gets it when read. It never fails a run — a font problem would otherwise block every CV — but it is logged and shown. `GET /cvs/{name}/ats` for the documents of the CVs view. `FakeCompiler` writes the CV's text into its PDF (`garble=` simulates a broken font). UI: CV tab "ATS-readable ✓" beside "1 page ✓", sub-tab **ATS** (findings, keywords, "what an ATS reads"); CVs view: a chip per document.
**AC:** literal PDFs: a clean one is `ok`; one whose umlauts come out as `a¨` names the literal word under `characters`; one with ß as `SS`; one without text; one whose sections come out in another order; a keyword that is in the tex but not in the PDF text is `unreadable`. S1: a run with a garbling compiler still ends with a version, `ats.ok` is false and the finding names the word. `@tectonic`: the three fixture Base CVs, the Bank and a German CV with `ä ö ü ß „quotes“ "straight" –` read back clean, with the literal words in the extracted text — this test fails loudly when a font or class change garbles the text.
**Tests (pure at `ats_check`, S1, S2, S4 with tectonic).**

### T41 — Shortlist queue survives a restart
**Goal:** closing the laptop does not lose the night's queue. (IDEAS #46)
**Build:** `PackQueue` keeps its state in the store (`app_state.pack_queue`, written on every change) and `resume()` at start: a queue that was `running` continues — the job that was being written is queued again (a pack run makes only what is missing), jobs already `done` / `failed` / `skipped` stay; a `cancelled` or finished queue is only shown. The view carries `resumed_at`. Today says once what a queue made since the "Seen" mark ("Your shortlist finished: 3 packs ready, 1 failed").
**AC:** S2 across app re-creation: with a held executor, 3 jobs queued, the first done → a new app on the same data dir shows the same queue with `resumed_at`, finishes jobs 2 and 3 in order and makes no second CV for job 1; a cancelled queue is not resumed; a finished one is still shown; a stored queue naming a lead that no longer exists is `skipped`.
**Tests (S2 with `HeldExecutor`).**

### T42 — Freshness from the newest posting date
**Goal:** a job that was posted again counts as fresh. (IDEAS #51)
**Build:** `leads.view.present`: `newest_posted` = the latest of the lead's `posted_date` and every date `lead_history` knows (`reposted`); Freshness, the "newest first" sort and Today's order use it; `posted_date` stays what the first list says and `first_posted` is shown beside it.
**AC:** the fixture's Adatum SE (Berlin list 2026-11-01, remote list 2026-11-22; today 2026-11-28) is `this week` with `newest_posted: "2026-11-22"`, `first_posted: "2026-11-01"`; a lead without history is unchanged; a lead without any date stays `unknown`.
**Tests (S3, S2).**

### T43 — Ask before applying twice
**Goal:** a second application to one company needs a second, informed click. (IDEAS #52)
**Build:** `applications.set_status(..., confirm_duplicate=False)`: moving a job to `applied` while another job of the same company (`company_key`) already has an application beyond `to-apply` raises `AlreadyApplied(other)` unless confirmed; route → `409 already_applied` with `also_applied` in the body; the UI asks once, naming the other application, and repeats the request with `confirm_duplicate: true`.
**AC:** literal: with an application `applied` at "Wingtip Consulting GmbH", marking another Wingtip job applied is 409 and changes nothing (no event, no tracker row); with `confirm_duplicate` it is applied; a job of another company, the applied job itself, and a later status change of the second job (`applied → interview`) are never asked.
**Tests (S9, S2).**

### T44 — Urgent deadlines first in the shortlist
**Goal:** a pack is made before the job closes, whatever its score. (IDEAS #53)
**Build:** `PackQueue.candidates`: jobs that are `closing_soon` (0–7 days left) first, soonest first, then the rest by fit score as before; a job whose deadline has passed is not a candidate; each candidate carries `closes_in_days`.
**AC:** with scores 80 / 60 / none and the 60-job closing in 3 days: the order is 60, 80, none; a job that closed yesterday is not listed; without deadlines the order of T38 is unchanged.
**Tests (S2).**

### T45 — Saved jobs that have closed or left the lists
**Goal:** Saved holds jobs that can still be applied to. (IDEAS #54)
**Build:** Today section `closed` ("Closed or gone", last): saved, not applied to, and either the deadline has passed or the lead is `gone` — each line says which and since when, action "Look" → Posting; the section carries one bulk action "Remove from Saved" (`POST /api/today/unsave-closed` → unsaves exactly the listed leads; nothing is deleted, an Application stays).
**AC:** a saved lead whose deadline was yesterday and a saved lead that left the lists are listed with literal details; an applied one, an unsaved one and one closing today are not; after the bulk action the section is empty, both leads are unsaved, their postings and versions are still there.
**Tests (S2).**

### T46 — One clock (REVIEW STD-10)
**Goal:** "now as a stamp" and "today" are written once.
**Build:** `jobhunt/clock.py`: `stamp(clock)`, `today(clock)`; `Deps.stamp()` / `Deps.today()`; the per-module `_now` / `_today` helpers and the 20-odd inline `isoformat(timespec="seconds")` / `.astimezone().date()` expressions use them. Behaviour-preserving.
**AC:** no `isoformat(timespec="seconds")` on a clock value outside `clock.py`; all tests green without a change to a test.

### T47 — `posting` as a package (REVIEW STD-7)
**Goal:** fetching, extracting, checking and reading facts stop sharing one 630-line file.
**Build:** `jobhunt/posting/{fetch,extract,check,facts,store}.py`; `jobhunt/posting/__init__.py` exports the interface of DESIGN §3.14 unchanged. Behaviour-preserving.
**AC:** every importer of `jobhunt.posting` is unchanged; all tests green without a change to a test's assertions.

### T48 — Thin routers and confined paths (REVIEW STD-5, SEC-7, STD-6)
**Goal:** a route validates, calls one module function and maps errors.
**Build:** the inbox hand-over → `posting.hand_over`; the once-only `portal_opened` event → `applications.record_portal_opened`; the Home counts → `leads.view.counts`; `import_leads` / `pull_cv_repo` out of the composition root into `jobhunt/sync.py` (with the `seen.json` reading of `api/sync.py`); the calendar route imports at module level. SEC-7: `_confined` refuses a symlinked category folder, Application folder or target file (test with real symlinks). STD-6: an unreadable CV file is `profile_error`, not `internal`.
**AC:** routes answer exactly as before (existing tests unchanged); a symlinked `application_cvs/technical` or a symlink named `cv.tex` → `PathNotAllowed`, nothing written outside; a `master_cv.tex` that is a directory → run fails with `profile_error`.
**Tests (S9, S2).**

### T49 — First-run setup card
**Goal:** a first start tells the owner the three things to do, in order.
**Build:** `setup.first_run(...)` → `GET /api/meta` gains `setup: {needed, steps: [{key: ai | cv_repo | first_cv, done, title, detail, action {label, href}}]}`: (1) connect an AI (provider connected), (2) check the CV repo (folder found, the three profiles parse, `tectonic` found), (3) make your first CV (any CV version or Application folder exists). `needed` while no AI is connected, or while nothing has ever been made. Home shows the card above Today, each undone step with its one button; step 3's button opens the best fresh lead. README "Getting started" matches the card.
**AC:** fresh data dir and no provider → `needed`, steps 1 and 3 undone, step 2 done with the literal bullet count; a broken CV repo path → step 2 undone and names the path; after `PUT /settings {provider}` step 1 is done; after one CV run `needed` is false; an install that already has applications from `tracker.md` and a provider is never shown the card.
**Tests (S2).**

### Built differently from the ticket text (iteration 4)
- **T40:** two commits followed the check's first real results. (1) The real Base CVs read back completely, but tectonic stores fi / fl / ff as one sign — “workﬂow” — so the CVs the app renders now switch those ligatures off (`render.NO_LIGATURES`, one XeTeX-only line before `\begin{document}`). (2) Reading the PDF of the real German run showed that the first version of that line (a kern after every f) stopped hyphenation and pushed two lines over the margin; it is now an unbreakable zero-width space between f and f / i / l, with a `@tectonic` test that compares overfull lines. The `order` rule does not order header fields or lines shorter than 12 letters.
- **T41:** no test for “a stored queue naming a lead that no longer exists” — leads are never deleted (D-14); the `UnknownLead` branch of T38 stays. The Today line is `notes[]` on `GET /today`, not a section.
- **T42:** the fixture's dates are 2026-11-05 / 2026-11-22 (the ticket said 11-01); `tests/test_api_leads.py` pinned the old bucket for Adatum SE and was changed with the behaviour.
- **T43:** the question is asked for every step into a sent application (`applied`, `interview`, `offer`), not only `applied`, and also when the earlier application was rejected or ghosted.
- **T45:** the bulk action is described by the section itself (`bulk: {label, path}`), so the page has no knowledge of which section can be cleared.
- **T46:** two functions on a `datetime` (`stamp`, `local_day`) plus `Deps.stamp()` / `Deps.today()`, not functions on the clock: a caller that needs both values of one reading reads the clock once. `RunService._now` / `PackQueue._now` remain as one-line wrappers.
- **T47:** five modules (`facts.py` is its own); the five helpers that cross a module lost their underscore.
- **T48:** STD-5 is not finished: the cover-letter upsert and the form-answers routes of `api/docs.py` still do their own storing (the route's whole job, no second caller); `_profile_health` still lives in `api/settings.py`.
- **T49:** `needed` does not look at applications imported from `tracker.md`: “first CV” means a CV version made in this app, so the owner's existing tracker does not hide the card. Step 2 is not computed (and the card not shown) once an AI is connected and a CV exists — a broken repo is then Settings' and the banner's job.

---

## Iteration 5 — safe to use for real today

Goal: the owner can sit down today and use the app on real jobs without a surprise: no AI request is ever
made after a restart unless a click asked for it, a CV whose line runs past the margin is repaired or
said so, German keywords match the way a reader matches them, the code written in iterations 2–4 has had
a second pair of eyes, and one page tells the owner what to do in the first session. Chosen from
`IDEAS.md`: #61 (raised to P1 by the owner: money and consent), #56, #58; REVIEW's request for a second
review ("the next review should start at `f4a2a50`" — taken wider, from `ac368fa`, because iterations 2
and 3 were never reviewed either) and the rest of STD-5. Decisions taken while the owner was asleep are in
the commits.

### T50 — Second review of T29–T49
**Goal:** everything built after the first review is read once by someone who did not write it.
**Build:** `.claude/skills/code-review` (Standards + Spec) on `git diff ac368fa...HEAD`, plus a security read (new routes, new JS, the `.ics` file, new prompt blocks, the stored queue, automatic AI work). Findings as a new section of `REVIEW.md` with the same status column; every High and every Medium that is a defect is fixed test-first, one commit per fix.
**AC:** `REVIEW.md` has the section; each fixed finding names its commit; what stays open says why.

### T51 — No AI call after a restart without a click (IDEAS #61)
**Goal:** starting the app never spends AI requests the owner did not just ask for.
**Build:** `PackQueue.resume()` goes on by itself only when the stored queue showed a sign of life at most `RESUME_WITHIN` (10 minutes) ago — the app was restarted, not left. Otherwise the queue is `paused`: nothing is submitted, the interrupted job is queued again, and Today has a line "Resume preparing 3 packs?" with **Resume** (`POST /pack-queue/resume`) and **Don't** (`DELETE /pack-queue`, the existing cancel). The Saved panel shows the same two buttons. A queue stored by an older version (no sign-of-life stamp) is paused. Automatic fit analyses are never kept across a restart; a test pins that a start with a saved, un-analysed job makes no AI request.
**AC:** restart 5 minutes after the last change → goes on (as T41); restart a day later → `paused`, zero AI requests, Today line with the count; Resume → the packs are made, nothing twice; Don't → `cancelled`, zero AI requests; a clock that went backwards → paused; a start with saved jobs that have a posting and no analysis → zero AI requests.
**Tests (S2 across app re-creation).**

### T52 — Lines that stick out of the margin (IDEAS #56)
**Goal:** a CV with a line past the right margin is repaired, or the owner is told which bullet it is.
**Build:** `cv.compile`: `CompileResult.overfull` — tectonic's `Overfull \hbox (N pt too wide) in paragraph at lines A--B` warnings, read from the whole log (not the kept tail), each once. `cv.overflow`: which of them are lines of the CV's body (the header block is the owner's own class), `loosen(tex)` (one `\emergencystretch` line before `\begin{document}` — TeX may then stretch the spaces of a paragraph instead of letting a word stick out) and `margin_findings` (the bullet behind each line). `generate_cv`: after the page fits, a body line more than 1 pt too wide → compile the loosened tex; it is used when it is still one page and has fewer such lines; what is left is a `margin` warning on the bullet ("sticks 86 pt out of the right margin — shorten the long word"), what was repaired a `margin` finding with action `repaired`. Never fails a run. The fake compiler can report overfull lines.
**AC:** a bullet with one unbreakable 130-letter word → real tectonic reports it, the stored version has a `margin` warning naming that bullet; a bullet that only needs looser spacing → no overfull line in the stored tex's compile and one `repaired` finding; the fixture's header warning is not reported; a CV without overfull lines is byte-identical to before.
**Tests (S1 with the fake compiler; `@tectonic` for the two real cases).**

### T53 — German word forms and compounds in keyword matching (IDEAS #58)
**Goal:** "Automatisierung" is not reported missing from a CV that says "automatisiert".
**Build:** `words.german_stem` (umlauts folded; -ierung / -ieren / -iert → one stem; -ung, -en, -e, -n, -es, -s; `entwickeln` ~ `Entwicklung`), `words.match_keyword(needed, text)` → `exact` | `form` | None: every word of the keyword is in the text as it stands, or by its stem, or — a compound of at least 10 letters — as parts that are each in the text (`Qualitätssicherung` ~ "Sicherung der Qualität", linking -s- / -n- allowed). Deterministic, no dictionary. `keyword_coverage` items gain `form: true` when the match is by word form only; the ATS keywords gain the status `word_form` (in the CV in another form: a system that stems finds it, a strict one does not). The fact-guard is not touched: a word form never makes a claim allowed. UI: such a chip is dashed and says so.
**AC:** the pairs above match as `form`; `Java` does not match `JavaScript`, `Entwicklung` does not match `Entwurf`, `Python` stays exact; counts per status unchanged for exact matches; same input → same output.
**Tests (S10, pure).**

### T54 — Letter routes are thin (rest of REVIEW STD-5)
**Build:** the upsert of an edited cover letter and its language fallback → `letters.keep_edit`; storing made letters / answers stays one call. Behaviour-preserving.
**AC:** existing route tests unchanged and green.

### T55 — User guide
**Build:** `docs/USER_GUIDE.md`: the first real session, step by step, and the two checks only the owner can do (API key, real push). Linked from README.

### T56 — Verification gate
**Build:** `scripts/smoke.py` and `scripts/screenshot.py` cover T51–T53; every new or changed PNG is read; statuses, `IDEAS.md`, `REVIEW.md`, `VERIFICATION.md`, README updated.

### Built differently from the ticket text (iteration 5)
- **T50:** the skill's two parallel sub-agents (and a third for security) were started and all three stopped at a usage limit before reporting. The review was made by the lead engineer alone — full reading of the new modules, sampling of the rest; REVIEW.md says which. IDEAS #64 keeps the independent pass on the list.
- **T51:** the resume-by-click method is `PackQueue.go_on()` (the name `resume` was taken by the start-up step). A paused queue blocks a new one (`409 queue_busy`) — the owner answers the question first. Besides the ticket: a job the user applied to, unsaved or hid while it waited is `skipped` (REVIEW SPEC-10), which matters most for a queue that waited a day.
- **T52:** the automatic repair is spacing only (`\emergencystretch`); "rewording" is the next regenerate, where the `margin` finding reaches the AI with its bullet — an AI request stays a click. The header block is never reported: the fixture's and the real `main.tex` both have a 30 pt warning in the address line. The excerpt is the long word, cut at 60 letters.
- **T53:** `WordSet(words).match(needed)` instead of a function `match_keyword`; -ierung / -ieren / -iert lose the whole ending (so `Analyse` ~ `analysieren`); a short keyword matches a longer form of itself (`Agent` ~ `Agenten`); compound parts need 5 letters. Not done, and now known from the real bank (VERIFICATION §8): a German keyword against an **English** CV or bank (`Automatisierung` vs "automation") — that is translation, not stemming (IDEAS #65).
- **T56:** no real Claude CLI call was made (two were allowed): the features of this iteration have no AI in them, the real-data checks ran on a temp copy of the CV repo with tectonic only, and the session had just hit a usage limit.

## Iteration 6 — nothing invented outside the CV, and a limit on spending

Independent review 2 named what it had not read line by line; the owner's real postings are German and the
Bank is English; a long evening of regenerates has no limit. Chosen from `IDEAS.md`: #65 (with #18), #66;
REVIEW R2-5 (the open xfail) becomes the owner's switch instead of a decision taken for him. Decisions
taken while the owner was asleep are in the commits.

### T57 — Third review: the modules nobody read line by line
**Goal:** `letters.py`, `prep.py`, `cv/ats.py`, `cv/changes.py` and the JS views are read with the questions of review 2: can an invented fact reach a letter, an answer or the prep sheet; is there a sink for outside text; does anything spend AI or write without a click.
**Build:** every finding reproduced as a failing test (`tests/test_review3_*.py`), fixed, one commit per fix (`Review3: …`); a section "Review 3" in `REVIEW.md` with the same columns.
**AC:** the section exists; every fixed finding names its commit; what stays open says why.

### T58 — German keyword, English CV (IDEAS #65, #18)
**Goal:** "Automatisierung" in a German posting is not reported missing from a CV that says "automation".
**Build:** `jobhunt/bilingual.py`: a small fixed table of DE↔EN pairs of the owner's domain (Automatisierung ↔ automation, Datenanalyse ↔ data analysis / data analytics, Prozessmanagement ↔ process management, Wirtschaftsinformatik ↔ information systems, KI ↔ AI, Schnittstelle ↔ API / interface, …) and `translations(keyword)` → the other-language phrases, by word form (T53's stem), deterministic. `WordSet.match` stays as it is; `words.match_keyword(needed_keyword, wordset)` → `exact` | `form` | `translation` | None tries the keyword, then its translations. `keyword_coverage` items gain `translation: "<the phrase found>"`; the ATS keywords gain the status `translation` (in the CV in the other language, and readable: a recruiter finds it, a keyword search for the German word does not). The fact-guard does not import the table (a test pins that): a translation never makes a claim allowed. UI: such a chip says "≈ in English: automation".
**AC:** the pairs above match as `translation` in both directions; a keyword that is there as it stands stays `exact`; a word that is not in the table stays missing; counts per status unchanged for existing matches; same input → same output; `guard` has no reference to `bilingual`.
**Tests (S10, pure).**

### T59 — A daily budget for AI requests (IDEAS #66)
**Goal:** a long evening can not use up the plan without the owner noticing.
**Build:** Settings `ai_daily_budget` (default 40, 0 = no limit, at most 500). `jobhunt/budget.py`: `AiBudget` counts every request that reaches a provider (`complete_json`; the retry of an invalid answer is a request) per local calendar day in the store (`app_state`), and `BudgetedProvider` wraps what `provider_factory()` returns — the one seam every AI call of the app goes through. At the limit: `AIBudgetReached` (`code: budget_reached`, "You have used 40 of 40 AI requests today — raise the limit in Settings or go on tomorrow") before the provider is called. The connection test of Settings counts too. `GET /api/meta` and Today carry `{used, limit, left}`; Settings shows the counter beside the field, the sidebar "12 / 40 today", Today a line when the budget is reached. The shortlist queue checks before each job (a pack needs up to three requests) and **pauses** (`paused`, reason `budget`) instead of failing the rest; a job that hits the limit mid-pack is queued again; Resume goes on when there is budget (the next day, or after raising the limit), else answers `409 budget_reached`. Automatic fit analysis does nothing when the budget is used up.
**AC:** request 41 of a day with limit 40 raises before the provider is called; the next local day starts at 0; limit 0 never stops; a queue of 3 with budget for 1 job → 1 done, 2 still `queued`, status `paused` with the reason, zero failed; Resume with no budget → 409 and nothing sent; after raising the limit Resume finishes them; a CV run at the limit fails with `budget_reached` and its message; counter visible in `meta`.
**Tests (S2 / S6 with the fake provider).**

### T60 — "Strict: treat new company names as errors" (REVIEW R2-5)
**Goal:** the owner chooses what a name the Bank does not have costs; German is no longer unchecked.
**Build:** Settings `strict_names` (default off). `guard.check(…, strict_names=False)`: the `new-capitalised` rule gets a German path — German capitalises every noun, so there a word counts only when it is a name by its context (after "für / bei / von / mit … [und]" as an organisation, or with a company suffix GmbH / AG / SE / KG) and is not a word of the Bank, the posting keywords or the source bullet. Off: a warning in both languages. On: an error in both — the bullet is repaired or goes back to the owner's wording like any other error. The xfail of review 2 becomes real tests of the switch: off → warning (en and de), on → error (en and de). `CvRequest.strict_names`, read from Settings by the run service.
**AC:** "for Globex and Siemens": off → `new-capitalised` warning, CV keeps it; on → error, the stored CV does not contain "Globex"; German "für Globex und Siemens" likewise; a German bullet of ordinary new nouns ("Automatisierung der Abläufe") has no finding in either mode; no xfail left.
**Tests (S7 pure; S1 for the pipeline; S2 for the setting).**

### T61 — First-session polish
**Build:** read every screenshot in the order of `docs/USER_GUIDE.md` as someone who has never seen the app; fix what stops or misleads. Listed under "Built differently" below.

### T62 — Verification gate
**Build:** `scripts/smoke.py` and `scripts/screenshot.py` cover T58–T60; every new or changed PNG is read; statuses, `IDEAS.md`, `REVIEW.md`, `USER_GUIDE.md`, `VERIFICATION.md`, README updated.

### Built differently from the ticket text (iteration 6)
- **T57:** one commit per group of findings that share a function, not one per finding as in review 2 (R3-1…R3-5 are all `guard.check_text` and `letters.checked_text`); the tests are one file per finding. Severity of a claim in a letter: an **error** removes the sentence (as rule 1 of the prompts always said), except the words that in prose are usually about the reader (`lead`, `expertise`) and a job-title technology in a sentence about the position — those are warnings. R3-8 (a new employer or person in a letter) was fixed with T60's switch.
- **T58:** the matching function is `bilingual.match(keyword, WordSet)` (not `words.match_keyword` — `words` must not import the table it is used by). A translation counts as covered (`in_cv`) and is *shown* as a translation; the AC "counts unchanged for existing matches" holds, the count of covered keywords grows by the translations. A translated phrase needs all its words, in any order and place — as every multi-word keyword in this app does (IDEAS #71).
- **T59:** a request that never reached a model (no CLI, rejected credentials) is given back to the budget; a rate-limited or failed one counts. Synchronous routes answer `429`. The counter is also on the CV tab under the Generate button. The harness of `smoke.py` / `screenshot.py` starts the server with the budget off (`Server(budget=0)`, a scripted session makes 50+ fake requests) and sets a limit where it checks it.
- **T60:** German names are found by context **and** by not being an ordinary noun (a list of ~200 CV nouns, noun endings, compounds ending in one) — the ticket's "by its context" alone flagged "für Kunden und Partner". `mit` is no name context ("mit Python"). In English the rule is unchanged (every new capitalised word), so strict mode there is as broad as the warning was. The same rule runs on letters, answers and follow-ups (by context in both languages).
- **T61:** (1) **Save to applications** is also above the PDF — it was only at the end of a long review column; (2) the first-run card says what the app does by itself (pull on start, never an AI request or a push without a click; review 2's remark under Consent); (3) the three fact-check boxes of letter / answers / follow-up say the same thing in the same words; (4) the keyword legend is three short lines instead of one paragraph; (5) `USER_GUIDE.md` said the review tabs are "under the PDF" — they are to its right. Found by reading the new PNGs: “Open PDF ↗” wrapped under the version buttons once the Save button was there (now “PDF ↗”, the two stay together).
- **T62:** no real Claude CLI call was made (two were allowed): T58 and T60 are deterministic and were run against a temp copy of the real CV repo; T59 counts requests whoever answers them. Not shown in a screenshot: a queue paused for the budget (the smoke script checks it against the real server) and the prep tab's “Not in your bullet bank” line (the fake provider's talking points have nothing to flag; unit-tested).

## Iteration 7 — one language per application, and no true sentence lost

The first real German posting (Siemens, "Werkstudent Data Quality Management", Claude CLI, temp copy of the
real CV repo): CV guard clean, ATS 50/50, letter honest — but with language "Auto" the **CV came out in
English and the letter in German**. Each prompt had its own idea of "auto" (CV: English unless the comment
asks; letter and answers: the posting's language; follow-up: the job title's). Chosen from `IDEAS.md`:
#20 (as the fix), #75's cause (true sentences removed), #71, #14. Decisions taken while the owner was
asleep are in the commits.

### T63 — One language rule for CV, letter, answers, prep and follow-up (IDEAS #20)
**Goal:** one application is in one language, and the user sees which before a request is spent.
**Build:** `jobhunt/language.py` — `detect(text)` → `de` | `en` | None (function words, deterministic, no network) and `resolve(asked, comment=, default=, posting_language=, title=)` → the language and why, in this order: the button (EN / DE) → a comment that asks for a language ("German CV", "auf Deutsch") → Settings `default_language` (`auto` = same as the posting, `en`, `de`) → the posting's language → a German job title when there is no posting → English. The posting's language is detected once, when the posting is stored (`postings.language`, backfilled at start). Every caller that spends a request resolves first and sends `en` or `de` — the AI never chooses: the run service (CV and pack with the same value), the letter, answers, follow-up and prep routes. Prep gets a language (questions and talking points in it). `GET /api/leads/{id}` carries `language` (`posting`, `default`, and for each button the resolved language with its sentence); `GET /api/leads/{id}/language?asked=&comment=` answers for a comment. UI: the line "German — the posting is German" under the language buttons of the CV, letter and answers tabs, on the follow-up and prep buttons; Settings has the default.
**AC:** German posting + Auto → CV `de`, letter `de`, answers `de`, follow-up `de`, prep `de`, and every prompt carries `<language>de</language>`; English posting → all `en`; Settings default `en` + German posting + Auto → all `en`; the button wins over everything; no posting and "Werkstudent (m/w/d)" → `de` with the reason "title"; no posting, English title → `en`; a posting pasted later changes the stored language; an old database gets the column and the languages.
**Tests (pure for `language`; S2 for the routes and the pack; store migration).**

### T64 — A letter does not lose a true sentence (IDEAS #75's cause)
**Goal:** "in the last two years", "two working-student roles", "seit 2021" are not removed when the Bank's dates say so.
**Build:** `guard` learns what can be computed from the Bank: spans of years from the entries' dates (per entry, per section and from the first date to today), counts of entries per section (work entries, working-student / intern roles by title, degrees), and the years the dates name. Such a number in a sentence of free text (`check_text`) is allowed when a unit beside it says what is counted (years / Jahre, roles / positions / Stellen / Tätigkeiten, companies, degrees) **and** the value is one the Bank's dates give (a span: any whole number up to the longest span, "over / more than N" likewise). A number without such a unit, a larger span, a count the Bank does not have stay errors. The CV guard (`check`) is unchanged: a CV bullet keeps the meaning of its source.
**AC:** with the fixture Bank: "Over the last two years I worked in two working-student roles." stays; "In den letzten zwei Jahren …" stays; "I have 12 years of experience" is removed; "at three companies" (Bank has two) is removed; "50 teams" (Bank: 35) is removed as before; `clock` is injected (the span to "today" is tested with a fixed day).
**Tests (pure at `check_text`, S1 at `write_cover_letter` with real-looking sentences).**

### T65 — A translated phrase stands together (IDEAS #71)
**Goal:** "Prozessmanagement ≈ process management" is covered only when the CV says the two words next to each other.
**Build:** `bilingual.match`: a translation of two or more words matches only where its words are adjacent and in order in the text (word forms as before; a hyphen or slash between them counts as adjacent). `WordSet` keeps the order of the words it was built from. Keywords that are in the CV as written keep today's rule.
**AC:** "process" in one bullet and "management" in another → not covered; "process management", "process-management", "Process Management" → `translation`; "data analysis" for "Datenanalyse" likewise; one-word translations unchanged; same input → same output.
**Tests (pure).**

### T66 — The two screenshots that were missing
**Build:** `scripts/screenshot.py`: a shortlist queue paused for the budget (Today and Saved with the reason and Resume), and a prep sheet with a "Not in your bullet bank" line (the fake provider gets a marker that puts an unstated number into a talking point). `smoke.py` asserts both.
**AC:** both PNGs exist and were read.

### T67 — "Use this keyword" (IDEAS #14)
**Goal:** a keyword the posting wants and the Bank has, but this CV does not use, costs one click.
**Build:** Keywords tab of the CV studio: every keyword with status "in your bank, not in this CV" is a button; a click adds `work in: <keyword>` to the feedback box (once; several add up to one line) and moves the view to it. No request is made by the click.
**AC:** the coverage item carries what the UI needs (status and keyword, already there); the button exists only for that status; smoke checks the feedback text after a click.
**Tests (smoke / screenshot; the feature is in the view).**

### T68 — Verification gate
**Build:** `scripts/smoke.py` and `scripts/screenshot.py` cover T63–T67; every new or changed PNG is read; at most two real Claude CLI calls on a temp copy of the CV repo (German posting, Auto: CV and letter in the same language) recorded in `VERIFICATION.md` §10; statuses, `IDEAS.md`, `DESIGN.md`, `USER_GUIDE.md`, README updated.

### Built differently from the ticket text (iteration 7)
- **T63:** the order has one more step than the ticket: on a **regenerate**, Auto keeps the language of the version being revised (before the Settings default) — the UI used to send the version's language itself, which made a feedback "in English please" impossible. `Deps.language(lead, posting, asked, comment)` is the one call of the routes; the run service resolves inside the run, after its own attempt to fetch the posting. The lower functions (`generate_cv`, `write_cover_letter`, …) still accept `"auto"` for their own tests, and the CV prompt's sentence for it now says "the language of the posting" like the letter's — but no caller of the app sends it (a test reads every `<language>` the fake provider receives). The letter tab also warns when the newest CV of the job is in the other language. A posting whose language is not clear (a few lines, a mix, another language) leaves the choice to the job title and else gives English, saying so (`unknown`) — found by reading `answers.png`, where a two-line English posting was first called "neither German nor English".
- **T64:** the fixture Bank has three employers, so the AC's "at three companies (Bank has two)" is tested as "five companies". "Almost N years" (at most six months short) and months ("16 months") were added; years next to a study word count from the first date of the Bank, years of work from the first work entry. A covered number gets no finding at all. `today` is a parameter of `check_text` and of the writers; the routes pass `Deps.today()`, a pack run the run service's clock. **Found on the way (own commit):** the company-suffix rule took the capitalised first word of a sentence into the name — "Bei Initech GmbH" was flagged as the unknown name "Bei" and, with strict names on, the true sentence was removed.
- **T65:** `WordSet(words, texts)` — the word set is given the text it came from; one without text keeps the old rule (every word, anywhere) instead of failing. The Bank is read piece by piece (`analysis.bank_texts`).
- **T66:** three PNGs, not two (`home-budget-paused`, `shortlist-budget-paused`, `prep-unverified`); the fake's marker is `[fake:claim]` in the posting text (a prep sheet has no comment).
- **T67:** checked in `screenshot.py` (it needs a browser), not in `smoke.py`. A keyword that the Bank has only in the other language is written as `Datenanalyse (your bank says “data analytics”)`.
- **T68:** the real run used a posting **written for the run** in the style of the Siemens ad (the coordinator's posting text was not in the repo).

## Iteration 8 — from draft to submitted application in one sitting

After iteration 7 a job has a fact-checked CV and a letter in one language — but the letter is plain text, the
PDF is called `cv.pdf`, and a portal wants two PDFs with names a recruiter can file. Chosen from `IDEAS.md`:
#84 (P1), #77, #80, #83 and — as the one more idea with the best value for applying this week — #75 (a
removed sentence comes back with one click: a letter that is about to be uploaded as a PDF should not cost
retyping). Decisions taken while the owner was asleep are in the commits.

### T69 — Ready-to-upload files: the letter as a PDF, both files named for the recruiter (IDEAS #84)
**Goal:** after "Save", the application folder holds the two PDFs a portal asks for, named `Aicha_Ghassen_CV_Siemens.pdf` and `Aicha_Ghassen_Anschreiben_Siemens.pdf`; the letter looks like the CV.
**Build:** `jobhunt/uploadnames.py` (pure): `upload_names(candidate, company, language)` → `{cv, letter}` — `<Last>_<First>_CV_<Company>.pdf`, `<Last>_<First>_Anschreiben_<Company>.pdf` (German) / `_Cover_Letter_` (English); the name is the one in the CV header (`letters.candidate_name`), never a constant; parts are ASCII letters and digits only (umlauts written out, legal forms like GmbH / AG dropped, at most 40 characters per part), so no input can make a path. `jobhunt/letterpdf.py`: `render_letter(...)` → a complete `cover_letter.tex` that starts with the **CV's own preamble** (class, fonts, the `\name` / `\address` header — the letterhead is the CV's header, printed by `resume.cls`) with letter margins; then the recipient block (the company; the address when the posting states one — `posting_address`, a street line followed by postcode and town — or the lines the user typed), the date in the letter's language ("Berlin, 29. November 2026" / "29 November 2026"; the town is the one of the header's address), the subject line in bold ("Bewerbung als …" / "Application for …", gender suffix dropped), greeting, paragraphs, closing. Every character of the letter, the company, the title and the recipient goes through `richtext.tex_escape` (the CV's escaping); a line break is `\\{}` so a line that starts with `[` or `*` is not read as its argument. `compile_letter` compiles with the injected compiler and tries smaller layouts (11 pt → 10.5 → 10, narrower margins) until the letter is one page; more than one page after the last is reported, not hidden. `cv/ats.read_back` takes the expected lines from the letter (`letter_expected`) — the same read-back check as for a CV (text layer, umlauts / ß, order, name at the top, e-mail). Routes: `POST /api/leads/{id}/cover-letter/pdf` (compile; `{pages, one_page, layout, filename, ats}` stored with the letter), `GET …/cover-letter/pdf` (the file, `?download=1` as an attachment under the recruiter name), `PUT …/cover-letter/recipient`, `GET /api/leads/{id}/upload/cv.pdf` (the saved — else the newest — CV version under its recruiter name). **Save**: `save_version` also writes `<…_CV_…>.pdf` beside `cv.pdf` (which stays — Overleaf and the tracker know it); "Save next to the CV" writes `cover_letter.md`, `cover_letter.tex` and `<…_Anschreiben_…>.pdf`; a file of the same kind under an older name of the app (other language, renamed company) is removed. UI (letter tab): Recipient box, "Make PDF", the PDF beside the text with "1 page ✓" and the read-back mark, "Download both".
**AC:** names: "GHASSEN AICHA" + "Siemens AG" → `Aicha_Ghassen_CV_Siemens.pdf` / `Aicha_Ghassen_Anschreiben_Siemens.pdf` (de) / `Aicha_Ghassen_Cover_Letter_Siemens.pdf` (en); "Müller & Söhne GmbH" → `Mueller_Soehne`; `../../etc`, a slash, a dot, a newline or an empty company never give a separator, a leading dot or an empty part; no name in the header → `CV_Siemens.pdf`. Letter tex: a letter with `\input{/etc/passwd}`, `$`, `%`, `&`, `#`, `_`, `{`, `}`, `~`, `^`, a `"` under ngerman and a line starting with `[` contains no command the app did not write; date "29. November 2026" (de) / "29 November 2026" (en) from the injected clock; subject per language; recipient with and without an address. Real tectonic (fixture repo): one page, "Grüße", "ß" and „quotes“ read back, read-back report ok, name at the top. A letter of 900 words is tried smaller and then reported as 2 pages. Save writes the named PDFs into the application folder and nowhere else (symlink and foreign-folder rules as for `cv.pdf`); publish takes them (they are inside the application folder).
**Tests (pure for names and tex; S1 with the fake compiler; `tectonic` marker for the real PDF; S2 for routes and Save).**

### T70 — A letter follows its CV (IDEAS #77)
**Goal:** when the job already has a CV, Auto for the letter, the answers, the prep sheet and the follow-up is the CV's language.
**Build:** `language.resolve(…, cv_language=)`: after the button and the comment, before the Settings default and the posting — reason `cv` ("like your CV v2 for this job"). `Deps.language(…, follow_cv=True)` reads the newest CV version of the lead; the CV's own run does not use it (it has `previous`). The lead detail carries the choices for documents (`language.documents`) so the letter / answers / prep / follow-up line says what will happen; the amber warning of the letter tab stays for a button that disagrees.
**AC:** German CV for an English posting + Auto → letter, answers, prep and follow-up `de`, and every prompt carries `<language>de</language>`; the EN button and a comment "in English" still win; no CV → as before; the CV run itself is unchanged; the newest version decides.
**Tests (pure for `resolve`; S2 for the routes).**

### T71 — Prep advice is not a claim (IDEAS #80)
**Goal:** "answer in three sentences", "name two examples" are advice about the answer — not listed under "Not in your bullet bank".
**Build:** `guard.check_text(…, advice=True)` (the prep sheet only): a number whose unit is a part of an answer (sentences, examples, minutes, points, steps, words, questions / Sätze, Beispiele, Minuten, Punkte, Schritte, Worte, Fragen) is no finding. Letters, answers and CVs do not pass the flag: there "three examples" stays a claim.
**AC:** "Answer in three sentences." / "Nennen Sie zwei Beispiele in 2 Minuten." → nothing unverified; "cut handling time by 73% across 4000 tickets" → still listed; the same sentence in a letter is still removed.
**Tests (pure at `check_text`, S1 at `interview_prep`).**

### T72 — Keyword coverage reads the CV as it is printed (IDEAS #83)
**Goal:** the Keywords tab and the ATS check agree about the same keyword of a German CV.
**Build:** `analysis.cv_plain_text` uses the labels `render_cv` prints: section titles, skill-group labels and language names of a German CV in German (`render.I18N` through one function both use).
**AC:** German CV, skill group "AI / Automation", keyword "Automatisierung" → `in_cv` without `translation` (it was "≈ automation"); the English CV of the same draft keeps "≈"; keyword status and ATS status agree for every keyword of the fixture run.
**Tests (pure; S2 for the version route).**

### T73 — Put a removed sentence back with one click (IDEAS #75)
**Goal:** a false positive of the fact check costs one click, not retyping.
**Build:** a `removed` finding of a letter carries the sentence and where it stood (`sentence`, `after`: the kept sentence before it, `before`: the one after). `letters.put_back(doc, index)` puts it back at its place (after `after`, else before `before`, else as a paragraph before the closing), marks the letter edited, and the finding becomes "kept by you" (a warning that stays visible). `POST /api/leads/{id}/cover-letter/put-back {finding}`; the letter tab shows "Put back" on each removed sentence.
**AC:** the sentence returns between its neighbours; twice the same finding → 409, the text unchanged; a letter the user has rewritten (neighbours gone) gets the sentence as its own paragraph before the closing; the PDF made afterwards has it; nothing is sent to an AI.
**Tests (pure for `put_back`; S2 for the route).**

### T74 — Verification gate
**Build:** `scripts/smoke.py` and `scripts/screenshot.py` cover T69–T73; the letter PDF of the screenshot run is rendered to a PNG and read (typography, umlauts, one page); every new or changed PNG is read; at most two real Claude CLI calls on a temp copy of the CV repo, recorded in `VERIFICATION.md` §11; statuses, `IDEAS.md`, `DESIGN.md`, `SPEC.md`, `USER_GUIDE.md`, README updated.

### Built differently from the ticket text (iteration 8)
- **T69:** `cv.pdf` **stays** and the upload name is a second copy beside it (Overleaf, `tracker.md`, the CVs view and every older folder know `cv.pdf`); the ticket's "also writes" is meant so. **One Save**: saving the CV also saves a letter the job already has (`letter` in the answer; a problem with the letter never fails the CV's save) — the ticket had two buttons. A line break in the letter is `\newline`, not `\\{}` (the ticket's wording): `\newline` takes no argument at all. The recipient's address comes from the posting only when it states **exactly one** street + postcode + town; a street is one word (or one capitalised word and a street word) so that no word of the sentence before it gets into the address. The date line carries the town of the header's address when it has a postcode. The page count of the fake compiler for a letter is characters per page (`letter_chars_per_page`), scaled by the font size. The letter's files are cached in `data/letters/<lead>/` by a hash of everything printed (text, recipient, header, day, name), so a GET compiles only when something changed; "Make PDF" always compiles. The AC "a letter of 900 words … reported as 2 pages" is tested with the fake compiler and — at ~520 words — with real tectonic (smaller layout or two pages). **Not built:** "Reveal in Finder" (IDEAS #84's last clause) → IDEAS #86.
- **T70:** the prep sheet and the follow-up follow the CV too (the ticket named them; the idea named letter and answers). A pack that keeps an existing CV writes its letter and answers in that CV's language. The newest version decides, saved or not.
- **T71:** minutes, steps, plain "points" and lines are **not** answer units, against the ticket's list: "saved 30 minutes per ticket" and "by 5 points" are claims about work. The AC sentence "… zwei Beispiele in 2 Minuten" would still list "2". Numbers of advice have at most two digits ("900 sentences" is no advice).
- **T72:** the shared piece is `render._Printed(language)` + `render.printed_text(profile, draft)`; `analysis.cv_plain_text` is its text. Section titles count as CV text (the ATS check reads them too).
- **T73:** the anchors are the AI's own neighbouring sentences whether they were kept or not, plus the paragraph before (`after_block`) — so a paragraph that was removed whole returns as a paragraph at its place, and two removed neighbours meet again. `LetterFinding` extends `Finding`; CV findings are unchanged. With unsaved edits in the box the button asks to save them first.
- **T74:** the real run (2 calls: `cv_draft`, `cover_letter`) found three faults of the German fact check, each fixed with tests in its own commit: a name ran past the end of a sentence ("…-Tools. Praktische Erfahrung" → “Praktische”), "Leitung eines Teams" for the Bank's "led a team" was called a rank and the true bullet was put back **in English**, and "beim Aufbau" was read as a company. The real CV of §11 was made before these fixes.

## Iteration 9 — strict but not paranoid

The fact check grew through three reviews (review 2, review 3, independent review 3). Every rule that was added
can also remove a **true** sentence, and a letter that loses true sentences is a worse letter. This iteration
measures that before it adds anything, and then builds the two ideas that need the guard to be trusted: #86 and
#85. Decisions taken while the owner was away are in the commits.

### T75 — False-positive audit: true sentences of the real bank are never removed
**Goal:** a number for "how often does the guard remove something true", and zero on the corpus.
**Build:** `tests/fixtures/real_bank/` — the owner's real Bank in every fact the rules read (dates, degrees, tools, numbers, languages, the shape of the employers' names), copied once by hand with the person and the two companies renamed; no test reads `../cv_auto_edit`. `tests/test_true_facts_corpus.py`: TRUE (≥ 40 sentences per language a good letter or answer says: "fluent in French" / "Französisch auf C1-Niveau", "since November 2025", "two working-student roles", "led a student team", "built AI agents with Claude Code", the thesis on data quality tools …) — none may be an error through the letter's own check (`check_text` with the letter's allowances + `earlier_contact`); FALSE (≥ 20) — each must be an error; KNOWN_MISSES — false and not removed, kept so the numbers are honest. Every rule that fires on a true sentence is fixed, with a test from the other side (the false neighbour stays an error). Precision and recall, before and after, in `VERIFICATION.md` §12.
**AC:** 0 errors on TRUE; every FALSE an error; the numbers of §12 are asserted by a test.
**Tests (pure).**

### T76 — The letter PDF says when a line runs out of the margin (REVIEW I3-11)
**Build:** `letterpdf.compile_letter` reads the compiler's `overfull` lines (T52) for the letter's body (after the rule under the header) and stores them with the PDF (`margin`: a list of findings with the word); the letter tab shows "a line runs out of the margin" beside "1 page ✓".
**AC:** a 60-letter word in a paragraph → one `margin` finding naming it (fake compiler; real tectonic under the marker); a normal letter → none; the header's own lines are not reported.
**Tests (pure with the fake compiler; `tectonic` marker; S2 for the route).**

### T77 — A referral nobody stated (REVIEW I3-10)
**Build:** `letters.earlier_contact` also knows a recommendation: "recommended / referred by …", "… recommended this position to me", "auf Empfehlung von …", "wurde mir von … empfohlen" — a `contact` error unless the user's comment speaks of one. The rest of I3-10 (a name with no context word; verbs) stays a limit.
**AC:** "Your colleague Anna Weber recommended this position to me" / "Auf Empfehlung von Herrn Müller bewerbe ich mich" → removed; with the comment "Anna Weber recommended me" → kept; "I can recommend …", "Empfehlungen für Prozesse" → no finding.
**Tests (pure; S1 at the writer).**

### T78 — Reveal in Finder (IDEAS #86)
**Goal:** one click from "Saved: …" to the folder with the two PDFs.
**Build:** `POST /api/applications/reveal {path}`: `path` is relative to `application_cvs/` and must resolve (symlinks followed) to an existing file or folder **inside** it — else 404 / 400; the server runs `open -R <absolute path>` as an argument list (no shell) through an injected `reveal` function of `Deps` (tests record the call; nothing is opened). Not macOS → 501 with the path to copy. UI: "Show in Finder" beside "Saved: …" in the CV studio, the letter tab, the answers tab and the CVs view.
**AC:** a saved application's folder → the recorded call is `["open", "-R", "<abs path>"]`; `../..`, an absolute path, a symlink that leaves the folder, a missing folder, a path in the CV repo outside `application_cvs/` → refused, nothing run; a path with spaces or `;` is one argument.
**Tests (S2).**

### T79 — LinkedIn profile kit (IDEAS #85)
**Goal:** the profile says what the best CV says — and nothing else.
**Build:** `jobhunt/linkedin.py`: `write_profile_kit(profile, language, focus, provider, today)` → `{headline (≤ 220 characters), about (≤ 2 600), roles: [{entry_id, title, company, dates, text}], skills: [...]}`; one AI request (`linkedin_kit`); every sentence of headline, About and role texts goes through `check_text` (the letter's rules; no company or job to allow) — a rejected sentence is removed and reported, a rejected headline falls back to one built from the Bank (the summary's first clause); a role text may only belong to an entry of the Bank (unknown ids dropped), its title, company and dates are the Bank's, never the AI's; `skills` are the Bank's skills list, in the order the AI ranks them, never a new one. Stored per language in the store (`linkedin_kit`); `GET /api/linkedin`, `POST /api/linkedin {language, focus}`. A new view "LinkedIn" in the sidebar: EN / DE, a focus line ("business / consulting"), each block with its character count against LinkedIn's limit and a **Copy** button; findings listed under the block. Counted by the AI budget like every request.
**AC:** fake provider: a kit with an invented "8 years", "Kubernetes at Siemens" and "fluent in Spanish" loses exactly those sentences; a role for an entry the Bank does not have is dropped; a headline over 220 characters is cut at a word; German kit → German; the view copies the About text (smoke/screenshot).
**Tests (pure for the checks; S1 with the fake provider; S2 for the routes).**

### T80 — Verification gate
**Build:** one real end-to-end run with the Claude CLI (≤ 2 calls) on a temp copy of the real CV repo for a **business / consulting** job — CV and letter — recorded in `VERIFICATION.md` §12 with every finding; a false positive found there is fixed with a test. `scripts/smoke.py` and `scripts/screenshot.py` cover T76–T79; every new or changed PNG is read; statuses, `IDEAS.md`, `REVIEW.md` (I3-10, I3-11), `DESIGN.md`, `SPEC.md`, `USER_GUIDE.md`, README updated.

### Built differently from the ticket text (iteration 9)
- **T75:** the corpus is larger than asked (170 true, 42 false) because the first 70 sentences found only four rules; the second and third batch found the rest. Two false sentences are **not** removed and are listed as `KNOWN_MISSES` instead of being left out — one of them ("Projektleiter bei <another employer>") is the price of a fix. The fixes are in the same commit as the corpus (the ticket said "fix any rule that fires"); each has a test from the false side. "Führungserfahrung" was added to the same-claim table of IDEAS #90, which stays open for the verbs it names.
- **T76:** only what TeX can not break is reported: real tectonic hyphenates a compound of 136 letters by itself, so the finding is about links and ids. The letter is still made — a warning, not a refusal.
- **T77:** narrower than the ticket's list after its own tests: "encouraged me to apply" and "hat mich … aufmerksam gemacht" are true sentences of ordinary letters ("my results encouraged me", "Ihre Stellenanzeige hat mich aufmerksam gemacht") and were taken out of the rule again.
- **T78:** for a folder the server selects the CV under its upload name inside it (else `cv.pdf`, else the folder) — `open -R <folder>` alone would show the folder closed in its parent. The path may also be one file of the folder (the letter tab sends the letter's PDF). `Deps.reveal` is injected; `JOBHUNT_NO_REVEAL=1` for the two scripts. The Activity checklist did not get the button (the three tabs and the CVs view did).
- **T79:** the role texts are checked **more** strictly than the ticket said: `guard.misattributed` — a number or a tool the Bank has, but not at that entry, is an `attribution` error (a role text has an entry to compare with; a letter has none). The kit is stored in `app_state` (`linkedin_kit:<language>`), not in `docs` (it belongs to no job). No Auto language: EN or DE, both can be kept. The category button chooses whose Base CV summary the AI reads first. Education entries may get a text too. **Not built:** editing a text in place, "Put back" (→ IDEAS).
- **T80:** the real run found two faults, fixed in one commit before the gate: a sentence about the company lost to the `term` rule, and a Bank wording the AI chose swapped for one with tools the posting does not ask for (business CVs only). REVIEW I3-12 was cheap after all and is fixed (a failure that may have reached a model stays counted).

## Iteration 10 — the first real session

The owner is awake and uses the app for real. Before anything was built, `docs/USER_GUIDE.md` was followed
literally as a first-time user — the real UI in headless Chrome, a temp data dir, the fake provider and a temp
copy of the real CV repo — and every confusion, dead end, wording problem and guide/app mismatch was written
down with a severity: `docs/UX_WALKTHROUGH.md` (W-01 … W-18). The tickets below fix those findings; each names
them. Prefer fewer clicks, clearer labels, visible progress, good empty states. The GitHub repository of the CV
repo was renamed to `ghassena94/jobHunt` on the same day. Decisions are in the commits.

### T81 — The job drawer never shows stale state (UX W-01)
**Goal:** what one tab changes, the next tab knows — without a reload.
**Build:** `drawer.js`: on every tab change of the open job the detail is read again (`GET /leads/{id}`, no AI) and the tab is re-rendered when something derived differs (language choices, checklist, documents, application, upload names, versions); what the user typed lives in `ctx` and survives. Saving or fetching a posting re-reads the whole detail instead of patching `posting`. `reloadDetail` no longer writes one job's detail into another job's drawer. The "AI: … N of 40 AI requests used today" line of the Make CV box follows `jobhunt:meta` like the sidebar.
**AC (screenshot script, `first_session`):** posting saved → CV tab says "the posting is German" (was: "no posting text"); letter written → Activity ticks "Cover letter written" (was: unticked until a reload); after a run the Make CV box shows the same count as `GET /meta`.

### T82 — No request spent on a job without a posting unasked (UX W-02)
**Goal:** a title-only CV or pack is a decision, not an accident.
**Build:** `posting.fetch.fetch_outlook(lead)` → `{fetchable, never, hosts}` from `candidate_links` (pure); `GET /leads/{id}` carries it as `posting_outlook`. CV tab without a posting: the amber note says what is true for this job — "Generate first tries to read it from <host>" only when a link can be read, else "LinkedIn is never read by the app — the CV would be tailored from the title only". **Generate**, **Apply pack** and **Retry** on a job with no posting: when a link can be read the page first fetches the posting itself (`POST …/posting/fetch`, no AI) and goes on with it; when that fails, or there is nothing to fetch, it asks first: "Paste the posting" (primary, opens the Posting tab) / "Use the title only".
**AC:** only LinkedIn links → `fetchable` false, `never` ["LinkedIn"]; a company link → true with its host; no link → false; the dialog appears before any request and "Paste the posting" spends none (budget unchanged).
**Tests (pure; S2 for the route; screenshot).**

### T83 — One step leads to the next (UX W-03, W-07, W-08, W-09, W-17)
**Build:** **Make CV** (cards, setup card) opens `#/lead/<id>/make`: the Posting tab while the job has neither posting nor CV, else the CV tab. Posting tab: after a posting is stored the primary button is **Next: make the CV →**; the note says in plain words what happens with the text. CV tab: once the shown version is saved a strip above the Make CV box says what is next (the first open step of the apply checklist, with its button). Activity: the checklist's **Commit & push…** opens the publish dialog itself. Cover letter tab without a letter: says that Recipient / Make PDF / Download both appear once there is a text.
**AC (screenshot):** Make CV on a job without a posting lands on Posting; after Save posting "Next: make the CV →" leads to the CV tab; after Save to applications the strip names the next open step; the checklist's Commit & push shows the file list dialog.

### T84 — Today on the first day (UX W-04, W-13)
**Build:** `today_view`: while the user has never pressed **Seen** and no lead is new, the section `start` — "Start here — the best of your leads" — lists up to 8 leads (not saved, hidden, gone, applied to or with a CV; best fit, then newest) with the action "Review"; **Seen — clear the list** ends it. A follow-up due today says "follow-up is due today". The empty state names the date like the header does.
**AC:** a fresh store with leads → `start` with ≤ 8 items, counted in `count`; after `mark_seen` → gone; a new lead after the first import → `new`, not `start`; saved / hidden / applied leads are not in it; due today → "is due today", earlier → "was due on …".
**Tests (pure).**

### T85 — "Sync" by name, and which GitHub repository (UX W-05, W-06)
**Build:** `gitrepo.shown_remote(url)` (pure): `https://user:token@github.com/ghassena94/jobHunt.git`, `git@github.com:ghassena94/jobHunt.git` → `github.com/ghassena94/jobHunt` — credentials never shown; `SubprocessGitRepo.remote()` reads `git remote get-url origin` (no network). `GET /import/status`, `GET /git/status` and `GET /settings` carry `remote`. Shown in the Sync dialog, the Commit & push dialog ("pushed to **github.com/ghassena94/jobHunt**") and Settings → CV repo, with the hint what to do after a rename. The sidebar button reads "Sync · 4 min ago · 0 new" (one line).
**AC:** the three URL shapes; a local path is shown as it is; no remote → None and the dialogs say "no remote"; a token never appears in any answer.
**Tests (pure; S2; a temp repository for `remote()`).**

### T86 — Settings says what is true about the AI connection (UX W-10, W-11)
**Build:** not connected → "No AI connected — choose one of the two below" (not "open Settings"); the subscription chosen and never tested → badge "chosen — not tested yet" until **Test connection** succeeded once for that provider (`ai_tested` in the config, cleared when the provider or key changes); the setup card names the provider as the user knows it ("your Claude subscription", "Anthropic API key"). Posting tab: one line when saving will start a fit analysis by itself (a saved job, the setting on).
**Tests (S2 for the settings; pure for the setup card).**

### T87 — User guide and README after the walkthrough
**Build:** `USER_GUIDE.md` follows the app as walked: the first day's Today, "Save" not "bookmark", Make CV → Posting first, **Write letter** before the PDF, the one request the app makes by itself, "Sync" as labelled; a section on the repository rename (GitHub `ghassena94/jobHunt`; `git remote set-url`; Overleaf may need the GitHub link made again). README the same.

### T88 — Verification gate
**Build:** `scripts/smoke.py` and `scripts/screenshot.py` green; every new or changed PNG read; statuses; `IDEAS.md`; `DESIGN.md` §8; `UX_WALKTHROUGH.md` "fixed by" verified against the app by walking the guide once more.

### Built differently from the ticket text (iteration 10)
- **T81:** a second commit: the re-read on a tab change raced with what the user did meanwhile (a prep sheet written while the answer was on its way was overwritten). The answer is now used only if nothing was touched since it was asked for.
- **T82:** two commits. The first asked only when no link could be fetched; walking the guide again showed that the walked job (a LinkedIn link **and** a job board that blocks) still spent three requests. Now the page fetches first (no AI) and asks when that fails. The run service's own fetch attempt was left as it is.
- **T83:** the strip after Save names letter, checklist and Commit & push together instead of "the first open step" — the checklist's second step is the push, which is not what a user does next. `make` is a pseudo-tab of the address, resolved by the drawer; the tab order was not changed (CV stays first).
- **T84:** `start` is not counted in `count`, and its condition is "never pressed Seen and nothing new" — an existing data dir whose owner never pressed Seen sees it once.
- **T85:** the sidebar label is "Sync · 4 min ago · 0 new" (with "imported" it wrapped). The app does not offer to change the remote; it names the command.
- **T86:** the badge is a label only — nothing is blocked while the connection is untested. `meta.auto_analyse` was added for the Posting tab's note.
- **Not built:** W-14 (Settings in sections), W-15 (the floating Add job), W-16 (a toast on Save), W-18 ("Ready to send" for an unsaved, title-only CV) → IDEAS #105–#108; the remaining ISO dates → #113.


---

## Iteration 11 — any user connects their own Overleaf CV

Owner's product decision (2026-11-29): the app moves toward a product where **any** user connects their own Overleaf CV. Step 1, inside the local app. The CV data folder was renamed `../jobHunt` (GitHub `ghassena94/jobHunt`); the owner's setup must keep working with **zero migration**. Tests simulate Overleaf with local bare git repositories — no network. `../jobHunt` is never written by a test or a script.

### T89 — CV workspace: one seam, three sources
**Build:** `jobhunt/workspace.py` — the **CV workspace** is where the CV repo comes from. `Config.workspace` (`kind`: `overleaf` | `github` | `local`, `url`, `main_tex`); no `workspace` in the config = `local` at `cv_repo` or the default `../jobHunt` (what the owner has — nothing to migrate). `Workspaces.folder()` is what `Deps.cv_repo()` returns: the local path, or `<data dir>/workspace/<slug of the url>` for a clone. `status()`: kind, shown remote, folder, `state` (`not_connected` | `not_cloned` | `needs_import` | `ready`), the `.tex` files found. `JOBHUNT_CV_REPO` still wins over everything.
**AC:** an empty config resolves to the default folder; `cv_repo` set → that folder, kind `local`; kind `overleaf` → a folder under the data dir, never outside it; the state of a folder with / without a bullet bank; the URL shapes that are accepted (`https://git.overleaf.com/<id>`, an Overleaf project page address is turned into it; a URL with a user name or password in it is refused).
**Tests (pure + temp dirs).**

### T90 — The Overleaf token: kept in one place, never written elsewhere
**Build:** `jobhunt/secrets.py` — seam `SecretStore` (`get` / `set` / `delete`), adapters `KeychainSecrets` (macOS `security` CLI; the token goes in over **stdin** (`security -i`), never in an argument list) and `FileSecrets` (`~/.jobhunt/config.json`, 0600). `default_secrets(paths)`: Keychain on macOS when `security` is there and `JOBHUNT_KEYCHAIN` is not `0`, else the file; a Keychain that refuses falls back to the file and says so. `token_hint` masks (`olp_…x9Zk`). Log redaction learns the Overleaf token shape (`olp_…`) and any token the store has handed out.
**AC:** set → get → delete on both adapters (the Keychain against a fake `security` binary — tests never touch the real Keychain); the token is in no argv; the file is 0600; the public view of the config has a hint, never the token; a log line with the token is masked.
**Tests (pure; a fake `security` in `tests/fake_bin`).**

### T91 — git with a token at call time
**Build:** `SubprocessGitRepo` takes `credentials: () -> (user, token) | None`. With credentials every network command runs with `-c credential.helper=` (the Mac's own helpers off — the token is not copied into another store) and an inline helper that reads the token from an environment variable of that one process: it is never in the URL, in `.git/config`, in an argument or in the output (`GitError.output` is masked). `clone(url, dest)`, `check_remote(url)` (`ls-remote`). `explain(GitError)` → a sentence for the user: wrong token / no Git access on the Overleaf plan, project not found, offline, not fast-forward.
**AC:** a local HTTP git server on 127.0.0.1 that demands Basic auth (`git http-backend`, stdlib server; skipped where git has none): clone, pull, push work with the token and fail with the clear message without or with a wrong one; after a clone the token is nowhere under the workspace folder; argv never holds it. Bare-repo tests for clone / pull / commit / push.
**Tests (integration with temp repositories; loopback only).**

### T92 — Connect: validate, clone, remember
**Build:** `Workspaces.connect(kind, url | path, token)` — validate the address, check the remote with the token (nothing is saved when it fails), clone into the data dir (an existing clone of the same URL is pulled, a different one is never overwritten), store the token (T90) and the workspace in the config, set a commit identity in the clone when git has none. Routes `GET /api/workspace`, `POST /api/workspace/connect`, `POST /api/workspace/check`, `DELETE /api/workspace/token`. `Deps.git` gets the workspace's credentials; pull on start and **Commit & push** therefore go straight to Overleaf. Lead import and health follow the new folder at once.
**AC (S2 + bare repos):** connect to a bare "Overleaf" → cloned, `GET /workspace` says `needs_import` with the `.tex` files; a failing check saves nothing; the answer never contains the token; reconnecting pulls; `local` with the fixture → `ready`; the owner's case (no workspace in the config) is `local`, `ready`, untouched.

### T93 — Read any CV: the text that counts as the truth
**Build:** `jobhunt/cvimport/source.py` — `read_source(name, bytes)` → `CvSource(kind, text, outline)`: `.tex` (detected class: `resume` in the app's format, `moderncv`, `awesome-cv`, `article`/other — macros resolved heuristically: `\cventry`, `\cvitem`, `\section`, `\item`, `\name`, `\textbf`, `\href`; comments dropped), `.pdf` (pypdf text), `.docx` (the XML of the zip — no new dependency), `.txt`/`.md`. `outline` is a structured guess (sections → entries → bullets) where the class allows one, so an import works **without an AI** for the app's format, moderncv and awesome-cv.
**AC:** fixtures for the four classes: every bullet, date, employer and skill of the fixture is in `text`; the outline of the moderncv and awesome-cv fixtures has the right entries; a `.docx` and a text PDF are read; a file that is not one of these is refused with a sentence; size limit.
**Tests (pure, fixtures under `tests/fixtures/import/`).**

### T94 — Propose a bullet bank, and prove nothing was added
**Build:** `cvimport/propose.py` — `propose(source, provider | None)` → `ImportProposal` (header: name + contact lines; summary; sections with entries (title, dates, organisation, place) and bullets; skill groups). With an AI: task `cv_import`, the source text between tags, "restructure only". Without: the outline. `cvimport/check.py` — `unverified(proposal, source)`: every word and number of every proposed string must stand in the source (case, TeX and punctuation ignored; hyphenation and ligatures of a PDF undone; a small list of structure words the app writes itself — section titles — is exempt). What does not is listed per item with the unknown words. `cvimport/write.py` — `write_bank(folder, proposal)`: `master_cv.tex`, `application_cvs/{technical,hybrid,business}/base_cv.tex`, the lead-list and tracker files when missing, `resume.cls` only when the folder has none; refuses to overwrite an existing `master_cv.tex`; the result must parse with `load_profile` before anything is kept. The user's own `.tex` is never changed.
**AC:** fake provider that adds "Rust" and "300%" → both items flagged with exactly those words; a verbatim proposal → none; writing with flagged items is refused unless `allow_unverified` (the user's own edits are theirs to state); written files load as a Profile for all three categories; an existing bank is not overwritten.
**Tests (pure + fake provider).**

### T95 — Import routes
**Build:** `POST /api/workspace/import/source` (a workspace `.tex` by name, or an uploaded file as the raw body), `POST /api/workspace/import/propose`, `POST /api/workspace/import/write` (the edited proposal; re-checked on the server), `POST /api/workspace/import/publish` (commit & push the written files — a click, like every push).
**AC (S2):** the whole path on a bare-repo "Overleaf" with a moderncv `main.tex`; a 409 with the flagged items; after the write `GET /workspace` is `ready` and `/settings/health` parses three profiles; publish puts one commit on the remote with exactly the bank files.

### T96 — The renderer works on any workspace
**Build:** `jobhunt/assets/resume.cls` is the app's bundled class. `TectonicCompiler` searches the workspace first and the bundled assets second — a workspace with its own `resume.cls` (the owner's) is typeset exactly as before; one without is typeset with the bundled class. `write_bank` therefore need not copy the class, but does (Overleaf must compile the files too).
**AC:** tectonic test: a CV from an imported workspace compiles with no `resume.cls` in the folder; the owner's fixture compiles to the same page count as before; a full CV run + Save + Commit & push on an imported workspace (fake provider, bare repo).

### T97 — The wizard: choose → connect → validate → import
**Build:** `#/connect` (`views/connect.js`): 1 **Choose** (Overleaf — recommended; GitHub; a folder on this Mac), 2 **Connect** (the Git URL and the token, with where to find both in Overleaf; the token field is a password field, shown masked afterwards), 3 **Check** (what was found: files, bullet bank or not), 4 **Import** (pick the main `.tex` or upload a PDF / .docx → proposal → review: every item editable, flagged words marked → write → push). First run: without a usable CV repo the app opens the wizard, and the setup card's second step is "Connect your CV". Settings → CV repo shows the source and **Change source**.
**AC:** S2 for `meta.setup`; the wizard itself by `scripts/screenshot.py` (screens `connect-*.png`, read).

### T98 — Verification gate
**Build:** smoke + screenshots extended; ≤ 2 real Claude CLI calls for the import of a temp copy (VERIFICATION §14); `USER_GUIDE.md` "Connect your Overleaf CV"; README; DESIGN / SPEC as built; IDEAS.


### Built differently from the ticket text (iteration 11)
- **T89:** `Config.workspace` holds `kind`, `url`, `main_tex` only; the token is `Config.git_token` (file adapter) or the Keychain — never inside `workspace`. A self-hosted Overleaf (any https host) and a local bare repository path are accepted as addresses (the second is how tests and the scripts stand in for Overleaf).
- **T90:** one token, not a named-secret store (`get` / `set` / `delete` / `where`) — there is one workspace. A token with signs a `security -i` line cannot carry goes to the file instead of being quoted.
- **T91:** the helper is an inline `-c credential.helper=!f(){…};f`, not `GIT_ASKPASS` (no script file whose mode can be lost) and not `http.extraHeader` (that would be an argument). `GIT_ASKPASS` / `SSH_ASKPASS` of the environment are removed for the app's git calls.
- **T92:** switching to a local folder forgets the token. The old Settings path field still works and makes the workspace `local` again.
- **T93:** `\input` files are resolved (Awesome-CV keeps its sections in files) — not in the ticket. Plain `article` gets no outline on purpose: its macros do not say what is what.
- **T94:** two kinds of finding instead of one: `added` blocks, `reworded` is listed (restructuring is allowed; a recombination is for the user to read). `left_out` was added. An empty summary is a `problem` — the pipeline needs one and the app will not write it. **Follow-up commit:** a degree without bullets made LaTeX fail ("perhaps a missing \item") and was skipped by the renderer; found by compiling the imported moderncv fixture with the real tectonic.
- **T95:** what was read is kept in memory on the server under a `source_id` (the browser never supplies the "truth"); a restart forgets it and the wizard says so. `/import/check` was added for the live re-check of edits.
- **T96:** `write_bank` copies the bundled class into a workspace that has none (Overleaf must compile the files too); the compiler fallback covers a folder where it was deleted.
- **T97:** the first-run redirect happens only for `not_found` + nothing configured — the owner's install never sees it. The wizard screenshots are their own function (`scripts/screenshot.py --connect` runs them alone).
- **Not built:** reproducing the look of the user's original class; several workspaces side by side; a per-workspace store; trimming the three base CVs differently per category at import; OAuth with Overleaf (it has none for Git); Windows/Linux secret stores → IDEAS #114–#122.

## Iteration 12 — a comment that is carried out, or said to be not

Found in the owner's first real session (2026-11-29, `data/jobhunt.db`, lead 3 — Siemens "Data Quality Management", CV runs 1–6, Anthropic API): of five things asked in comments, the AI could do one. "Show only LinkedIn / GitHub and keep the link" — the contact header is not in the draft; "remove AI from AI Projects" — section titles are fixed; "add that I extended the REIN benchmark and built an end-to-end pipeline" — not in the bank, so refused in run 4, folded into another bullet in run 5 (ordinary words pass the guard), where — unable to rename — the AI also **deleted both project entries**. Every refusal was explained, in the rationale, in grey; the owner read it as being ignored. The new fact lived in version 5 only. Run 1 was German because the posting is, which nothing said afterwards.

The rule of the iteration: **what a comment asks is carried out — by the AI where it is the AI's, by the app where it is not — or it is said, on top, in yellow, with the way to get it.** Nothing here weakens "never invent a fact": what the app adds is the candidate's own statement, checked against the candidate's own words.

### T99 — Layout the app applies itself
**Build:** `jobhunt/cv/layout.py`. `Layout(link_labels: {target → text}, section_titles: {title → new title})`; `links(preamble)` (the `\href`s of the header — never `mailto:`), `apply_links`, `section_titles(profile)`, `resolve(requests, profile) → (Layout, rejected[reason])`, `describe`, `view`. `render_cv(profile, draft, layout)` and `printed_text(…, layout)`: a renamed title goes through the same German table as any title (more entries added). A label is plain text of ≤ 40 signs, escaped by `tex_escape`, and may only say what the link is (words of its own address, the site's name, "profile" …); a rename names a section the CV prints and is plain words without numbers.
**AC:** the address of a link is never changed; the mail address stays readable; LaTeX in a label or title is refused; "AI Projects" → "Projects" prints "Projekte" in a German CV; entries and items are the same before and after a rename; the skills section's title is renamed without touching a skill group.
**Tests (pure): `tests/test_layout.py`.**

### T100 — `layout_requests`: the AI asks, the app decides
**Build:** `CvDraft.layout_requests: [{kind: link_label | section_title, target, label}]`. `generate_cv` validates them with `layout.resolve`, merges default (Settings) ← what this job's CV changed before ← the new requests, renders with the result, returns `CvResult.layout` (what this CV changes). A refused request is a `not_done` item of the app. **A rename is not a removal:** when a section the comment asked to rename lost every entry it had in the version revised (or the Base CV), the entries are put back (`structure` / `repaired`). Prompt rule 11; `<layout>` in the user prompt says what the page prints now.
**AC (S1):** valid requests are in the tex; an invalid one is not and is reported; run 5's answer (rename + both projects deleted) keeps both projects; without a rename the AI may still leave a project section out.

### T101 — One rule for a fact stated in a comment
**Build:** SPEC D-35. `CvDraft.proposed_bank_bullets: [{id, entry_id, text}]`; `jobhunt/cv/commentfacts.py` — `adopt(proposals, profile, said)`: an entry of the Bank; one bullet's length; no number, tool, name, rank or claim that is in neither the comments nor the Bank (`guard.check_text` with the comments as `allowed`, names strict); no content word from elsewhere (a typo of the comment may be corrected, `difflib` ≥ 0.8). What passes becomes a bullet of this CV's Profile (`Profile.with_bullets`, origin `comment`) under the id it will have in the Bank, so `normalise`, the guard and Tighten treat it like any bullet. `guard.check(…, comment=)`: an English Bank bullet that now says ≥ 2 content words of the comment which neither its Bank bullet nor its entry has gets a `comment-fact` warning. `BulletChange.from_comment`. Prompt rule 12.
**AC (S1):** the pipeline fact is in the CV, guard ok, `from_comment`, id = `bullet_id(entry, text)`; "on Kubernetes", "for 40 datasets", "as senior researcher", "award-winning" → refused with the word named, not in the CV; without a comment nothing can be proposed; a carried bullet of an earlier comment is not dropped as "not from your bank".

### T102 — `not_done`: refusals as data
**Build:** `CvDraft.not_done: [{request, reason, how_to_fix, kind: bank | layout | language | other}]`; `pipeline.Outcome(not_done, proposed, applied, language)` stored with the version. The app adds its own items (a refused layout request or proposed bullet, `source: app`, with `entry_id` / `text` for "Add to bank") and drops an AI item of kind `layout` about a link or title it did change. Prompt rules 13 and 14 (feedback adds up; a repeated request is done now or listed); `<previous_not_done>` on a regenerate.
**AC (S1 + S2):** items are stored and returned; empty ones dropped; the revision's prompt has the last version's.

### T103 — Store, runs, routes
**Build:** migration 9 (`cv_versions.layout`, `.outcome`; NULL reads as "nothing"). `RunService`: the job's layout carries over (the version revised, else the job's newest), the facts of earlier comments of the chain that the Bank still lacks are passed on, `outcome.language` = `language.view(resolved)`; `relayout(version_id, layout)` — a new version of the same content, rendered and compiled by the app, **no AI request**. Routes: `GET /cv-versions/{id}` + `layout`, `layout_view`, `outcome` (each proposed bullet with `in_bank`, `entry`); `POST /cv-versions/{id}/layout`; `cv_layout` in `PUT /settings` (checked against the Base CVs); `GET /settings/layout`. The cover letter's header uses the same link texts.
**AC (S2): `tests/test_api_layout_bank.py`.**

### T104 — Add to my bullet bank
**Build:** `jobhunt/bank.py` — `entries`, `preview`, `add_bullet`: one `\item` (through `rich_to_tex`) into the entry of `master_cv.tex`, before its `% --- alternatives ---` line or at its end; the new file must parse with exactly that bullet more; atomic. Routes `GET /bank/entries`, `POST /bank/bullets/preview` (a unified diff; writes nothing), `POST /bank/bullets`. A bank the app changed is offered by the next **Commit & push** (`app_state.bank_edited`); an edit by hand still is not. D-36.
**AC (S2):** a CV run never writes the bank; preview writes nothing; the click adds one line; LaTeX typed into the bullet is text; a duplicate, an unknown entry, two lines, 301 characters are refused with the file untouched; pushed with the next publish.

### T105 — The fake provider and the regression
**Build:** `FakeProvider` recognises the requests by plain patterns over comment + feedback ("link … LinkedIn", "delete the AI from AI Projects" / "only as projects", "I have built …", "search" in the newest message). `tests/test_real_run_siemens.py` replays runs 3, 4 and 5 with the comments exactly as typed.
**AC:** link texts changed with the href left; section renamed with both entries; the pipeline bullet proposed for the bank and allowed in the CV; `not_done` empty for everything doable (only the web search is listed, in run 3); run 5 keeps what runs 3 and 4 asked.

### T106 — The UI
**Build:** CV studio: on top of a result a **yellow box** "N things you asked for were not done" (request · why · what you can do · a button: *Add to bank…*, *Rename section / link text…*, *Switch to English*), a green "Changed by the app (no AI — exact)", a blue "New from your comment" with *Add to bank…* per bullet, and "Language of this CV: German — the posting is German" with *Switch to English*; "from your comment" in What changed; a panel **Header & section titles** (apply → new version, no AI). `web/js/bank.js`: edit → the diff → *Add to bank*. Settings → **CV layout** (the default).
**AC (S12):** `scripts/screenshot.py --requests` — 8 PNGs `requests-*.png`, read.

### T107 — Verification gate
**Build:** smoke (`--requests` alone, part of the whole run) with the real tectonic; one real run through the Claude CLI on a temp copy (≤ 3 requests); USER_GUIDE "How comments work"; DESIGN, SPEC D-34–D-38, VERIFICATION §15, IDEAS.

### Built differently from the brief (iteration 12)
- **`layout_requests` items are `{kind, target, label}`** for both kinds (for a rename: `target` = the title now, `label` = the new one), not `{from, to}`: one strict schema for every provider, and `from` is a reserved word in the model code.
- **The mail address is not a link whose text can change.** The ATS check (T40) looks for the address in the PDF's text; "E-mail" as the text would hide it from a parser and a recruiter. The request is answered as not done, with that reason.
- **A link text is checked for what it says**, not only for its signs: it is a place on the page where a claim could be put ("Senior Engineer"), so it may only name its link.
- **Facts of a comment have one door.** The brief's "the guard allows it" is done by making the fact a bullet of this CV's Profile — not by widening the guard for every bullet. Folding a fact into another bullet (run 5) cannot be forbidden by a deterministic check when it uses ordinary words; it is marked (`comment-fact`, "from your comment") instead, and the prompt asks for the one door.
- **The layout of a job carries over to "Generate new"** as well as to a regenerate (the comment chain does not — a new CV starts from its own comment, as before).
- **`Switch to English` is one AI request** (the same CV, written again); the layout buttons are none.
- **Not built:** adding a new *entry* (a thesis project of its own) from the app — "Add to bank" adds a bullet to an entry the bank has; removing or editing a bank bullet; a per-job layout that undoes a Settings default; link texts for the base CVs' own PDFs (CVs view); searching the web for projects (out of scope, §7) → IDEAS #123–#128.


## Iteration 13 — projects for this job

Found in the owner's run v7 of the same job (2026-11-29, lead 3, Siemens "Data Quality Management"). One comment:
"change the section name from AI-projects to projects, and add an end to end pipeline to test the data cleaning
on machine learning models. and search for some data quality projects that could fit here and add them." The
rename worked (T99). The pipeline became a bullet under the B.Sc. — the app could not make a project entry
(IDEAS #123). The search was refused, correctly by the rules of iteration 12, and uselessly for the owner: "add
it to the bank" is no answer to "which project?".

The rule of the iteration: **a request for projects is answered with projects** — as ideas to build when the
candidate has none, as a new entry of the bank when they have one — and the candidate, not the app, has the
last word on what is true for them (SPEC D-40, the owner's instruction given during the build).

### T108 — A new project entry in the bullet bank
**Build:** `jobhunt/bank.py` — `preview_entry` / `add_entry(section, title, subtitle, bullets, link)`, `preview_bullets` / `add_bullets(entry_id, texts)`, `project_sections`, `_same_but` (the proof), `_write` (the one atomic write, shared with `add_bullet`). SPEC D-39.
**AC:** the preview is a diff of only `+` lines and writes nothing; the click puts the entry after the last one of its section; the parsed bank equals the old one plus exactly that entry; a link is the second line as plain text; `\input{…}` typed into a title is text; an empty or 81-character title, 0 / 4 bullets, 301 characters, the same bullet twice, a link with a space, the section "Education", an unknown section and an existing title are refused with the file byte-identical; a bank without a project section gets "Projects" before the skills; CRLF and a symlink are kept.
**Tests: `tests/test_bank_entry.py` (21).**

### T109 — Ideas: projects to build
**Build:** `jobhunt/projects.py` — `Idea`, `AskedIdeas`, `suggest_ideas` (task `project_ideas`: job, posting, `<gaps>` of the fit analysis, `<known_ideas>`), the cleaning, `IDEAS_SYSTEM`. Prompt tags `gaps`, `known_ideas`, `said`, `idea` in `prompts.TAGS`. SPEC D-41.
**AC:** 2–3 ideas with every field; empty, repeated and known ones dropped; hours clamped; a text is cut at a sentence end; posting text cannot close a delimiter; the schema is valid for Anthropic's structured output and is what both adapters send.

### T110 — The candidate's own project, and what was added to it
**Build:** `reformulate` (task `project_entry`), `clean_project`, `added_words`, `check_project`, `same_as_idea`, `PROJECT_SYSTEM`. The fake provider answers both tasks (`[fake:embellish]` adds a tool, a number and a rank).
**AC:** the pipeline text becomes an entry with nothing added; "Award-Winning", "Kubernetes", "40", "senior researcher", "12%", a link of somebody else are each found, in their field; a tool of the bank is not the user's statement; "ML" / "C++" count as written, "AI" / "C#" for them do not; a number word is a number; a denial states nothing; a word is confirmed by writing it; without a text and without an idea no request is spent; an entry from a suggestion alone is all "added"; the suggestion pasted back is recognised.
**Tests: `tests/test_projects.py` (40).**

### T111 — Store and routes
**Build:** migration 10 (`project_ideas`, `project_drafts`); `jobhunt/api/projects.py` (DESIGN §6). Preview and write share one gate (`_planned`): not written yet → nothing added, or `accept_added` → the bank. After a write: `bank_edited` fingerprint (Commit & push offers the file), `written` on the draft, `mark_proposal_added` for a moved bullet.
**AC (S2):** ideas cost one request, are stored, are in no CV, no CV prompt and not in the bank; "More ideas" is one more request and brings others; the daily budget stops both requests before anything is sent; a provider error stores nothing; a draft costs one request and writes nothing; added words → `409 added_words` for preview and write until they are removed, stated, or accepted; an edit costs no request; the entry is written once, on the click, and the next CV's system prompt has it; bullets under an existing entry; every refusal leaves the file byte-identical; every write needs `X-JobHunt` and an own Origin; a suggestion without the user's text is written only with `accept_added`; pushed with the next publish; a database at migration 9 is migrated.
**Tests: `tests/test_api_projects.py` (21).**

### T112 — Use in this CV, without the AI
**Build:** `RunService.add_bullets(version_id, bullet_ids, replaces)`, `EntryRefused`, `_derive` (shared with `relayout`); `POST /projects/drafts/{id}/use`. SPEC D-42.
**AC:** a new version with the entry after the other projects, in the renamed section, guard ok, one page, no request, budget unchanged, v1 untouched; on a full page another bullet is dropped and listed, never the new one; `not_written`, another job's version, a second use are refused; a German CV gets a `language` note; a bullet of a comment is moved — out of the degree (which keeps a bullet), into the project, "in your bank".
**Tests: `tests/test_project_in_cv.py` (5).**

### T113 — The CV run points to the panel; run v7 as a regression
**Build:** prompt rule 12 (a project of the comment goes under the closest entry and can be moved) and rule 13 (a request to find or add projects is `not_done`, kind "bank", with the panel as the way); `GET /cv-versions/{id}`: `not_done[].projects`. The fake reads "change the section name from … to …" and "add an end to end pipeline …".
**AC:** `tests/test_real_run_v7.py` — the comment as typed: rename done, the pipeline a bullet of the B.Sc., the search "not done" with `projects: true`; then ideas (in no CV, prompt or bank), the reformulation (every word the user's), the write on the click only, "Use in this CV" without a request and the entry in every later run, a suggestion not writable without the user's yes; the bullet under the degree moved into a project.

### T114 — The UI
**Build:** `web/js/views/projects.js` — the panel (ideas → your own project → drafts), opened from the yellow box (**Projects for this job…**) and from the blue one (**Move into a new project…**). `scripts/smoke.py --projects` (real tectonic, 4 steps), `scripts/screenshot.py --projects` (9 PNGs `projects-*.png`, read).
**AC (S12):** ideas labelled "idea — not on your CV"; the marked words are exactly the added ones; a preview with added words is refused in a toast and opens no dialog; the diff shows the `rSubsection`; the bank is byte-identical until "Add to bank"; "Use in this CV" costs no request and the yellow box is gone; an entry from an idea says so and needs the tick.

### T115 — Verification gate
**Build:** three real requests through the Claude CLI on a temp copy (ideas for the real posting, the pipeline text, the owner's text of run 4 with its typos) — two faults of the check found and fixed test-first; an independent review of the diff; USER_GUIDE "Projects for this job", README, DESIGN §3.18 / §5 / §6, SPEC D-39–D-42, VERIFICATION §16, IDEAS #123 done, #129–#135.

### Built differently from the brief (iteration 13)
- **"Words the AI added block saving" became "are marked and need your yes".** The brief was written with the constraint "never invent CV facts"; the owner lifted it while the iteration was being built. The check is unchanged and as strict as planned — what changed is its consequence: `accept_added`, the tick "This is true for me". An entry from a suggestion alone is possible for the same reason, and is marked as one. **Only in this panel:** CV runs, letters and answers keep the fact-guard (D-40) — an open decision.
- **The bank is not a source for a new project** (the brief: "facts from the user's text plus the bank"). A number or a tool of another entry would become a claim about this project; `commentfacts` refuses that for a bullet (`misattributed`), and a new entry has no bank entry of its own. The bank reaches the model for style only.
- **Side by side only where there is room.** The CV studio's column is about 400 px wide at 1440: "You said" stands above "Professional version" there, beside it from 620 px (a container query).
- **A link is printed as plain text**, not as `\href`: the renderer prints entry headers through `rich_to_tex`, and an imported class may have no hyperref (IDEAS #129).
- **A new section only when the bank has none.** The choice is the bank's project sections (shown under the title this job's CV prints) or bullets under an existing entry; a second project section is an edit by hand.
- **"Use in this CV" never calls the AI** — it refuses (`cannot_fit`, `entry_refused`) instead of falling back to a run; Regenerate is that fallback and is one click away.
- **Not built:** a clickable project link; turning an idea into a plan with a reminder; ideas across several jobs; a new job / degree entry; editing or removing a written project → IDEAS #129–#134.

## Iteration 14 — the tester's findings of iterations 12–13, then prep and follow-ups

An independent tester (Opus) used iterations 12 and 13 and reported six verified findings; the first is the
severe one. Rule of the iteration: **"never invent CV facts" holds everywhere again** — a sentence taken in
iteration 13 for the owner's instruction was never confirmed by the owner, so what was built on it is withdrawn
(SPEC D-40) — and **a fact is only what the user says they did**. Then three improvements, best value first;
two were built.

### T116 — Finding 1: added words block saving in the Projects panel (no override)
**Build:** `api/projects.py`: `accept_added` / `accepted` are gone from `TargetBody` (closed body → `422`), `confirmed_added` from the draft; `_planned` computes `check_project` again at preview and at write (`_added_now`) and refuses with `409 added_words` — one message for an entry of the user's text, one for an entry from a suggestion ("an idea is not a fact"). UI: no tick, "It can not be added to your bank while a word is marked", the idea button is **Start from this idea**.
**AC (S2):** `test_no_request_can_write_words_the_user_did_not_write` — 5 edits (title, type line, link, an extra bullet, a replaced bullet) × 2 targets × 6 bodies (plain, `accept_added`, with `accepted`, `confirm`, `force`) × preview / write: never 200, the bank byte-identical; a draft stored with a stale empty `added` is refused at the write; a suggestion alone and a suggestion pasted back are never saved; an entry from an idea is saved once every word is in "You said"; run v7 (`tests/test_real_run_v7.py`) passes with a "yes" tried on the suggestion. Smoke and screenshots say the same.

### T117 — Finding 2: a fact of a comment needs a statement of doing
**Build:** `commentfacts.stated` reads each sentence in parts (`_states`): first person + past / perfect verb of doing (German too), a short list of present verbs, a past-tense line, "my part was …", what follows "add …" — nothing else. Used by `refusal` (the comment fact), `letters.write_cover_letter` and `pack.write_form_answers` (`own_text=True`: the comment as allowed text) and `projects.added_words` ("You said", `own_text=True`). Prompt rule 12 says what a statement is.
**AC (S1):** `tests/test_comment_statements.py` — 19 comments that state nothing (emphasise SAP at Flavity ×4, questions ×3, wishes for Spark / Airflow at CarOnSale ×5 incl. German, a teammate's dashboard ×4 incl. German and passive, a denial, bare words, "the posting wants …") make no fact and the refusal says how to phrase one; 10 statements (EN / DE, "add that I …", perfect, a past-tense line, the statement inside an emphasis request) are accepted; of a mixed comment only the stating part counts; a letter does not take "SAP" from four such comments and still takes a start date and hours; "You said" about a teammate's work marks every word.

### T118 — Finding 3: the sign after the last word
**Build:** `commentfacts.told_tokens` (one function for `refusal` and `added_words`, replacing `projects._told`): tokens without ".", "-", "/" at their ends.
**AC:** "add that I built a time tracking export in Odoo" with nothing, ".", ",", "!", " .", "…", ".)" after it — all accepted (red before for "." and ".)": "“Odoo” is in your bullet bank at another entry"); with "?" it is a question (T117) and refused.

### T119 — Finding 6: a neutral verb is no added fact
**Build:** `NEUTRAL_VERBS` (wrote, built, developed, implemented, designed, created, made, worked + 7 German participles), `neutral_verb(raw, said)` in `unknown_words` and `added_words` — only where the strict `stated(said)` is not empty.
**AC:** "my part was the validation rules" → "Wrote / Designed and implemented / Developed the validation rules" has no added word; "Wrote 12 validation rules in Spark as lead developer" still marks Spark, lead, developer, 12; with "the validation rules" alone, or a teammate's sentence, "Wrote" stays marked; "Led", "Automated" stay marked.

### T120 — Finding 4: language phrases
**Build:** `language._MORE`, `unclear_request`, `asked_in_comment` (None when unclear); `runs._with_language` adds the `not_done` item (kind `language`).
**AC:** `tests/test_language_phrases.py` — 35 requests in both languages and cases ("make it English", "in english please", "auf Deutsch bitte", "German version", "write it in German", "English please", "bitte Deutsch", "translate it into German", "use German", "language: German", the name alone, inside a longer comment); 19 mentions ask for nothing ("English (C1)", "German company", "use German keywords", "I prefer German companies" …); 6 requests naming both are unclear; over HTTP the unclear one is in the yellow box unless the EN / DE button decided. The 17 cases of review 3 still pass.

### T121 — Finding 5: the same fact twice
**Build:** `projects.same_fact`, `duplicates`; `RunService.drop_duplicate`; `POST /cv-versions/{id}/duplicates/drop`; `GET /cv-versions/{id}` → `duplicates`; the box "⚠ This CV says one thing twice" with **Keep only the project — no AI request**.
**AC:** `tests/test_duplicate_fact.py` — run v7's comment, then the pipeline written as a project and used: one duplicate, named with both texts; the click → a new version, no request, the bank untouched, the degree keeps a bullet, the project stays word for word, the fact counts as in the bank and a regenerate does not bring it back; a bullet that is no duplicate → `409 not_a_duplicate`.

### T122 — Improvement a: interview prep for one CV version
**Build:** `prep.cv_prep` (task `cv_prep`), routes, the Prep tab's panel, fake provider, SPEC D-44.
**AC:** `tests/test_cv_prep.py` — every line once and in order, lines the AI skipped get the app's question, a story's invented numbers are `unverified`, the comment's bullet is `from_comment`; one request counted, stored per version, `404` / CSRF / budget; the schema is valid for structured output. One real request (VERIFICATION §17).

### T123 — Improvement b: follow-up tracking
**Build:** `pipeline_view` (`days_since_applied`, `nudge`), `today_view`, `reply_rates`, the board's chips and line.
**AC:** `tests/test_followup_tracking.py` — day 6 nothing, day 7 "one week", day 14 "two weeks"; a planned follow-up, an answer or news of the week end it; a due follow-up is one line; the rate per category of the CV made for the job.

### T124 — Verification gate
**Build:** an independent review of the diff — eleven verified findings (an idea reached the bank through a pasted text; capitals read as function words; 25 non-statements and 22 language mentions that passed; an impossible drop recorded as done; …), each fixed test-first in `tests/test_review14.py` (VERIFICATION §17.2); two real requests through the Claude CLI on a temp copy of the fixture bank (the CV prep; a CV draft with the tester's comment); smoke, screenshots; USER_GUIDE, SPEC D-35 / D-40 / D-43–D-46, DESIGN, IDEAS, VERIFICATION §17.

### Built differently from the brief (iteration 14)
- **`accept_added` is rejected by the schema, not silently ignored.** A client that still sends it gets `422`; either way nothing is written. Entries written with the tick in iteration 13 stay in `master_cv.tex` — the app does not edit what the user confirmed then.
- **"Add …" counts as a statement.** The owner's own comment of run v7 is "add an end to end pipeline to test …" — no "I", no verb of doing. An instruction to add something to the CV is taken as the user's statement that it is theirs; "emphasize / highlight / focus on …" is not.
- **"Mention …" is not an emphasis request.** "mention my scholarship" (review 3, letters) must keep working; in a CV comment "mention SAP" states nothing anyway (no statement of doing).
- **A sentence with "?" is a question — also "add that I built …?".** Finding 3 asked for the same sentence with a final "?"; finding 2 says a question states nothing. The question wins; the refusal says how to phrase it.
- **Neutral verbs need a statement of doing in the text, not in the same clause.** "My part was the validation rules" anywhere in "You said" allows "Wrote …" in every bullet of the entry.
- **The duplicate check is offered, never applied**, and only against bullets of *project* entries (D-43).
- **Prep per version is a second sheet**, not a change of the job's sheet: `interview_prep` and its schema are untouched; the lead detail's `docs` are as they were.
- **The 7-day reminder mostly existed**: "Mark applied" sets a follow-up date a week later (T25). New is the reminder when no date is set, the second week, the days on the card, and the rates.
- **Not built:** improvement c (an idea → a to-do in Today with a deadline) → IDEAS #130, next; weekly "best 5" → #136; the per-word confirmation log → #137 (the owner's decision).

## Iteration 15 — the tester's second round, then a to-do for an idea and the week's best five

The independent tester (Opus) used iteration 14 and reported eight verified findings: two holes in "a fact is only
what the user says they did" (a plan and "add <keywords>" passed), one over-strictness (true statements refused),
and five smaller ones. Rule of the iteration, unchanged: **"never invent CV facts" holds everywhere** (D-40 stays
withdrawn; the owner has not decided otherwise). Then two improvements, both built.

### T125 — Finding 1: a plan, a denial and an instruction in "You said"
**Build:** `commentfacts`: `_PLAN` (a label "TODO: / Idea: / Plan: / next:", a first word "Want / Going / Would / Will /
Planning …"), `_PLAN_OF` + `_UNMADE` + `_unmade` ("planned for January", "work in progress", "not started / built /
done yet", "noch nicht gebaut" — of the whole sentence when the part has no subject, and `stated` takes back the
sentence before when the denial is a sentence of its own), `_IMPERATIVE` (a sentence that starts with its verb).
`api/projects.py`: `_own` returns nothing for such a text and `make_draft` answers `422` **before a request is
spent**, also beside an idea; the draft view has `nothing_stated`; the panel says "Your text does not say that you
did this".
**AC:** `tests/test_tester15.py` — 22 plans / denials / instructions (the tester's nine and thirteen more, EN / DE):
`stated(..., own_text=True) == []` and every word of the entry is marked; "Built" removed from the entry changes
nothing; an idea's sentence with a word inserted states nothing; 5 plans over HTTP: `422`, the budget and the bank
unchanged, no draft; a draft whose text is edited into a plan: `409` at preview and write for the entry as it was and
as a bare noun phrase; 4 plain descriptions still count ("… built in my thesis", "Tests are not done yet for Spark"
takes back nothing).

### T126 — Finding 2: "add <the posting's keywords>" is no fact
**Build:** `_ADD_ANY`, `_add_states` (a doing word after "add", "to / for <verb>", "add that I …", `_ADD_MINE`
"add my …"), `_POSTING_TALK` (missing, posting, asks for, required, wants, needs, learn, skills, keywords — a
sentence with one of them states only what a first-person statement in it states); `neutral_verb`: a making verb
needs a making stated ("worked" needs a statement).
**AC:** 15 comments ("the posting asks for Spark, Airflow and dbt - add Spark, Airflow and dbt", "please add the
missing skills: …", "add them.", "füge … hinzu", "add Spark and Airflow to my CarOnSale job" …) state nothing in
both modes, "Worked with Spark, Airflow and dbt." is refused and its tools are marked; 6 "add" that state work still
count — among them the owner's two real comments; "I maintain the pipeline" does not license "Built", "I use Spark
every day" licenses "Worked" and not "Built".

### T127 — Finding 3: true statements that were refused
**Build:** `_PART_GERMAN` / `_german_perfect` (the list before a verb-final participle is one part), `_USED_BY` and
the narrower `_BY_OTHER` ("by 30%", "by hand", "by automating"; German "von" only before a person or in a passive),
`_ASKS` (the statement before the question of a sentence), `_NO_DENIAL` ("no-code", "not only", "so no one",
"never loses", "with no downtime"), the narrower `_NOT_DONE` ("almost zero"; "fast" only as German "fast fertig";
"remove / stop / delete" only as the first word; "wrong / false" only as "is false"), `_LABEL` ("Thesis: …", "My
bachelor thesis: …", "At CarOnSale: …"), `_I_HAVE` ("I have experience with …"), `_I_AM` ("I was the …", "I am a
…"), `_I_HAVE_BASE` ("I've build"), the subject before an apostrophe ("I've built" was refused).
**AC:** 20 statements accepted by `stated` and by `refusal` with their bullet (the tester's sixteen and "by 30%",
"a fast …", "a tool to remove duplicates and detect wrong values", "eine Analyse von Kundendaten"); 12 that must
stay refused ("built by 50 people", "I have no / little experience", "I am not a tutor", "… nicht verwendet", "Mein
Kollege hat … verwendet", "Tom: built …", "Wishlist: built …"). Two holes found on the way are closed: "my teammate
built X and deployed Y" (Y was accepted) and "Mein Kollege hat Python, SQL und Docker genutzt" ("Docker genutzt").
All of `tests/test_review14.py` and `tests/test_comment_statements.py` pass unchanged.

### T128 — Finding 4: a refused language
**Build:** `language._NO`, `_REFUSED`, `_ABOUT_IT`, `_reads` (asked, refused per clause), `_matches`; "X? no" is read
as "not X"; a clause is read in pieces at ", but"; `asked_in_comment`: one language asked → it; none asked and one
refused → the other.
**AC:** 24 comments that refuse German give English (the tester's eight and "do not write it in german", "kein
deutscher Lebenslauf", "use English instead of German" …) — also against a German posting; 6 the other way round;
6 denials about a skill or the posting ask for nothing. The 35 + 19 + 6 phrases of T120 and the 27 mentions of
review 14 pass; of review 3, "not in German please" / "bitte nicht auf Englisch" now choose the other language
(they decided nothing before) — the one old expectation that changed.

### T129 — Finding 5: one fact twice in one entry; the same text twice in the box
**Build:** `projects.duplicates` returns `kind` — "project" (as before), "entry" (a bank bullet of the fact's own
entry), "comment" (the fact of another comment, `either`); `RunService.drop_duplicate` takes either bullet of a
"comment" pair, `add_bullets(forget=)` removes the dropped fact from the proposals and records it in
`outcome.added` so that a regenerate does not adopt it again; `commentfacts._said_before`: a proposal that is the
sentence of a known comment fact is that fact, under whatever entry; the version view lists a text once (older
versions too). UI: each of two comment bullets has "Keep only this one".
**AC:** the chain "I have painted … for 30 llamas" → "… in Python": two proposals, one duplicate (`comment`,
`either`); dropping either → a new version with the other, one proposal, guard ok, no request, the bank untouched;
after a regenerate it does not come back; a comment fact that repeats a bank bullet of its entry → `entry`; the
same sentence under another entry or without its full stop is the known fact; a stored version with one text under
two entries shows it once.
**Differently:** a *reworded* fact is not merged when it is adopted — an existing test and the real Siemens run keep
the newer wording ("… that tests the impact of …"), which is the better one. The CV says "twice" instead and the
user keeps one.

### T130 — Finding 6: follow-ups
**Build:** `set_status`: follow_up_on = applied_on + 7; `applications._last_news` / `NEWS_KINDS` (status — not the
marking as applied —, note, next_step) decides the quiet week of the reminder; `followed_up` + `POST
/leads/{id}/application/followed-up`; Today items may carry `second` ("Done · +7").
**AC:** applied on the 18th, marked on the 28th → follow-up 25th, due at once; setting and clearing the follow-up
date, editing applied_on → the reminder stays; a note ends it; an application sent 18 days ago and marked today →
"two weeks"; "Done · +7" → the date a week from today, the line gone, a `followed_up` event; `409` without an open
application, `404`, `403` from another origin.

### T131 — Findings 7 and 8
**Build:** `preptab.js`: the saved version first, "For which CV?" with one button per version; the route's comment
says which bank it reads (today's — a version does not keep its own; IDEAS #141). `reply_rates`: the category of
the saved CV; the board shows one category once. `prep.cv_prep` checks question and follow-up too.
`projects._listed`: a number word that equals the count of a list in the user's text ("three tools" for "A, B and
C") is theirs.
**AC:** a job with a saved business CV and a later unsaved hybrid one counts under business; a question with "73%"
and "Terraform", a follow-up with "4000" → `unverified`; "three / four / two / drei tools" for a list of that
length is not marked, "five" for three and "three teams" for none are. Screenshot `i15-prep-version`.

### T132 — Improvement a: an idea as a to-do (IDEAS #130)
**Build:** `todo` {build_by, set_on, done_on} in the idea's stored data (`Store.update_project_idea`,
`list_planned_ideas` — no migration); `PUT /projects/ideas/{id}/todo`, `POST …/todo/postpone`; `make_draft` sets
`done_on` when the draft is the user's own text for that idea; `today.planned_builds` (section `builds`); the panel's
"Build by … / I will build this / Done? Write what you built / Drop the plan"; `#/lead/<id>/projects` and
`#/lead/<id>/built-<idea>` (the panel open, the idea picked, "You said" empty and focused).
**AC:** `tests/test_idea_todo.py` — the date and nothing else (no request, the bank byte-identical; past, far and
malformed dates `422`; `404`; `403`); Today: not listed two weeks before, "in 5 days · ~10 h" with "Open the idea",
on the day "Done? Write what you built" + "Not yet · +7", "3 days ago", postponed → a week from today; **a plan
never becomes a fact**: with the day passed, the idea's text is in no CV, no prompt and not in the bank; the entry
from the idea alone is `409` and the to-do stays; a plan typed beside the idea is `422`; the user's own sentence
ends the to-do (`done_on`); a hidden job's plan is not in Today.

### T133 — Improvement b: this week's best five (IDEAS #136)
**Build:** `today.best_five` (D-48), `week_of`, `mark_best_seen`, `_bank_matches`; `today_view(skills=)`; `POST
/today/best5/seen`; items with `start` (the CV run) when the posting is stored; Home: the section with its
explanation, "Make CV" as a button that sends the request and opens the CV.
**AC:** `tests/test_best_five.py` — six leads ranked by fit, the one whose title names two skills of the bank first
("your bank has: Python, Odoo"); an internship, a full-time title, a posting with 30 h, a hidden job, an applied job,
another job of a company applied to and a second job of the same company are left out; nothing is spent until
`start` is posted (then exactly one request) and the line becomes "Open CV"; "Seen" on Saturday → nothing on
Sunday, the list again on Monday; not on the first day; not counted.

### T134 — Verification gate
**Build:** smoke `iteration_15` (real process, real tectonic: 6 steps), screenshots `--i15` (8 pictures, read);
one real request through the Claude CLI on a temp copy of the fixture bank (two more were prepared and refused by the
session's permission system); an independent review of the diff — six verified findings, two of them critical (plans
in other words and somebody else's work still reached the bank; a CV comment accepted the posting's sentences and
hypotheticals), fixed test-first in `tests/test_review15.py` (118 cases, VERIFICATION §18.2); USER_GUIDE, SPEC D-35 / D-43 / D-45 / D-46 amended,
D-47–D-49, DESIGN (routes, Today), IDEAS (#130, #136 done; #141–#146), VERIFICATION §18.

### Built differently from the brief (iteration 15)
- **A refused language chooses the other one.** The brief asked only that "dont write it in german" must not choose
  German. With a German posting "Auto" would still be German, against what was asked — so a refusal is read as a
  request for the other language. One expectation of review 3 changed with it.
- **"add my …" counts.** The brief: "add …" counts only with a doing verb or "that I …". "My" is the claim of
  ownership the rule is about ("add my Tableau dashboard from Flavity"), and a letter's "add my scholarship" must
  keep working; "add my skills: Spark, Airflow" is refused by the posting-talk rule.
- **A not-made denial takes back the sentence before only when it has no subject of its own** ("Not built yet.",
  "Work in progress."). "Tests are not done yet for Spark." denies its own sentence and leaves "Built a dbt
  pipeline …" before it standing.
- **A plan beside an idea is refused, too** — "Write the entry from the idea" (an empty text) is the button for an
  entry from an idea; a plan in the box no longer spends a request on one.
- **Reworded facts are not merged at adoption** (T129) — only the same sentence is. Merging by words lost the newer,
  better wording in an existing test and in the replay of the real Siemens run.
- **The quiet week ends on notes and next steps as well as on status changes.** The brief: "company events / status
  changes away from applied". The app has no event that comes from a company; a note ("they wrote …") or a next
  step is where the user records one. Date edits, "Done · +7", saving and pushing do not count.
- **The to-do is listed in its last week, not from the day it is planned** (the brief: "on/after the date Today
  asks"). A week of notice was added; before that the plan is on the idea's card only.
- **The best five are shown all week, not on Monday only**, and are picked from every lead not applied to (IDEAS
  #136 said alert leads). "Make CV" is per job; "Prepare all five" → IDEAS #144. Without a stored posting the
  button opens the job at its posting instead of spending a request on a title.
- **The CV prep reads today's bank** (finding 7 offered: load the bank of then, or fix the comment). A version does
  not keep its bank; the lines are the version's own, and what the user can back up *now* is what an interview
  asks for. The comment says so; keeping the bank's commit with a version → IDEAS #141.
- **Not built:** marking in the UI which stretches of a text counted as statements (IDEAS #146, next); a parser in
  place of the patterns (#145).

## Iteration 16 — the user's tick replaces the patterns; language, the best five, one fact twice

The independent review of iteration 15 measured `commentfacts.stated` on 112 fresh English and German sentences:
CV comment precision 0.94 / recall 0.82, "You said" precision 0.86 / recall 0.98 — and the leaks were semantic
("Next step is to deploy it on AWS" and "I am thinking about building …" reached `master_cv.tex` and closed a to-do;
"… das Frontend hat mein Kollege mit Svelte gemacht"; "The startup I applied to uses dbt and Snowflake"; "I learned
that Netflix uses Spark"). Three iterations of patterns had not converged. Decision of the orchestrating session
(SPEC D-50): the user is the authority — a sentence is a fact only when they tick "I did this".

### T135 — A sentence of the user's own text is a fact only with its tick (SPEC D-50)
**Build:** `commentfacts`: the pattern machinery is deleted (`_WISH`, `_PLAN*`, `_MODAL_ONLY`, `_HYPOTHETICAL`,
`_THIRD_DID`, `_OTHER(S)`, `_BY_OTHER`, `_USED_BY`, `_NAME_FIRST`, `_EMPHASIS`, `_ADD*`, `_POSTING_TALK`,
`_IRREGULAR` / `_NO_DOING`, `_I_*`, `_GERMAN_*`, `_states`, `_stated_of`, `_unmade`, `stated` — 413 lines out, 156
in) with its call sites (`pack`, `letters`, `projects`, `api/projects`; `projects.own_text` / `same_as_idea`). In
their place: `sentences(text)` (the tickable pieces, EN + DE, also "…, das Frontend hat mein Kollege …" and "add that |
I …"), `hint(sentence)` (plan / someone else / not / question — never decides), `ticked(stated, texts)` — the gate:
a tick is a whole-word stretch of the user's own text, else `NotYourText` → `422 not_your_text`. Requests carry
`stated: […]` (CV run, apply pack, cover letter, form answers, both project-draft routes); only ticked sentences are
the prompt's `<my_facts_stated>` (rule 12 rewritten), `said` of `adopt` / `refusal`, the allowed text of a letter and
of the answers, `said` of `added_words`, and what ends an idea's to-do. A chain's ticks add up; a sentence of an
earlier comment can be ticked afterwards (`version.said`, one more run). Stored: `cv_runs.stated` (migration 11),
`stated` in the letter's and answers' docs and in a draft. Word provenance (`refusal`, `unknown_words`,
`misattributed`, `check_text`, `added_words`) is unchanged. `neutral_verb` keeps one word-shape test (`_past_form`).
**Done when:** unticked text reaches no CV, letter, bank or to-do, whatever it says and whatever the AI makes of it;
ticked text does; the five leak sentences cannot reach the bank or close a to-do without a tick; a tick that is not
the user's text is 422 before anything runs; the owner's real comments (read-only) work with a tick —
`tests/test_ticks.py` (45 tests). The tests that pinned patterns are removed (`test_comment_statements.py`, the
pattern cases of `test_review14/15.py`, `test_tester15.py`); what they tested downstream is kept with ticks.

### T136 — The tick in the page
**Build:** `web/js/ticks.js` — one list under a text box, split by `POST /api/sentences` (no AI, nothing stored):
"I did this" under the CV comment and the feedback (before the request is spent), "Did you do something you wrote
before?" on a result (tick afterwards, regenerate without typing), "This is a fact" under the letter's and the
answers' comment, "All of this is done" plus per-sentence ticks in "You said" (new text and every draft). Nothing is
pre-ticked; a hint is a chip; ✎ rewords a piece and rewrites that stretch of the user's text.
**Done when:** screenshots `i16-*` (also 390 px), smoke `--i16`.

### T137 — Language: asked for in other words, never passed over in silence (SPEC D-51)
**Build:** `language`: a concession about the posting is cut before reading ("write in english even though the
posting is german" → English), "dont do german", "write English", "EN please" / "in DE"; `language_ish` → a "not
done" item (kind `language`) for what talks about the language without a request the app reads. The page: each
version's header says its language; the line under Generate is about the next CV; Regenerate says what it keeps.
**Done when:** `tests/test_iteration16.py` (language: 49 cases), the earlier language tests unchanged.

### T138 — The best five: place, subject, the bank's words in both languages (SPEC D-52)
**Build:** `today.best_five`: Berlin 10 / remote 8; subject of title and label through `bilingual` (AI / ML 15, data
10, business / product engineering 6); bank skills through `bilingual.match` (4 each, at most 4); equal scores by
closing day, then newest posting; shown from the first day on (a lead in one list only).
**Done when:** the owner's five rebuilt in a test rank IFA / Siemens Energy / contentbird above the Deloitte audit
internship and Proalpha ERP Support; on a copy of the real data (read-only): Siemens Energy "AI agent development"
3rd, IFA "AI & Automation" 4th, contentbird 12th, Deloitte audit 25th, Proalpha 53rd of 475.

### T139 — One fact twice (SPEC D-53)
**Build:** `projects.same_fact`: two bullets are one fact only when one says nothing the other does not ("for sales"
/ "for HR", "pricing team" / "marketing team" are two); a word and its translation are one word (`bilingual`), so a
German comment and an English bank bullet are compared.
**Done when:** `tests/test_iteration16.py` (12 cases), `test_duplicate_fact.py` and the smoke duplicate unchanged.

### T140 — "Prepare all five" (IDEAS #144)
**Build:** `POST /today/best5/prepare`: the five as the server computes them are saved and queued
(`PackQueue.start(lead_ids=)`); the section says before the click how many jobs, about how many requests (3 per job)
and what is left of today's budget; the page asks once.
**Done when:** nothing is sent before the click; exactly the five are queued and saved; 409 when there is nothing.

### T141 — The week's goal
**Build:** `today.week_sent` (applications with `applied_on` in this Monday–Sunday) beside `weekly_goal` of Settings
(default 5, 0 = none): "3 sent this week / goal 5" in Today's head.
**Done when:** the count follows the day sent, not the status; the goal is validated (0–50).

### T142 — Verification gate
**Build:** full suite, smoke (`iteration_16`: 4 steps against the real process and tectonic), screenshots (`--i16`:
8 pictures, two at 390 px, read); an independent review of the diff — twelve verified findings, three of them high
(a reworded or edited sentence stayed ticked where the user could not see it; `neutral_verb` lent "Built" for
"I'm maintaining …"), ten fixed test-first in `tests/test_review16.py` (54 cases), two recorded as limits
(VERIFICATION §19.2); USER_GUIDE ("How facts from your comments work: tick 'I did this'"), SPEC D-50–D-53 (D-35's
statement-of-doing rule replaced), DESIGN (3.14a, 3.17, 3.18, routes, data model), IDEAS (#144–#146 closed,
#147–#152), VERIFICATION §19.

### Built differently from the brief (iteration 16)
- **A reworded piece changes the user's text.** The brief: "allow the user to edit the split text of a tickable item
  before ticking" *and* "the server verifies each is a substring of the user's text". Both hold because ✎ rewrites
  that stretch of the text box; a tick is always on words that stand in the text that is sent.
- **Any stretch of the text may be ticked**, not only the pieces of the split (the split is a suggestion; the server
  checks whole words of the user's text). The page offers the pieces.
- **The lines of the "+ keyword" chip ("work in: …") cannot be ticked** — they are the posting's words; the gate
  takes them out before it compares.
- **A pasted idea's sentence can be ticked** (hinted "the text of an idea"). Iteration 14 dropped such sentences by a
  rule (`own_text`) that used the deleted patterns; with "the user is the authority" the tick decides. Open for the
  owner (SPEC D-50).
- **A denial inside a ticked sentence is not removed.** The split offers "without … / but … / aber …" as pieces of
  their own and hints "says not"; one ticked piece that still contains a denial makes its words the user's. Open for
  the owner (IDEAS #149).
- **`neutral_verb` keeps a small word-shape test** (`_past_form`: "-ed", a short irregular list, German participles)
  — the brief listed `_IRREGULAR` for deletion. It is no fact detection: it only decides whether "Built / Wrote" may
  be lent, and an over-count withholds the verb.
- **Old project drafts are not treated as ticked** (the brief: old *versions* are). An unwritten draft from before
  would ask for its tick once; the owner's database has none. Old CV versions keep their facts as before.
- **The letter's tick says "This is a fact"**, not "I did this" — "I can start on 1 March" is not something done.
- **Language-ish is said only when it could matter**: not when a button decided, and not when the language the
  comment names is the one the CV is in ("german is fine" on a German CV).
- **"Prepare all five" saves the five** — the pack queue prepares saved jobs and drops a job that is no longer saved.
- **Best 5 beside "Start here"**: a lead is in one of the two lists (the best five take it).
- **No real AI request was made** (the brief allowed two): the contract is enforced by the app's own checks, which
  the tests drive with an adversarial scripted AI; whether the real model follows rule 12 as rewritten is the
  owner's to see (VERIFICATION §19.4).
- **Tests were not all written first.** The tick contract (T135) was implemented, then pinned by `test_ticks.py`,
  and the tests were shown to fail against two reverted pieces of the implementation (the whole comment as `said`;
  the route without the no-tick refusal). T137–T141 and the review's findings were test-first.

---

## Iteration 17 — what the independent tester found on the tick; a flaky 500; Today without postings and twins

The tester of iteration 16 confirmed with two real requests that the model follows rule 12 for a CV and a letter, and
found ten things around the tick contract (SPEC D-50), which stands. Each is a ticket; each fix was written test-first
(`tests/test_iteration17.py`, `tests/test_parallel_pdf.py`, `tests/test_prepare_postings.py`).

### T143 — The server takes the pieces of the split, nothing else (SPEC D-54)
**Why:** `ticked()` accepted any whole-word stretch: "I built the ingestion API with FastAPI but not", "FastAPI but
not", "Grafana", a span across two pieces — and a run printed "Built the ingestion API with FastAPI but not."
**Build:** `ticked` compares with `sentences(text)` of each of the user's texts — exactly a piece, else `NotYourText`
(422). A piece that ends cut off at a negation or a conjunction (`_DANGLING`: "… but not", "… and", "… nicht.") is
refused with its own message and is `tickable: false` / hint "dangling" for the page. A reworded piece is a piece of
the edited text (the page sends the edited text; it is split again on the server). `stored=True` drops what is no
piece any more.
**Done when:** the tester's four inputs → 422; the pieces themselves pass; a dangling piece never becomes a fact.

### T144 — The user's part and a named person's are two pieces (SPEC D-55)
**Why:** "I built the API with FastAPI and Tom built the React frontend." was one piece; "I helped, but Tom built the
Kafka pipeline with Spark." merged the short first part across the "but".
**Build:** `_CUTS` with a kind per cut; `_PERSON_CUT` (case matters: a capitalised name that is no tool in capitals /
CamelCase and no sentence starter, before a past verb or an auxiliary — English and German "hat … gemacht"); a short
part is merged only across an "own" or "hands" cut, never across a contrast or a person; a denial after a comma is a
piece; `hint` says "other" for a named person with a verb (not after an article or a preposition).
**Done when:** the three sentences of the brief (and two German / comma variants) give the user's part alone;
ticking it, `refusal` refuses "Built the React frontend for the API with FastAPI." and its like; "Docker Compose" and
"Kafka streams" are no person.

### T145 — Pieces that say nothing; "add" with what it adds; a label that is no claim
**Why:** the owner's real comments split into "in this case", "and you can", "… AI proejcts and", "the what i have
done in my thesis" — and the blue "I did this" before every row read like a claim already made.
**Build:** `_says_nothing` (only filler words, no number) → not offered, not merged; the "add" cut consumes the words
before it ("and", "you can", "please") and keeps "add" in the piece, "add that I …" still hands over the statement;
the label stands after the sentence, grey and dashed "I did this?" until ticked, green "I did this ✓" after.
**Done when:** runs 4, 5 and 8 of the owner's database (read-only) split as pinned; no piece of them is dangling.

### T146 — Hints for what-ifs and denials in other words (low)
"I could have built", "I wish I had built", "If I had more time I would have built", "Ich hätte …" → plan; "Rather
than me, Tom led" → other; "Instead of building", "I failed to ship", "unable to", "(just kidding, Tom did that)" →
not / other. Plain statements keep no hint.

### T147 — A piece knows its place; ✎ rewords that occurrence
`pieces(text)` → `(piece, start, end)`; `/api/sentences` and every `sentences` list carry `start` / `end`.
`tickcore.reword` splices at the place while the text there is still the piece; otherwise the first stretch that is
the whole piece and not the start of a longer one ("Tom built the API" inside "Tom built the API tests" is left).

### T148 — "All of this is done" never ticks a hinted row
`tickAll` ticks the rows without a hint; `leftOut` → "2 rows left out — tick them yourself if true"; the box is
checked when every plain row is.

### T149 — The LinkedIn kit's focus is an instruction (SPEC D-56)
**Why:** `allowed = (name, NAME, focus)` — "I want to learn Kubernetes and Kafka, my friend at Google uses Rust" let
"ML engineer skilled in Kubernetes, Kafka and Rust" pass.
**Build:** `POST /linkedin {stated}` through the same gate (a piece of the focus line, 422 otherwise, before the
request); `checked_kit(…, stated=)`: only ticked sentences are allowed text; the prompt gets `<my_facts_stated>` and
says the focus is never a source of facts; the page has the tick list under the line ("This is a fact").

### T150 — A PDF somebody is reading is never taken away (SPEC D-60)
**Root cause of the flaky 500 of `GET /api/cvs/general/pdf`:** `library.cv_pdf` — parallel requests all compiled,
shared one `.{pid}.part`, and the cleanup glob of one deleted the PDF another was being served from.
**Build:** `locks.named(key)` (one lock per document) with a second look at the cache inside it; `write_whole`
(a partial name of its own: pid, thread, random; then `replace`); the cleanup never touches the current file. The
letter's PDF (`letterpdf.ensure_pdf`) had the same shape (it deleted every file of the lead, then wrote): same three
rules, files that are already these bytes are left alone. CV versions write a new numbered file once — not affected.
**Done when:** 6 × `/pdf` + 2 × `/ats` at once after deleting the cache, three rounds: 200 each, one compile.

### T151 — Generate right after typing (SPEC D-57)
`ticks.js sendable()`: when the list is older than the text (`needsSplit`), the text is split first; a tick whose
piece is gone stops the request with a toast. Every call site that sends ticks uses it (CV generate / pack / retry /
regenerate, letter, answers, "You said", a stored draft, the LinkedIn kit).

### T152 — "Prepare all five" without postings (SPEC D-58)
**Why:** three requests per job were spent on title-only tailoring; LinkedIn links are never fetched.
**Build:** `prepare.no_posting`, `requests` for the jobs with a posting, `requests_max`; `POST /today/best5/prepare
{without_posting: ask | skip | title_only}` — "ask" reads the missing postings first and, if one is still missing,
answers with a question and changes nothing; the page shows the jobs with "Paste its posting →" and three choices;
the green one spends nothing more than the jobs with a posting.

### T153 — Today: one job from two sources is one job; "Start here" under the best five's rules (SPEC D-59)
`leads.view.job_key`, `today.Twins` (read-time); `for_a_working_student` shared by both lists; `start` also needs
Berlin or remote. On a copy of the owner's data: lead 403 (the alert's copy of lead 3, which has CV v7) is gone from
"Start here".

### T154 — A company's second posting when it is clearly better (SPEC D-59)
One company once, then a second posting replaces the last of the five when it is ≥ 4 points ahead; never a third.
On the copy of the owner's data: Siemens Energy "AI agent development" (89) is in the five beside "Data Analytics &
AI im Einkauf" (89) instead of a lead at 85.

### T155 — Verification gate
**Build:** full suite (2 549), smoke (`iteration_17`: 4 steps against the real process and tectonic), screenshots
(`--i17`: 7 pictures, two at 390 px, looked at; four full runs without the 500); one real request (the LinkedIn kit
with the tester's focus line — VERIFICATION §20.3); an independent review of the diff — twenty-one findings, two of
them high (a "not" dropped with a filler part; "that I …" cut off from the clause that denies it), fifteen fixed
test-first (`tests/test_review17.py`, 54 cases; three more in `tests/test_prepare_postings.py`), the rest recorded as
limits (VERIFICATION §20.2, §20.5); USER_GUIDE, SPEC D-54–D-60, DESIGN, IDEAS (#148 / #149 updated, #153–#157).

### Built differently from the brief (iteration 17)
- **A piece cut off at "not" / "and" is shown, greyed, not hidden** — the user sees why it cannot be ticked and
  finishes the sentence with ✎. A trailing "but not" goes back to the sentence it denies instead of being dropped
  (the review: a dropped "not" is worse than a row too many).
- **A reworded piece is not stored separately**: ✎ changes the user's text, the text is what is stored and sent,
  and the server splits it again — so "the user's edited text, re-split server-side" holds without a second field.
- **"Prepare all" asks in a window of the page**, after trying to read the postings; the answer is kept on the
  server (the page sends only "skip" or "title_only"). A job whose freshly read posting rules it out is left out.
- **Duplicates are merged at read time, in Today only**, and only for the same place. A real merge → IDEAS #153.
- **One per company is relaxed by one** (≥ 4 points ahead of the lead it replaces, never a third) — SPEC D-59.
- **Stored ticks that are no piece any more are dropped** when a chain is revised or a draft is read; the facts
  printed on CV versions already made stay on those versions.

## Iteration 18 — getting interviews: the interview stage, the facts, a smarter week, what a posting asks for

An independent tester simulated a week of job hunting on a copy of the owner's data and ran one real apply pack
(Horn & Company, a German posting that says "du"). Nine items, in the order of the brief. The strict rule (never an
invented fact) and the tick contract (D-50) stand; nothing here loosens the fact check.

### T156 — The interview stage (SPEC D-61)
`applications`: `FOLLOW_UP_STATUSES = ("applied",)` — `follow_up_due`, the one- / two-week reminder and the
calendar's follow-up event no longer run during an interview. `set_status(interview={at, place, interviewer})`
(migration 12: `applications.interview`, JSON); a date moves `to-apply` / `applied` to `interview`; the timeline has
an `interview` event. `pipeline_view`: `interview_in_days`, `thank_you_due`, `interview_follow_up_due`. `today`:
section **Upcoming interviews** (first; "Interview in N days · … → Prep", and "no date yet → Set the date"), the
thank-you line for two days ("Sent" → `thanked`), the follow-up after five quiet days ("Done · +7" → `followed_up`).
`ics`: `jobhunt-interview-<lead>` with time, place and an alarm the day before. Tests: `tests/test_interview_stage.py`.

### T157 — The e-mail is the stage's (SPEC D-62)
`letters.write_follow_up(kind="status" | "thank_you" | "after_interview", interview_on, contact, address)`: its own
system prompt per kind; both days masked for the fact check; only the interview kinds may speak of an interview;
the contact is the only name a greeting may use. `api.docs.mail_kind` chooses; the stored draft has `kind`, `to`,
`to_name`. The Activity tab names the e-mail, shows whom it goes to, and before an interview says there is nothing
to chase.

### T158 — The interview on the page
Activity: **Interview on / Time / Place or link / Interviewer**, the green line with the countdown and the link to
Prep; Pipeline cards: the 🎤 chip (in N days / send a thank-you / no word — follow up / no date yet), **Prep**,
**Draft thank-you**.

### T159 — Application facts as a first-run blocker (SPEC D-63)
`config.REQUIRED_FACTS` (start, hours, **remote** — a new fact); `today.facts_card` → the orange card on top of
Today until the three are set; Settings marks them "needed" and `#/settings/facts` scrolls there. `pack.fact_asked`:
a short question of a form about a fact is answered with the fact as written (when the AI's answer does not state
it and nothing was ticked in the comment); without the fact: empty, with a `fact_missing` finding that says where
to set it.

### T160 — The form's own questions once; du / Sie (SPEC D-64)
`pack._SAME_AS_STANDARD`: a standard question the form asks itself is left out. `language.form_of_address`;
`<address>du</address>` in the letter's, the answers' and the follow-up's prompt; `letters.du_greeting` ("Liebes Team
von <company without legal form>,") replaces a formal or rejected greeting; the standard questions in du.

### T161 — Subject lines without the gender suffix
`letterpdf.subject_title` (":in", "*in", "/in", "_innen", "(gn)", on top of "(m/w/d)", "(all genders)") — the
letter's subject, the follow-up's fallback subject and the subject the AI wrote.

### T162 — Per cent as the language writes it (SPEC D-65)
`language.percent_style`: "50 %" (de) / "50%" (en) — `cv.render._Printed.text` (tex and `printed_text`), the
letter's paragraphs, an answer. The stored draft keeps the AI's text.

### T163 — The weekly pick: where the user already is, and stale postings (SPEC D-66)
`weekly_pick`: a company with an application (any status) or a ready pack under another lead is skipped;
`posting.facts.start_day` → `posting_facts.start_date` ("zum 1. Juli 2026", "ab 01.03.2027", "Beginn ab Oktober
2026", "starting July 1, 2026", "as of March 2027"; not after "bis" / "by" / "seit" / "gegründet"; backfilled at
start); a start date in the past ranks after everything that is not stale and says so.

### T164 — The five stay the week's five; "Next up"; AI / ML by the job's own words (SPEC D-66)
`app_state.best5_pick`; items carry `state` (`open` / `ready` / `sent`); a hidden, gone or closed one gives its
place to the next; `next5` (five more, not while "Start here" is shown); "Prepare" counts the open ones;
`_job_focus`: the title, else the posting — a label only for data / business. Tests: `tests/test_weekly_pick.py`.

### T165 — Required documents in the Apply checklist (SPEC D-67)
`posting.documents.required_documents` (ten kinds, "none needed" recognised, the sentence that says it);
`apply_checklist` → `documents` (`auto` for the CV and the letter — done when saved; the rest ticked by the user,
`tick_document`, kept in `lead_people.documents`); `PUT /leads/{id}/documents`.

### T166 — Contacts per application (SPEC D-67)
`contacts.extract_contacts` (a person's name after a contact word, their address and LinkedIn profile nearby; a
shared address as its own contact; never the data-protection address), `clean_contacts`, `people_view`,
`people_search` (two LinkedIn people-search links — URLs only); `PUT /leads/{id}/contacts`; the follow-up is
addressed to the first person, the thank-you to the interviewer; "Open in your mail app" when there is an address.

### T167 — Minor
One `letter_saved` / `answers_saved` timeline entry per saved text (the letter goes along with "Save CV" and was
then saved again); `reply_rates`: a row `no_cv` for applications the app made no CV for. Titles of the bank in a
German CV: not translated and not flagged — IDEAS #163.

### T168 — Bank hygiene (SPEC D-68)
`bankhygiene.bank_report` (`profile.read_bank`): numbers two or more bullets state, pairs of bullets with ≥ 70 % of
their words in common — with the numbers in which they differ; declared wordings of one point left out.
`GET /bank/hygiene`; the CVs page shows it. Read-only: a test compares the bytes of `master_cv.tex`.

### T169 — Friday's review
`today.weekly_review` (Friday to Sunday): sent beside the goal, this week's answers, the reply rates, open
follow-ups, interviews ahead, next week's five.

### T170 — The harness can not hang
`dialog.confirmDialog` replaces the three `window.confirm` calls ("Prepare", "Replace the letter?" twice);
`scripts/_chrome.py` dismisses and records a native dialog (`chrome.dialogs`) and keeps the id of its own call;
`clock.clock_from_env` — `JOBHUNT_NOW` for scripted sessions (`Server(now=…)`).

### T171 — The pipeline on a phone
≤ 820 px: one column at a time, chosen with tabs that carry the counts; Interview first when it has a card, else
Applied, else To apply. No sideways scroll (checked at 390 px by `screenshot.py --i18`).

### T172 — Verification gate
**Build:** full suite (2 699), smoke (all sections; `--i18`: 6 steps against the real process, the clock at a
Friday), screenshots (all sections; `--i18`: 14 pictures, four at 390 px, looked at); two real requests through the
Claude CLI on a temp copy (a du letter with the facts; a thank-you — which found the gender suffix in the AI's
subject, VERIFICATION §21.3); an independent review of the diff — twenty-three findings, two of them high (a
thank-you could state what was "agreed"; the contact string was allowed text), twenty-one fixed test-first (two of them in part;
`tests/test_review18.py`, 70 cases), two recorded as limits (VERIFICATION §21.2, §21.5); USER_GUIDE, SPEC
D-61–D-69, DESIGN, IDEAS #158–#166.

### Built differently from the brief (iteration 18)
- **Thank-you "within 24 h" is by the day**: Today asks on the two days after the interview; the Activity tab
  offers the draft on the interview's day too. Follow-up after an interview: N = 5 days, then weekly.
- **A fact question is not always overwritten with the fact**: an empty answer becomes the fact as written; an
  answer that passed the check stays, with a note (the review: a wrong match must not destroy a real answer).
- **Stale postings rank last and are flagged — not removed.** A deadline in the past still removes a job.
- **A prepared job of the five is "ready" inside the five and not also under "Ready to send"** (a job is listed
  once); with the five put away it is under "Ready to send" again.
- **Contacts are per job, not per application** — they are there before the application is.
- **Titles of the bank in a German CV are neither translated nor flagged** (IDEAS #163 — the owner decides).
- **`JOBHUNT_NOW`** was added so that the scripts can show a Friday; it is not a setting of the app.
- **Weekly review**: answers are counted from status changes of this week; the per-category rates are all-time.

## Iteration 19 — the tester's findings on iteration 18, and the company's own posting for a LinkedIn-only job

An independent tester verified iteration 18 on a copy of the owner's data: eight findings (one medium-high: "Prepare
all" knocked two prepared jobs out of the week's five), then IDEAS #158 as the feature. The strict rule (never an
invented fact) and the tick contract (D-50) stand; nothing here loosens the fact check, and nothing here spends an AI
request.

### T173 — The week's five never change because they were prepared (SPEC D-66, amended)
The owner's five held two Siemens Energy jobs (the second-posting rule, T154); preparing both made each count the
other as "the user is at this company already", both left, and the pick went [390, 1, 383, 104, 72] →
[1, 104, 72, 73, 5]. `today.weekly_pick`: for a pinned job, "another job of the company" is one **outside the five**
(`busy − pinned`); the redundant `also_applied` test is gone (`busy` has every application). A job outside the five —
an application, a pack — still frees the place (review 18's rule stands). `prepare_offer.same_company`: two open jobs
of the five at one company are said in the question before "Prepare" (each gets its own CV, letter and answers).
Tests: `tests/test_iteration19.py` (three cases; the first red with the tester's shape).

### T174 — Sentences of a posting; a document is needed, optional, for later or not needed (SPEC D-67, amended)
`posting.sentences` (new): `spans` / `sentences` — a full stop ends a sentence unless it belongs to an abbreviation
("z.B.", "ggf.", "bzw.", "u.a.", "d.h.", "ca.", "Nr.", "e.g.", "i.e.", …), an initial ("z. B.") or a day ("1. März");
"etc." / "usw." end one when a capital follows; a blank line ends one, a wrapped line does not.
`posting.documents.required_documents`: each row has `status` — `needed`, `optional` ("Anschreiben (optional)", "ggf.
ein Anschreiben", "references if available", "… sind keine Pflicht", "nice to have", "freiwillig"), `later` ("reicht
später", "kannst du nachreichen", "can be handed in later") or `not_needed`; `needed` is true for `needed` only (the
count "still open"). What stands directly with a document is its own; what a plural verb says of a list is said of
each of the list. The checklist shows optional and later rows greyed, tickable, with the label saying which.

### T175 — The start date as postings write it (SPEC D-66)
`posting.facts`: one date grammar (`_DATE`, `_day`) for the card's `start` and the pick's `start_date`: "Start: as of
1 March 2026", "Start: as of March 2027", "Starting date: 01.03.2026", "Start date: as of 01.03.2026", "Start: March
1, 2026", "March 1st, 2026", "per 01.04.2027", "from 1st of March 2027". "ab sofort" / "zum nächstmöglichen Zeitpunkt"
/ "as soon as possible" is `start: "now"`, no date — never stale. "Wir suchen … ab 1. März 2027" is read within its
sentence (`sentences.spans`: "z.B." in between no longer hides it).

### T176 — Names in their own letters; never "Frau <first name>" (SPEC D-67)
`contacts`: a name's letters are every capital and small letter of the Latin scripts ("Frau Özlem Yılmaz | Recruiting",
"Łukasz Żółkowski", "Søren Ångström", "Çağla Öztürk-Şahin"); particles belong to the family name ("Jana van der Berg,
Recruiterin", "Herr von der Heide", "María José de la Cruz"). `surname_greeting`: a greeting that has a title and the
first name of the person named ("Sehr geehrte Frau Özlem,") gets the family name ("… Frau Yılmaz,") — in the letter
(the posting's contacts) and the e-mails (the contact); "Liebe Özlem," and the whole name stay.

### T177 — The thank-you has the interviewer's address; nothing to send before an interview (SPEC D-62)
`contacts.match_contact`: the interviewer typed on the Activity tab ("Frau Weber", "Jana Weber", "Dr. Weber") is the
one contact with that family name and no other first name → `to` is their address and "Open in your mail app" is
there; nobody's address is guessed (two Webers, another first name: none). `api.docs.mail_kind`: an application in
the interview stage whose interview is ahead — or has no date — is `before`: `POST /follow-up` answers 409
`nothing_to_send`, as the page says. An explicit `kind` is still the user's choice (D-62).

### T178 — From the interview on there is no follow-up date
`applications.apply_checklist`: the step "Follow-up date set" belongs to `to-apply` / `applied`; the Activity form
hides "Follow up on" for the stages after (and does not send it).

### T179 — The calendar file: Berlin time, a time zone, reminders a calendar shows
`ics`: a timed interview is `DTSTART;TZID=Europe/Berlin:…` with a `VTIMEZONE` (CET / CEST, the last Sundays of March
and October) before the events — only when a time needs it; alarms: the day before and 30 minutes before; an
interview without a time: 09:00 the day before (`-PT15H`, as for a deadline). Tests read the file back with the
`icalendar` parser (a dev dependency) and compare the file's rules with the tz database for seven moments.

### T180 — Today, small things
"Start here" (the first day): no company the user is at already (an application, a pack that waits) and each company
once — its best lead. The note "Your shortlist finished" is said on the day and the two after (`finished_note(today)`;
"Seen" is only there when leads are new). Fewer than five rows under "This week's best 5" say why (`short`: a job of
the five is shown further up — which, and where; or no other lead qualifies).

### T181 — One form of address per document; dates as the language writes them (SPEC D-64, D-70)
`language.address_mix` / `letters.address_findings`: in a German letter, answer or e-mail that speaks "du", a sentence
with "Sie / Ihnen / Ihr" (with a capital, inside a sentence) gets a yellow note — and "du / dein / euch" in a formal
one. The sentence is kept: style, not a fact. `language.natural_dates`: "2026-12-03" is printed "3. Dezember 2026" /
"3 December 2026" (letter, answers, e-mail text and subject — at print time, after the fact check); the five prompts
say so. Found in the prompts: the status e-mail's said "A German e-mail is formal" although `<address>du</address>`
was passed — it now says "unless <address> says du".

### T182 — Where the posting and the facts disagree (SPEC D-63)
`posting.conflicts.fact_conflicts` → `apply_checklist(...).conflicts`: the posting's start is before the day the
user's facts say (or it wants a start right away and theirs is more than a month off); the hours a week of the two
do not overlap. One line each above the documents, with the link to Settings. A hint: nothing is changed or hidden.

### T183 — The company's own posting for a LinkedIn-only job (IDEAS #158; SPEC D-71)
139 of the owner's 475 leads (100 companies) have no link but LinkedIn's, which is never read.
- **`careers`** (new, deterministic, no AI): `slug_variants` (the name in one word, with hyphens, with its legal form,
  without "Group"), seven boards with their documented public listing (`PROVIDERS`: Personio `/xml`, join.com's
  company page, Ashby's posting API, Greenhouse's boards API, SmartRecruiters' postings, Lever's postings, Recruitee's
  offers), `parse_offers` (patterns and JSON — never an XML parser), `candidates` (title words either way, the city,
  student / senior; at most three), `search` (a known board alone — else by name until one lists the job; robots.txt
  first; a day's cache; a site that does not answer is not remembered), `seed_sources` (from the leads' links, at
  every import), `remember_source`, `offer_text`.
- **`posting.fetch.fetch_page`** — the guard's second door (`_download` is shared with `fetch_posting`): any status
  is an answer, 5 s; `_checked` refuses LinkedIn — also behind a redirect.
- **Store** (migration 13): `company_sources`, `lead_links` (the job's page at the company — the lists own
  `leads.platforms`; shown as the lead's first link "Company site"), `web_cache`.
- **Routes** (`api.careers`): `GET /leads/{id}/company-posting` (memory only), `POST …/search` (the click), `POST
  …/choose` ("this is the job": the link, the company's source, the posting through the lead's links — else the
  listing's description, else `problem`), `PUT …/source` (a pasted careers page), `POST /today/best5/company-postings`.
- **Page**: the panel "The company's own posting" on the Posting tab; the button in the week's five with one
  confirmation and a window of results.
Tests: `tests/test_careers.py` (72 cases) on recorded listings (`tests/fixtures/ats`, `SOURCES.txt`) — no test uses
the network.

### T184 — Verification gate
**Build:** full suite (2 918), smoke (all eight sections; `--i19`: 4 steps against the real process), screenshots (all
sections; `--i19`: 12 pictures, four at 390 px, looked at); two real requests through the Claude CLI on a temp copy
and the two named companies through the app's own code against the real boards (VERIFICATION §22.3); an independent
review of the diff — fifteen findings, two of them high (a greeting rewritten with the company's name; LinkedIn
requested behind a trailing dot), all fifteen and four of its suspicions fixed test-first (`tests/test_review19.py`),
three recorded as limits (VERIFICATION §22.2, §22.5); USER_GUIDE, SPEC D-70–D-72, DESIGN, IDEAS #158 done, #167–#174.

### Built differently from the brief (iteration 19)
- **A sent sibling does not move its sibling out either** — the brief names preparation; the same loop ran when one of
  the two was marked applied. Only a job outside the five frees a place.
- **"Says so" is a sentence in the question before "Prepare"** — both jobs are still prepared when the user confirms;
  there is no per-job choice in that window (one can prepare a job from its own page).
- **"References are welcome" stays "needed"** (an existing test of iteration 18 says so); "(optional)", "ggf.", "if
  available", "keine Pflicht", "nice to have", "freiwillig" are optional.
- **"Start here" shows a company once** (the brief: "dedupes") — the test of iteration 17 that expected two jobs of
  one company there was changed; hiding the first brings the second.
- **du / Sie is a yellow note, not a repair request** — a second request would spend AI for style; the user rewords.
- **An ISO date is rewritten at print time** as well as asked for in the prompts — the fake provider and a real model
  both write ISO now and then. A fact typed in Settings is printed as typed.
- **The calendar keeps the reminder of the day before** for a timed interview and adds the one 30 minutes before.
- **"One GET per host"** is kept literally: on the hosts that serve every company (Ashby, Greenhouse, Lever,
  SmartRecruiters, join.com) one name is tried; the further spellings are tried where the name is the host (Personio:
  three, Recruitee: two). Each host's robots.txt is one more request, once a day. A company nobody lists costs up
  to 9 listings + 9 robots.txt the first time.
- **A guessed board is not the company's source until the user confirms a job there** — a name can be another
  company's (moss.jobs.personio.de exists and forbids robots; join.com/companies/moss is somebody's empty page).
- **"Possibly gone" is said for a known board** (from the leads, confirmed, pasted) that does not list the job — for a
  guessed one the app says that no board lists it and asks for the careers page.
- **Seeding covers little of the owner's data**: 15 of the 100 LinkedIn-only companies have another lead with a
  readable link, 6 of them one that is the company's own (2 boards, 4 sites) — the rest are job portals. The search by
  name is what finds postings.
- **The hit rate over the network was not measured** — the brief allows a handful of requests; the two named
  companies were run for real (VERIFICATION §22.3).

## T185 — Fact check switch, off by default (30 Nov 2026, the user's request in chat)
The user asked to remove the "never invent CV facts" constraints. `jobhunt/factcheck.py` + Settings → Fact check
(`fact_check`, default **off**). Off: guard errors are notes (nothing reverted or removed), every sentence the user
writes counts as theirs (no tick needed), the Projects / Add-to-bank word check blocks nothing, LinkedIn skills
outside the bank are kept, the AI prompts say the check is off. On: the old behaviour (D-34…D-50). Tests run with
it on (conftest) except tests/test_factcheck_off.py; smoke sections switch it on, `smoke.py --factcheck` checks off.

## T186 — Archive a job with a reason (1 Dec 2026, the user's request)
"Hide" became **Archive**: on a job card and in the job's header, a dialog asks why — No longer available / Not for me /
Other reason — with an optional note (migration 14: `archive_reason`, `archive_note`, `archived_on`; `hidden` is the
archived flag, so Today, the five and the lists leave it out as before). Jobs → "🗄 Archived (n)" shows only archived
jobs with their reason and day; Restore brings one back and clears the reason. Nothing is deleted. tests/test_archive.py.

## T188 — The archive button shows its state (1 Dec 2026, the user's idea)
One button per job: "Archive", or amber "🗄 Archived · <reason>" (on a card "🗄 Archived", reason in the tooltip) that
reads "↩ Restore" on hover and restores on click. The change shows in place — button, faded card, the "Archived (n)"
count — without re-rendering; the card leaves the list the next time it is opened, so a misclick is undone where it happened.

## T189 — The archive button in the app's own colours (done)
User: "the button does not align with the theme and colors of the design". The amber #f0b442 outline + bold + emoji was a colour the app uses nowhere. Archived now uses the warm tint of the "listed"/warning chips (#ffb86b18 fill, #ffcf9a text, faint border — the .btn.done recipe), normal weight, no emoji; hover "↩ Restore" looks like any plain button. In the job header it has the ✕ button's shape (32 px, panel fill, no border).

## T190 — No fact rules at all: the AI writes the best CV (done)
User (1 Dec 2026): "please delete all these rule that are strict or these fact check, the main idea is to help the job seeker to create the best cv". Supersedes the setting of T185 (SPEC D-73):
- `factcheck.strict()` is always False in the app (no setting; the Settings "Fact check" panel and the strict-names switch are gone). Only tests (`force`) and the smoke harness (`JOBHUNT_TEST_STRICT_FACTS=1`) turn it on.
- The CV prompt uses `OPEN_RULES`: rules 1–3 ("only the bank", "never add facts", "keep the meaning") and 12–13 (ticks, not_done for missing facts) replaced by "the strongest possible CV": reword and strengthen freely, everything the candidate writes is true, carry out every request; `not_done` only for what is truly impossible. Every other AI prompt starts with the OPEN goal paragraph.
- The guards no longer report fact rules (`factcheck.FACT_RULES`: number, term, seniority, new-capitalised, attribution, experience, comment-fact, drift, contact) — no reverts, no notes. Format, length and layout checks stay.
- A bullet from the comment is accepted with only the structural checks (entry exists, one line); no tick needed.
- The "I did this" tick boxes are hidden; "Fact check" tabs are now "Checks".

## T191 — "📬 Fetch new jobs": job alerts of LinkedIn, Indeed and Glassdoor on a click (done)
User (5 Dec 2026): a button in the app that fetches the new jobs from the alerts and adds them to the dashboard, newest first; no cloud task. No AI (the cards are parsed deterministically).
- `jobhunt/mailalerts/`: `imap.py` reads Gmail over IMAP — EXAMINE (read-only) of "All Mail", BODY.PEEK, only the alert senders, SINCE the last fetch − 2 days (first: 30 days); `parse.py` LinkedIn (plain text) and Indeed / Glassdoor (HTML cards, job id from `jk=` / `jl=` / `jobListingId=`), only clean job links kept (no login tokens); `leadlist.py` writes `alerts/seen.json` + `application_cvs/job_leads_alerts.md` in the format of the repo's `alerts/ingest.py` (Berlin / remote, student roles; one job of two sites = one row with both links); `service.py` remembers the Message-IDs read (~/.jobhunt/alerts_state.json, 0600), then runs the lead import.
- Login: Gmail address (config) + Google app password (Keychain, else config 0600 — `secrets.gmail_passwords`), checked on connect; never sent back or logged.
- API: GET /api/alerts, PUT/DELETE /api/alerts/account, POST /api/alerts/fetch. UI: "📬 Fetch new jobs" in the top bar (connect dialog when not connected), "✦ new" on the jobs it added, list switched to "Newest first"; Settings → Job alerts card.
- To check against the first real Indeed and Glassdoor alert e-mails (their HTML is parsed by card heuristics; an alert that yields no job is reported as "could not be read").

## T192 — Fetch new jobs opens only the Gmail label "Job Alerts" (done)
User (5 Dec 2026): "for safety reasons, make it only search the Job Alerts". `imap._alerts_folder` selects the label "Job Alerts" (EXAMINE, read-only) and nothing else — never the inbox or "All Mail"; without that label nothing is read and the user is told to create the Gmail filter. The sender search stays inside the label as a second guard.

## T196 — "Use in this CV" can replace a project (done)
Found in the user's data (6 Dec 2026, lead 584): a planned project was added to the CV; in the project chat the user wrote that this idea brings no value and asked for another one instead — the new project was added and the rejected one stayed.
- `RunService.add_bullets(…, replace_entries=[entry ids])`: those project entries leave the CV in the same step (never education / work, never the bank); `outcome.applied`: “Replaced “A” with “B” … “A” stays in your bullet bank; no AI request.”
- `POST /projects/drafts/{id}/use {version_id, replaces?}`: a list = exactly those; `[]` = next to them; left out = the draft's `rejects` that this CV prints.
- `rejects` of a draft (`projects.rejected_projects`, deterministic): the bank's projects that “You said” turns down — a sentence names the project by two words of its title, and that sentence or its neighbour says no / instead / another / better / replace. A default for the button, never a silent guess: the UI always sends `replaces`.
- UI (Projects for this job, a written project): “Use in this CV (vN), replacing “A”” is the main button when the chat turned A down, with “Add next to it instead”; “…or in the place of:” offers every other project of the CV. A project that is in the CV says so instead of offering the button again. tests/test_replace_project.py.

## T197 — A full page: planned projects go first, real content is never cut for a plan (withdrawn by T199)
Lead 584: to fit projects that say “Planned … not yet built”, a built project, two lines of the working-student job and a line of the degree were dropped, and the note said only “2 other bullets were dropped”.
- `profile.planned(entry)`: a project whose header says “(Planned)” / “geplant” or one of whose bullets says “not yet built”. Version view: `project_entries[].planned` (the chip says “· planned”).
- `_tighten_once` (AI runs and “Use in this CV”): a bullet of a planned project goes before any real bullet, whatever its priority.
- “Use in this CV” of a project that is itself planned costs no real bullet: other planned bullets go first, then its own last bullets (“Only 1 of the 2 bullets of “B” fit on the page — left out: “…”. … nothing else was cut”); when not even one bullet fits: `409 cannot_fit` (`PlanDoesNotFit`) naming the bullet it would have cost and pointing to “in the place of”. A built project makes room as before (lowest priority first).
- `outcome.applied` names what went: “Dropped to keep the CV on one page: “first words …” (entry)”. tests/test_drop_priority.py.
- Not done: a version made by replace / remove does not put back what an earlier step dropped for the project that left (regenerate does).

## T198 — No stale "no project could be added" note (done)
Lead 584: v5 and v6 (made by “Use in this CV”) still carried the run's note “Projects for this job … none could be added to the CV truthfully”. The filter looked for `kind == "bank"`; the AI had said `other`. `projects.project_note` recognises the note by what it says; a version that adds a project drops it (other notes stay; taking a project out does not drop it), and the note gets its “Projects for this job…” button. tests/test_stale_project_note.py.

## T199 — Nothing is cut to fit a page (done)
Lead 584, runs 23/24: the user pasted two bullets of a planned project and asked for exactly them; the AI filled the page, it overflowed, and T197's planned-first Tighten dropped the bullet the user had asked for — and the run's result did not name it.
- The Tighten loop is gone from `generate_cv`, `add_bullets` (use / replace) and `relayout`; `_tighten_once`, `CannotFitOnePage`, `PlanDoesNotFit`, `MAX_FIT_ROUNDS` and every `409 cannot_fit` with them. tests/test_drop_priority.py is deleted; the Tighten tests of test_pipeline.py now say that nothing is cut.
- `outcome.pages`; a version longer than a page says so in `outcome.applied`; the CV tab shows “2 pages” and **Make it fit on one page** (`POST /cv-versions/{id}/fit`, one AI request = a revision with `FIT_REQUEST`).
- Every AI revision names what it took out or shortened against the version it revised (`runs._since`).
- Prompt rule 6: aim for one page; the app cuts nothing, so what the candidate asks for by name is always in. tests/test_no_cutting.py.

## T200 — The AI can build the CV the comment asks for (done)
Lead 584: “separate these into two independent projects” was answered with “Project headings come from the bank”.
- `CvDraft.cv_entries` (`CvEntry`): entries a CV has of its own (`cv-<slug>`) and headings it prints for Bank entries; CV-local bullets `<entry>#cv-<hash>`. `Profile.with_cv(draft)` overlays them (origin "cv"); `RunService._profile_of`, the version view, coverage and CV prep use it.
- `cv.local.localise`: ids for what the AI made; ids are stable through later revisions. `normalise_free` (the app's path): the draft as built — no restoring of entries, no forced order, no variant swap; an empty summary or skills list removes that section; skills may get a keyword. The strict `normalise` stays for the tests that force the fact check.
- Prompt (open rules 1, 4, 8, 12): structure is the candidate's; `cv_entries` is how an entry is made or re-titled; a revision starts from `<previous_draft>` “with everything they changed by hand”.
- Render: no summary section when the summary is empty; a degree or job without bullets is a heading. tests/test_free_cv.py (the lead-584 comment → exactly two project entries, one bullet each, two pages, nothing dropped, bank untouched).

## T201 — Edit this CV by hand (done)
- `cv.edit.apply_edit` (pure) + `RunService.edit` + `POST /cv-versions/{id}/edit`: delete a bullet / entry / section, rewrite a bullet or the summary, rename a heading, add a bullet or an entry (also in a new section), move a bullet or an entry. A new version each time, no AI request, bank untouched. T195's `entries/remove` route and `remove_entry` are folded into it (the ✕ chip calls `delete_entry`; a degree or a job can be deleted too).
- “Save to bank”: a bullet of a Bank entry through the existing Add-to-bank dialog; a CV-local project through `POST /cv-versions/{id}/entries/bank` (`bank.add_entry`).
- UI: `views/editcv.js`, the panel “Edit this CV”. Checked in headless Chrome against a throwaway server (add / edit / rename / move / delete entry / new section / delete section / 2 pages → Make it fit). tests/test_edit_cv.py.
- Not done: editing skill items by hand; saving a CV-local degree or job to the bank; after “Save to bank” the CV keeps its own ids (the editor shows it as saved by text / title).

## T202 — The static lead lists are retired (done)
User (6 Dec 2026): `job_leads.md` and `job_leads_remote.md` were filled once by a manual search (28 Nov 2026) and are never updated — stop importing them.
- `importer.LIST_FILES` = `job_leads_app.md` + `job_leads_alerts.md` (and `tracker.md`, as before); the two retired files are `RETIRED_FILES` — never read, never written, not deleted.
- Their leads stay: a lead with an origin in a list the import does not read keeps that origin and what that list gave it — curated fit, label, links, dates — where it precedes the lists read now (`_keep_unread`; `Store.imported_lead`), and is never marked gone, also when it leaves the alerts (`Store.mark_gone(keep=…)`). A row added to a retired file is no lead; a row removed there closes nothing.
- "Fetch new jobs" no longer opens the two files to mark an alert `in lists` (`leadlist.known_keys` is gone; rows that have the mark keep it).
- Sync reports `alerts` only. The Berlin / Remote filters are places, not lists — unchanged.
- Tests start where the user is: `tests/legacy.py` (`import_every_list`, through `import_all(lists=…)`) puts the leads of all four fixture lists in the store before the app starts (conftest `paths`; `scripts/_harness.py` does the same for smoke / screenshots). tests/test_importer.py (the five T202 tests), test_sync.py.

## T203 — StepStone job alerts in "Fetch new jobs" (done)
User (6 Dec 2026): add the StepStone alert e-mails (`info@jobagent.stepstone.de`) the way of T191 / T192. Their cards link through personal click-tracking links (`https://click.stepstone.de/f/a/…`) that name no job.
- `parse.parse_stepstone` (pure): the cards of the user's matches — title, company, place, click link (`AlertJob.link`, no `url` / `key` yet). Text part first (title line, link line, company, place; it cuts long titles later than the HTML), HTML part otherwise (a click link with a text, then two texts; the logo link has none). Everything from "Andere Bewerber interessierten sich auch für diese Jobs", "Weitere passende Jobs anzeigen", "E-Mail-Einstellungen", "abbestellen" or the footer on is no card; and whatever the layout becomes, a link whose text says unsubscribe / abmelden / Einstellungen / pausieren / löschen is never a card. A cut title ends in "…".
- `mailalerts/stepstone.py`: `resolve_click(link, get=…)` — one GET, redirects not followed, only `https://click.stepstone.de`, the posting fetcher's SSRF-safe client, 8 s, no cookies, body not read; `job_id_of(Location)` takes the number of `/stellenangebote--…-<id>-inline.html` from `returnUrl` (host stepstone.de). The Location's `magicLink` login token and the click link are never followed, stored, logged or put in an error. Job: `https://www.stepstone.de/stellenangebote----<id>-inline.html`, key `ss:<id>`, label "StepStone alert". The HTTP library logs every request address at INFO (the app's log level): a filter on its loggers drops any record with a click link or `magicLink`.
- `service._stepstone_jobs`: a request only for a card the list would keep (`leadlist.wanted`: Berlin area / remote Germany, student titles) whose job the list does not have from StepStone yet (same company and title — a later mail repeats a job under a new link), once per fetch; at most `MAX_RESOLVE` = 25 — cards beyond wait: their mail is not marked read and the next fetch looks as far back. A card that does not resolve is skipped, counted and not asked again (`alerts_state.json` keeps its company and title, never the link). Result: `stepstone: {resolved, unresolved, waiting}`; the toast says both.
- `imap.SENDERS` + `jobagent.stepstone.de` (inside the label "Job Alerts" only, as T192). `Deps.resolve_alert_link` (none with `JOBHUNT_NO_FETCH`; the tests' default asks nothing).
- UI: the button, the connect dialog and the Settings card name StepStone, say that its sender must be added to the Gmail filter of "Job Alerts", and what is asked of StepStone. USER_GUIDE: "New jobs from your alert e-mails". tests/test_mailalerts.py — synthetic mail (invented tokens and names).
- Not done: the full title of a cut one (the posting has it); a real request was not made by the tests or by this ticket — the answer's shape is the one seen on 30 Nov 2026 (docs: 302 + `returnUrl`).

## T204 — the LinkedIn profile kit is removed (done)
User (10 Dec 2026): remove the LinkedIn tab completely for now.
- Gone: the sidebar tab and its view (`web/js/views/linkedin.js`, its CSS), `GET/POST /api/linkedin` (`api/linkedin.py`), `jobhunt/linkedin.py`, the fake provider's `linkedin_kit` task, `tests/test_linkedin.py`, the T149 kit tests of `test_iteration17.py`, and the kit steps of `scripts/smoke.py` / `scripts/screenshot.py`. README, USER_GUIDE and SPEC D-24 (retired) say so.
- Kept: `guard.misattributed` (the comment facts use it; its test moved to `test_guard_experience.py`). Kits stored before (`state` keys `linkedin_kit:en|de`) are left in the database, unread. Everything else named LinkedIn — alert e-mails, the company's own posting of a LinkedIn-only job, contacts' profile links, CV link labels, never reading linkedin.com — is unchanged.

## T206 — link texts of Settings set after a CV was made: Apply prints them (done)
User (15 Dec 2026): link texts set in Settings (LinkedIn / Github) showed in a CV's "Header & section titles" panel as "Settings", but the CV still printed the addresses, and Apply answered "Nothing would change".
- A version's file is made once: a default of Settings saved later is not in it. `RunService.relayout` now refuses only when the CV it renders is the stored one (`tex` compared), not when this CV's own layout is unchanged.
- `GET /cv-versions/{id}`: every link of `layout_view` carries `printed` — the text the version's file prints for it. The panel says "This CV still prints … — Apply prints …" under such a link, and its summary counts them.
- tests/test_api_layout_bank.py (`test_apply_prints_a_default_of_settings_set_after_the_cv_was_made`).

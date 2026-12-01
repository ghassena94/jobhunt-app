# Branches and history

How this repository is organised, and a map of the history built so far.

## Branch model

| Branch | Role | Who writes to it |
|---|---|---|
| `master` | **Stable.** Every commit here works: tests pass and the smoke gate is green. | Only merges from `develop` (a release) or a `hotfix/*` |
| `develop` | **Integration / dev environment**, directly under `master`. New work lands here first. | Merges from `feature/*`, `fix/*`, `docs/*` |
| `feature/<slug>` | One feature or iteration in progress, branched from `develop` | You |
| `fix/<slug>` | A bug fix, branched from `develop` | You |
| `hotfix/<slug>` | An urgent fix for `master`, merged into **both** `master` and `develop` | You |
| `docs/<slug>` | Documentation only | You |

```
master   ──●───────────────────●──────────  (releases)
            \                 /
develop      ●───●─────●─────●─────────────  (integration)
                  \   /
feature/xyz        ●─●
```

### Day-to-day workflow

```bash
git switch develop && git pull
git switch -c feature/i20-<short-name>       # one branch per iteration or feature
# … commit, using ticket ids in messages: "T187: …"
git push -u origin feature/i20-<short-name>
gh pr create --base develop                  # review, then merge into develop

# release: once develop is green (tests + smoke)
gh pr create --base master --head develop --title "Release: iteration 20"
```

Naming: `feature/iNN-<what-it-delivers>` for an iteration, `feature/tNNN-<slug>` for a single ticket.
Commit messages start with the ticket id (`T187: …`), `Fix:`, `Docs:` or `Review:`, as before.

### Never commit secrets

`.env`, `data/` (the local database, CVs, tokens) and build output are in `.gitignore`. API keys and the Git
token of the CV workspace live in the macOS Keychain or the environment, never in the repository. Test files
use obviously fake values (`sk-ant-api03-TESTKEY…`, `olp_…Token…`); keep it that way.

## History map

Until 1 Dec 2026 all work was committed straight onto `master` as one linear history. To make that history
navigable, each iteration got a `feature/*` branch that points at the **last commit of that iteration**.
These branches are already merged into `master` and `develop`. They are labels for browsing and comparing,
not branches to keep working on.

To see exactly what an iteration changed:

```bash
git log --oneline <previous-branch>..<branch>      # its commits
git diff --stat <previous-branch> <branch>         # its files
```

| Branch | Scope | Commits | What it delivered |
|---|---|---:|---|
| `feature/i00-mvp-cv-pipeline` | MVP (T01–T15) | 20 | Skeleton, store and lead import, Jobs UI, rich-text profile parser, LaTeX renderer/compiler, AI seam, fact-guard, CV pipeline and studio, Settings + Anthropic / Claude CLI adapters, save to applications, smoke & screenshot gate |
| `feature/i01-postings-letters-pipeline` | Enhancements (T16–T28) + review 1 | 24 | Posting fetch, fit analysis & keyword coverage, pipeline kanban, sync panel, German CV, cover letter, interview prep, apply checklist, posting from the browser, bank variants; first whole-codebase review and its fixes |
| `feature/i02-applying-this-week` | Iteration 2 (T29–T33) | 10 | Length budget per language, rationale, deadline reminder, auto-analyse saved jobs, apply pack |
| `feature/i03-week-in-one-place` | Iteration 3 (T34–T39) | 11 | Application facts, guard for experience/seniority claims, Today view, calendar file, shortlist packs, repost detection |
| `feature/i04-reliability-and-trust` | Iteration 4 (T40–T49) | 15 | ATS readability check, restart-safe queue, freshness, ask before applying twice, one clock, posting package, thin routers, first-run card |
| `feature/i05-safe-for-real-use` | Iteration 5 (T50–T56) + review 2 | 29 | No AI call after restart without a click, margin overflow, German word forms, user guide; independent review 2 (CSP, DNS-rebinding, key masking …) |
| `feature/i06-free-text-check-ai-budget` | Iteration 6 (T57–T62) | 8 | Review 3 of free text, DE↔EN keywords, daily AI budget, strict company names setting |
| `feature/i07-one-language-per-application` | Iteration 7 (T63–T68) | 9 | One language rule, no true sentence lost in letters, translated phrases, 'Use this keyword' |
| `feature/i08-ready-to-upload-files` | Iteration 8 (T69–T74) + review 3b | 19 | Letter PDF in CV design, letter follows its CV, prep advice, printed-CV keyword coverage, restore removed sentences |
| `feature/i09-strict-not-paranoid` | Iteration 9 (T75–T80) | 9 | False-positive audit on the real bank, letter margin warning, referral check, Show in Finder, LinkedIn profile kit |
| `feature/i10-first-real-session` | Iteration 10 (T81–T88) | 12 | UX walkthrough fixes: fresh drawer state, no unasked requests, guided next steps, Today on day one, honest Settings |
| `feature/i11-connect-overleaf-cv` | Iteration 11 (T89–T98) | 12 | CV workspace seam (Overleaf / GitHub / folder), Keychain token, read any CV, propose a bullet bank, connect wizard |
| `feature/i12-comment-carried-out` | Iteration 12 (T99–T107) + review | 8 | Layout requests the app applies, 'Add to my bullet bank', not-done box, comments explained |
| `feature/i13-projects-for-this-job` | Iteration 13 (T108–T115) + review | 10 | Project ideas for a posting's gaps, new bank entries, projects panel |
| `feature/i14-prep-and-follow-ups` | Iteration 14 (T116–T124) + review | 12 | Comment facts need a statement of doing, language requests, duplicate facts, prep per CV version, follow-up tracking |
| `feature/i15-idea-todos-best-five` | Iteration 15 (T125–T134) + review | 11 | Plans are not facts, refused languages, follow-up timing, ideas as to-dos, the week's best five |
| `feature/i16-user-tick-replaces-patterns` | Iteration 16 (T135–T142) + review | 8 | 'I did this' tick decides facts, language in other words, 'Prepare all five' |
| `feature/i17-tick-fixes-today-twins` | Iteration 17 (T143–T155) + review | 11 | Split contract for ticks, PDFs never pulled away, jobs without postings, one job from two sources |
| `feature/i18-interview-stage` | Iteration 18 (T156–T172) + review | 7 | Interview stage, application facts until complete, documents a posting asks for |
| `feature/i19-company-own-posting` | Iteration 19 (T173–T184) + review | 17 | Stable best five, posting sentences, start dates, names with particles, timezone-correct calendar, company's own posting for LinkedIn-only leads |
| `feature/t185-t186-factcheck-setting-and-archive` | T185–T186 | 2 | Fact check as a setting (off by default); archive a job with a reason, Archived view, Restore |

The detailed tickets are in [`TICKETS.md`](TICKETS.md), the reviews in [`REVIEW.md`](REVIEW.md), and what was
verified in [`VERIFICATION.md`](VERIFICATION.md). [`PENDING_REVIEW_I19.md`](PENDING_REVIEW_I19.md) lists the review
findings that are still open, as input for the next iteration.

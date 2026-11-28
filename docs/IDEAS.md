# Ideas backlog — making job hunting better

Living list, added to on every improvement loop. Priority: P1 (next), P2 (soon), P3 (later). Status: idea → ticket → done.

| # | Idea | Why it helps | Priority | Status |
|---|---|---|---|---|
| 1 | **Fit score per job** from the posting text vs. master CV (skills overlap, must-haves missing, language requirement) | Spend applications on jobs you can actually win; explains *why* a job is high fit | P1 | done T17 |
| 2 | **"Apply pack"**: tailored CV + short cover letter + 3 answers to typical form questions, generated together | Most portals ask the same questions; one click instead of 20 minutes | P1 | idea |
| 3 | **Follow-up reminders**: applied 7 days ago with no answer → nudge with a polite follow-up draft | Follow-ups measurably raise reply rates; easy to forget | P2 | reminder done T18 · draft → T25 |
| 4 | **Posting snapshot**: save the posting text when you apply (postings vanish, needed for interview prep) | Interviews come weeks later; the ad is gone by then | P1 | done T13/T16 (job.md keeps the posting) |
| 5 | **Interview prep sheet** per application: company summary, likely questions from the posting, STAR stories mapped from master CV bullets | Turns the CV facts into ready answers | P2 | ticket T22 |
| 6 | **Rejection learning**: tag rejections (Gmail label "ABSAGE" already exists) and show which categories/fit levels convert | Data-driven targeting after ~20 applications | P3 | idea |
| 7 | **Duplicate & repost detection** across platforms (same company+role reposted = still hiring / urgent) | Reposts are a strong signal; avoids double applications | P2 | idea |
| 8 | **Weekly digest**: top 10 new high-fit jobs + pipeline status | One calm overview instead of scattered alerts | P3 | idea |
| 9 | **Company card**: size, funding/stage, Kununu/Glassdoor score, tech stack, Berlin office, who else from TU Berlin works there (LinkedIn alerts already show "Studienkolleg:innen") | Better targeting + warm intro paths; feeds cover letter and interview prep | P2 | idea |
| 11 | **Bullet impact scoring**: rank bank bullets by evidence strength (has a metric, names a tool from the posting, recency) and show "weakest bullet" hints so the bank itself improves over time | CVs are only as good as the bank; tells you which achievements to quantify next | P2 | idea |
| 12 | **One-click "Apply" checklist** per job: CV saved → cover letter → portal link opened → mark applied → follow-up date set | Removes friction and forgotten steps at the moment of applying | P1 | ticket T25 |
| 10 | **Hourly-rate & hours extraction** from postings (€/h, 15–20 h, start date, duration) shown as chips + filter | Working-student constraints (≤20 h) are hard filters; pay comparison | P2 | hours check done T16 · chips → T28 |
| 13 | **Posting from the browser**: clipboard button + bookmarklet that hands the page you are reading to the app | Most leads are LinkedIn links, which the app must not fetch; pasting is the bottleneck of every CV | P1 | ticket T26 |
| 14 | **"Use this keyword"**: in the Keywords tab, click a keyword that is in the bank but not in the CV → it is added to the feedback box ("work in: Docker") | Turns keyword coverage into one click instead of typing feedback | P2 | idea |
| 15 | **Auto-analyse**: run the fit analysis when a posting is saved for a saved job, and sort Saved by fit score | The score exists (T17) but needs a click per job; saved jobs are the ones worth the tokens | P2 | idea |
| 16 | **Unpublished badge**: sidebar shows "3 files not pushed" from `GET /api/git/status` | Saved CVs that never reach GitHub/Overleaf are easy to forget | P2 | idea |
| 17 | **Variant groups in the bank**: show which bullets count as "the same point", allow explicit markers in `master_cv.tex` | The duplicate-bullet fix relies on word overlap; the owner should see and overrule it | P2 | ticket T27 |
| 18 | **Bilingual keywords**: small DE↔EN synonym table (Datenanalyse ↔ data analytics) for keyword coverage and the guard | German postings currently show every keyword as "not in your bank" | P2 | idea |
| 19 | **Pipeline stats**: applied → interview → offer rates per category and per fit score once there are ~20 applications | Shows which kind of job converts; pairs with idea 6 | P3 | idea |
| 20 | **Language detection → auto CV language**: German posting → offer German CV + German keyword set by default; show "posting is in German" chip | Many Berlin Werkstudent ads are German-only; matching language raises response rate | P2 | idea |
| 21 | **Real-run quality log**: keep a small local log of every real generation (model, tokens/time, guard findings, dropped bullets, user edits after) to spot systematic weaknesses | Turns real usage into evidence for prompt/guard tuning | P3 | idea |

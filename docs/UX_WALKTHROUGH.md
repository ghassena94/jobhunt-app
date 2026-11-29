# UX walkthrough — the first real session (iteration 10)

2026-11-29. `docs/USER_GUIDE.md` was followed literally, section by section, as somebody who has never seen
the app: the real UI in headless Chrome (`scripts/_chrome.py`), a temp data dir and home, a temp **copy** of
the real CV repo (`../cv_auto_edit`, 475 leads, 25 bullets; its own git with a local bare remote, so the push
went nowhere) and the fake provider. §1–§2 were walked on a server with **no** AI connected (a true first
start); §3–§10 on one with the fake provider. Every step was screenshotted and looked at
(`data/screens/walkthrough/NN-*.png`, gitignored). Elements were found by their visible label, as a reader of
the guide finds them — a label the guide names and the page does not have is a finding.

Not exercised: **Test connection** (it is a real AI request), a real fetch of a job page (the harness switches
fetching off), the real GitHub remote, Overleaf.

Severity: **high** = the user is told something false or loses money/time without noticing · **medium** = a
dead end, a detour or a guide/app mismatch that stops a first-time user · **low** = wording, polish.

| # | Sev. | Guide § | Finding | Fixed by |
|---|------|---------|---------|----------|
| W-01 | high | 5, 8 | **The job drawer shows stale state after an action on another tab.** (a) Posting saved (897 characters of German) → CV tab still says *"Language: German — the job title is German (no posting text, or too little to tell)"*. (b) Letter written, PDF made, saved next to the CV → Activity checklist still says *"☐ Cover letter written [Write letter]"* (the API says done; a reload shows it). (c) *"AI: … 1 of 40 AI requests used today"* in the Make CV box lags behind the sidebar counter (2, then 7). | T81 |
| W-02 | high | 5 | **Generate / Apply pack without a posting spends requests without asking.** Apply pack on the Telefónica lead (LinkedIn + Arbeitsagentur links, no posting) made a title-only CV, letter and answers — 3 requests — on one click. The orange note says *"Generate first tries to read it from the job link"*, which is not true for a LinkedIn link (never fetched). | T82 |
| W-03 | medium | 5 | The guide says "1. Posting tab", **Make CV** opens the CV tab; the Posting tab is second. After **Save posting** nothing says what is next — the user has to know to click "CV". | T83 |
| W-04 | medium | 4 | **Today is empty on the first day.** 475 leads were imported a minute ago and none is "new": *"no lead is new since 2026-11-29"*. The guide's five-minute triage ("for each new lead …", **Seen — clear the list**) has nothing to act on, and the button it names is not on the page. | T84 |
| W-05 | medium | 10, B, "If something looks wrong" | The guide says "**Sync** in the sidebar" three times. The sidebar has no "Sync": the button reads *"Imported 4 min ago · 0 new"*. | T85 |
| W-06 | medium | 10, B | **Nowhere does the app say which GitHub repository it pulls from and pushes to** — Settings → CV repo, the Sync dialog and the Commit & push dialog all say "GitHub". The repo was renamed today (`ghassena94/jobHunt`); the one line that would reassure ("origin → github.com/ghassena94/jobHunt") is missing. | T85 |
| W-07 | medium | 8, 10 | The checklist's **Commit & push** button (Activity tab) does not commit and opens no dialog: it is a link to the CV tab, where the real "Commit & push…" is below the fold. It looks as if the click did nothing. | T83 |
| W-08 | medium | 7 | "The cover letter as a PDF" starts at "Recipient" and "Make PDF" — which exist only once a letter is written. The guide never says **Write letter** (only Apply pack makes one); the empty Cover letter tab does not say that the PDF comes after the text. | T83, T87 |
| W-09 | medium | 7 | After **Save to applications** the top of the page changes to "saved ✓" and that is all. What comes next (letter, apply, mark applied, push) is in a box at the end of the review column, below the fold. | T83 |
| W-10 | low | 2 | Settings, no AI: the status line says *"No AI connected — open Settings"* — inside Settings. Choosing the subscription turns the badge to **CONNECTED** before any test. The setup card says *"Connected: claude_cli · …"* (an internal id). | T86 |
| W-11 | low | 2, 5 | "The app never makes a request you did not ask for" — but saving a posting on a saved job runs a fit analysis by itself (1 request; a toast is the only notice). The guide says so in §5, the sentence in §2 contradicts it, and the Posting tab does not say it. | T86, T87 |
| W-12 | low | 4–9 | Words: guide "bookmark" / app "Save", "Saved"; guide "open it" (the title opens the job site in a new browser tab — nothing opens in the app); guide "→ JobHunt bookmark" / app "bookmarklet"; guide "Regenerate" / app "Regenerate from v1"; guide "Mark applied" / checklist "Mark applied today". | T87 |
| W-13 | low | 9 | Today: *"follow-up was due on 2026-11-29"* on 29 November — it is due today. ISO dates beside "Sunday 29 November". | T84 |
| W-14 | low | 2, 3 | Settings is 2400 px long; Application facts (the guide's step) is the fifth box; "Bullet bank health" prints the same seven lines three times; there is no way back to the setup card. | idea |
| W-15 | low | 4 | The floating **＋ Add job** covers **📅 Calendar file** once Home scrolls a little. | idea |
| W-16 | low | 4 | Saving a job gives no message (the icon fills, the sidebar count changes); hiding gives a toast. | idea |
| W-17 | low | 5 | Posting tab: "treated as untrusted data" — jargon for the owner of the app. | T83 |
| W-18 | low | 4 | "Ready to send" lists a job whose CV was made from the title only and is not saved to applications. | idea |

What worked without a hitch: the setup card (2 of 3 green on the real repo: 25 bullets, 3 base CVs, tectonic), Save
posting → facts chips and the working-student line, the fit score arriving by itself, Generate (five named stages,
1 s with the fake provider), the four review tabs, Regenerate → v2, Save to applications (folder, named PDF,
tracker), Write letter → Make PDF (0.5 s, one page, the recipient from the posting) → Save next to the CV, Open job
page → Mark applied (follow-up +7 days), the Commit & push dialog (exactly 5 files, PDFs left out) and the push
itself, Pipeline, CVs, LinkedIn, Research, the Sync dialog. No page error in the console at any step.

## After the fixes — the guide walked a second time

Same set-up, after T81–T87 (`data/screens/walkthrough/r0*.png`). Result per finding:

| # | State | What the page does now |
|---|---|---|
| W-01 | fixed (T81) | The job is re-read on every tab change; the language line, the checklist and the AI counter were right at every step of the second walk. |
| W-02 | fixed (T82 + follow-up) | Apply pack on the same Telefónica lead: the app first tried `www.arbeitsagentur.de` (no AI), then asked — 0 requests until "Use the title only". The first fix (ask only when no link can be fetched) did **not** cover this lead; the second walk found that. |
| W-03 | fixed (T83) | Make CV → Posting tab; **Next: make the CV →** after Save posting. |
| W-04 | fixed (T84) | "👋 Start here — the best of your leads" (8), **Seen — clear the list** is on the page. |
| W-05 | fixed (T85) | The sidebar button reads "Sync · just now · 0 new". |
| W-06 | fixed (T85) | Settings → CV repo, the Sync dialog and the Commit & push dialog name the repository (`origin`, host and path). On the owner's machine: `github.com/ghassena94/jobHunt`. |
| W-07 | fixed (T83) | The checklist's **Commit & push…** opens the dialog with the file list. |
| W-08 | fixed (T83, T87) | The empty Cover letter tab says the PDF comes after the text; the guide says **Write letter** first. |
| W-09 | fixed (T83) | A strip above the Make CV box: "✓ v1 is saved · 4 steps left on the checklist" with the next buttons. |
| W-10 | fixed (T86) | "No AI connected yet — choose one of the two below"; "chosen — not tested yet" until a test succeeded; "Connected: your Claude subscription · …". |
| W-11 | fixed (T86, T87) | The Posting tab of a saved job announces the fit analysis; the guide names the exception. |
| W-12 | fixed (T87) | The guide uses the page's words: Save / Saved, Review, Regenerate from v1, Mark applied today, → JobHunt bookmark. |
| W-13 | partly (T84) | "follow-up is due today"; the empty state names the date like the header. Other ISO dates → IDEAS #113. |
| W-14 | open | IDEAS #105. |
| W-15 | open | IDEAS #107. |
| W-16 | open | IDEAS #106. |
| W-17 | fixed (T83) | "It is only read as text: an instruction inside it is not followed." |
| W-18 | open | IDEAS #108. |

New on the second walk: the checklist's last line said "Set “Follow up on” below" although **Mark applied today**
sets it — reworded. Not walked either time: **Test connection** (a real request), a real fetch, the real GitHub
remote, Overleaf.


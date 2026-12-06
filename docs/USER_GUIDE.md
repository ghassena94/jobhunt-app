# JobHunt — your first real session

About 30 minutes, one real application at the end. Nothing in this guide sends anything anywhere
without a click from you: the app only talks to the AI when you press a button, and only pushes to
GitHub when you confirm.

## 1. Start the app (1 minute)

```sh
cd ~/Desktop/JobHunting/jobhunt-app
./run.sh
```

Open <http://127.0.0.1:8765>. Leave the terminal open; `Ctrl-C` stops the app. If the page says a tool
is missing: `brew install tectonic`.

On the first start Home shows a card **Set up JobHunt** with three steps. The next three sections are
those steps.

> **The CV repo was renamed (29 November 2026).** On GitHub it is `ghassena94/jobHunt`, and the folder on this
> Mac is now `jobHunt` (beside `jobhunt-app`); the app finds it there by itself — nothing to set. **Settings →
> CV workspace** shows it: *Pulls from and pushes to github.com/ghassena94/jobHunt*. If it shows the old name,
> run `git remote set-url origin https://github.com/ghassena94/jobHunt.git` in `jobHunt`.
> **Overleaf** keeps its own link to GitHub: if *Menu → GitHub → Pull GitHub changes* fails or shows the old
> repository, unlink GitHub in that menu and link the project to `ghassena94/jobHunt` again — see §10.

**Your CV is already in the folder `jobHunt` beside the app?** Then skip the next section — nothing changed for you.

## Connect your Overleaf CV (a new setup — 5 minutes)

For anyone whose CV is an Overleaf project. A new install opens this page by itself (**Connect your CV**); later
it is under **Settings → CV workspace → Change source**. Three steps:

1. **Get the two things Overleaf gives you.** In Overleaf, open your CV project → **Menu → Git** (under *Sync*):
   copy the address, `https://git.overleaf.com/<project id>`. Then **Account → Account settings → Git
   integration → Create token** and copy the token (`olp_…`) — Overleaf shows it once.
   *Git access is part of Overleaf's paid plans and of the plans universities give their members (TU Berlin's
   Commons plan has it); the free plan has none.*
2. **Paste them and press Connect.** Choose **Overleaf**, paste the address and the token. **Test the
   connection** checks them and saves nothing; **Connect** makes JobHunt's own copy of the project (in the app's
   `data/workspace/` folder) and shows what it found. A wrong token, a plan without Git access or a wrong
   address is said in those words.
3. **Import your CV.** If the project has no bullet bank yet, press **Import your CV**, pick your CV's `.tex`
   (or upload a PDF / Word file) and **Propose a bullet bank**. You get your CV as entries, bullets and skills
   to read and correct. **Write the bullet bank**, then **Commit & push these files to Overleaf**.

What to know:

- **The token.** It is kept in the macOS Keychain (item "JobHunt"), or — when the Keychain is not available —
  in `~/.jobhunt/config.json`, readable only by you. It is never written into the project's files or its git
  configuration, never logged, and the app shows only its first and last four signs. **Settings → CV workspace →
  Forget token** removes it.
- **Your own file is not changed.** The import writes new files beside it: `master_cv.tex` (the bullet bank),
  three `application_cvs/<category>/base_cv.tex` (the starting CV per job category — the same content at first),
  `application_cvs/tracker.md` and `resume.cls`. It never overwrites a bullet bank that is there.
- **Nothing is added to your CV.** The file you chose is the truth. A CV in moderncv or Awesome-CV is read by the
  app itself (no AI request); a plain LaTeX file, a PDF or a Word file is sorted by the AI — one request — which
  is told to copy, not to write. Either way every word and number of the proposal is compared with your file:
  *"1 item says something your CV does not"* lists the words that stand nowhere in it, and the bank is not
  written until you changed them — or ticked **These words are true and mine**. Only you may add to your CV.
- **How the tailored CVs look.** They are typeset with the app's own one-column class (`resume.cls`), not with
  your original template. Your original stays in the project as it is.
- **From then on:** the copy is pulled when the app starts (Settings → Sync), and **Commit & push** (§10) goes
  straight into the Overleaf project — no GitHub in between, no "Pull GitHub changes".
- **GitHub or a folder instead.** *GitHub repository* clones `owner/repository` with the access your Mac's git
  already has. *A folder on this Mac* uses a folder as it is (what the owner's setup does).

## 2. Connect your Claude Code subscription (2 minutes)

1. Press **Connect AI** on the card (or **Settings** in the sidebar).
2. Choose **Use my Claude subscription**. This uses the `claude` command you are already logged in to —
   no key, and the app never sees your login.
   The badge beside *AI connection* now reads **chosen — not tested yet**: the `claude` command was found,
   whether your login works is not known yet.
3. Press **Test connection** (one small request). It should say *✓ Connection works* and the badge turns
   to **connected**. If it says you are not logged in: run `claude` in a terminal, then `/login`.
4. While you are in Settings, scroll to **Application facts** (the fifth box): earliest start, hours per
   week, pay expectation, notice period → **Save facts**. Cover letters and form answers may state these —
   and only these.
5. **Home** in the sidebar takes you back; the card now shows step 1 green.

Each "Generate", "Apply pack", "Analyse fit" or letter is one or a few requests against your Claude
plan. The app makes a request only when you press such a button — with **one exception it tells you about**:
when you store the posting of a job you have **saved**, its fit analysis runs by itself (one request; the
Posting tab says so before you save, and **Settings → Sync** switches it off). Nothing else: if you close the
app while it is preparing several jobs and come back later, Home asks **"Resume preparing 3 packs?"** and
waits for **Resume** or **Don't**.

**AI budget.** The app counts its requests and stops at a daily limit — 40 by default, about ten jobs with
their packs. **Settings → AI budget** shows "N of 40 used today" and lets you change the number (0 = no
limit); the sidebar shows the same counter beside *Settings*. At the limit nothing more is sent: the button
you pressed answers *"You have used 40 of 40 AI requests today — raise the limit in Settings or go on
tomorrow"*, and a shortlist that is being prepared **pauses** (nothing fails, what was made is kept) until
you press **Resume** the next day or after raising the limit.

## 3. Check your CV repo (1 minute)

Step 2 of the card should be green: *Found at …/jobHunt · N bullets in your bank · 3 base CVs
read · tectonic ready*. If it is not, it says what is wrong (folder not found, a line of
`master_cv.tex` it cannot read); **Open Settings** shows the details under *CV workspace* — also which GitHub
repository the folder pulls from and pushes to.

The app reads `master_cv.tex` (your bullet bank) and the three base CVs. It only ever writes inside
`application_cvs/` and to `tracker.md` / `job_leads_app.md` — with one exception you control: **Add to bank**
writes one bullet into `master_cv.tex` when you click it (see *How comments work*).

## 4. Triage Today (5 minutes)

Home → **Today** lists what needs you, most urgent first:

- **✍️ Set your application facts** — the orange card on top until your **earliest start**, **hours per week** and
  **remote / on-site** preference are in Settings → Application facts. Every form asks for them and only you know
  them: the app never guesses. Until they are set, a question about them stays empty and your letters say nothing
  about your availability. Pay and notice period are yours to leave open.
- **🎤 Upcoming interviews** — "Interview in 3 days · Monday 7 December, 14:00 · Video call · with Tom Berg" →
  **Prep**. An application in the interview stage without a date asks for the date. See §9.
- **Follow-ups due** — applications without an answer; after an interview: the thank-you, later the question how
  it stands.
- **Closing this week** — saved jobs with a deadline.
- **Ready to send** — jobs that already have CV, letter and answers.
- **Projects you planned to build** — an idea you gave a date ("Build by …"), in its last week; on the day the
  line asks **Done? Write what you built** (or **Not yet · +7**). See *Projects for this job*.
- **New since your last visit** — fresh leads, best fit first.
- **⭐ This week's best 5 to apply to** — picked by the app every Monday from the leads you have not applied to:
  the lists' fit, how fresh the posting is, **where the job is** (Berlin counts most, remote work nearly as much),
  **what it is about** (AI / ML first, then data, then business / product engineering — read from the title and the
  label, in German or English: "KI-Agenten" is "AI agents") and the skills of your bullet bank that the title or the
  posting names, also in the other language; no internships, no full-time jobs, nothing above 20 h a week, one job
  per company (a second one only when it is clearly ahead of the job it would push out — at least 4 points — and
  never a third), no company you already applied to **or have a pack or an application waiting for**. A posting
  whose **start date has passed** ("zum 1. Juli 2026") comes last and says so — check that it is still open.
  "AI / ML" is said only where the title or the posting says it, not because a list labelled the job so.
  **The five stay the same five all week**: one you prepared stays in the list as **ready** (Review & send), one you
  sent as **sent ✓**; only a job you hid or that closed gives its place to the next — and preparing or sending one of
  the five never moves another of them out, also not the second job of the same company. When fewer than five
  rows are shown, a line under the list says why (one of the five is shown further up, e.g. under "Closing this
  week"; or no other lead qualifies). **➕ Next up** lists five more
  by the same rules. A job that is in two of your lists (the Berlin list and an
  alert, "Siemens AG" and "Siemens") is one job here when it is in the same place: the one you have a CV for is shown, the copy is not. Of two jobs with the same score the one that closes first comes
  first, then the newer posting. The line of each job says why it is there ("fit: high · posted this week · Berlin ·
  AI / ML · your bank has: AI Agents"). Nothing is sent to the AI for this list. **Make CV** opens the job where the
  work starts (its posting); when the posting is already stored the button says **Make CV — 1 AI request** and that
  one click makes the CV. **Prepare all 5 — about 15 AI requests (N left today)** asks once, then saves the five and
  makes CV, cover letter and form answers for each in the background (the same queue as "Prepare my top 5" under
  Saved; it pauses when today's budget is used up). When two of the five are at one company, the question says so
  ("2 of them are at Siemens Energy — each gets its own CV, letter and answers") — prepare one from its own page
  instead if you only want one. **🔎 Find the company's posting for N LinkedIn-only jobs** looks for the postings
  LinkedIn does not give the app — see "A job from LinkedIn" below; do that first. **When some of the five have no posting** the button says so
  ("2 of 5 have no posting · about 9–15 AI requests"). After you confirm, the app first tries to read those
  postings from the job pages (LinkedIn is never read; no AI request). If one is still missing, nothing is
  prepared yet — a window lists the jobs without a posting, each with **Paste its posting →**, and you choose:
  **Prepare the 3 with a posting** (the green button; the others are left out, not saved; paste their posting and prepare them from
  their own page), or **Prepare all 5 — 2 from the title only** (your explicit choice: CV, letter and answers for
  those two are then tailored to the job title alone), or **Cancel**. Until you choose, no AI request is sent. A job whose posting, read just now, turns out to be full-time or an internship is left out and named. **Seen — until next Monday** puts the list away. The list is
  there from your first day on, beside *Start here* (a job is in one of the two lists only).
- **N sent this week / goal 5** (top right of Today) — the applications you marked as sent from Monday to Sunday,
  beside your goal. The goal is a number in **Settings → Weekly goal** (0 = none); nothing else depends on it.
- **Closed or gone** — saved jobs you can no longer apply to; **Remove from Saved** clears them.

**On your first day** nothing is "new" — all your leads were imported at once. Instead Today shows
**👋 Start here — the best of your leads**: up to eight jobs nobody has touched, best fit first — only jobs a
working student can take (no internship, no full-time job, nothing above 20 h, no senior role), in Berlin or
remote, each job once even when it is in two of your lists (a job you already have a CV for does not come
back under its second source), each company once (its best lead), and no company you already have an
application or a waiting pack at. Work through
them the same way as through new leads on any later day:

For each lead press **Review** (the job opens in the app, on its Posting tab) or click a card's title (the
job site opens in a new browser tab). Read the posting, then **save** it — the bookmark icon in the corner of
its card; saved jobs are under **Saved** in the sidebar — **Hide** it (not for you) or leave it. When you are
through, press **Seen — clear the list**; from then on this place lists the leads that arrive later.

Chips worth reading: **≤ 20 h**, a pay chip, **⏳ closes in N days**, **🔁 reposted**, **✉ applied here**
(you already applied at that company — the app asks before you apply twice).

## New jobs from your alert e-mails: 📬 Fetch new jobs (1 minute, no AI)

**📬 Fetch new jobs** (top bar) reads the job-alert e-mails of **LinkedIn, Indeed, Glassdoor and StepStone** and adds
their jobs, newest first, marked **✦ new**. Only Berlin-area and remote (Germany) jobs are kept, and no senior /
full-time / internship titles. Nothing in your mailbox is changed: the app opens only the Gmail label
**Job Alerts**, read-only — never the inbox.

Set up once:

1. **Gmail filter** (Gmail → Settings → Filters → Create a new filter). *From:*
   `jobalerts-noreply@linkedin.com OR jobs-noreply@linkedin.com OR indeed.com OR glassdoor.com OR info@jobagent.stepstone.de`
   → *Apply the label* **Job Alerts** (and, if you like, *Skip the Inbox*). **StepStone was added later (T203): if
   your filter is older, add `info@jobagent.stepstone.de` to its From line** — the app never sees a mail that is
   not under the label. To bring in StepStone mails you already have, tick "Also apply filter to matching
   conversations" when you save the filter.
2. **Google app password** (needs 2-step verification): Google account → Security → App passwords → create
   "JobHunt", paste the 16 letters into the dialog the button opens. It is kept in the Keychain.

**StepStone is the one site the app has to ask.** A StepStone e-mail does not name the job: each card links
through a personal tracking link. For every new card that fits (place and title), the app requests that link
**once**, does not follow it, and reads from the answer only the job's number — the job is stored as
`https://www.stepstone.de/stellenangebote----<number>-inline.html`. StepStone counts this as a click on the job.
The tracking link and the login token in its answer are never followed, stored or logged; "Diese E-Mail
abbestellen", "E-Mail-Einstellungen verwalten", "Weitere passende Jobs anzeigen" and the footer links are never
opened; the block "Andere Bewerber interessierten sich auch für diese Jobs" is left out (those are not your
search). A job StepStone does not resolve is skipped and the message says how many; at most 25 are asked per
click — the message says when more wait ("fetch again"). StepStone cuts long titles in its e-mails
("Werkstudentin Supply Chain & Logistics Ope…"): the card shows it that way until you open the posting.

## A job from LinkedIn: find the company's own posting (1 minute, no AI)

LinkedIn is never read by the app, so a job that came from a LinkedIn alert has no posting — and a CV made from
the title alone is three requests for little. Most companies list the same job on a job board of their own.

**On the job's Posting tab** the panel **The company's own posting** appears when the job has no link but
LinkedIn's (or none at all):

1. **Search the company's job board.** The app asks the public listings of Personio, join.com, Ashby, Greenhouse,
   SmartRecruiters, Lever and Recruitee under the names the company may have there ("contentbird",
   "doc-cirrus-gmbh"). One request per site and its robots.txt, remembered for a day; a company nobody lists costs
   up to about 20 small requests. **No AI request, never LinkedIn, and nothing is stored about the job.**
2. Up to **three candidates** come back, the best first — the board's title, city and kind of job; "not listed as
   a student job" is said in orange. **Open ↗** shows the page; **This is the job** stores the link as the job's
   first link ("Company site") and fetches the posting from it. From then on "Fetch from job link" works, and the
   company's board is remembered for its other jobs.
3. **Nothing found?** Paste the company's careers page into the box and press **Remember as careers page** — it is
   kept for every job of that company; if it is one of the seven boards, **Search again** looks there. Or paste
   the job's own page and press **This is the job's page**. A company site the app can not list (jobs.siemens.com)
   is shown as a link: open it, find the job, paste its address.

Picked the wrong one? The Posting tab then shows the page you picked with **Not the right job — remove the
link**; the posting text stays until you replace or empty it.

If the company's board is known and does **not** list the job, the panel says **possibly gone** — LinkedIn shows a
posting longer than the company does. It is a hint: check before you spend an afternoon on the application.

**For the week's five at once:** the button **🔎 Find the company's posting for N LinkedIn-only jobs** under "This
week's best 5" asks once ("Search — no AI request"), then lists each job with its candidates; press **This is the
job** per job. Then **Prepare** has the postings it needs.

Where the app already knows a company's board — because another of your leads links to it — the search goes there
directly (Settings shows nothing for this; the panel names the source and where it came from).

## 5. Make a CV for one job (5 minutes)

Pick one saved job and press **Make CV**. The job opens where the work starts: on its **Posting** tab while
it has no posting, on the **CV** tab once it has one.

1. **Posting tab:** get the posting text in. **Fetch from job link** works for many company sites.
   LinkedIn is never fetched — copy the text on the job page and press **Paste from clipboard** (or use the
   **→ JobHunt** bookmark from Settings), then **Save posting**.
   The line above the text says whether it really is a working-student job (≤ 20 h/week).
   Then press **Next: make the CV →**.
2. **Fit tab** (optional, one request): **Analyse fit** gives a score, the must-haves you match, the
   gaps and the posting's keywords. For saved jobs this happens by itself once the posting is there.
3. **CV tab:** type a comment if you want ("emphasize Odoo") and press **Generate**.
   If the job still has no posting, Generate (and Apply pack) first reads it from the job's own link — no AI
   request. When that is not possible (a LinkedIn link, a site that does not allow it) the app asks before it
   spends anything: *Paste the posting* or *Use the title only* — a CV made from a job title alone is rarely
   worth a request.
   About a minute. You get a one-page PDF on the left.
   **Which language?** Under the Auto / EN / DE buttons a line says it before you spend a request:
   *Language: German — the posting is German*. Auto follows the posting; EN or DE overrules it; so does a
   comment that asks for a language ("German CV"). The cover letter, the form answers, the prep sheet and
   the follow-up e-mail follow the same rule, so an application is never in two languages — and once the
   job has a CV they follow **that CV**: *Language: German — like your CV for this job*, also when you made
   a German CV for an English posting. If you always want English (or German), set it once in
   **Settings → Language**.

Want everything at once? **Apply pack** makes the CV, a cover letter and answers to the usual form
questions in one run (up to three requests).

## 6. Review the fact check and the ATS check (5 minutes — do not skip)

To the right of the PDF, below the Generate box, there are four tabs:

- **What changed** — every bullet compared with your base CV: kept, reworded, added, dropped.
- **Fact check** — everything in the CV must trace to your bullet bank. What the AI invented was
  reverted or removed before you saw it; the list says what and where. Read the entries marked
  *flagged*: only you know whether they are true.
  A **company or person name that is not in your bank** ("for Globex and Siemens") is such a flagged entry
  — a warning, the sentence stays. If you would rather have it rejected, switch on **Settings → Fact check
  → Strict: treat new company names as errors**: the bullet then goes back to your own wording (in a letter
  the sentence is removed). In German the check looks only where a name stands (after bei / für / von,
  before GmbH / AG) — read German bullets yourself all the same.
  If a line of the PDF sticks out of the right margin you see **⚠ 1 line too wide** beside *1 page ✓*
  and a `margin` entry naming the bullet. Type "shorten the bullet about …" in the feedback box and
  **Regenerate**.
- **Keywords** — which of the posting's keywords are in this CV, in your bank but not used, or not in
  your bank (never claimed). A chip with **≈** is there in another word form ("automatisiert" for
  "Automatisierung"): fine for a human reader, but a strict keyword search would not find it — if the
  posting's own word is true for you, ask for it in the feedback box.
  A chip with **+** is a keyword your bank has and this CV does not use: click it and "work in: …" is
  written into the feedback box — then **Regenerate**. The click itself sends nothing.
  A translated phrase of two words ("Prozessmanagement ≈ process management") counts only when your CV says
  the two words together — "process" in one bullet and "management" in another is not it.
  **Automatisierung ≈ automation** means the keyword is there in the other language (a German posting, your
  English CV): a recruiter reads it as covered, a keyword search for the German word does not find it. For a
  German posting, make the German CV (language **DE**) — then the posting's own words are in it. A German CV
  is read as it is printed: "KI / Automatisierung", "Deutsch (C1)", "Berufserfahrung" count as written, and
  this tab says the same as the ATS tab.
- **ATS** — the text a company's applicant-tracking system reads from the PDF. You want
  **ATS-readable ✓** above the PDF. A red **⚠ ATS** says what a machine would misread.

Not happy? Write what to change in the feedback box → **Regenerate from v1** makes v2; v1 stays.
What a comment can and cannot change — and what to do when it cannot — is the next section.

Read the PDF itself once, top to bottom. The checks catch invented facts and broken text; they do not
judge whether the CV is the one you want to send.

## How comments work (read once — it saves you three regenerates)

A comment (before **Generate**) or feedback (before **Regenerate**) is read by the AI. Three different things
can happen to what you ask, and the result tells you which, **on top, before anything else**:

| You ask for … | Who does it | What you see |
|---|---|---|
| **Emphasis and wording** — "lead with the thesis", "shorter summary", "drop the plugin project", "German CV" | The AI. It chooses, orders and rewords bullets **of your bullet bank**, writes the summary, orders the skills. | The CV, and *What changed*. |
| **The page itself** — the text of a link in the header ("show only LinkedIn and GitHub, keep the link"), the title of a section ("call AI Projects just Projects") | **The app**, exactly as asked. The AI only passes the request on; it never writes your header. The address a link opens is never changed, and a renamed section **keeps its entries**. | Green: **✓ Changed by the app (no AI — exact)**. |
| **Something new about you** — "I extended the REIN benchmark and built an end-to-end pipeline …", **ticked "I did this"** under the comment | It is **your statement**, so this CV may say it. The app checks that the bullet says only what you ticked (no number, tool or claim added) and marks it. | Blue: **New from your comment** — with **Add to bank…**. In *What changed*: *from your comment*. |
| Anything that could not be done — a project that is not in your bank, "search the web", a fact you did not state | Nobody. | Yellow: **⚠ N things you asked for were not done** — each with *Why*, *What you can do*, and a button. |

### How facts from your comments work: tick "I did this"

**The app does not guess what you did. You tell it — with a tick.** Whatever you write in a comment is an
*instruction* to the AI ("shorter summary", "emphasize SAP"). A sentence of it becomes a **fact about you** — something
this CV may say and your bullet bank is offered — only when you tick **I did this** for it. No tick, no fact: however
the sentence is worded, and whatever the AI makes of it.

Why: for three iterations the app tried to read from the wording whether a sentence says something you did. It let
plans through ("Next step is to deploy it on AWS" became a bullet), and a colleague's part ("… das Frontend hat mein
Kollege mit Svelte gemacht"), and what a company uses ("The startup I applied to uses dbt and Snowflake"). Only you
know which of your sentences is your work. One click is cheaper than a wrong line on a CV.

**How it goes — CV comment and feedback.**
1. Type the comment. Under the box a list appears: your text, sentence by sentence (a long sentence is split where
   one part may be yours and the next not — "I built the API | but my colleague did the frontend", "I built the
   API with FastAPI | and Tom built the React frontend", "I helped, | but Tom built the Kafka pipeline"). Parts that
   say nothing by themselves ("in this case", "and you can") are not listed; "add …" stays with what it adds
   ("add what I did in my thesis").
2. Tick what you did. Each row ends in a small grey **I did this?** — a question, not a claim; it turns into a green
   **I did this ✓** when you tick it. **Nothing is ticked for you.** An orange hint — *looks like a plan or a
   what-if*, *may be someone else's work*, *says "not"*, *a question* — only warns; it never decides. You may tick
   a hinted sentence, and a sentence without a hint is no fact either until you tick it. One kind of row cannot be
   ticked: a sentence **cut off at "not" or "and"** ("I built the API but not", "I shipped the export and") — it is
   greyed, and says *finish the sentence (✎) before you tick it*.
3. A sentence is not quite what you mean? Press **✎**, reword it, **Save** — your comment above changes with it (it
   is your text), then tick it.
4. **Generate** (or **Regenerate**). Only the ticked sentences are handed to the AI as your facts, and only their
   words — plus your bank's — may appear in the new bullet. The blue box **New from your comment** shows it, with
   **Add to bank…**.

**Only the rows of the list can be ticked** — a whole row, as it stands. The app accepts no part of a row and no two
rows as one, so "I built the API with FastAPI but not the Grafana dashboards" can never become "I built the API with
FastAPI … Grafana": you tick "I built the API with FastAPI", and the row "but not the Grafana dashboards" stays
unticked. If a row is cut in the wrong place, reword it with ✎ — the list is made again from your edited text.

**Generate right after typing.** The list follows your text a moment after the last key. If you press Generate in
that moment and a sentence you ticked is no longer in the text, nothing is sent: the app says *Your text changed
after you ticked — look at the list again, then press once more*.

**Forgot to tick?** Nothing is lost and nothing was invented. Under the feedback box of the CV:
*Did you do something you wrote before? N sentences are not ticked "I did this"* — open it, tick, **Regenerate**
(one AI request; you need not type anything). If the AI tried to add something from an unticked sentence, the yellow
box lists it: *You ticked no sentence … Tick what you did … and run it again.*

**The same tick in three more places.**
- **Cover letter and form answers** — the list under their comment says **This is a fact**: tick "I can start on
  1 March", "I know the team from a meetup", "I used SAP every day at Flavity". Unticked, the comment only tells the AI
  *how* to write; a sentence of the letter that states something from an unticked line is removed and reported. (Start
  date, hours and pay are better kept in **Settings → Application facts** — those need no tick.)
- **Projects for this job → You said** — **All of this is done** ticks every sentence **without a hint**. A row with
  a hint (a plan, somebody else's work, a "not", a question, the text of an idea) is left out, and the list says so:
  *2 rows left out — tick them yourself if true.*
- **LinkedIn profile → "What should the profile be found for?"** — that line is an instruction too. "I want to learn
  Kubernetes" does not make Kubernetes a skill of yours; tick **This is a fact** only for a sentence that is one
  ("I am available from March 2027"). Without a tick no AI request is spent, nothing is
  saved, and **Add to bank** stays closed.
- **"Done? Write what you built"** (the to-do of an idea in Today) — it is done when you have written what you built
  **and ticked it**.

**What a tick can never be on:** text that is not yours. The app checks every tick against your own text before
anything runs; the words of the posting, of an idea and of the AI cannot be ticked into a fact (the lines the
"+ keyword" chip writes — "work in: Spark" — are not offered at all).

**CVs you made before this change** keep their facts: what a comment of yours added then is on those CVs and in
their blue box as before. Only new runs ask for the tick.

**The yellow box.** Every line is one request that is *not* in this CV. The button beside it is the way to
get it:
- **Add to bank…** — the thing is missing from your bullet bank. Write it as a bullet (see below), then
  regenerate.
- **Rename section / link text…** — opens *Header & section titles*; you type it yourself, no AI.
- **Switch to English / German** — one AI request: the same CV in the other language.
- **Projects for this job…** — you asked the AI to find, suggest or add projects. It cannot look anything up
  and it does not make a project up; the panel below is where that request is answered (next section).

Nothing in yellow means: everything you asked was done. You do not need to repeat a request — **what you
asked in earlier feedback still holds** for every later Regenerate of that CV (the link texts, the section
title and the facts you stated travel with it).

**Add to my bullet bank.** A fact you state in a comment lives in that CV only. To keep it:
1. Press **Add to bank…** on the blue box (or on a yellow line).
2. Choose the entry it belongs to, and **edit the bullet until it is exactly true** — it becomes a fact for
   every future CV, letter and answer. `**two asterisks**` make bold.
3. **Preview the change** shows the one line that will be added to `master_cv.tex`, as a diff.
4. **Add to bank** writes it. Not before, and never by itself.

The file changes on this Mac only. The next **Commit & push** lists `master_cv.tex` among the files and takes
it to Overleaf. A *new project entry* is added with **Projects for this job** (next section); a new job or a
new degree is still written in `master_cv.tex` by hand — in Overleaf, then **Sync**.

**Header & section titles — without the AI.** Below the feedback box of every CV: one field per link in your
header and per section title. Change a field, press **Apply — new version, no AI request**: the same CV with
the new text, in a few seconds. For every new CV and cover letter at once: **Settings → CV layout**. In a
German CV a title is translated ("Projects" → "Projekte"). The e-mail address cannot be given another text —
a recruiter's system must be able to read it.

**Why is my CV German?** Under the comment of every result: *Language of this CV: German — the posting is
German*, with **Switch to English**. A comment can ask for the language in plain words — "make it
English", "in english please", "auf Deutsch bitte", "German version", "write it in German", "language: German".
A comment that names both ("in English or German, whatever fits") decides nothing: the CV follows the other
rules and the yellow box says so, with **Switch to …**. A language you refuse is not chosen — "dont write it in
german", "dont do german", "skip the German version", "not German" give you **English** (and the other way round);
"make it English, not German" and "English please, but keep German job titles" are English. What you say *about the
posting* decides nothing by itself: "write in english even though the posting is german" is **English**. The
buttons' own names work too: "EN please", "in DE". And when a comment talks about the language in words the app
cannot read as a request ("german is fine", "change language", "bitte übersetzen"), it does not guess and does not
stay silent: the CV follows the other rules and the yellow box says *This talks about a language, but the app could
not read it as a request* — with **Switch to …**. Each version says its own language in its header (*v3 · English*);
the line under the **Generate** button is about the *next* CV (*A new CV would be in: German — the posting is
German*), and **Regenerate** says that it keeps the version's language. To never get German by itself: **Settings → Language → Always English**.

What the AI still cannot do in a CV run, by design: state anything about you that is neither in your bank nor
written by you in a comment **and ticked "I did this"** — also when the posting asks for it — and look anything up on the internet. What
you want to add beyond that, you add yourself: **Projects for this job**.

## Projects for this job (when the posting wants something your bank does not show)

In the CV studio of every job, below the feedback box: the panel **Projects for this job**. The yellow box
opens it for you when you asked for projects ("search for some data quality projects that fit and add them").
It does two different things, and keeps them apart:

**1 · Ideas — projects you could build.** Press **Suggest projects — 1 AI request**. You get two or three
small projects that would close the gaps between this posting and your bullet bank: a title, what to build,
the tools, which requirements of the posting it would show, a rough effort in hours, and why it fits. Each
card says **idea — not on your CV**: an idea is something to *do*. It is never put on a CV and never into
your bank by the app. The ideas are kept with the job (opening the panel again costs nothing); **More ideas**
is one more request and brings different ones.

**Plan to build one: "Build by".** Every idea has a date field and **I will build this**. That sets a date on
the idea and nothing else (no AI request): the card then says *🛠 you plan to build this by …*, Home → Today lists
it in the last week before the day, and on the day asks **Done? Write what you built**. That button opens this
panel with the idea as the starting point and an **empty** "what you built" box — you write it; the app does not
fill it in from the idea. **Not yet · +7** moves the date a week; **Drop the plan** removes it. A plan is never a
fact: it is in no CV, no AI request and not in your bank, and the to-do ends only when you write, in your own
words, what you built — and tick it **I did this**.

**2 · Your own project.** Write in the box what you actually built — a sentence is enough:

> built an end-to-end pipeline that tests data cleaning impact on ML models downstream, extending REIN,
> Python, scikit-learn

(If one of the ideas is what you built, press **Start from this idea** first: the AI then knows what
the project is for. The idea stays an idea — only your own text counts as what you did.) Under the box the app
lists your sentences: tick **All of this is done**, or sentence by sentence **I did this** — leave a plan, the pasted
text of an idea or a colleague's part unticked (see *How facts from your comments work*). Without a tick the button
answers "Tick what you did first" and nothing is sent. **Write it professionally — 1 AI request**
gives you a card with two sides:

- **You said** — your text, editable, with its tick list. Only what stands here **and is ticked** counts as your
  statement; only the ticked sentences were sent to the AI. The app no longer reads from the wording whether a
  sentence is a plan — you say so by not ticking it. If you untick everything (or change the text so that a tick no
  longer fits), every word of the entry is marked, the card says *Nothing of your text is ticked "I did this"*, and
  it can not be saved. Press **Check again** after changing text or ticks — no AI request.
- **Professional version** — a title, a type line (the words beside the title, like "Applied AI / Operations
  Automation"), one to three bullets and an optional link — all editable.

Below it the app tells you, exactly, what the professional version says **beyond your text**:

- **✓ Every word of the professional version is from your text** — nothing was added. (A corrected typo, "ML"
  written out as "Machine Learning" and "Extension" for your "extended" count as your words.)
- **⚠ N words are not from your text** — each one is marked in orange under its field ("Kubernetes", "40",
  "senior"). Two ways on: **remove** the word on the right, or — if it is true — **write it into your
  text** on the left. Then **Check again** (no AI request). While a word is marked the entry can not be added
  to your bank: the app never puts a fact on your CV that you did not write yourself. There is no tick that
  overrides this.

**Add it to your bank.** Choose where it goes — *New entry in "Projects"* (your project section, under the
title this job's CV prints), or *As bullets under* one of your degrees or jobs — and press **Preview the
change…**. You see the lines that will be added to `master_cv.tex`, as a diff. Only **Add to bank** writes
them; **Commit & push** offers the file the next time.

**Use in this CV.** A written project shows **Use in this CV (vN) — new version, no AI request**: the app puts
the entry into that CV word for word. Nothing is dropped to make room: if the CV gets longer than a page, the
version says so (**2 pages**) and you decide what goes — see *Length* below. No request is spent. Every CV you
generate afterwards can choose the project like any entry of your bank.

**Length: nothing is cut for you.** One page is what the AI aims for, but the app never removes a bullet by itself.
When a version is longer, **2 pages** stands beside the version buttons with **Make it fit on one page**: one AI
request that shortens bullets and takes out the least important ones. The new version lists every bullet it took
out or shortened ("Taken out in this version: …"). Or take out what you do not need yourself under *Edit this CV*.

**Edit this CV.** Below the result, *Edit this CV* shows the CV piece by piece. Every click makes a new version at
once — no AI request, and your bullet bank is not changed:
- **✕ / Delete / Delete section** — a bullet, an entry (also a degree or a job), or a whole section (summary and
  skills too);
- **Edit** — rewrite a bullet or the summary by hand (`**two asterisks**` make bold);
- **Rename** — the heading this CV prints for an entry (title, the text beside it, the second line);
- **+ Bullet**, **+ Entry**, **+ Entry in a new section** — your own text; a project needs at least one bullet;
- **↑ ↓** — move a bullet inside its entry, or an entry inside its section.
What you add is marked *this CV only*. **Save to bank…** writes a bullet (into its entry) or a whole project you
added into `master_cv.tex` — only then can other CVs use it. *Regenerate* starts from the version you see, with
your edits.

**Ask for any change.** In the feedback box you can ask for more than wording: "delete everything in projects and
add these two as separate projects", "merge the two agent projects", "put projects before work", "drop the summary".
The AI builds that CV; entries it creates are in this CV only, like your own edits.

**…replacing another project.** When the CV already prints projects, the same place offers **…or in the place of:**
with one small button per project: the new version has your project *instead of* that one (it stays in your bullet
bank). If you wrote in "You said" that an earlier project should make way ("the German documents idea brings no
value — a better one instead"), the main button already reads **Use in this CV (vN), replacing "…"** and **Add next
to it instead** is the other choice. No AI request either way.

**The same thing twice.** If you stated a fact in a comment (it is a bullet under a degree or a job) and then
wrote the same thing as a project, the CV has both after *Use in this CV*. The result says **⚠ This CV says one
thing twice**, shows the two bullets and offers **Keep only the project — no AI request**: a new version without
the bullet from your comment. The same box appears when a bullet from your comment repeats **a bullet your bank
already has in the same entry** (*Keep only the bank's bullet*), and when **two comments** of one CV said the same
thing in different words or under two entries — then each of the two has **Keep only this one**, and the other is
gone from the CV and from "New from your comment" (it does not come back with the next Regenerate). The same
sentence is listed once there, with one **Add to bank**. The app compares words, not meaning — if they are two
different things, leave both.

**A bullet that should have been a project.** When a fact from a comment ended up as a bullet under a degree
(blue box, *New from your comment*), **Move into a new project…** makes a draft from it (one AI request).
After *Add to bank*, **Use in this CV** takes the bullet out of its old place and prints the project instead.

**An entry straight from an idea.** With an idea picked and nothing typed, **Write the entry from the idea**
writes the idea as an entry. It is then marked *This entry comes from a suggestion — you have not written
that you built it*, every word is orange, and it **can not be added to your bank** like that: an idea is
not a fact. When you have built the project, write under **You said** what you built, in your own words, tick it
**I did this**, and press **Check again** — the entry can be saved once every word of it is backed by your text. A CV line is
something you can talk about in the interview.

What it costs: ideas 1 request, the professional version 1 request, everything else none. The counter in the
sidebar counts them.

## Prepare the interview for the CV you send (Prep tab)

Besides the questions for the job, the **Prep** tab has **Your CV vN, line by line — 1 AI request**. An
interviewer reads your CV and asks about its lines; for every bullet of that CV version you get:

- the **question** the line invites, and the one that follows a first, general answer;
- the **story** to have ready, as S · T · A · R (situation, task, action, result). Where your CV line does not
  say it — most lines state no situation and many no result — the sheet says **Have ready: …** and what to
  recall. The app does not invent your story; "⚠ Not in your bullet bank" marks anything the AI wrote beyond it.
- **⚠ be ready to explain — from your comment** on every bullet that you stated in a comment and that is not
  in your bullet bank: nothing but your memory backs it, and a good interviewer asks exactly there.

The sheet belongs to one CV version. The panel starts with **the version you saved to your applications** — the
CV you send — or, when none is saved yet, the newest; **For which CV?** lets you choose another one (its stored
sheet is shown; a new one costs one request). The story is checked against your bullet bank as it is today, and
so are the questions: a number or a tool the AI put into a question is listed under "⚠ Not in your bullet bank".

## 7. Save (1 minute)

**Save to applications** (above the PDF, and again at the end of the review column) writes
`application_cvs/<category>/<company>-<role>/` with `cv.tex`, `cv.pdf` and `job.md`, and adds the job to
`tracker.md` as *to-apply*. Nothing leaves your computer yet. A green strip above the Make CV box then says
what is left — **Next: cover letter →**, **Apply checklist**, **Commit & push…**.
The same PDF is also there under the name a recruiter files it by — `Aicha_Ghassen_CV_Siemens.pdf` (your
name as it is in the CV's header, then the company). If the job already has a cover letter, this one Save
takes it along. If you made a cover letter or answers later, their tabs have **Save next to the CV**.
**Show in Finder** beside the saved path opens a Finder window with the PDF selected — drag it into the
portal's upload box, or use it to find the folder in the upload dialog. (The same button is on the Cover
letter and Answers tabs and on each tailored CV of the **CVs** view.)

### The cover letter as a PDF

A portal wants two PDFs. On the **Cover letter** tab, first get the text: **Write letter** on the right (one
request; a comment like "mention I can start in January" is optional) — or type your own and **Save edits**.
(**Apply pack** in §5 has written it already.) Then, under the text:

1. **Recipient** — the company, and its address when the posting states one. Change the lines if you
   know better (a contact person, a department); empty the box to get the default back.
2. **Make PDF** — the letter in your CV's design: the same header with your name and contact lines, the
   date in the letter's language ("Berlin, 29. November 2026"), a subject line ("Bewerbung als …" /
   "Application for …"), your text, room for a signature. Nothing is sent to an AI for it; it takes a
   second or two. You want **1 page ✓** and **text readable ✓** beside the button — a letter that is too
   long is first set a little smaller (10.5 pt, 10 pt) and then says "2 pages — shorten the letter".
   **"a line runs out of the margin"** means a link or an id in your letter is too long to break: shorten
   it or put it on a line of its own (the PDF is made anyway).
3. **Download both** — the CV and the letter, named `Aicha_Ghassen_CV_<Company>.pdf` and
   `Aicha_Ghassen_Anschreiben_<Company>.pdf` (`…_Cover_Letter_…` for an English letter). The browser may
   ask once whether the page may download two files.
4. **Save next to the CV** writes `cover_letter.md` (the text), `cover_letter.tex` and the named PDF into
   the application folder. Commit & push takes the text and the tex; the PDFs stay on your Mac, because
   your CV repo ignores `*.pdf` (as it does for `cv.pdf`).

The text on the left stays the source: edit it, press **Make PDF again**. Read the PDF once before you
upload it.

**Read the letter and the answers before you save them.** Their fact check works sentence by sentence: a
sentence with a number (also "ten years", "doubled"), a tool, a title or a degree that your bank does not
state is **removed** and quoted in the list beside the text. If it was true, press **Put back** on it: the
sentence returns to where it stood and stays marked "You put this sentence back" (the letter is yours from
then on; no AI request).
What is **not** removed, although no bullet says it in so many words: what your dates and lists give ("in
the last two years", "two working-student roles", "I speak four languages", "in my first Master's
semester"), a count of what the sentence itself lists ("two reasons: …"), "IT" and "CV", and a sentence
about the **company** in the posting's words ("you introduce ERP and CRM systems") — as long as it does not
say *you* have used the tool. "Recommended by …" is removed unless your comment says so.
A sentence marked *read* was kept but may say more than your bank does. A greeting names a person only if
the posting (or your comment) does. In the **Prep** tab, "⚠ Not in your bullet bank: …" under a talking
point means the AI wrote something about you that your bank does not show — do not repeat it in the
interview unless it is true. Advice about the answer itself ("in three sentences", "name two examples") is
not listed.

## 8. Apply, then mark applied (the application itself)

Open the job's **Activity** tab — it is the checklist: CV → published → cover letter → job page →
applied → follow-up date.

1. **Open job page** and apply there with the two named PDFs (**Download both** on the Cover letter tab, or
   the files in the application folder); the answers can be copied from their tab.
2. Back in the app press **Mark applied today** on the checklist. This sets today's date and a follow-up
   date one week ahead.

The checklist's **Commit & push…** is §10 — it is not needed for applying; do it now or later.

### What the posting asks you to send

Under the checklist: **The posting asks for** — the documents the posting names (CV, cover letter — or "none
needed" —, certificates, transcript of records, certificate of enrolment, portfolio, references, work permit) and
what it wants stated (salary expectation, earliest start), each with the sentence that says so. The CV and the
letter are ticked by the app once they are saved to the application folder; the others you tick yourself when
you have the file ready.

A document the posting calls **optional** ("Anschreiben (optional)", "ggf.", "if available", "keine Pflicht", "nice
to have") or wants **later** ("die Immatrikulationsbescheinigung reicht später") is listed greyed with that word
behind it and does not count as open — tick it if you send it anyway. Only what is needed now counts in "N still
open".

**Where the posting and your facts disagree** the checklist says so in an orange line above the documents: "The
posting starts on 1 January 2027 — your facts say you can start 1 February 2027", "The posting says 20 h a week —
your facts say 10". Nothing is changed or hidden: say it in your letter, or change the fact in Settings →
Application facts. A fact without a day or a number ("nach Absprache") is not compared.

### People

**People** lists whom the posting names as a contact (name, e-mail, LinkedIn profile) — **Edit** makes the list
yours. **Find recruiters at <company> ↗** opens LinkedIn's people search in your browser; the app itself never
opens LinkedIn. Follow-ups are addressed to the first person of the list, with **Open in your mail app** when
there is an address.
A name is read in its own letters ("Frau Özlem Yılmaz", "Jana van der Berg"); a greeting uses the family
name, never "Frau Özlem".

## 9. Follow-ups

The **Pipeline** card of a sent application says how long ago it was sent ("applied 20.11. · 10 days ago").
**Mark applied** sets the follow-up date to **a week after the day you applied** — also when you enter an earlier
day (applied on the 18th, marked on the 28th: the follow-up was due on the 25th and Today says so at once).
If you cleared the follow-up date, Today still reminds you **after one week** and **after two weeks** without
a reply ("14 days ago, no reply — two weeks: follow up once more, or move on") — until you set a date, press
**Done · +7** (on the Today line or the Pipeline card: you followed up, ask again in a week), or the application
has news: a status that changed, a note, a next step. Editing a date is no news — the reminder stays. After three quiet weeks the card offers **Mark ghosted**. Above the
board: **Replies by CV category** — of the applications you sent with a technical / hybrid / business CV (the
category of the CV you **saved** for the application), how
many were answered (interview, offer or rejection) and how many led to an interview. A hint about which CV
works, not a statistic: with five applications one answer is 20 %.

When the follow-up date arrives the job appears under **Follow-ups due** on Home. **Draft e-mail** opens
its Activity tab; **Write follow-up e-mail** there writes a short, polite follow-up (one request) that you
copy into your mail program. Change the status
on the **Pipeline** board as answers come in (interview, offer, rejected, ghosted).
**📅 Calendar file** on Home downloads deadlines, interviews and follow-up dates for your calendar app.

### When you get an interview

On the job's **Activity** tab enter **Interview on**, the **time**, the **place or link** and the
**interviewer**, then **Save** — the application moves to *interview*. From then on:

- no follow-up reminders: they answered. The checklist has no "Follow-up date" step and the form no "Follow up
  on" while the status is *interview* or later; before the interview there is no e-mail to write ("nothing to chase");
- Today counts down under **Upcoming interviews** and links the **Prep** tab; the calendar file has the
  interview with its time (Berlin time, summer and winter) and place, and reminds you the day before and 30
  minutes before — without a time: at 09:00 the day before (download the file again after a change);
- the day after: **Draft thank-you** — a short thank-you addressed to the interviewer. If the interviewer is one
  of the job's **People** ("Frau Weber" for "Frau Dr. Jana Weber"), their address is filled in and **Open in your
  mail app** is there; nobody's address is guessed. It says nothing about what was said in the interview (the
  app was not there): add one line of your own. Press **Sent** when it is out;
- five days later without news: **Draft e-mail** — a follow-up that refers to the interview; **Done · +7** asks
  again in a week. A note, a next step or a new status counts as news and ends the reminder.

On a phone the **Pipeline** shows one column at a time — the tabs above the board; the Interview column first
when it has a card.

### Friday: the week in one card

From Friday to Sunday Today shows **Your week**: sent beside your goal, the answers of this week, open
follow-ups, interviews ahead, the answers per CV category (applications the app made no CV for have a row of
their own — they say nothing about which CV works) and next week's five as they look today.

### A posting that says "du"

A German posting that addresses you with "du" gets a letter that opens "Liebes Team von …" (or the greeting the
AI wrote — never "Sehr geehrte Damen und Herren") and answers in du. A subject line has no "(m/w/d)" or ":in".
German documents write "50 %", English ones "50%" — the CV and its letter the same way.

A letter, an answer or an e-mail keeps **one form of address**: if a sentence says "Sie / Ihnen / Ihr" in a du
document (or "du / dein / euch" in a formal one) the yellow box lists it — "sentences mix du and Sie" — and the
sentence stays; reword it before you send. Dates are written the way the language writes them ("3. Dezember 2026",
"3 December 2026"), never "2026-12-03".

## LinkedIn profile (once, 10 minutes)

**LinkedIn** in the sidebar writes the texts of your profile from the same bullet bank: a **headline**, the
**About** text and a **description per role**, in English or German (LinkedIn can keep both). Type what the
profile should be found for ("business / consulting roles"), choose the category whose summary fits, press
**Write kit** (one AI request). What you type there steers the AI and states nothing about you: a sentence of it
is a fact only when you tick **This is a fact** in the list under the line (see *How facts from your comments
work*) — what you want to learn or what a friend uses never reaches the profile. Each block shows its length against LinkedIn's limit and has a **Copy** button;
you paste the texts into LinkedIn yourself — the app sends nothing there.

The fact check is the letter's, and one step stricter for the roles: a description may only say what *that*
job's bullets say — "90 %" under the other employer is removed and listed. Title, company and dates beside
each description are your bank's; enter them in LinkedIn as they stand. Skills are your bank's skills list,
most relevant first. Read every text once before you paste it: the list under the skills says what was
removed and why.

## 10. Commit & push to Overleaf

Press **Commit & push…** — on the Activity checklist, in the green strip above the Make CV box or in the
saved CV's box. The app shows exactly which files it will publish (the application folder and `tracker.md`),
the commit message and **the repository it pushes to** — expect `github.com/ghassena94/jobHunt`; nothing
happens until you confirm. Then: `git pull --ff-only`, add exactly those files, commit, push.

In Overleaf: **Menu → GitHub → Pull GitHub changes**. Your tailored `cv.tex` is then in
the project. (Connected to Overleaf directly — the section *Connect your Overleaf CV* — the dialog names
`git.overleaf.com/<project id>` and the files are in the project as soon as the push is done.)

**After the rename.** Overleaf remembers the repository it was linked to. If the pull there fails, or the
GitHub menu still names the old repository: **Menu → GitHub → unlink**, then link the project to
`ghassena94/jobHunt` again and pull. Your files in Overleaf and on GitHub are not touched by re-linking.

---

## Check your bullet bank (CVs page, 5 minutes, now and then)

**CVs → Bullet bank check** is a read-only report on `master_cv.tex`: every **number that more than one bullet
states** ("50%" in three bullets reads like one result counted three times — an interviewer will ask which is
which), pairs of **nearly identical bullets**, and pairs that say nearly the same **with different numbers**. The
app never edits the bank because of it — decide in Overleaf what to merge, reword or keep. Two wordings you mark
as one point in the bank (`% variant`) are not listed.

## Two checks only you can do

They were not possible while the app was built, so the first time is the test. Both are safe to try.

### A. An Anthropic API key (only if you want one — the subscription is enough)

1. Settings → paste the key → **Test connection** → expect *connected*.
2. Make one CV with it.
3. If the test or the CV fails, the message says why; switch back to **Use my Claude subscription**
   and note the message in `docs/VERIFICATION.md` §3.

The key is stored only in `~/.jobhunt/config.json` (readable by you alone) and is never shown again in
full.

### B. The first real push

1. Before you confirm **Commit & push**, read the dialog: the file list must contain only your new
   application folder and `tracker.md` / `job_leads_app.md`, and the repository must be
   `github.com/ghassena94/jobHunt`.
2. Confirm. Expect *pushed* and the reminder to pull in Overleaf.
3. On GitHub: one new commit with exactly those files. In Overleaf: pull, open the new `cv.tex`,
   compile.
4. If git refuses (for example because the remote has changes): nothing was pushed and nothing is lost —
   the message shows git's own words. **Sync** (bottom of the sidebar: *Sync · 4 min ago · 0 new*) →
   **Pull from GitHub & import** pulls; then try again.

Note: Overleaf compiles with pdfLaTeX, the app with tectonic. The page can differ by a line. If the
Overleaf PDF is the one you send, look at it once before sending.

---

## If something looks wrong

- **"JobHunt is not running"** — the terminal with `./run.sh` was closed. Start it again; nothing is lost.
- **A CV run fails** — the message names the cause (AI limit reached, posting missing, bank unreadable).
  Nothing half-made is stored. Try again.
- **"You have used 40 of 40 AI requests today"** — the app's own daily budget, not your Claude plan. Nothing
  was sent. Raise the number in Settings → AI budget, or go on tomorrow.
- **The app was closed while it prepared several jobs** — Home asks whether to resume. **Don't** costs
  nothing.
- **"I asked for something and it is not in the CV"** — look at the yellow box on top of the result; it says
  why and has the button. If there is no yellow box and it is still not there, write it again in the feedback
  box in other words — and tell `docs/UX_WALKTHROUGH.md`.
- **A bullet I added to the bank is wrong** — edit or delete the line in `master_cv.tex` (Overleaf, or any
  editor); the app only ever adds.
- **A lead is missing** — **Sync** at the bottom of the sidebar → **Import again** re-reads the jobs you added
  (`job_leads_app.md`), the job alerts (`job_leads_alerts.md`) and `tracker.md` from the CV repo. The two old
  hand-kept lists `job_leads.md` and `job_leads_remote.md` are no longer read: the jobs they brought stay in the
  app, but a row you add to them now does not appear — use **＋ Add job** or **📬 Fetch new jobs**.
- **A push or pull names the wrong repository** — Settings → CV repo shows where the folder points; the line
  under it has the one command that changes it.
- **The page shows something you just changed as unchanged** — it should not any more (the job is re-read
  on every tab change); reload the page and tell `docs/UX_WALKTHROUGH.md`.
- Everything the app keeps is in `jobhunt-app/data/` (its database and PDFs) and in your CV repo.
  Deleting `data/` resets the app; your CV repo is untouched.

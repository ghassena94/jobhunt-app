# JobHunt — your first real session

About 30 minutes, one real application at the end. JobHunt is for students looking for a **working-student job**
(Werkstudent), in any field. Nothing in this guide sends anything anywhere without a click from you: the app only talks to the AI
when you press a button.

## 1. Start the app (5 minutes the first time)

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows, macOS) or Docker Engine
with the compose plugin (Linux), and git. Open a terminal:

```sh
git clone https://github.com/ghassena94/jobhunt-app.git
cd jobhunt-app
docker compose up -d
```

The first start builds the image (a few minutes). Then open <http://127.0.0.1:8765>. The app keeps running in the
background; `docker compose down` stops it, `docker compose up -d` starts it again, `docker compose logs -f` shows
what it does. After `git pull` (a new version) start it with `docker compose up -d --build`.

**Everything the app keeps is in the folder `data/`** inside `jobhunt-app`: the database, your CV, your settings,
your API key and mailbox password, and the AI logins. **Never share or commit `data/`** — it is in `.gitignore`.
Deleting it resets the app.

On Linux, if the log says *JobHunt cannot write to ./data*: your user is not number 1000. Run
`echo "JOBHUNT_UID=$(id -u)" >> .env && echo "JOBHUNT_GID=$(id -g)" >> .env`, then `docker compose up -d` again.

On Windows the commands of this guide work in PowerShell as they are written (`docker compose …`). Only
`./docker.sh` and `./run.sh` need Git Bash or WSL; you do not need them.

A first start opens **Set up JobHunt** with six steps — every one can be skipped and done later (**Settings →
Setup steps**). The next sections are those steps.

## 2. Set up JobHunt (15 minutes)

1. **Connect an AI** — first, because a PDF or Word CV is read with it. One of three:
   - **Claude subscription** (Pro or Max): press **Log in to Claude**, open the sign-in page, sign in and paste the
     code it shows into JobHunt, then press **Finish login**. JobHunt tests the connection by itself.
   - **ChatGPT subscription** (Plus or Pro): press **Log in to ChatGPT (Codex)**, open the sign-in page and enter
     the one-time code JobHunt shows. JobHunt notices the login and tests the connection by itself.
   - **API key**: paste an Anthropic API key in **Settings → AI connection**.

   No terminal is needed (in one, `docker compose exec jobhunt claude auth login` or `… codex login --device-auth`
   does the same). The logins are kept in `data/` and survive `docker compose down` / `up`. **Test connection** sends one small
   request and says whether it works; the step is done only once a test went through.
2. **Upload your CV** — a PDF, a Word file (.docx), a LaTeX file (.tex) or text. JobHunt reads it and proposes a
   *bullet bank*: your CV as entries, bullets and skills to read and correct. **Write the bullet bank** saves it
   (with your file beside it) in `data/cv_repo`.
3. **Your targets** — the kinds of work you look for (see *Your targets* below). **✨ Suggest from my CV** proposes two or
   three (one AI request); change them as you like and press **Save targets**. Or add one by hand.
4. **Your profile** — the cities you look in (and whether remote jobs in your country count), the most hours a week
   you can work during the semester (20 at most), the languages you work in, and whether you are a Bachelor or a
   Master student. A city counts under its usual other spellings too (Munich = München = Muenchen). **Save profile.** The fit analysis
   and the cover letter start from it, the alert filter keeps only jobs in these places, Today offers them first.
5. **Set up job alerts** — JobHunt finds jobs only in the alert e-mails the job sites send you (it cannot create
   alerts itself). The guide has a link per city to the LinkedIn and Indeed search for *Werkstudent*, and one per
   target, such as *Werkstudent Steuern* (StepStone and
   Glassdoor optional): open it, turn the search into an alert. Then the Gmail label **Job Alerts** with its filter,
   a Google app password, **Connect mailbox…** and **Test mailbox** — it says *It works* or why not (wrong
   password, label missing).
6. **Fetch new jobs** — reads your alert e-mails for the first time. New alerts can take a day to arrive.

What to know about the CV upload:

- **Your own file is not changed.** The import writes new files beside it: `master_cv.tex` (the bullet bank),
  `application_cvs/base_cv.tex` (the starting CV every tailored CV is made from)
  and `resume.cls`. It never overwrites a bullet bank that is there.
- **Nothing is added to your CV.** The file you uploaded is the truth. A CV in moderncv or Awesome-CV is read by the
  app itself (no AI request); a plain LaTeX file, a PDF or a Word file is sorted by the AI — one request — which
  is told to copy, not to write. Either way every word and number of the proposal is compared with your file:
  *"1 item says something your CV does not"* lists the words that stand nowhere in it, and the bank is not
  written until you changed them — or ticked **These words are true and mine**. Only you may add to your CV.
- **How the tailored CVs look.** They are typeset with the app's own one-column class (`resume.cls`), not with
  your original template.

While you are in Settings, fill in **Application facts**: earliest start, hours per week, pay expectation, notice
period → **Save facts**. Cover letters may state these — and only these.

**No Claude plan, but ChatGPT?** Choose **Use my ChatGPT subscription**. It runs OpenAI's Codex CLI, which is in
the Docker image: in a terminal in the JobHunt folder run `docker compose exec jobhunt codex login --device-auth`
once, open the link it prints and enter the code, then press **Test connection**. The model list then shows the
Codex models of a ChatGPT plan, and each request counts against your plan's Codex limits.

Each "Generate", "Analyse fit" or letter is one or a few requests against your Claude
plan. The app makes a request only when you press such a button — with **one exception it tells you about**:
when you store the posting of a job you have **saved**, its fit analysis runs by itself (one request; the
Posting tab says so before you save, and **Settings → Automatic steps** switches it off). Nothing else.

**AI budget.** The app counts its requests and stops at a daily limit — 40 by default, about ten jobs with
their CVs and letters. **Settings → AI budget** shows "N of 40 used today" and lets you change the number (0 = no
limit); the sidebar shows the same counter beside *Settings*. At the limit nothing more is sent: the button
you pressed answers *"You have used 40 of 40 AI requests today — raise the limit in Settings or go on
tomorrow"*. It goes on the next day or after you raise the limit.

## 3. Your CV in the app (1 minute)

**Settings → Your CV** shows the bullet bank's health: per starting CV the entries and bullets it read, and a line
of `master_cv.tex` it cannot read, if there is one. The app writes into `data/cv_repo` only when you click:
**Add to bank** writes one bullet into `master_cv.tex` (see *How comments work*), and the upload writes the bank of a
new setup. Your applications and letters stay in the app's database.

## 4. Triage Today (5 minutes)

Home → **Today** lists what needs you, most urgent first:

- **✍️ Set your application facts** — the orange card on top until your **earliest start**, **hours per week** and
  **remote / on-site** preference are in Settings → Application facts. Only you know them: the app never guesses.
  Until they are set, your cover letters say nothing about your availability. Pay and notice period are yours to leave open.
- **🎤 Upcoming interviews** — "Interview in 3 days · Monday 7 December, 14:00 · Video call · with Tom Berg" →
  **Prep**. An application in the interview stage without a date asks for the date. See §9.
- **Follow-ups due** — applications without an answer; after an interview: the thank-you, later the question how
  it stands.
- **👻 Probably ghosted** — applications still *applied* with no reply 30 days after the last follow-up you sent
  (or, without one, the day you applied). **Confirm ghosted** sets the status; **Dismiss** keeps it *applied*. The
  app never sets ghosted on its own. See §9.
- **Closing this week** — saved jobs with a deadline.
- **Ready to send** — jobs that already have a CV and a cover letter.
- **Projects you planned to build** — an idea you gave a date ("Build by …"), in its last week; on the day the
  line asks **Done? Write what you built** (or **Not yet · +7**). See *Projects for this job*.
- **New since your last visit** — jobs new from your alerts, newest first.
- **N sent this week / goal 5** (top right of Today) — the applications you marked as sent from Monday to Sunday,
  beside your goal. The goal is a number in **Settings → Weekly goal** (0 = none); nothing else depends on it.
- **Closed or gone** — saved jobs you can no longer apply to; **Remove from Saved** clears them.

**On your first day** nothing is "new" — every job came in at once. Instead Today shows
**Start here — your newest leads**: up to eight jobs nobody has touched, newest first — only jobs a
working student can take (no internship, no full-time job, more hours than your profile's, no senior role), in
your profile's places or remote, each job once even when several alerts announced it, each company once (its newest job), and no
company you already have an application or a CV and letter waiting to be sent at. Work through them the same
way as through new jobs on any later day:

For each job press **Review** (the job opens in the app, on its Posting tab) or click a card's title (the
job site opens in a new browser tab). Read the posting, then **save** it — the bookmark icon in the corner of
its card; saved jobs are under **Saved** in the sidebar — **Archive** it (no longer available, not for me) or
leave it. Archived jobs leave Today and the lists; nothing is deleted, and **🗄 Archived** in the sidebar brings
one back with **Restore**. When you are through, press **Seen — clear the list**; from then on this place lists
the jobs that arrive later.

Chips worth reading: **≤ 20 h**, a pay chip, **⏳ closes in N days**, **🔁 reposted**, **✉ applied here**
(you already applied at that company — the app asks before you apply twice).

## Your targets

A **target** is a kind of work you are looking for, in your own words, for example "Data analyst" or "Tax & audit". You can
have up to five. Each has keywords, and a new job goes to the first target with a keyword in its title (no AI). A job that
matches none is under **Other jobs**. A short keyword such as "SAP" must be a word of its own; one of five or more letters
is also found inside a word ("steuer" in "Steuerberatung").

- **Change them** in **Settings → Your targets**: name, words, order (the first one that matches gets the job), themes.
  When a change moves jobs, JobHunt first says how many and from where to where, and saves after your yes. A new name or
  a changed theme moves nothing. Deleting a target deletes no job, no CV and no application.
- **Search words for job alerts**: what the alert guide puts behind "Werkstudent" ("working student" outside Germany,
  Austria and Switzerland) in the search links of this target, for example "Steuern". A new target takes its name when you
  leave them empty; empty them later and the target has no link of its own.
- **Sort again** (in the same place) puts all jobs where the saved targets say, archived ones too.
- **Themes** are the planets around a target. A job is on the first theme with a word in its title, else on "Other roles".
- **A starting CV of its own**: every CV starts from `application_cvs/base_cv.tex`. If one target needs another start, put
  a file at `data/cv_repo/application_cvs/<target>/base_cv.tex`, where `<target>` is the
  target's `key` in `data/settings/config.json` (its first name in small letters with dashes).
- **Move a job** with the list beside its place in the job's header, or with **Move it there** on the Fit tab when the AI
  suggests another target. A job you moved stays there.
- If you used JobHunt before there were targets, your three categories Technical, Hybrid and Business / IS are your targets
  now, with the same jobs. New jobs that match none of them go to **Other jobs** (they used to go to Hybrid). Your older
  jobs stay until you press **Sort again** or change the words of a target.

## Getting around: the sidebar, ⌘K and the Universe

- **The sidebar** is a slim row of icons that opens when you point at it. The pin beside the logo keeps it open; this
  browser remembers that. On a phone it is the ☰ menu. The bar on top hides while you scroll down and comes back as
  soon as you scroll up.
- **Day and night**: the sun or moon at the bottom of the sidebar switches the mode, and so does ⌘K → *Day mode* /
  *Night mode*. This browser remembers your choice; until you make one, JobHunt follows your system. The Universe
  stays dark, but by day a burning Sun stands far in its background and by night the Moon:
  click it, or **☀️ The Sun** / **🌙 The Moon** in the bar on top, to fly there; scroll to get closer, Esc to go back. Each target keeps its own colour by day
  and by night.
- **⌘K** (Ctrl K on Windows and Linux), or **Go to…** in the sidebar: type a few letters of a job, a company or a page
  and press Enter.
- **🪐 Universe** shows your jobs as a sky. Each sun is one of your targets, each planet a theme
  read from the job titles (no AI); jobs outside your targets circle a dim sun of their own, **Other jobs**, each small moon a job. Drag to turn, scroll to zoom, click a sun or a planet to go
  there, Esc to go back. **7 days / 14 days / 30 days / All** is this page's own window on the last alert; saved jobs and jobs you
  worked on always show, archived ones never.
- **At a planet, distance is time**: the newest jobs are right in front of you, older ones further out, behind gates such
  as "1 week ago". Fly with the scroll wheel or **W / S** (Shift: faster), steer with **A / D**, or drag the slider at the
  bottom. Click a job to open it; the list on the right holds the same
  jobs. It slides away as soon as you fly; the tab at the right edge or **L** brings it back, at the job you have reached.
  The green marks on the slider jump to a gate. **🚀 Fly through the latest jobs** does this
  with all jobs of the Universe or of one sun.

All jobs, Saved and the Pipeline work as before. If your system asks for reduced motion, the animations are off.

## New jobs from your alert e-mails: 📬 Fetch new jobs (1 minute, no AI)

**📬 Fetch new jobs** (top bar) reads the job-alert e-mails of **LinkedIn, Indeed, Glassdoor and StepStone** and adds
their jobs, newest first, marked **✦ new**. Only jobs in your profile's places and remote ones are kept, and no senior /
full-time / internship titles. Nothing in your mailbox is changed: the app opens only the Gmail label
**Job Alerts**, read-only — never the inbox.

Set up once:

1. **Gmail filter** (Gmail → Settings → Filters → Create a new filter). *From:*
   `jobalerts-noreply@linkedin.com OR jobs-noreply@linkedin.com OR indeed.com OR glassdoor.com OR info@jobagent.stepstone.de`
   → *Apply the label* **Job Alerts** (and, if you like, *Skip the Inbox*). **If your filter is
   older than StepStone support, add `info@jobagent.stepstone.de` to its From line** — the app never sees a mail that is
   not under the label. To bring in StepStone mails you already have, tick "Also apply filter to matching
   conversations" when you save the filter.
2. **Google app password** (needs 2-step verification): Google account → Security → App passwords → create
   "JobHunt", paste the 16 letters into the dialog the button opens. It is kept in `data/settings/config.json`,
   readable only by you. **Test mailbox** (setup step 5) checks the password and the label.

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

### The jobs list: by Last alert, and old jobs archived as Stale

**All jobs** shows the jobs an alert announced in the **last 7 days** by default; the buttons *24 h · 3 days ·
7 days · 14 days · 30 days · All* change the window. The window counts from a job's **Last alert** — the newest
day any alert announced it (a job you added by hand: the day you added it). Each card still shows its **Job
date** — the first alert, or the date its posting gives — and *last alert …* when an alert announced it again
later. **Saved** and **Archived** show every date, a job you touched (saved, a CV, an application, notes) is
always listed, and a search looks at every date.

At the end of every **📬 Fetch new jobs**, a job from an alert whose Last alert is **more than 60 days** old is archived as
**Stale** — unless you touched it: saved it, made a CV for it, have an application for it or wrote notes on it
(opening it does not count). A job you added by hand is never archived by itself. The message says *N jobs archived as stale* with **Undo**, which brings back exactly
those jobs; the Archived view keeps **Undo last archive** for the last fetch. A Stale job comes back by itself when an alert announces it again; one you archived yourself (not
for me, gone, other) stays archived. A job you restore is not archived again until a newer alert announces it.

**🗄 Archived** in the sidebar lists every archived job, filtered by reason, each with **Restore**. The old
*Berlin* and *Remote (DE)* lists are gone: those jobs came from a one-off search, not from alerts, and the ones
you had not touched were archived as Stale when you updated — your saved ones, the ones with a CV, an application
or notes stay, and **Restore these N** in the Archived view brings them all back.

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

Where the app already knows a company's board — because another of your jobs links to it — the search goes there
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
3. **CV tab:** until the job has a CV of its own, it shows the starting CV of the job's target — the one
   Generate starts from. Type a comment if you want ("emphasize Salesforce") and press **Generate**.
   If the job still has no posting, Generate first reads it from the job's own link — no AI
   request. When that is not possible (a LinkedIn link, a site that does not allow it) the app asks before it
   spends anything: *Paste the posting* or *Use the title only* — a CV made from a job title alone is rarely
   worth a request.
   About a minute. You get a one-page PDF on the left.
   **Which language?** Under the Auto / EN / DE buttons a line says it before you spend a request:
   *Language: German — the posting is German*. Auto follows the posting; EN or DE overrules it; so does a
   comment that asks for a language ("German CV"). The cover letter, the prep sheet and
   the follow-up e-mail follow the same rule, so an application is never in two languages — and once the
   job has a CV they follow **that CV**: *Language: German — like your CV for this job*, also when you made
   a German CV for an English posting. If you always want English (or German), set it once in
   **Settings → Language**.

## 6. Review what changed and the ATS check (5 minutes — do not skip)

To the right of the PDF, below the Generate box, there are three tabs:

- **What changed** — every change of this CV: bullets kept, reworded, added, dropped, what came from your comment,
  and what the app itself did (a bullet it could not place, a skill moved to another group). The app does not check
  your CV against your bullet bank: a request is carried out also when your bank has nothing on it, and this tab is
  where you see it. Read it — only you know whether it is true.
  If a line of the PDF sticks out of the right margin you see **⚠ 1 line too wide** beside *1 page ✓*
  and the bullet under *Too wide for the page*. Type "shorten the bullet about …" in the feedback box and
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

Read the PDF itself once, top to bottom. The ATS check catches broken text; nothing judges whether the CV is the
one you want to send but you.

## How comments work (read once — it saves you three regenerates)

A comment (before **Generate**) or feedback (before **Regenerate**) is read by the AI. Three different things
can happen to what you ask, and the result tells you which, **on top, before anything else**:

| You ask for … | Who does it | What you see |
|---|---|---|
| **Emphasis and wording** — "lead with the thesis", "shorter summary", "drop the plugin project", "German CV" | The AI. It chooses, orders and rewords bullets **of your bullet bank**, writes the summary, orders the skills. | The CV, and *What changed*. |
| **The page itself** — the text of a link in the header ("show only LinkedIn and GitHub, keep the link"), the title of a section ("call AI Projects just Projects") | **The app**, exactly as asked. The AI only passes the request on; it never writes your header. The address a link opens is never changed, and a renamed section **keeps its entries**. | Green: **✓ Changed by the app (no AI — exact)**. |
| **Something new about you** — "I extended the ORBIT benchmark and built an end-to-end pipeline …" | It is **your statement**, so this CV says it. | Blue: **New from your comment** — with **Add to bank…**. In *What changed*: *from your comment*. |
| Anything that could not be done — a layout the app can not make, a language it could not read, "search the web" | Nobody. | Yellow: **⚠ N things you asked for were not done** — each with *Why*, *What you can do*, and a button. |

### How facts from your comments work

What you write in a comment is yours: a sentence about something you did becomes a bullet of this CV and is offered
for your bullet bank (**New from your comment**, with **Add to bank…**). Nothing is ticked and nothing is checked
against your bank — read *What changed* before you send the CV. The same holds for the comment of a cover letter, and for **You said** in *Projects for this job*.

**The yellow box.** Every line is one request that is *not* in this CV. The button beside it is the way to
get it:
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
   every future CV and letter. `**two asterisks**` make bold.
3. **Preview the change** shows the one line that will be added to `master_cv.tex`, as a diff.
4. **Add to bank** writes it. Not before, and never by itself.

The file changes in `data/cv_repo` only (see §10). A *new project entry* is added with **Projects for this job**
(next section).

**Header & section titles — without the AI.** Below the feedback box of every CV: one field per link in your
header and per section title. Change a field, press **Apply — new version, no AI request**: the same CV with
the new text, in a few seconds. For every new CV and cover letter at once: **Settings → CV layout**. In a
German CV a title is translated ("Projects" → "Projekte"). The e-mail address cannot be given another text —
a recruiter's system must be able to read it.

**Address and phone number.** **Settings → CV layout → Address and phone**: type the new postal address or
phone number (empty = as in your CV file) and press **Save layout**. Every new CV and cover letter prints them;
the e-mail and the links stay as they are, and the AI cannot change them. A CV made before keeps its old header
until you open it and press **Apply** under *Header & section titles* — the new version says what changed.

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
not read it as a request* — with **Switch to …**. Each version says its own language at the top of *What changed* (*v3 · English*);
the line under the **Generate** button is about the *next* CV (*A new CV would be in: German — the posting is
German*), and **Regenerate** says that it keeps the version's language. To never get German by itself: **Settings → Language → Always English**.

What the AI still cannot do in a CV run: look anything up on the internet.

## Projects for this job (when the posting wants something your bank does not show)

In the CV studio of every job, below the feedback box: the card **Work on this CV**, row **Projects for this job**. The yellow box
opens it for you when you asked for projects ("search for some data quality projects that fit and add them").
On top it lists your past projects; below, it does two different things, and keeps them apart:

**Past projects — reuse, no AI request.** Every project you have written up already: in your bullet bank, on a CV of
any job (also *this CV only* ones), or in a draft. The best match with this posting comes first, with the words they
share; the search box finds the rest. A project is one row, whatever names and wordings it had.
- **A tick means: in the CV. No tick means: not in it.** The button on the right opens a row: choose the wording (the
  newest one in the CV's language is preselected) and untick single bullets.
- **With a CV:** the projects it prints are ticked. Tick or untick, read what goes in and what comes out, then **Update
  this CV**. You get a new version with the ticked projects, word for word, and no other; what you did not touch stays as
  it is. With no tick left the CV has no projects section. Nothing is cut to fit, and your bullet bank is not changed.
  If you press *Regenerate*, *Switch to …* or *Make it fit* first, the ticks are put into the CV before the AI starts,
  and an unticked project of your bank does not come back — unless your feedback names it or asks for projects.
- **Before the first CV:** tick, then **Generate**. The CV prints the ticked projects as they are and no other of your
  bank; the AI writes the rest. **Nothing ticked: the AI chooses** the projects that fit best, and they are ticked
  afterwards. **Generate new** prints the ticks you see, word for word — with no tick left, no projects. For the same CV
  in the other language use *Switch to …*: it translates the projects too.
- **Planned** marks a project you have not built yet. The CV says "(Planned)" beside it. **Mark as built…** (in the open
  row) lets you correct the text and saves it in your bullet bank; CVs made before stay as they are.
- **To build** lists ideas of other jobs that nobody has written up. They can not be added to a CV.

A wording in the other language is printed as it is; the page warns you.

**Ideas to build.** Press **Suggest projects — 1 AI request**. You get two or three
small projects that would close the gaps between this posting and your bullet bank: a title, what to build,
the tools, which requirements of the posting it would show, a rough effort in hours, and why it fits. Click an
idea to open or close it. An idea is something to *do*. It is never put on a CV and never into
your bank by the app. The ideas are kept with the job (opening the panel again costs nothing); **More ideas**
is one more request and brings different ones.

**Plan to build one: "Build by".** Every idea has a date field and **I will build this**. That sets a date on
the idea and nothing else (no AI request): the card then says *🛠 you plan to build this by …*, Home → Today lists
it in the last week before the day, and on the day asks **Done? Write what you built**. That button opens this
panel with the idea as the starting point and an **empty** "what you built" box — you write it; the app does not
fill it in from the idea. **Not yet · +7** moves the date a week; **Drop the plan** removes it. A plan is never a
fact: it is in no CV, no AI request and not in your bank, and the to-do ends only when you write, in your own
words, what you built.

**Your own project.** Write in the box what you actually built — a sentence is enough:

> built an end-to-end pipeline that tests image sorting impact on ML models downstream, extending ORBIT,
> Python, scikit-learn

(If one of the ideas is what you built, press **Start from this idea** first: the AI then knows what
the project is for. The idea stays an idea — only your own text counts as what you did.) **Write it professionally — 1 AI request**
gives you a card with two sides:

- **You said** — your text, editable. Press **Check again** after changing it — no AI request.
- **Professional version** — a title, a type line (the words beside the title, like "Applied AI / Operations
  Automation"), one to three bullets and an optional link — all editable.

Below it the app tells you, exactly, what the professional version says **beyond your text**:

- **✓ Every word of the professional version is from your text** — nothing was added. (A corrected typo, "ML"
  written out as "Machine Learning" and "Extension" for your "extended" count as your words.)
- **⚠ N words are not from your text** — each one is marked in orange under its field ("Kubernetes", "40",
  "senior"). Read them: **remove** what is not true on the right, or **write it into your text** on the left,
  then **Check again** (no AI request). The marks never stop you — you decide what goes into your bank.

**Add it to your bank.** Choose where it goes — *New entry in "Projects"* (your project section, under the
title this job's CV prints), or *As bullets under* one of your degrees or jobs — and press **Preview the
change…**. You see the lines that will be added to `master_cv.tex`, as a diff. Only **Add to bank** writes
them, in `data/cv_repo` only.

**Use in this CV.** A written project shows **Use in this CV (vN) — new version, no AI request**: the app puts
the entry into that CV word for word. Nothing is dropped to make room: if the CV gets longer than a page, the
version says so (**2 pages**) and you decide what goes — see *Length* below. No request is spent. Every CV you
generate afterwards can choose the project like any entry of your bank.

**Length: nothing is cut for you.** One page is what the AI aims for, but the app never removes a bullet by itself.
When a version is longer, **2 pages** stands beside the version buttons with **Make it fit on one page**: one AI
request that shortens bullets and takes out the least important ones. The new version lists every bullet it took
out or shortened ("Taken out in this version: …"). Or take out what you do not need yourself under *Edit this CV*.

**Work on this CV.** One card below the feedback box holds four rows: *What changed*, *Edit this CV*, *Projects for
this job* and *Header & section titles*. Click a row to open it; the one that was open closes. The head of the open row
stays in sight while you scroll, so you can close it from anywhere. How a version came about (your comment, what the app
changed itself, why the AI made it this way) is at the top of *What changed*; a box of its own appears only when
something needs you, such as a request that was not done.

*Make CV* and *Ask the AI for a change* close and open the same way, each on its own. The app remembers in this browser
which ones you closed, for every job. A running request and its errors stay visible when *Make CV* is closed.

**Edit this CV** shows your CV as an outline: click an entry to open it (or **Open all**). Every change makes a new version at
once — no AI request, and your bullet bank is not changed:
- **✕ / Delete entry / Delete section** — a bullet, an entry (also a degree or a job), or a whole section (summary and
  skills too);
- **Click a bullet or the summary** — rewrite it by hand (`**two asterisks**` make bold);
- **Change heading** — the heading this CV prints for an entry (title, the text beside it, the second line);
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
that you built it*, and every word is orange. When you have built the project, write under **You said** what you
built, in your own words, and press **Check again**. A CV line is something you can talk about in the interview.

What it costs: ideas 1 request, the professional version 1 request, everything else none. The counter in the
sidebar counts them.

## Prepare the interview for the CV you send (Prep tab)

Besides the questions for the job, the **Prep** tab has **Your CV vN, line by line — 1 AI request**. An
interviewer reads your CV and asks about its lines; for every bullet of that CV version you get:

- the **question** the line invites, and the one that follows a first, general answer;
- the **story** to have ready, as S · T · A · R (situation, task, action, result). Where your CV line does not
  say it — most lines state no situation and many no result — the sheet says **Have ready: …** and what to
  recall.
- **⚠ be ready to explain — from your comment** on every bullet that you stated in a comment and that is not
  in your bullet bank: nothing but your memory backs it, and a good interviewer asks exactly there.

The sheet belongs to one CV version. The panel starts with **the version you chose for the application** — the
CV you send — or, when none is chosen yet, the newest; **For which CV?** lets you choose another one (its stored
sheet is shown; a new one costs one request).

## 7. Choose the CV for the application (1 minute)

**Use for the application** (above the PDF, and again at the end of the review column) marks this version as
the CV you send (**chosen ✓**) and adds the job to your applications as *to-apply*. Nothing is written into your
CV repo and nothing leaves your computer. A green strip above the Make CV box then says what is left —
**Next: cover letter →**, **Apply checklist**.
**Download PDF** on the CV tab gives you the PDF under the name a recruiter files it by —
`Example_Alex_CV_Siemens.pdf` (your name as it is in the CV's header, then the company). Drag it into the
portal's upload box.

### The cover letter as a PDF

A portal wants two PDFs. On the **Cover letter** tab, first get the text: **Write letter** on the right (one
request; a comment like "mention I can start in January" is optional) — or type your own and **Save edits**.
Then, under the text:

1. **Recipient** — the company, and its address when the posting states one. Change the lines if you
   know better (a contact person, a department); empty the box to get the default back.
2. **Make PDF** — the letter in your CV's design: the same header with your name and contact lines, the
   date in the letter's language ("Berlin, 29. November 2026"), a subject line ("Bewerbung als …" /
   "Application for …"), your text, room for a signature. Nothing is sent to an AI for it; it takes a
   second or two. You want **1 page ✓** and **text readable ✓** beside the button — a letter that is too
   long is first set a little smaller (10.5 pt, 10 pt) and then says "2 pages — shorten the letter".
   **"a line runs out of the margin"** means a link or an id in your letter is too long to break: shorten
   it or put it on a line of its own (the PDF is made anyway).
3. **Download both** — the CV and the letter, named `Example_Alex_CV_<Company>.pdf` and
   `Example_Alex_Anschreiben_<Company>.pdf` (`…_Cover_Letter_…` for an English letter). The browser may
   ask once whether the page may download two files.
The text on the left stays the source: edit it, press **Make PDF again**. Read the PDF once before you
upload it.

**Read the letter before you send it.** The app does not check it against your bank: what
the AI wrote stays, and only you know whether it is true. A greeting names a person only if the posting (or your
comment) does — otherwise the plain greeting is used and the **Notes** beside the text say so. A letter written
before the app stopped checking may list sentences it took out: **Put back** returns one where it stood (no AI
request).

## 8. Apply, then mark applied (the application itself)

Open the job's **Activity** tab — it is the checklist: CV chosen → cover letter → job page opened →
applied → follow-up date.

1. **Open job page** and apply there with the two named PDFs (**Download both** on the Cover letter tab).
2. Back in the app press **Mark applied today** on the checklist. This sets today's date and a follow-up
   date one week ahead.

### What the posting asks you to send

Under the checklist: **The posting asks for** — the documents the posting names (CV, cover letter — or "none
needed" —, certificates, transcript of records, certificate of enrolment, portfolio, references, work permit) and
what it wants stated (salary expectation, earliest start), each with the sentence that says so. The CV and the
letter are ticked by the app once a CV is chosen and a letter is written; the others you tick yourself when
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
has news: a status that changed, a note, a next step. Editing a date is no news — the reminder stays.
With no reply **30 days after the last follow-up you sent** (**Done · +7**; without one: after the day you applied)
the application is **probably ghosted**. Anything you recorded on it since — a note, a next step, an interview, a
status — counts as a reply; moving the planned follow-up date does not. Today lists it under **👻 Probably ghosted**
with **Confirm ghosted** and **Dismiss**, and the Pipeline card offers **Mark ghosted**. Only you set the status. A
dismissed suggestion comes back only after you follow up again and another 30 days pass without a reply. Above the
board: **Replies by target** — of the applications you sent, by the target of the CV you **chose** for the application, how
many were answered (interview, offer or rejection) and how many led to an interview. A hint about which CV
works, not a statistic: with five applications one answer is 20 %.

When the follow-up date arrives the job appears under **Follow-ups due** on Home. **Draft e-mail** opens
its Activity tab; **Write follow-up e-mail** there writes a short, polite follow-up (one request) that you
copy into your mail program. Change the status
on the **Pipeline** board as answers come in (interview, offer, rejected, ghosted).

**Rejected** always asks for the **Rejection stage**: *before any interview* or *after an interview*. The card and
the Activity tab show it, and above the board **Rejections** counts them per stage — do your CVs get you to
interviews? A rejection recorded before the app asked shows *stage not recorded*; **Record where you were rejected**
on its Activity tab adds it. Moving a rejected application back (they wrote again) clears the stage.

### When you get an interview

On the job's **Activity** tab enter **Interview on**, the **time**, the **place or link** and the
**interviewer**, then **Save** — the application moves to *interview*. From then on:

- no follow-up reminders: they answered. The checklist has no "Follow-up date" step and the form no "Follow up
  on" while the status is *interview* or later; before the interview there is no e-mail to write ("nothing to chase");
- Today counts down under **Upcoming interviews** and links the **Prep** tab;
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
follow-ups, interviews ahead, the answers per target (applications the app made no CV for have a row of
their own — they say nothing about which CV works).

### A posting that says "du"

A German posting that addresses you with "du" gets a letter that opens "Liebes Team von …" (or the greeting the
AI wrote — never "Sehr geehrte Damen und Herren"). A subject line has no "(m/w/d)" or ":in".
German documents write "50 %", English ones "50%" — the CV and its letter the same way.

A letter or an e-mail keeps **one form of address**: if a sentence says "Sie / Ihnen / Ihr" in a du
document (or "du / dein / euch" in a formal one) the yellow box lists it — "sentences mix du and Sie" — and the
sentence stays; reword it before you send. Dates are written the way the language writes them ("3. Dezember 2026",
"3 December 2026"), never "2026-12-03".

## 10. Your CV and your data

Your applications and letters live in the app's database; your CV (the bullet bank and the file you uploaded) in
`data/cv_repo`. They change only when you click **Add to bank**, write a project into the bank or upload a CV. The
app runs no git and sends none of it anywhere but to the AI you connected, when you press a button. Back up `data/`
when you like — and never share it.

---

## Check your bullet bank (CVs page, 5 minutes, now and then)

**CVs → Bullet bank check** is a read-only report on `master_cv.tex`: every **number that more than one bullet
states** ("50%" in three bullets reads like one result counted three times — an interviewer will ask which is
which), pairs of **nearly identical bullets**, and pairs that say nearly the same **with different numbers**. The
app never edits the bank because of it — decide in `master_cv.tex` (any editor) what to merge, reword or keep. Two wordings you mark
as one point in the bank (`% variant`) are not listed.

## A check only you can do

It was not possible while the app was built, so the first time is the test. It is safe to try.

### A. An Anthropic API key (only if you want one — the subscription is enough)

1. Settings → paste the key → **Test connection** → expect *connected*.
2. Make one CV with it.
3. If the test or the CV fails, the message says why; switch back to **Use my Claude subscription**
   and keep the message.

The key is stored only in `data/settings/config.json` (readable by you alone) and is never shown again in
full.

### B. Your ChatGPT subscription (Codex CLI)

Built and tested against a stand-in for `codex`; the first real run is yours.

1. In a terminal in the JobHunt folder: `docker compose exec jobhunt codex login --device-auth` (sign in with
   ChatGPT at the link it prints).
2. Settings → **Use my ChatGPT subscription** → **Test connection** → expect *connected*.
3. Make one CV with it. If the test or the CV fails, keep the message: it says whether the login, the plan's
   limit or the answer was the problem.

Note: the app typesets with tectonic; another LaTeX tool (pdfLaTeX in an online editor) can break a page one
line differently. If you send a PDF made elsewhere, look at it once before sending.

---

## If something looks wrong

- **"JobHunt is not running"** — Docker Desktop was closed or the container stopped. `docker compose up -d` in
  the `jobhunt-app` folder starts it again; nothing is lost.
- **A CV run fails** — the message names the cause (AI limit reached, posting missing, bank unreadable).
  Nothing half-made is stored. Try again.
- **"You have used 40 of 40 AI requests today"** — the app's own daily budget, not your Claude plan. Nothing
  was sent. Raise the number in Settings → AI budget, or go on tomorrow.
- **"I asked for something and it is not in the CV"** — look at the yellow box on top of the result; it says
  why and has the button. If there is no yellow box and it is still not there, write it again in the feedback
  box in other words.
- **A bullet I added to the bank is wrong** — edit or delete the line in `master_cv.tex` (any
  editor); the app only ever adds.
- **A job is missing** — jobs live in the app's database, not in the CV repo: **📬 Fetch new jobs** reads new
  alert e-mails, **＋ Add job** adds one by hand. A job from an alert is only kept when its place is one of
  **Settings → Your profile** (or it is remote, if ticked).
- **The page shows something you just changed as unchanged** — it should not any more (the job is re-read
  on every tab change); reload the page.
- Everything the app keeps is in `jobhunt-app/data/`: the database and PDFs, your CV (`data/cv_repo`), your
  settings and secrets (`data/settings`) and the AI logins (`data/home`). Deleting `data/` resets the app.

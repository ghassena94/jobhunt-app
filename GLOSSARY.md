# JobHunt

JobHunt helps one candidate (a student looking for a working-student job) reach a first interview, above all with a CV that fits each job: it collects jobs from job-platform alerts, tailors the CV (and, when asked, a cover letter) for each job and tracks every application. What happens after the first interview is out of scope for now.

## Jobs and where they come from

**Job**:
An opening the candidate might apply to, known from one or more **Alerts**.
_Avoid_: lead, vacancy, offer

**Posting**:
The ad text of a **Job** as the employer or **Platform** publishes it.
_Avoid_: job description, listing

**Alert**:
An e-mail from a **Platform** that announces one or more **Jobs**; Alerts are the only source of Jobs.
_Avoid_: search result, notification

**Platform**:
A job site whose **Alerts** JobHunt reads (LinkedIn, Indeed, Glassdoor, StepStone); one **Job** can come from several Platforms.
_Avoid_: source, board, portal

**Theme**:
What the work of a **Job** is about (Data & Analytics, Software Development, SAP & ERP, …), read from its title with the keywords of the **Target** it belongs to; each Target has its own Themes, and a Job that matches none is under "Other roles".
_Avoid_: topic, field, planet (that is only how the Universe page draws it)

**Job date**:
The earliest date any **Alert** announced the **Job**, or the publication date in its **Posting** when the Posting gives one.
_Avoid_: posted date, publication date (unless taken from the Posting)

**Last alert**:
The most recent date an **Alert** announced the **Job**; a repost moves it forward and makes the Job fresh again.
_Avoid_: last seen, repost date

## The candidate

**Target**:
A kind of work the candidate is looking for, in their own words ("Data analyst", "Tax & audit"), with the keywords that sort the **Jobs** by title and its own **Themes**, and the search words for its job alerts. The candidate has none to five, the most important first: the first Target with a keyword in the title gets the Job, and a Job no Target matches is one of the "Other jobs". A Job the candidate moved by hand stays where they put it. Without any Target every Job is under "All jobs".
_Avoid_: category, field, track, sun (that is only how the Universe page draws it)

**Starting CV**:
The CV every tailored CV is made from. There is one for all Targets; a Target may have its own.
_Avoid_: base CV (except in the file name `base_cv.tex`), template

**Profile**:
What the candidate looks for, set in Settings: the places (cities, and remote in one country), the most hours per week they can work during the semester, the languages they work in, and whether they are a Bachelor or a Master student. For now always a working-student job. The AI prompts, the **Alert** filter and Today read it.
_Avoid_: preferences, search criteria, settings (for these three)

## Ranking

**Interview chance**:
How likely an application to a **Job** is to reach an interview, as judged by the AI analysis, together with the CV changes and projects that would raise it. (Planned; how it is scored is still open.)
_Avoid_: fit score, match, fit

## Archive

**Archived**:
A **Job** taken out of the working lists but still findable and restorable; it always carries a reason (**Stale**, **Gone**, not for me, other).
_Avoid_: deleted, hidden

**Stale**:
The archive reason for a **Job** whose **Last alert** is more than 60 days old and that is not **Touched**.
_Avoid_: old, expired

**Touched**:
A **Job** the candidate saved, made a CV for, applied to or wrote notes on; a Touched Job is never archived automatically.
_Avoid_: active, engaged

**Gone**:
The archive reason for a **Job** whose **Posting** is no longer online.
_Avoid_: deactivated, closed

## Applications

**Application**:
The candidate's attempt at one **Job**, from deciding to apply through to an offer, a rejection or being ghosted. It lives only in JobHunt's own database: no folder or file in the **CV repo** stands for it.
_Avoid_: tracker row, application folder, pipeline entry

**Ghosted**:
An **Application** the employer stopped answering; JobHunt suggests it, and only the candidate sets it.
_Avoid_: no response, dead

**Rejection stage**:
The point in an **Application** where the employer said no: before any interview, or after one.
_Avoid_: rejection reason

## CV and projects

**CV repo**:
The folder `data/cv_repo` that holds the candidate's CV: the file they uploaded, the bullet bank and the **Starting CV** made from it. JobHunt reads it and writes to it only when the candidate imports a CV or adds to the bank; the CV is edited in the app. It runs no git: nothing is pulled, committed or pushed.
_Avoid_: workspace, Overleaf project

**Project idea**:
A project the candidate could build to raise their **Interview chance**; it is advice and never goes onto a CV as it stands. Once the candidate writes it up it is a **Past project**, **Planned** until it is built.
_Avoid_: suggested project, recommendation

**Past project**:
A project the candidate already has written up, in the bullet bank, on an earlier CV or as a draft, that can be put on the CV of another **Job**. However many names and wordings it has had, it is one Past project.
_Avoid_: memory, similar project, reusable project, suggested project

**Planned**:
A **Past project** the candidate has written up but not built yet; it may go on a CV, and the CV says "(Planned)" beside it until the candidate marks it built.
_Avoid_: idea, future project, unfinished

## Trying JobHunt

**Demo mode**:
A way to try JobHunt with one made-up **Job**, its tailored CV and cover letter already made, apart from any real candidate's data and without a mailbox or an AI login.
_Avoid_: sandbox, trial, test mode

# Setup guide for new users

JobHunt runs on your own computer in Docker, the same way on Windows, macOS and Linux. Setup takes about 20 minutes.
It is made for students looking for **working-student jobs** (Werkstudent), in any field.

## What you need

- **Docker**: [Docker Desktop](https://www.docker.com/products/docker-desktop/) on Windows or macOS, or Docker Engine
  with the compose plugin on Linux. Start it once and wait until it says it is running.
- **git**: [git-scm.com](https://git-scm.com/downloads).
- **An AI**, one of these:
  - a Claude subscription (Pro or Max),
  - a ChatGPT subscription (Plus or Pro),
  - or an Anthropic API key (you pay per request).
- **A Gmail account** that receives your job alerts, with 2-step verification switched on (needed for an app password).
- **Your CV** as PDF, Word (.docx), LaTeX (.tex) or text.

## 1. Install and start

Open a terminal (on Windows: PowerShell) and run:

```sh
git clone https://github.com/ghassena94/jobhunt-app.git
cd jobhunt-app
docker compose up -d
```

The first start builds the image and takes a few minutes. Then open <http://127.0.0.1:8765> in your browser.
The app opens **Set up JobHunt** with six steps. Each one can be skipped and done later from Settings.

## 2. Connect an AI

| You have | In the app |
| --- | --- |
| Claude subscription | press **Log in to Claude**, open the sign-in page, sign in, paste the code it shows back into JobHunt |
| ChatGPT subscription | press **Log in to ChatGPT (Codex)**, open the sign-in page and enter the one-time code JobHunt shows |
| Anthropic API key | paste the key |

No terminal is needed. If you prefer one, run in the `jobhunt-app` folder:
`docker compose exec jobhunt claude auth login` or `docker compose exec jobhunt codex login --device-auth`.

Then choose the same option and press **Test connection**. The step is done only when the test works.
Your login is stored in the `data/` folder and survives restarts.

## 3. Upload your CV

Upload your CV file. The app proposes a **bullet bank**: your CV split into entries, bullets and skills.
Read it, correct what is wrong, and save it. Every tailored CV is built from this bank.

## 4. Choose your targets

A target is a kind of work you look for, for example "Data analyst" or "Tax & audit". Press **Suggest from my CV** and
change what the AI proposes, or add one by hand with a name and a few words from such job titles. Then **Save targets**.
You can skip this: all jobs are then in one list.

## 5. Fill in your profile

Your cities (and whether remote jobs in your country count), the most hours a week you can work, your languages,
and Bachelor or Master. Jobs outside your places are filtered out.

## 6. Set up job alerts

JobHunt finds jobs only through the alert e-mails that job sites send you. The app gives you the links:

1. Open each LinkedIn and Indeed link from the setup page (StepStone and Glassdoor are optional), sign in on that
   site, and press its **Create alert** / **Job alert** button. Choose daily e-mails.
2. In Gmail, create a filter for these alert e-mails that applies the label **Job Alerts** (the exact name).
   The setup page lists the sender addresses.
3. Create a Google **app password**: Google account → Security → 2-Step Verification → App passwords.
   It is 16 letters. Your normal password does not work.
4. Enter your Gmail address and the app password in the app and press **Test mailbox**.

The app only reads the label **Job Alerts**, never your inbox, and never changes or deletes an e-mail.

## 7. Fetch jobs and make your first CV

Press **Fetch new jobs**. Alerts arrive from the next day on, so the first fetch may find few jobs.

For a job: **Make CV** → paste the posting text (LinkedIn postings must be pasted) → **Generate**. Read
*What changed*: it lists every change. The AI may add skills from the posting, so check the CV before you send it.
Then **Download PDF**, and optionally write the **Cover letter**.

## Everyday commands

Run these in the `jobhunt-app` folder:

| Command | What it does |
| --- | --- |
| `docker compose up -d` | start the app |
| `docker compose down` | stop it |
| `git pull` then `docker compose up -d --build` | update to the newest version |
| `docker compose logs -f` | show what the app is doing |

## Your data

Everything the app keeps is in the `data/` folder: your CV, jobs, settings, API key, mailbox password and AI login.
**Never share, upload or commit `data/`.** To back up, copy the whole folder while the app is stopped.

## If something goes wrong

- **The page does not open:** is Docker running? Run `docker compose ps`; it should say *healthy*.
- **Port 8765 is taken:** put a line `JOBHUNT_PORT=9000` in a file named `.env` in the folder, run
  `docker compose up -d`, and open <http://127.0.0.1:9000>.
- **"Not logged in" on Test connection:** press the Log in button from step 2 again.
- **Linux, "cannot write to ./data":** run `echo "JOBHUNT_UID=$(id -u)" >> .env && echo "JOBHUNT_GID=$(id -g)" >> .env`,
  then `docker compose up -d`.
- **Test mailbox fails:** use the 16-letter app password, not your normal one, and check the label is named exactly
  **Job Alerts**.

More detail on every screen: [`USER_GUIDE.md`](USER_GUIDE.md).

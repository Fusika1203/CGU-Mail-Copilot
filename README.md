# CGU Mail Copilot

A local app that helps international students at Chang Gung University read university emails, which are mostly in Traditional Chinese with details in attachments. Each email becomes an action card (priority, deadline, required actions) in the student's own reading language plus English, and Ask AI answers questions across saved emails with citations. It uses the CGU AIR API.

## Project layout

```text
CGU Mail Copilot/
├── backend/             # FastAPI API (inbox, Ask AI, digest, fetch)
├── frontend/            # React + Vite UI
├── sample_data/         # 12 simulated emails for demos (committed)
├── data/                # SQLite DB and runtime files (never committed)
├── scripts/             # Seed, test and debug scripts
├── tests/               # Offline unit tests (no API calls)
├── docs/                # Team roadmap: multilingual RAG plan
├── email_processor.py   # Email + attachment extraction and summarization pipeline
├── db_writer.py         # SQLite persistence and dedup
├── requirements.txt     # Python dependencies
└── CLAUDE.md            # Technical notes: architecture, summary format, conventions
```

## Install

**Get the code:** clone the repository, or click **Code > Download ZIP** on GitHub and unzip it.

```powershell
git clone https://github.com/Fusika1203/CGU-Mail-Copilot.git
cd CGU-Mail-Copilot
```

**Windows:** double-click `setup.bat`. It checks for Python 3.11+ and Node.js 20.19+ (and offers to install them with `winget` if they are missing), creates `.venv`, installs the Python and frontend packages, and can start the app at the end. Run it again at any time: it only adds what is missing. After that, start the app with `start-mail-copilot.bat` and add your CGU AIR key in **Settings > Connection** (see below).

To fetch real mail you also need classic Outlook on Windows (the new Outlook has no COM interface) or Apple Mail on a Mac.

## Quick start with demo data

You do not need Outlook or real emails to see the UI. To install by hand (or on macOS and Linux):

```powershell
# 1. Python environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Demo database: 12 simulated notices
python scripts/seed_demo_db.py

# 3. Backend
uvicorn backend.main:app --port 8001 --reload
```

```powershell
# 4. Frontend, in a second terminal
cd frontend
npm install
npm run dev
```

On macOS or Linux, use `source .venv/bin/activate` instead. Fetch needs classic Outlook on Windows or Apple Mail on a Mac; everything else works the same.

Open `http://localhost:5173`. The frontend proxies `/api` to the backend on port `8001`. On Windows, `start-mail-copilot.bat` starts both.

The Inbox works from the demo database alone. Summaries, Ask AI and Digest call CGU AIR, so they need your own key:

1. Sign in at [air.cgu.edu.tw/mercuryapi/me](https://air.cgu.edu.tw/mercuryapi/me) with your CGU Microsoft 365 account and click **Copy the key**.
2. In the app, open **Settings > Connection** (it opens there while no key is saved), paste the key and click **Save key**.

The app checks the key with CGU AIR's model list (no AI call), then writes it to `.env` in the project folder. Git ignores `.env`, the key is never sent back to the browser, and it works at once without a restart. Each student uses their own key and weekly quota. You can also put `CGU_API_KEY=...` in `.env` by hand (see `.env.example`).

## Settings

Open **Settings** with the gear button in the bottom-left corner of the sidebar.

| Section | What it controls |
| --- | --- |
| Student profile | Degree, study stage, program, Chinese level, ARC and dorm status, interests, priority contacts, less relevant topics. Inserted into prompts as `{{student_profile}}`. |
| Prompts | The email summary prompt (edit, insert variables, import a `.txt`/`.md` file, preview the full prompt, test it on a pasted notice), plus extra instructions for Ask AI and Digest. |
| Defaults | Inbox summary language (each teammate can read summaries in Chinese, Vietnamese, Thai, English or 6 other languages), default answer language for Ask AI and Digest, Ask AI context size, Digest and Fetch starting values. |
| Connection | The CGU AIR key, and the AI models: Saver, Balanced (recommended: the most accurate model for summaries and pictures, a low-cost one for Ask AI and Digest), Best quality, or a model per job. Also shows the database, settings file and Outlook availability. |

Settings are saved per computer in `data/settings.json`, which git ignores, so each teammate can experiment with their own prompt. The safety rule and the output format stay locked in `backend/services/prompts.py`, because the inbox parses those exact fields; the sample prompt there is the team default.

On the first run, the app asks for your reading language, degree and a short profile. The profile is sent to CGU AIR inside every prompt, so keep student IDs and phone numbers out of it.

## Demo data

`sample_data/demo_emails.json` holds 12 simulated notices in the same format the pipeline stores: scholarship, course registration, dormitory, thesis defense, ARC renewal, a lecture, an internship session, system maintenance, a congratulations notice, one phishing email with a planted prompt-injection line for safety tests, a correction that extends the scholarship deadline, and a notice whose body and attachment give different dates (see Deadline tracking). Every office, address and link in it is fictional.

Their student-facing fields are in Vietnamese, to show a reading language other than English; every email also carries English fields, and the summary panel switches between the two. To reset the demo database: `python scripts/seed_demo_db.py --force`.

The summaries were prepared for the demo: none was produced by running the pipeline. Five notices (#1, #2, #3, #11, #12) also carry a short made-up original text, and their Verified badge comes from the app's real date check on that text. So the phishing email (#10) shows what a good result looks like, not that the model resists prompt injection, and the same holds for the date conflict in #12. The dates are set for the poster and the final presentation (15 to 21 December 2026): the scholarship (#1, corrected by #11), dormitory (#3) and committee list (#12) notices are all in This week then, none under Missed.

## Deadline tracking

Schools often change a deadline by sending a new email, and a body and its attachment sometimes disagree. The app handles both:

- **Inside one email**: the summary prompt asks for `Deadline sources` (each date with where it appears: email body or attachment name) and `Deadline conflict` (`None`, or one sentence naming both dates and sources). The card shows a warning and suggests confirming with the office.
- **Across emails**: `backend/services/deadline_tracking.py` links a later notice to an earlier one when it says a date changed (更正, 延長, extended, postponed…), comes from the same sender or a CGU address, and shares the Outlook conversation or a near-identical subject. It must also name a new date and arrive no later than a week after the old deadline, so reminders and recurring notices are left alone. The old card then shows the new date with a "Date changed" badge, and Ask AI and Digest are told to use the newer date and cite both emails. No LLM call, so it costs no quota.

## Verified dates

When an email is fetched, plain code looks for the card's deadline in the original text (subject, body, attachment text) and keeps the sentence it found. The card then shows **Verified** with that sentence. If the date is in none of them, or only in a picture that the vision model read, it shows **Check original**. Verified means that the date is written in the email, not that the notice itself is right. It costs no quota. Emails saved before this feature show no badge until they are summarized again.

## Search in Ask AI

Ask AI finds emails in two ways: by words (with synonyms and dates in English, Vietnamese, Chinese and Thai) and by meaning, so "Does the school give foreign students money?" finds the scholarship notice. For the second way, the summary of each saved email and each question are sent to CGU AIR, which returns a vector (model `bge-m3`). The vectors stay in your local database. If CGU AIR is not reachable, the search by words still works. The first start with many saved emails makes their vectors in the background (about half a minute for 700 emails).

## Data and secrets

Never commit `.env`, `.venv/`, `data/`, any SQLite database, real email content or attachments, or `frontend/node_modules/`. Screenshots from `frontend/test_ui.mjs` go to `frontend/test_screenshots/`, which is ignored because they can show real inbox data.

## Tests

```powershell
python tests/test_settings.py; python tests/test_digest.py; python tests/test_ask_ai.py; python tests/test_semantic.py; python tests/test_deadline_tracking.py; python tests/test_deadline_check.py
$env:CGU_API_KEY="dummy"; python tests/test_dedup.py; python tests/test_pipeline.py
cd frontend; npx tsc -b; npx eslint src
```

None of them call CGU AIR or touch `data/`.

## License

Our code is released under the [MIT License](LICENSE). The libraries it uses keep their own licenses. In particular, PyMuPDF, which reads the PDF attachments, is licensed under AGPL-3.0 or a commercial license, so check its terms before you distribute the app or offer it as a service.


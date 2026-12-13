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

## Quick start with demo data

You do not need Outlook or real emails to see the UI.

```powershell
# 1. Python environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Settings: copy the template, then add your own CGU AIR key
copy .env.example .env

# 3. Demo database: 12 simulated notices
python scripts/seed_demo_db.py

# 4. Backend
uvicorn backend.main:app --port 8001 --reload
```

```powershell
# 5. Frontend, in a second terminal
cd frontend
npm install
npm run dev
```

On macOS or Linux, use `source .venv/bin/activate` and `cp .env.example .env` instead; everything except Fetch (which needs Outlook on Windows) works the same.

Open `http://localhost:5173`. The frontend proxies `/api` to the backend on port `8001`. On Windows, `start-mail-copilot.bat` starts both.

The Inbox and Digest views work from the demo database alone. Ask AI and summarization call the LLM, so they need a valid `CGU_API_KEY` in `.env`. Fetching real mail needs Outlook on Windows.

## Settings

Open **Settings** with the gear button in the bottom-left corner of the sidebar.

| Section | What it controls |
| --- | --- |
| Student profile | Degree, study stage, program, Chinese level, ARC and dorm status, interests, priority contacts, less relevant topics. Inserted into prompts as `{{student_profile}}`. |
| Prompts | The email summary prompt (edit, insert variables, import a `.txt`/`.md` file, preview the full prompt, test it on a pasted notice), plus extra instructions for Ask AI and Digest. |
| Defaults | Inbox summary language (each teammate can read summaries in Chinese, Vietnamese, Thai, English or 6 other languages), default answer language for Ask AI and Digest, Ask AI context size, Digest and Fetch starting values. |
| Connection | Read-only: API key present or not, models, database, settings file, Outlook availability. |

Settings are saved per computer in `data/settings.json`, which git ignores, so each teammate can experiment with their own prompt. The safety rule and the output format stay locked in `backend/services/prompts.py`, because the inbox parses those exact fields; the sample prompt there is the team default.

The profile is sent to CGU AIR inside every prompt, so keep student IDs and phone numbers out of it.

## Demo data

`sample_data/demo_emails.json` holds 12 simulated notices in the same format the pipeline stores: scholarship, course registration, dormitory, thesis defense, ARC renewal, a lecture, an internship session, system maintenance, a congratulations notice, one phishing email with a planted prompt-injection line for safety tests, a correction that extends the scholarship deadline, and a notice whose body and attachment give different dates (see Deadline tracking). Every office, address and link in it is fictional.

Their student-facing fields are in Vietnamese, to show a reading language other than English; every email also carries English fields, and the summary panel switches between the two. To reset the demo database: `python scripts/seed_demo_db.py --force`.

## Deadline tracking

Schools often change a deadline by sending a new email, and a body and its attachment sometimes disagree. The app handles both:

- **Inside one email**: the summary prompt asks for `Deadline sources` (each date with where it appears: email body or attachment name) and `Deadline conflict` (`None`, or one sentence naming both dates and sources). The card shows a warning and suggests confirming with the office.
- **Across emails**: `backend/services/deadline_tracking.py` links a later notice to an earlier one when it says a date changed (更正, 延長, extended, postponed…), comes from the same sender or a CGU address, and shares the Outlook conversation or a near-identical subject. It must also name a new date and arrive no later than a week after the old deadline, so reminders and recurring notices are left alone. The old card then shows the new date with a "Date changed" badge, and Ask AI and Digest are told to use the newer date and cite both emails. No LLM call, so it costs no quota.

## Data and secrets

Never commit `.env`, `.venv/`, `data/`, any SQLite database, real email content or attachments, or `frontend/node_modules/`. Screenshots from `frontend/test_ui.mjs` go to `frontend/test_screenshots/`, which is ignored because they can show real inbox data.

## Tests

```powershell
python tests/test_settings.py; python tests/test_digest.py; python tests/test_ask_ai.py; python tests/test_deadline_tracking.py
$env:CGU_API_KEY="dummy"; python tests/test_dedup.py; python tests/test_pipeline.py
cd frontend; npx tsc -b; npx eslint src
```

None of them call CGU AIR or touch `data/`.


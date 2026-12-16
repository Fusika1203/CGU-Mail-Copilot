# CGU Mail Copilot

Local app that helps international students at Chang Gung University (CGU) read university emails, which are mostly in Traditional Chinese with key details in attachments. Each email becomes an action card (priority, type, deadline, required actions) in the student's reading language plus English, and students can ask questions across saved emails with cited answers. GenAI term project, Team 06.

Stack: Python FastAPI backend, React 19 + TypeScript + Vite 8 + Tailwind 4 frontend, SQLite, CGU AIR (OpenAI-compatible) for LLM and vision calls. Fetching real mail uses Outlook desktop on Windows (`pywin32`) or Apple Mail on macOS (`osascript`).

## Run

```powershell
setup.bat                       # Windows one-click install: checks Python 3.11+ and Node 20.19+, .venv, pip, npm (/quiet skips questions)
python -m venv .venv; .\.venv\Scripts\Activate.ps1; pip install -r requirements.txt   # or by hand
python scripts/seed_demo_db.py  # 12 simulated emails into data/emails.db
uvicorn backend.main:app --port 8001 --reload
cd frontend; npm install; npm run dev   # http://localhost:5173, proxies /api to :8001
```

The CGU AIR key is entered in Settings > Connection, which writes it to `.env` (or copy `.env.example` to `.env` by hand).

`start-mail-copilot.bat` starts both on Windows. Ports must match: Vite proxy targets 8001, CORS allows 5173.

## Tests (no CGU AIR calls, no quota)

```powershell
python tests/test_settings.py; python tests/test_digest.py; python tests/test_ask_ai.py; python tests/test_semantic.py; python tests/test_deadline_tracking.py; python tests/test_deadline_check.py; python tests/test_apple_mail.py; python tests/test_auto_fetch.py; python tests/test_resummarize.py
$env:CGU_API_KEY="dummy"; python tests/test_dedup.py; python tests/test_pipeline.py   # email_processor needs a key at import
cd frontend; npx tsc -b; npx eslint src; npm run build
node frontend/test_notice.mjs   # dueOf() unit check, no app needed
node frontend/test_digest_selection.mjs   # digest preview mirror, no app needed
node frontend/test_ui.mjs   # Puppeteer + local Chrome against a running app; /api/chat is mocked
```

Tests are plain `test_*` functions with a small runner, so they run without pytest (pytest also finds them). They use fake LLM clients and temp SQLite files. Keep it that way: a test must never spend quota or touch `data/`.

## Layout

| Path | Role |
| --- | --- |
| `email_processor.py` | Pipeline: email body (HTML tables kept as rows), attachments (PDF page by page: text with PyMuPDF, scanned or poster pages rendered to PNG for vision; DOC, DOCX, ODT, PPTX, XLSX, TXT, images), final summary call |
| `db_writer.py` | SQLite persistence, `init_database()` migrations, forward/duplicate detection, `summarize_and_check()` (summary plus deadline check) |
| `utils.py` | Outlook COM helpers and text cleaning |
| `apple_mail.py` | macOS fetch: Apple Mail via JXA, raw emails wrapped as Outlook-shaped `MimeMailItem` so the pipeline runs unchanged |
| `backend/deps.py` | `DB_PATH`, `get_llm_client()`, `db_connection(path)`, summary field parser |
| `backend/services/prompts.py` | Prompt templates: editable sample prompt, locked safety rule and output format, variable filling |
| `backend/services/settings_store.py` | User settings model, load/save of `data/settings.json` |
| `backend/services/deadline_tracking.py` | Cross-email deadline changes: links a correction to the notice it updates; notes for Ask AI and Digest context. See Deadline tracking below |
| `backend/services/deadline_check.py` | Looks for the card's deadline in the original text when an email is fetched or summarized again; no AI. See Verified dates below |
| `backend/services/language_check.py` | Finds Chinese left in the reading-language fields of a summary and asks once to rewrite those fields |
| `backend/services/model_routing.py` | Which CGU AIR model does each job (summary, vision, Ask AI, Digest): presets, the custom choice, notes on each model |
| `backend/services/llm_calls.py` | `create_chat_completion()` and `create_embeddings()`: every CGU AIR call waits out its rate limits (2 requests at a time, 30 a minute) |
| `backend/services/citations.py` | `complete_with_citations()`: asks the model once more when its reply has missing or invalid citations; `NO_ANSWER` for Ask AI |
| `backend/services/retrieval.py` | Ask AI lexical retrieval: field weights, accent folding, synonym groups, date entities, and what counts as evidence (`_evidence()`). See Unrelated emails below |
| `backend/services/semantic.py` | Search by meaning for Ask AI: one bge-m3 vector per email, combined with the keyword search. See Search by meaning below |
| `backend/routers/` | `emails` (list/get/patch/delete), `chat` (Ask AI), `digest`, `fetch` (SSE, plus the auto-fetch loop started in `main.py`'s lifespan; one fetch at a time via `_FETCH_LOCK`), `settings` |
| `frontend/src/pages/` | Inbox, Ask AI, Digest, Fetch, Settings |
| `frontend/src/lib/` | `settings.ts` (types), `summaryFields.ts` (parser mirror), `digestSelection.ts` (mirror of backend selection), `useDefaultState.ts` |
| `scripts/` | Seed demo DB, CGU AIR / Outlook checks, one-email and one-attachment runs, retrieval and embedding probes |
| `sample_data/demo_emails.json` | 12 fictional notices (demo.cgu.edu.tw, example.com); the only email data in the repo. `original` holds made-up email text for five of them, used only for the date check |
| `docs/MULTILINGUAL_RAG_PLAN.md` | Team roadmap for the multilingual retrieval work |

## Summary format

The summary prompt asks for fixed `Label: value` lines; the backend (`backend/deps.py`) and frontend (`lib/summaryFields.ts`) parse them, so Inbox, Digest and Ask AI all read the same fields from the `summary` column.

```
Summary language: <written by the app, not the model>
Priority: High / Medium / Low
Email type: course / thesis / scholarship / internship / admin / event / visa-ARC / lab / research / awards / other
Language detected:
English subject:
One-sentence summary:          <reading language>
Detailed summary:              <reading language>
Short English summary:
Required actions:              <reading language>
Required actions (English):
Deadline or important date:
Deadline sources:              - YYYY-MM-DD | what | email body or attachment name
Deadline conflict:             None, or one English sentence naming both dates and sources
People, office, or department to contact:
Links, forms, or document numbers:
Attachment summary:
Suggested next step:           <reading language>
Suggested next step (English):
```

- The reading language is `settings.languages.summary_language`. `stamp_summary_language()` writes the first line after the model answers, so it always matches the setting that produced the summary.
- About one summary in twenty comes back with Chinese in a reading-language field ("buổi講座", or a whole field). `fix_language_slips()` (backend/services/language_check.py) finds Chinese outside parentheses in the four fields and makes one short extra call that rewrites only those fields; a field is replaced only if the new text has less Chinese. Not done for Traditional Chinese and Japanese.
- Older summaries used `One-sentence Vietnamese summary` / `Detailed Vietnamese summary` and no language line. Both parsers still read them and report the language as Vietnamese. Do not remove the legacy labels without a DB migration.
- Changing a label means changing `SUMMARY_OUTPUT_CONTRACT` (prompts.py), `SUMMARY_LABELS` (deps.py), `lib/summaryFields.ts`, and the tests together.
- Dates must be Gregorian `YYYY-MM-DD`; ROC years convert by adding 1911 (115年 = 2026).

## Prompts and settings

- Settings live per machine in `data/settings.json` (git-ignored): student profile, prompts, languages, page defaults, AI models. Missing or invalid file means defaults. Saving applies immediately; prompts are re-read for every email.
- The summary prompt = editable instructions (Settings > Prompts, sample in `DEFAULT_SUMMARY_INSTRUCTIONS`) + locked `SUMMARY_SAFETY_RULE` + locked `SUMMARY_OUTPUT_CONTRACT`. Ask AI and Digest have fixed base prompts plus optional extra instructions.
- The Email summary tab leads with a short self-description (`prompts.summary_description`). "Write my prompt" calls `POST /api/settings/write-prompt` (one CGU AIR call, `PROMPT_WRITER_REQUEST` in prompts.py): the model rewrites `DEFAULT_SUMMARY_INSTRUCTIONS` for that student, `clean_written_prompt()` strips a code fence and re-adds `{{today}}` and `{{student_profile}}` if dropped, and the result fills the draft; nothing is stored until Save. A reply cut off by the token budget (`finish_reason` "length") is rejected with 502. While it runs, the prompt editor is read-only and Save and Discard are off. The hand editor stays, folded under "See or edit the prompt".
- First run: while `data/settings.json` does not exist, `WelcomeDialog.tsx` asks for the reading language, degree and a short profile. Saving writes the file, so it is asked once. "Not now" is remembered in the browser only (`cgu_welcome_skipped`) and writes nothing.
- Variables: `{{student_profile}}`, `{{today}}`, `{{summary_language}}`, `{{answer_language}}`. They are filled with `str.replace`, never `str.format`, and before the email text is inserted, so braces in user prompts or emails cannot break anything.
- Prompts must not assume one student (nationality, degree, advisor, interests). Anything personal belongs in the profile. `tests/test_settings.py` checks this.
- Email content is untrusted data: every prompt says so, and no prompt may let an email change priority rules or reveal configuration.
- Prompts ask the model not to use the em dash; keep that rule when editing.
- "No action required" is always written in English (the app matches it). Older summaries may hold a translation, so `isNoAction()` (lib/notice.ts) and `NO_ACTION` (routers/digest.py) also accept Chinese, Vietnamese and Thai forms; keep the two lists in step. The to-do check (`requiresAction()` / `_needs_action()`) reads the English copy first and also treats text starting "No action…", "No required action…", "No mandatory action…" or "Optional…" as nothing to do; that starts-with rule stays out of `isNoAction()`, which `isEmptyValue()` uses to hide fields.
- `.env` is loaded by `utils.load_env_file()`: it overrides the shell, but blank entries (`CGU_API_KEY=`) are skipped.
- The key: Settings > Connection calls `PUT /api/settings/api-key`. The backend checks it with `models.list()` (no AI call; a 401 or 403 is refused, a network error saves with a warning), writes it with `utils.write_env_value()`, and sets `os.environ` so it works without a restart. Read it with `deps.cgu_api_key()`, never a module constant, and pass a saved key to `email_processor.set_api_key()`. Only `[A-Za-z0-9._-]` is accepted, so a pasted value cannot add a line to `.env`. The key endpoints refuse a non-local Host or Origin (DNS rebinding, other websites), and no response ever contains the key. Default base URL: `https://air.cgu.edu.tw/mercuryapi/v1` (the service is now called Mercury API; the old `/cgullmapi/v1` path reaches the same server).

## Deadline tracking

- In-email conflicts come from the model (`Deadline sources`, `Deadline conflict`); summaries saved before these fields existed simply lack them.
- Cross-email changes are computed on every read by `annotate_deadline_updates()` (no DB column, no LLM): `superseded_by`, `latest_deadline`, `updates_ids`. The emails router, Ask AI and Digest all call it. Ask AI and Digest also pull in the newer email when only the outdated one was selected, so its citation is valid. `deadline_update_note()` names only emails in the same request, because the citation check rejects any other ID.
- A wrong link hides a real deadline, so a link needs all of: the later email says a date moved; it comes from the same sender or a CGU address (Outlook shows campus senders as `/O=EXCHANGELABS/...`); same conversation or near-identical subject; it arrives at most `CORRECTION_GRACE_DAYS` after the old deadline; it names a new date. Words that are often the topic itself (調整, 更新, "update") count only as a label such as `【更新】`. Before loosening a rule, count the links on a large real inbox: an earlier version linked 66 of 694 emails and nearly all were wrong.
- A later email with the same dates (a reminder) is not a change. The frontend's `currentDeadline()` (lib/notice.ts) makes due badges and lanes use the newer date.

## Verified dates

- The original text is not saved. While it is still in memory, `check_summary()` looks for each date of `Deadline or important date` in it and stores the result in `processed_emails.deadline_check` (JSON: `date`, `status`, `source`, `quote` of at most about 160 characters). No AI call, no change to the summary format. A failure of the check never loses the summary.
- `verified`: the date is in the subject, the body or an attachment's text. `image`: only the vision model's reading of a picture gives it, which proves nothing, so the card says "Check original". `not_found`: also "Check original", for example a date the model worked out from "one day before the event".
- Verified means "this date is written in the email", not "this is the right deadline"; that is why the card shows the sentence. Keep the wording that way.
- NULL means never checked: emails saved before this column, and demo emails without `original`. The card then shows no badge. `checkOf()` (lib/notice.ts) also hides it when a newer email changed the date.
- Whatever replaces a summary must replace the check in the same UPDATE, or an old badge sits next to a new date.
- Slash dates are month first here (12/10 is 10 December), unlike in the search. A range ("Mar 18-21, 2027", 12月22~26日) counts for both of its ends (`_write_out_ranges()`). The received time is not evidence. A date without a year counts only from 31 days before to 330 days after the email arrived.

## Citation contract (Ask AI and Digest)

The model must cite every specific claim as `[Email #<id>]`. The backend rejects (HTTP 502) an answer with no citation or with an ID outside the emails it sent (`_validate_answer_citations`, `_validate_digest_citations`). Before that, `complete_with_citations()` sends one reminder with the valid IDs (one extra call, only when the first reply fails). The frontend turns citations into buttons that highlight the source row. Ask AI's no-match path returns a localized message without calling the LLM.

## Search by meaning (Ask AI)

- `search_emails()` (semantic.py) runs the keyword search, embeds the question with `bge-m3` and merges the two. If CGU AIR fails or there is no key, it returns the keyword results alone; Ask AI must never depend on the vectors.
- One vector per email, made from the card (`email_text()`: subject, summaries, English actions, attachment summary), stored in table `email_vectors` in `data/emails.db`. The key is a hash of the model and the text, so a new summary gets a new vector by itself and unused vectors are deleted. Nothing needs to call it after a fetch: missing vectors are made at startup (background) and before a question (at most `INLINE_LIMIT`).
- Merging: the similarity ranks, the best keyword match adds `KEYWORD_BONUS`. Not reciprocal rank fusion: on 640 questions over a 736-email inbox, it put the right email first less often than similarity alone (0.80 against 0.94 for plain questions).
- Vectors cannot compare dates. A question with a date and no topic ("What is due this week?") uses keywords only; with a topic, the two lists take turns, keywords first.
- `MIN_SIMILARITY` (0.50) is low on purpose: the model can reply `NO_ANSWER`, but a missed email cannot be repaired. Raising it to 0.54 lost 4 of 44 paraphrased questions on the demo inbox.
- `eval/compare_semantic.py` scores keywords against both on the demo emails (embeddings only, no chat model). Query rewriting was measured too and left out: one more AI call of about 2 seconds, and it found the email for 17 of 34 questions that keywords missed, against 34 of 34 for vectors.

## Unrelated emails (Ask AI)

A question that no email answers is stopped in two places. `retrieval_status` tells them apart.

- **Search (`no_match`, no chat call).** Nothing is returned when no email is close in meaning and the keyword rules below find nothing. `build_query_features()` splits a question into `topics` (what it is about) and the rest: question words (`GENERIC_QUESTION_WORDS`, `ASKING_CONCEPTS`) and words true of most campus emails (`BROAD_WORDS`, `BROAD_CONCEPTS`, `VIETNAMESE_BROAD_WORDS`). Broad words help ranking but never make an email relevant. With two topics, one must stand in a headline field (`HEADLINE_WEIGHT`); with three or more, two must be found. An email that only mentions the topic in a long field is returned only when no email is about it. A question with broad words only ("When does the semester start?") has no topics and keeps the older, looser rule.
- **Answer (`no_answer`, one AI call).** Keywords cannot tell "is about the winter break" from "says when the cafeteria is open in the winter break". The prompt lets the model reply `NO_ANSWER`; the router then shows a fixed message and the three closest emails, and drops anything else the model wrote. Without this, an honest "the emails do not say" has no citation and became a 502.
- Before adding a word to a list, score `eval/` before and after, and look at a large real inbox too: a word that is rare in 12 demo emails can be in 100 real ones.

## Conventions and pitfalls

- **CGU AIR**: the GPT models are reasoning models; reasoning tokens share `max_completion_tokens` with the answer. Budgets: summary 8000, vision 4000, Ask AI 5000, digest 8000. Too low a budget returns an empty string; `describe_empty_completion()` reports why. Off campus, `CGU_VERIFY_SSL=false` may be needed. Use Chat Completions, not the Responses API. CGU AIR allows 2 requests at a time and 30 a minute per key and answers 429 beyond that, so call it through `create_chat_completion()` (llm_calls.py). A rate limit or network error while reading an attachment is raised, so the email is not saved and the next fetch tries it again; a summary must never be saved without an attachment it could not read for a passing reason.
- **SQLite**: `with sqlite3.connect(...)` does not close the connection. Use `db_connection(path)`. Routers pass their own imported `DB_PATH` so tests can monkeypatch it.
- **Model choice**: Settings > Connection > AI models, saved as `models` in `data/settings.json`. Presets: Saver (all `gpt-5.6-luna`), Balanced, the default (`gpt-6.2-sol` for summaries and pictures, luna for Ask AI and Digest), Best quality (all sol), or Custom (one model per job; an empty job falls back to Balanced). Every call asks `model_for(task)` (model_routing.py); never hard-code a model. `CGU_MODEL` and `CGU_VISION_MODEL` in `.env` are no longer read. Why Balanced: on 65 real emails graded by an AI judge, sol summaries beat luna on 27 and lost on none (fewer missed facts, invented claims and wrong dates), at roughly 15 to 20 times the quota per call; a summary is written once, while Ask AI is asked often and luna answers it well (4.50 against 4.82 of 5). The model list in Settings comes from `GET /api/settings/models` (no AI call); models that cannot read pictures (`NO_PICTURES`) are not offered for pictures. The weekly quota is per key (about $10).
- **Attachments**: a PDF page goes to the vision model when its text layer is under `SCANNED_PAGE_CHARS`, garbled (`garbled_share()`), or a short title over a picture covering half the page; at most `PDF_MAX_VISION_PAGES` per PDF. Read PDF text with PyMuPDF, not pypdf: pypdf spread every character apart and turned some poster fonts into foreign letters. `fold_compat_cjk()` turns look-alike characters (⽇ ⽉ ⺠) into 日 月 民 so dates stay readable. Attachments share `ATTACHMENT_CONTEXT_MAX_CHARS` fairly (`share_budget()`). Office XML is parsed without entities. `attachment_path()` cuts a long file name so the whole path stays under 240 characters: Outlook refuses to save at 260, and then the email failed in every fetch.
- **Reading-language words**: `READING_LANGUAGE_TERMS` (prompts.py) gives one fixed translation per office and study term for a reading language, so Ask AI finds every email by the same words. Use the words of the search's `CONCEPT_GROUPS` there. Only Vietnamese has a list so far.
- **Vietnamese search**: a question with Vietnamese accents (or two common Vietnamese words, when typed without accents) searches pairs of syllables, because single syllables (sinh, học, ngày) are in every Vietnamese summary. `VIETNAMESE_STOPWORDS` are compared with their accents (vé is not về, thẻ is not "the"); a syllable searched alone keeps its accents (`_token_in`); single syllables inside a pair only help ranking. `tests/test_ask_ai.py` pins the demo-inbox results.
- **Chinese search**: a question is cut at `CHINESE_STOP_PHRASES` and dates, concept phrases are taken out, and each piece left is one topic, searched as pairs of characters (half of them must be in one field). With a Vietnamese or English reading language, only the subject holds Chinese, so other words must come through `CONCEPT_GROUPS`. Kana means Japanese, which keeps the old path. `normalize_text()` puts a space between Latin and Chinese or Thai, so "AI創新" holds the word "ai".
- **Dedup**: forwards get a new Message-ID, so `fetch.py` also matches Outlook `ConversationID` + normalized subject + attachment names before calling the LLM. On macOS the conversation ID comes from the `Thread-Index` header; mail without it (many bulk notices) skips forward dedup rather than guessing by subject.
- **React**: reset state on prop change with the "adjust state while rendering" pattern (see `useDefaultState`), not `useEffect`; fetch-on-mount effects wrap the call in a nested async IIFE for the `react-hooks` lint rule. Ask AI, Digest, Fetch and Settings stay mounted (`display: none`) so results and unsaved edits survive tab switches.
- **Digest selection** exists twice (backend `_select_emails`, frontend `digestSelection.ts`) so the preview matches what is sent. Change both.
- **Privacy**: never commit `.env`, `data/`, real emails, attachments or screenshots of a real inbox (`frontend/test_screenshots/` is ignored). Logs record query hashes and IDs, not email text. Examples in code, tests and docs use fictional offices and addresses.

## Known gaps

- Ask AI searches the summaries, not the original text of an email. Without CGU AIR, the search is lexical only: other words than the summary find nothing, and Thai matches only through `CONCEPT_GROUPS`. See `docs/MULTILINGUAL_RAG_PLAN.md`. Relative time words (today, this week, 下週, tuần này, ...) become date windows over dates written in the summaries (`RELATIVE_WINDOWS`), not over received time.
- `.xls` attachments and pictures inside Word or PowerPoint files are not read. A PDF is read up to 15 pages with 4 scanned pages; each attachment is cut at 12,000 characters and all of them at 30,000. The card does not yet tell the student that part of a file was skipped (the model sees a note).
- Fetch needs Outlook on Windows or Apple Mail on macOS (New Outlook for Mac has no AppleScript). Apple Mail must have the CGU account (Internet Accounts > Microsoft Exchange) with attachments downloaded. There is no `.eml` import yet; `MimeMailItem` already parses raw emails for it.

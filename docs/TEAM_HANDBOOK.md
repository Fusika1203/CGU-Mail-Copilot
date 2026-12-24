# CGU Mail Copilot: Team Handbook

> **Note for readers outside the team:** these are our working notes from December 2026, kept as a record of the project. Some parts are out of date: branches marked "not merged yet" are now in `main`, and some open items are done. For the current app, read the [README](../README.md).

For HengB, Fusika, Por, and the AI agents that help us.

This handbook explains what we promised, what the app does today, what needs work, and how to find your way in the code. It describes `main` at commit `74fcc28` (after pull request #20) on 13 December 2026. Line numbers belong to `74fcc28`. If a line has moved, search for the function name.

**How to read it**

- **Teammates:** sections 1 and 2, then your own part of section 4.
- **AI agents:** [CLAUDE.md](../CLAUDE.md), then section 3, the task you were given in section 4, and section 8.

**Contents:** [1 Start here](#1-start-here) · [2 Promises and status](#2-what-we-promised-and-where-it-stands) · [3 The code](#3-understand-the-code) · [4 Work list by lead](#4-work-list-by-lead) · [5 See the search problems yourself](#5-see-the-search-problems-yourself) · [6 Evaluation](#6-evaluation) · [7 Plan](#7-plan-to-25-december) · [8 Working with AI agents](#8-working-with-ai-agents) · [9 Decisions](#9-decisions-we-need-to-make) · [10 Glossary](#10-glossary) · [11 What was checked](#11-what-was-checked)

---

## 1. Start here

**The product.** CGU Mail Copilot turns each university email, usually in Traditional Chinese with the details in an attachment, into an action card: does it matter to me, what must I do, and by when. Students can also ask questions across all saved emails and get answers that cite the source.

**Where we are**

- The app runs from end to end: Inbox, Ask AI, Digest, Fetch and Settings all exist.
- On 11 and 12 December we merged deadline-change tracking (with stricter rules), Mac support, automatic fetch, "summarize again", much better Thai search, a newest-first Inbox and "Write my prompt". [Section 2.1](#21-finished) has the list.
- The feature that makes us different, **Verified / Check original** with the source sentence, is done for the deadline field on `feat/verified-deadline`, not merged yet ([CARD-1 and CARD-2](#card-1)).
- Search works in English, Vietnamese, Chinese and most Thai questions, and questions that no email answers now get "no match" or "your emails do not answer this" ([RET-1](#ret-1), [RET-3](#ret-3); not merged yet). On `feat/semantic-search`, Ask AI also searches by meaning, in all four languages ([RET-6](#fusika-next)).
- We have first results for search and for questions without an answer ([section 6](#6-evaluation)), but none yet for deadlines, actions or real students. The golden questions and the scoring script have started on the branch `eval/eval-1-golden-set`, which is not merged. Technical strength is 60% of the grade, so this is as important as any feature.

**Dates:** feature freeze 14 December · **poster file due 16 December, 2 PM** · final presentation 21 December · final report 25 December.

**First tasks for each person** (suggested, based on the leads on slide 2 of our deck)

| Member | Start with | Then |
| --- | --- | --- |
| **Fusika** | [CARD-1 and CARD-2](#card-1) verified deadlines | [RET-1](#ret-1), [RET-2](#ret-2), [RET-3](#ret-3) search fixes |
| **HengB** | [EVAL-1](#eval-1): merge the golden-set branch, check the Chinese questions, save both baselines | [DEMO-1](#demo-1) demo data, [EVAL-2](#hengb-next) labelled notices |
| **Por** | [SAFE-1](#safe-1) injection tests, [ASK-1, ASK-2](#ask-1) prompt fixes | [RET-4](#ret-4) the last Thai gaps, [FETCH-1](#por-next) `.eml` upload |

---

## 2. What we promised, and where it stands

Sources: the submitted proposal and the proposal deck. **Working** means the code is there and the offline tests pass. See section 11 for what was not checked.

| Feature | Why a student needs it | Today | Work item |
| --- | --- | --- | --- |
| Action card in the student's language plus English | Understand a Chinese notice in seconds | Working | |
| Priority based on a personal profile | The urgent few come first | Working. "Write my prompt" (Settings > Prompts) turns a short self-description into the summary prompt, and the first run asks for a profile (`feat/first-run-profile`, not merged yet) | [PERS-2](#fusika-next) |
| "✓ Applies to you" on the card (slide 6) | Answers "is this for me?" | Missing. The profile affects priority, but the card does not say who the notice is for | [PERS-1](#fusika-next) |
| Reads PDF, Word, Excel and poster attachments | The key detail is often in the file | Working. On `fix/vietnamese-search`, scanned and poster pages inside a PDF, `.doc`, `.odt` and `.pptx` are read too. Still open: `.xls`, and telling the student when part of a file was skipped | [FETCH-4](#por-next), [OPS-4](#shared-tasks) |
| **Verified / Check original**, with the source sentence (slides 5, 6, 11) | Trust a date without reading Chinese | Done for the deadline on `feat/verified-deadline`. Emails saved earlier have no badge until they are summarized again | [CARD-1, CARD-2](#card-1) |
| All / This week / Missed / Later / Done | See what is due now | Working. All lists the newest email first, and each view can sort by "Due soonest". Urgent emails without a date still go to Later | [UI-1](#fusika-next) |
| Ask AI in any language, with citations | Ask without knowing the Chinese office name | Mostly working. It understands "this week" and remembers 10 turns. Chinese is fixed on `feat/first-run-profile`; questions in other words than the email, and Thai, on `feat/semantic-search` | [RET-1](#ret-1) to [RET-4](#ret-4) |
| "No match" instead of a guess, and which office to ask (slide 7) | No confident wrong answers | Partly. The app now says so when no email answers ([RET-3](#ret-3)). The reply names no office | [RET-3](#ret-3), [ASK-2](#ask-1) |
| Digest with citations | One plan for the week | Working | |
| Fetch from Outlook or Apple Mail, skip duplicates | One click, no wasted quota | Working on Windows with classic Outlook, and on a Mac with Apple Mail. Can also run automatically (off by default). The full log opens with "Show details" | [FETCH-2, FETCH-3](#por-next) |
| `.eml` upload (slide 9, marked "planned") | Works without Outlook or Apple Mail | Missing | [FETCH-1](#por-next) |
| Warns when a deadline changes or two dates disagree | Offices correct dates by sending a new email | Working, with stricter rules against wrong links (#17). One known gap remains | [DL-1](#dl-1) |
| `.ics` calendar export | Deadlines in the student's own calendar | Missing, stretch goal | [OPS-6](#shared-tasks) |

### 2.1 Finished

Do not start these again. If an older note, issue or agent mentions them, they are done.

| What | By | Pull request |
| --- | --- | --- |
| Deadline changes across emails, and a warning when the body and an attachment disagree | HengB | #5 |
| "No action" is recognized in other languages; an empty `CGU_API_KEY=` line no longer breaks the tests | HengB | #5 |
| Fetch on macOS through Apple Mail | Por | #6 |
| Ask AI knows today's date and understands "this week"; optional events are not to-dos | Por | #7 |
| Automatic fetch on an interval, one fetch at a time | Por | #8 |
| The live log box was removed from the Fetch page; errors are listed under the result (the log came back behind "Show details" in #17) | Por | #9 |
| Thai search, more topic groups, and the bug that read `2026-12-15` as 26 December | Por | #10 |
| The Inbox opens on All | Por | #11 |
| Ask AI remembers 10 turns | Por | #12, #14 |
| "Summarize again", Chinese terms are translated, and the main date is used for the badge | Por | #13 |
| A confirmation step before the profile is reset | Por | #15 |
| Stricter deadline-change rules ([DL-1](#dl-1)); the digest preview labels the newer email it adds | Fusika | #17 |
| The Inbox lists the newest first, with a sort menu; the fetch log behind "Show details"; plainer Settings text | Fusika | #17 |
| Vietnamese search uses pairs of syllables ([RET-1](#ret-1), [RET-3](#ret-3)); "No mandatory action" is no longer a to-do; the summary prompt converts ROC dates in every field | Fusika | `fix/vietnamese-search` |
| Search reads every date format in the ROC-1 list (25 of 25, was 11), including `民國115年`, `115.12.15`, ranges, Chinese numerals, `Dec. 15` and Thai months; "What is due on 15 December?" finds #1 and #11 ([RET-2](#ret-2)) | Fusika | `fix/ret-2-roc-dates` |
| Attachments: PDFs are read page by page, so scanned and poster pages reach the vision model ([FETCH-4](#por-next)); PyMuPDF replaces pypdf; `.doc`, `.odt` and `.pptx` are read; CGU AIR rate limits are waited out instead of losing the poster; Chinese left in a reading-language field is rewritten with one short extra call; Vietnamese summaries use one fixed word per office and study term | Fusika | `fix/vietnamese-search` |
| Urgent tasks without a date start in This week ([UI-1](#fusika-next)); one automatic retry when the AI forgets a citation ([OPS-3](#shared-tasks)); short English questions with their own topic are no longer follow-ups ([RET-5](#fusika-next)) | Fusika | `fix/ui-1-ops-3-ret-5` |
| **Verified / Check original** for the deadline, with the source sentence ([CARD-1, CARD-2](#card-1)); Chinese source text for five demo notices ([DEMO-1](#demo-1), point 2) | Fusika | `feat/verified-deadline` |
| Chinese questions are searched as pairs of characters ([RET-1](#ret-1)); unrelated emails are stopped by the search, or by the AI replying that no email answers ([RET-3](#ret-3)); Chinese and Thai questions with a topic are no longer follow-ups ([RET-5](#fusika-next)) | Fusika | `feat/first-run-profile` |
| The first run asks for the reading language, degree and a short profile ([PERS-2](#fusika-next)) | Fusika | `feat/first-run-profile` |
| `2026年12月15日` no longer shows as the year 21937 (OPS-5) | HengB | #18 |
| "Write my prompt": the AI writes the summary prompt from a short self-description | Por | #20 |
| `setup.bat` installs everything; the CGU AIR key is added and checked in Settings > Connection | Fusika | `feat/api-key-setup` |
| AI models in Settings > Connection: Saver, Balanced (default: `gpt-6.2-sol` for summaries and pictures, `gpt-5.6-luna` for Ask AI and Digest), Best quality, or one model per job | Fusika | `feat/model-routing` |
| The Digest knows today's date ([ASK-1](#ask-1)); the Fetch page says only what it checked, and the real cost ([FETCH-5](#por-next)); demo dates moved so #3 and #12 are in This week from 15 to 21 December ([DEMO-1](#demo-1), point 1) | Fusika | `fix/freeze-day-polish` |

Two of these differ from our proposal slides: slide 9 shows the live log always open (it is now behind "Show details"), and slide 6 shows the Inbox opening on This week. Use new screenshots on the poster.

### 2.2 Out of scope

**What we will not do this semester:** fine-tune a model, connect to Microsoft Graph, reply to emails or submit forms for the student, or add new pages before we have measurements. We can offer 10 answer languages, but we should always say how many we actually evaluated.

---

## 3. Understand the code

[README.md](../README.md) has the setup steps. [CLAUDE.md](../CLAUDE.md) has the file layout, the summary format and the technical rules. This section adds what those two files do not cover.

### 3.1 Setup problems to avoid

- **On Windows, run `setup.bat`.** It checks Python 3.11+ and Node.js 20.19+, creates `.venv` and installs every package. Run it again after a pull that changes `requirements.txt` or `package.json`.
- **You do not need Outlook or real email.** `python scripts/seed_demo_db.py` creates 12 fictional notices.
- **`--force` deletes your database.** Do not run `seed_demo_db.py --force` if you have already fetched real mail that you want to keep.
- **Add your CGU AIR key in Settings > Connection.** The app checks it, saves it to `.env` and uses it at once. Never put a key in `.env.example`, which is committed.
- **If your database was seeded before 11 December, it has only 10 notices.** Notices #11 (a correction) and #12 (two dates that disagree) are missing, so you will not see the deadline warnings.
- **Restart the backend after editing `.env` by hand** (base URL, SSL). Models are chosen in Settings > Connection > AI models, not in `.env`. A key saved in Settings, and prompt and profile changes, apply immediately.

### 3.2 Follow the data

Read one of these paths from start to finish before you change anything on it.

**One email becomes a card**

1. [FetchPage.tsx](../frontend/src/pages/FetchPage.tsx) calls `POST /api/fetch`.
2. [fetch.py](../backend/routers/fetch.py) `_sync_fetch` takes the fetch lock, then `_fetch_new_mail` reads Outlook or Apple Mail (`_mail_source`), skips saved and forwarded emails, and streams the progress. Automatic fetch (`auto_fetch_loop`) uses the same path.
3. [db_writer.py](../db_writer.py) `summarize_and_check` runs the pipeline for one email.
4. [email_processor.py](../email_processor.py) reads the body (`build_email_metadata_and_body`) and the attachments (`build_attachment_context`, which calls `process_attachment` for each file and `read_pdf` for a PDF), then calls the model (`summarize_email_and_attachments`).
5. [prompts.py](../backend/services/prompts.py) `build_summary_prompt` builds the prompt from the profile, the editable instructions and the locked output format.
6. `save_summary_record` in [db_writer.py](../db_writer.py) saves **only the summary text** and the result of [deadline_check.py](../backend/services/deadline_check.py), which looked for the deadline in the original text. The original body and attachment text are dropped here.
7. [deps.py](../backend/deps.py) `db_rows_to_summaries` splits the summary into fields for the Inbox, Ask AI and Digest.
8. [deadline_tracking.py](../backend/services/deadline_tracking.py) `annotate_deadline_updates` links corrections to older notices. It runs on every read, with no AI and no database column.

**"Summarize again"** (`POST /api/emails/{id}/resummarize`) reads the email from the mail app once more, runs steps 3 to 5, and replaces the summary. It only finds emails among the newest 100 in the Inbox.

**One question becomes an answer**

1. [AskAIPage.tsx](../frontend/src/pages/AskAIPage.tsx) calls `POST /api/chat`.
2. [chat.py](../backend/routers/chat.py) `_retrieval_query` may join the question with the previous one.
3. [retrieval.py](../backend/services/retrieval.py) `retrieve_emails` scores the saved summaries. There is no AI in this step. Words such as "this week" become a range of dates (`RELATIVE_WINDOWS`).
4. No match: a fixed message is returned and the model is not called.
5. Match: if a selected email has a newer correction, `_with_deadline_updates` adds it. The model answers, then `_validate_answer_citations` rejects any answer without a valid `[Email #id]`. If the model replies `NO_ANSWER`, the page says that the saved emails do not answer the question and lists the closest ones.

**The Inbox views:** [App.tsx](../frontend/src/App.tsx) `toEmail` → [notice.ts](../frontend/src/lib/notice.ts) `dueOf`, `laneOf`, and the two orders `sortByNewest` and `sortByDue` → [InboxPage.tsx](../frontend/src/pages/InboxPage.tsx) → [EmailDetail.tsx](../frontend/src/components/inbox/EmailDetail.tsx).

**The Digest:** [DigestPage.tsx](../frontend/src/pages/DigestPage.tsx) shows a preview from [digestSelection.ts](../frontend/src/lib/digestSelection.ts) → [digest.py](../backend/routers/digest.py) `_select_emails` chooses the same emails again → the model writes → citations are checked.

### 3.3 Files that must change together

Most hidden bugs come from changing only one of these.

| If you change | Also change |
| --- | --- |
| A summary field or label | `SUMMARY_OUTPUT_CONTRACT` in [prompts.py](../backend/services/prompts.py), `SUMMARY_LABELS` in [deps.py](../backend/deps.py), `SUMMARY_LABELS` in [summaryFields.ts](../frontend/src/lib/summaryFields.ts), the demo data, [test_settings.py](../tests/test_settings.py) |
| A database column or table | `init_database` in [db_writer.py](../db_writer.py), `SCHEMA` in [seed_demo_db.py](../scripts/seed_demo_db.py), `db_rows_to_summaries` in [deps.py](../backend/deps.py), [types.ts](../frontend/src/types.ts), `toEmail` in [App.tsx](../frontend/src/App.tsx) |
| What replaces a saved summary | Save the `deadline_check` of the same run in the same UPDATE (`resummarize` in [emails.py](../backend/routers/emails.py)), or an old badge sits next to a new date |
| The rule for which date is current | `annotate_deadline_updates` in [deadline_tracking.py](../backend/services/deadline_tracking.py) and `currentDeadline` in [notice.ts](../frontend/src/lib/notice.ts) |
| Which emails go into a digest | `_select_emails` in [digest.py](../backend/routers/digest.py) and [digestSelection.ts](../frontend/src/lib/digestSelection.ts) |
| The phrase "No action required" | [prompts.py](../backend/services/prompts.py), `NO_ACTION` and `NO_ACTION_START` in both [notice.ts](../frontend/src/lib/notice.ts) and [digest.py](../backend/routers/digest.py) |
| A setting | [settings_store.py](../backend/services/settings_store.py) and [settings.ts](../frontend/src/lib/settings.ts) |
| How the CGU AIR key is read or saved | `cgu_api_key()` in [deps.py](../backend/deps.py) (never a module constant), the key endpoints in [settings.py](../backend/routers/settings.py), `set_api_key()` in [email_processor.py](../email_processor.py), [test_settings.py](../tests/test_settings.py) |
| The sample summary prompt | `DEFAULT_SUMMARY_INSTRUCTIONS` in [prompts.py](../backend/services/prompts.py) and [test_settings.py](../tests/test_settings.py). "Write my prompt" rewrites this sample (`PROMPT_WRITER_REQUEST`), so try it once after the change |
| The list of languages | [schemas.py](../backend/schemas.py), [settings_store.py](../backend/services/settings_store.py), [settings.ts](../frontend/src/lib/settings.ts), [notice.ts](../frontend/src/lib/notice.ts), [summaryFields.ts](../frontend/src/lib/summaryFields.ts), `NO_MATCH_MESSAGES` in [chat.py](../backend/routers/chat.py) |
| The Vietnamese word for an office or a study term | `READING_LANGUAGE_TERMS` in [prompts.py](../backend/services/prompts.py) and `CONCEPT_GROUPS` in [retrieval.py](../backend/services/retrieval.py), so search finds what the summaries write |

### 3.4 What already works well, and must stay

1. An answer without a valid citation never reaches the student.
2. When nothing matches, the model is not called.
3. Priority only breaks ties in search. It never makes an unrelated email relevant.
4. Email text is untrusted data in every prompt.
5. Forwarded copies are skipped before any AI call, but a correction with a new subject or file is still processed.
6. Tests never call CGU AIR and never touch `data/`.
7. Only one fetch, automatic fetch or "summarize again" runs at a time.
8. Logs contain question hashes and email IDs, never email text.

### 3.5 What costs quota

| Action | Calls to CGU AIR |
| --- | --- |
| Scanning the mail app, searching saved emails, or linking deadline changes | 0 |
| Summarizing one email, or "summarize again" | 1, plus 1 for each image, plus 1 for each scanned or poster page of a PDF (at most 4 per PDF), plus 1 when Chinese is left in a reading-language field (about 1 email in 20) |
| One Ask AI question | 1, or 0 when nothing matches; 1 more when the citations are missing or wrong |
| One digest | 1, plus 1 more when the citations are missing or wrong |
| "Test" button in Settings > Prompts | 1 |
| "Write my prompt" in Settings > Prompts | 1 |
| Save key or Check key, or opening AI models, in Settings > Connection | 0 (reads the model list only) |
| Automatic fetch | Same cost per new email, **without asking each time**. By default, up to 10 emails every 30 minutes |

Useful trick: the test in Settings > Prompts (`POST /api/settings/test-summary`) runs the real summary prompt on text you paste. You can test prompts, languages and injection attempts without Outlook and without saving anything. It does not read attachments.

---

## 4. Work list by lead

Leads come from slide 2. Owners are suggestions: swap if it suits you better, but tell the group.

- **Now:** before the freeze on 14 December.
- **Next:** only when the "Now" tasks are merged.
- **Later:** after the course, or as future work in the report.

### 4.1 Fusika

*Leads: prototype · personalized user experience · retrieval and verification pipeline · Vietnamese and English answer keys*

<a id="ret-1"></a>
#### RET-1 · Vietnamese and Chinese words are lost before the search · Now

- **Problem:** the search drops every word shorter than 3 letters. `ký túc xá` (dormitory) becomes only `tuc`, and `thẻ` (card) is removed because it looks like the English word "the". "AI" cannot be searched at all. A Chinese question stays as one long word, such as `宿舍申請什麼時候截止`. No email contains that whole string, so it always counts as a word that did not match.
- **What #10 changed:** there are now 33 hand-written topic groups (17 before), and dormitory is one of them. This helps, but "宿舍申請什麼時候截止？" still finds **nothing**: the long word and the topic "截止" both fail, and the weak-match rule then removes the right email. Topics outside the groups, such as health check and insurance, still depend on single words.
- **Where:** [retrieval.py](../backend/services/retrieval.py) `_tokenize` ([L288-L300](../backend/services/retrieval.py#L288-L300)), `TOKEN_RE` (L185), `STOPWORDS` (L25-L38), and the weak-match rule ([L873-L903](../backend/services/retrieval.py#L873-L903)).
- **Fix:** one tokenizer that treats each language differently. Vietnamese: keep 2-letter syllables, add pairs of syllables, and use its own stopword list before accents are removed. Chinese: pairs of characters. English: allow short terms such as AI, CV, ID and TA. Thai stays as it is, unless Por adds a word splitter ([RET-4](#ret-4)).
- **Done when:** the dormitory question in section 5 ranks email #3 first in English, Vietnamese and Chinese, with a new test for each, and the existing search tests still pass. Vietnamese and Thai already do this today, so protect them with tests first.
- **Vietnamese and acronyms done on `fix/vietnamese-search`:** a question with Vietnamese accents (or, typed without them, two common Vietnamese words) searches pairs of syllables (`sinh viên`, `ký túc`). Its stopwords are compared with their accents, so `thẻ` is no longer "the". A syllable alone keeps its accents, so `đóng` (pay) is not `đông` (winter); old and new tone placement (`hoà`, `hòa`) match. Single syllables only help ranking. AI, CV and ID are searched in every language. The Vietnamese dormitory question now returns 2 emails instead of 8, with #3 first.
- **Chinese done on `feat/first-run-profile`:** the question is cut at question words (`什麼時候`, `需要`), known topics are taken out, and the rest is searched as pairs of characters. On the golden set, Chinese hit@5 goes from 9/11 to 11/11 and "no match" from 4/5 to 5/5. HengB still has to check the Chinese questions ([EVAL-1](#eval-1)) and the word lists `CHINESE_STOP_PHRASES` in [retrieval.py](../backend/services/retrieval.py).

<a id="ret-2"></a>
#### RET-2 · Some date questions still fail · Now

- **Fixed in #10:** `2026-12-15` is no longer read as 26 December as well.
- **Fixed in #18:** the Inbox badge reads `2026年12月15日` correctly. Search uses its own date parser (below), which still has the problems in point 2.
- **Still open:**
  1. "What is due on 15 December?" returns nothing, although email #1 gives that date. The rule that filters weak matches counts "due" and "December" as two words that did not match.
  2. The year is lost in `民國115年12月15日`, in `繳費至115年12月15日止`, in `2026年12月15日` and in `115/12/15`. Only a plain `115年12月15日` with nothing before it keeps its year. `115.12.15` and `15 ธันวาคม 2569` are not recognized at all.
- **Where:** [retrieval.py](../backend/services/retrieval.py) `extract_date_signals` ([L491-L557](../backend/services/retrieval.py#L491-L557), mainly L514 and L523) and the weak-match rule in `_score_document` ([L873-L903](../backend/services/retrieval.py#L873-L903)).
- **Fix:** replace `\b` with `(?<!\d)` before ROC years, and accept 4-digit years before `年`. Do not count month names as search words, and count a matched topic such as "deadline" as a match.
- **Done when:** "What is due on 15 December?" returns emails #1 and #11 (the correction mentions the old date), and every format in HengB's list ([ROC-1](#hengb-next)) has a test.
- **Done on `fix/ret-2-roc-dates`.** `eval/check_dates.py` gives 25 of 25 (was 11). The words of a date in the question ("December", "15", "2026") are no longer search words, and an email whose deadline field holds the asked date counts as answering "deadline" or "截止". On the golden set, Thai hit@5 goes from 9/11 to 10/11 (the `15 ธ.ค.` question); other languages are unchanged. On a 736-email inbox, "What is due on December 20?" now returns the same 3 emails as `2026-12-20` (it returned none), and wrong years such as 2012 from `12/15-12/19` are gone.

<a id="ret-3"></a>
#### RET-3 · Vietnamese questions return too many emails · Now

- **Problem:** common syllables are enough to match. In a small check, each Vietnamese question returned the right email plus about 6 unrelated ones, out of 12. "Mật khẩu wifi thư viện là gì?" (What is the library wifi password?) returns four emails, with the **phishing email first**. A question about tuition returns six, although no notice mentions tuition. The model then has to write an answer from unrelated emails.
- **Also in Thai since #10:** "จ่ายค่าเทอมเมื่อไหร่" (When do I pay tuition?) returns six emails, because `เทอม` (semester) is part of the word for tuition.
- **Where:** `MIN_RELEVANCE_SCORE` (L21) and the checks at the end of `_score_document` ([L864-L903](../backend/services/retrieval.py#L864-L903)).
- **Fix:** after RET-1, give pairs of syllables more weight than single ones, then choose the threshold on questions that have no answer. Do not tune it on the test questions.
- **Done when:** on the development questions, at least 80% of unanswerable questions get "no match", and no more than 10% of answerable ones do.
- **Vietnamese done on `fix/vietnamese-search`, without changing the threshold.** Pairs of syllables (RET-1) did most of it. One more rule: a single syllable is not enough when the question asks more ("đóng" must not answer a question about tuition). On the 16 Vietnamese golden questions, which are still drafts ([EVAL-1](#eval-1)): dev "no match" 2 of 2 (was 0 of 2), test 2 of 3 (was 0 of 3), every answerable question still found (11 of 11), and 1.9 emails per question instead of 7.0. On 22 more Vietnamese questions written afterwards and not used for tuning: 7 of 7 and 15 of 15. English, Chinese and Thai results did not change. 
- **Done in every language on `feat/first-run-profile`, in two layers.** Moving the threshold would not help: "When is the graduation ceremony?" and a good question can score the same.
  1. **The search asks what the question is about.** `campus`, `student`, `semester` and "how to apply" are in most emails, so they no longer count as evidence: a question about a campus parking permit must find parking, not campus. A word found only in passing (#7 says "if you want an internship after graduation" in its next step) does not count when the question asks for more.
  2. **The AI may say that nothing answers.** Some emails share the topic and still have no answer: "Is the cafeteria open during the winter break?" finds the ARC notice about the winter break. Keywords cannot see the difference, so the model may now reply `NO_ANSWER`. The page then says "Your saved emails do not answer this" and lists the closest emails. Before, an honest "the emails do not say" was refused because it had no citation. It costs no extra call.
- **Numbers (search only, no AI).** Golden set, "no match" on the 5 unanswerable questions: English 3 to 5, Chinese 4 to 5, Vietnamese 4 to 5, Thai 4 to 5, with no answerable question lost. These questions were known while the rules were written, so 120 new ones were drafted first, in `eval/drafts.jsonl`: 60 for tuning, and 60 that were never used for tuning. On the second 60, hit@5 is English 7/7, Vietnamese 7/7, Chinese 6/7 (was 3/7) and Thai 6/7; "no match" is 7 of 8 in each language, and the one left is the cafeteria question above.
- **With the real model (15 December, `gpt-5.6-luna`, 12 demo emails, one run):** all 184 questions (64 golden, 120 drafts) were asked through Ask AI. Of 84 without an answer, 84 got "no match" or "no answer" (8 of them through `NO_ANSWER`). Of 100 with an answer, 96 were answered with a citation to the right email. The other 4 (3 Thai, 1 Chinese) were not found by the search; the model itself refused none that had an answer. No citation retry was needed.
- **Limits:** the drafts were written by an AI agent and half of them were used for tuning, so a native speaker must check them before we report these numbers. The run checks the cited email, not every sentence of the answer. It has not been repeated on a large inbox, where more emails share a word with the question.

<a id="card-1"></a>
#### CARD-1 and CARD-2 · Verified deadlines with the source sentence · Now

This is the main promise of our proposal. Start with the **deadline** field only. Add other fields if there is time.

- **Problem:** the original text is thrown away after the summary is written, and only email IDs are checked. A wrong date with a valid citation passes every check we have ([chat.py L137-L153](../backend/routers/chat.py#L137-L153)).
- **CARD-1, keep the source:** add a table, for example `email_sources(message_uid, source, page, kind, text)`, where `kind` is `text` or `image`. Both texts are already available in `summarize_selected_email` ([db_writer.py L266-L280](../db_writer.py#L266-L280)).
- **CARD-2, check the date:**
  1. The prompt already asks for `Deadline sources: - date | what | where it appears` ([prompts.py L158](../backend/services/prompts.py#L158)), and the card shows it under "Date sources". Add a fourth part, the **exact quote**, instead of inventing a second format.
  2. Add `backend/services/verify.py`, with no AI in it. It checks that the quote really occurs in the saved text (ignore spaces and full-width differences) and that the date in the quote converts to the date on the card.
  3. Return the status and the quote from the API, and show **✓ Verified** or **Check original** in [EmailDetail.tsx](../frontend/src/components/inbox/EmailDetail.tsx). Por leads the design.
- **Do not forget "summarize again".** It replaces only the summary ([emails.py L113-L136](../backend/routers/emails.py#L113-L136)). It must also save the new source text and check the date again, or an old badge will sit next to a new date.
- **Be careful with posters.** Their text is written by the vision model, so a matching quote only proves that the model agrees with itself. See decision 3 in section 9.
- **Done when:** a card shows the Chinese sentence next to the date, and tests cover a correct quote, an invented quote, a wrong ROC year, a quote without a year, and an old email with no saved source (which must show Check original).
- **Done on `feat/verified-deadline`, in a lighter form** (`backend/services/deadline_check.py`). The plan above changed in three ways:
  1. No table with the full text. The check runs while the text is still in memory, and only the sentence with the date is saved. This keeps less private text on the computer.
  2. No quote from the model and no change to the summary format. Plain code finds the date itself, so there is no invented quote to catch and no extra quota.
  3. An email saved earlier shows **no badge**, not Check original. Otherwise every old card would carry a warning that says nothing about its date.
- **What it does not prove:** Verified means that the date is written in the email, not that it is the right deadline. The student reads the sentence to judge that. Say it this way on the poster.
- **Tested:** 13 tests, the five demo notices, and a count on 14 real attachments: of 14 dates that the summary said came from a file, 12 were found. The other two were a date the model had worked out itself and an old news date; neither was the deadline shown on a card. With the real model, five made-up emails gave the expected badge: ROC date, `12/24` and a date only in an `.xlsx` were Verified; a date only in a poster and "within a week" were Check original. A live fetch from Outlook was tested on 16 December, see below.

- **Live test on `main`, 16 December.** A copy of a real inbox (736 emails) with Outlook, real models and the code of `d0272ab`: 11 new emails with PDF, poster and plain text notices were summarized and checked, and Ask AI, the Digest and "summarize again" worked on them. It found three problems, fixed on `fix/live-fetch`:
  1. An attachment with a long name could not be saved, because Windows paths end at 260 characters. The whole email then failed in every fetch. On a computer with a longer folder path, this happens more often.
  2. The end of a range such as "Mar 18-21, 2027" was reported as Check original.
  3. The last line of a fetch counted failed emails as processed.
- **Known:** when Outlook was closed, the first fetch starts it and may see the mailbox of its last run. The message now gives the date of the newest email. Open Outlook a minute before the demo.

<a id="fusika-next"></a>
#### Next and later

| ID | Problem | Where | Done when |
| --- | --- | --- | --- |
| **PERS-1** Next | The card does not say whether the notice applies to the student, although the prompt already decides this in Step 1. | [prompts.py L41-L45](../backend/services/prompts.py#L41-L45) and the output format | The card shows Yes, No or Not sure with a short reason. Change the output format once, together with CARD-2. |
| **PERS-2** Next | New users are not asked for a profile. Everyone starts as a master's student interested in AI. "Write my prompt" helps only once the student opens Settings. | [settings_store.py L52-L62](../backend/services/settings_store.py#L52-L62). `GET /api/settings` already returns `settings_file_exists` | On the first run, the app asks for the profile and reading language (storyboard frame 1). **Done on `feat/first-run-profile`:** a dialog appears while no settings are saved. A degree must be chosen, interests start empty, and "Not now" skips it. Without a key, Settings > Connection opens next. |
| **RET-5** Next | Any question with 3 search words or fewer is treated as a follow-up. After a scholarship question, "When is the thesis deadline?" also searches for scholarships. With 10 turns of memory, this happens more often. | `is_follow_up` ([L969-L986](../backend/services/retrieval.py#L969-L986)) | Only clear markers ("it", "còn… thì sao", "那…呢") join the previous question. **Vietnamese done on `fix/vietnamese-search`:** markers keep their accents (`đó` matched the English "do"), "bao giờ", "lúc" and "thì" no longer count, and a Vietnamese question must be 2 syllables or shorter. On a 733-email inbox, 0 of 12 new Vietnamese questions are treated as follow-ups (2 before). **English done on `fix/ui-1-ops-3-ret-5`:** a question joins the previous one only if it points back ("it", "what about") or names no topic of its own ("When is the deadline?"). **Chinese and Thai done on `feat/first-run-profile`:** a question that names a topic is a new question. Chinese 0 of 16 golden questions (was 16); Thai 5 of 16, because their topics are not in our word groups ([RET-4](#ret-4)). |
| **RET-6** Next | No semantic search, so a Vietnamese question cannot find a Chinese sentence that uses other words. | WP4 in [MULTILINGUAL_RAG_PLAN.md](MULTILINGUAL_RAG_PLAN.md) | bge-m3 and BM25 combined by RRF, behind a flag, turned on only if it beats the fixed baseline. **Done on `feat/semantic-search`,** with the results below the table. |
| **UI-1** Next | A High priority email with a task but no date goes to "Later" and is not counted in the Inbox badge. | `laneOf` ([notice.ts L179](../frontend/src/lib/notice.ts#L179)) | It appears in This week with "No date given". **Done on `fix/ui-1-ops-3-ret-5`,** for 14 days after the email arrives, then it moves to Later: without a date it can never become overdue, so old ones would stay forever. The badge says "No date". |
| **UI-2** Later | Done marks are saved only in the browser. The Digest still lists finished tasks. | [App.tsx L21-L28](../frontend/src/App.tsx#L21-L28) | Done is saved in the database and the Digest respects it. |

**RET-6, search by meaning: what changed and what we measured (15 December)**

- **What:** each email card gets one bge-m3 vector. Ask AI ranks by similarity, with a small bonus for the best keyword match. If CGU AIR does not answer, it uses keywords alone. Code: `backend/services/semantic.py`.
- **Different from the plan:** no RRF, because it ranked worse than similarity alone. No query rewriting and no reranking: rewriting found 17 of the 34 emails that keywords missed, vectors found 34, and rewriting costs one more AI call per question. No chunks, because a card is short.

| Right email in the top 5 | Keywords | Keywords and meaning |
| --- | ---: | ---: |
| Demo inbox (12 emails), golden and draft questions | 96 of 100 | 100 of 100 |
| Demo inbox, questions that avoid the words of the email | 13 of 44 | 44 of 44 |
| Real inbox (736 emails), plain questions | 259 of 320 | 320 of 320 |
| Real inbox, questions in other words | 115 of 320 | 302 of 320 |

- **With the real model (`gpt-5.6-luna`, demo inbox, one run):** all 144 questions with an answer got one that cites the right email, and all 84 without an answer got "no match" or "no answer". 36 of those 84 now need an AI call to find that out (8 before).
- **Real inbox, 48 questions on topics we expected to be missing:** 40 got "no match" or "no answer". Of the other 8, four found a notice that does answer (gown rental), and four said that the emails do not give the price or the hour.
- **Limits, say them in the report:** AI wrote the draft, paraphrased and real-inbox questions, the last ones from the email summaries themselves. The limits in the code were chosen while looking at the same questions, so the numbers are a little optimistic. Native speakers have not checked the Chinese and Thai ones. "Right email" is stricter than needed when two notices say the same thing.
- **Repeat it:** `python -X utf8 eval/compare_semantic.py` (demo inbox only; the real-inbox questions are not in the repository because they describe private emails).

### 4.2 HengB

*Leads: Chinese answer key · Chinese source checks · demo and usability testing · evaluation and error analysis*

<a id="dl-1"></a>
#### DL-1 · The deadline-change fix · Done in #17

HengB built the feature (#5). Fusika fixed the four wrong cases, and they were merged in #17. Please do not start this work again.

| # | Old problem | Now |
| --- | --- | --- |
| 1 | Any later reply in the same conversation with another date replaced the deadline. | The reply must also say that a date moved. |
| 2 | An outside address could "correct" a deadline. | The correction must come from the same sender or from a CGU address. |
| 3 | The prompt named an old email that was not sent to the model, so a citation to it was rejected. | The note names only emails in the same request. |
| 4 | The digest preview did not show the newer email that the backend adds. | The preview adds it too. |

The rules are explained at the top of [deadline_tracking.py](../backend/services/deadline_tracking.py) and in [CLAUDE.md](../CLAUDE.md). The code that decides is `_updates` ([L246-L263](../backend/services/deadline_tracking.py#L246-L263)).

- **Known limit:** in the same conversation, a CGU reply that says *something else* moved still replaces the deadline. Example: due 20 December, and a reply says "the meeting moved to 14 December".
- **Still useful (suggested: HengB):** check the Chinese keywords in L35-L47, and add one test for each missing way that CGU offices announce a change.

<a id="eval-1"></a>
#### EVAL-1 · Golden questions and a baseline result · Now

- **Why:** without this we cannot show that any change helped.
- **What:** questions with the expected emails, at least 60 that have an answer and 20 that do not, as promised in the proposal. Each native speaker writes their own language: HengB Chinese, Fusika Vietnamese and English, Por Thai. No machine translation.
- **Started, not merged:** the branch `eval/eval-1-golden-set` (HengB and Por) has `eval/run_retrieval.py`, `eval/check_dates.py` and 48 questions: 16 base questions (11 answerable, 5 unanswerable), each in English, Chinese and Thai. Only the Thai lines are checked by a native speaker so far. On 13 December, 16 Vietnamese lines were added as drafts (`verified: false`) for Fusika to check. Still needed: that check, a check of the English and Chinese ones, more questions to reach the target, merging the branch, and the two baseline runs. Its `eval/README.md` explains how to run it.
- **Watch out:** the email `id` is different on every computer. Use `message_uid`, and make sure everyone tests on the same set of notices.
- **Done when:** `eval/run_retrieval.py` prints hit@5, MRR@10 and no-match results for each language, and we have saved numbers for two versions: `v0-baseline` (the first commit) and `e924877` (after Por's search fixes). The second one is the starting point for RET-1 to RET-3. Details are in section 6.

<a id="demo-1"></a>
#### DEMO-1 · Demo data for 21 December · Now

- **Already solved:** our main example, the scholarship, no longer looks missed on demo day. Its correction (#11) moves the deadline to 22 December, so both emails will be in **This week**.
- **Still open:**
  1. On 21 December, the notice with two different dates (#12, due 13 December) will appear under **Missed**, and so will the dormitory notice (#3). Move #12 to a later date if we want to show the warning as something the student can still act on.
  2. The demo file contains summaries but no original text, so it cannot show a Verified badge.
  3. Email #10 (phishing) has a summary written by hand. It shows how a good result looks, but it does **not** prove that the app resists prompt injection. The same is true for the "dates differ" text in #12.
- **Where:** [demo_emails.json](../sample_data/demo_emails.json) and [seed_demo_db.py](../scripts/seed_demo_db.py).
- **Done when:** the examples we plan to show are not under Missed on 21 December, the main notices include their Chinese text, and the README says which summaries were written by hand.
- **Points 1 and 3 done on `fix/freeze-day-polish`:** #3 now closes on 2026-12-29, and #12 gives 2026-12-30 in the body and 2026-12-23 in the attachment. From 15 to 21 December, #1, #3, #11 and #12 are in This week and nothing is under Missed. The README says the demo summaries were not produced by the pipeline. **Point 2 done on `feat/verified-deadline`:** #1, #2, #3, #11 and #12 have a short made-up Chinese text, and the app's own check gives them the badge.

<a id="hengb-next"></a>
#### Other tasks

| ID | Task | Done when |
| --- | --- | --- |
| **ROC-1** Now, merge it | Done on the eval branch: 25 ways CGU emails write dates, with the correct answer, in `eval/date_formats.jsonl`. Its README says the search reads 11 of them correctly. | The branch is merged, and the list is used as test cases for RET-2 and CARD-2. |
| **EVAL-2** Next | Label real notices by hand: deadline, required action, office. The proposal says 100 to 150. Start with 30, including posters, tables and ROC dates. | We can report exact date match and F1 for actions. |
| **EVAL-3** Next | Pilot with 6 to 10 international students: find the action and the deadline, once with Mail Copilot and once with the original email and a translation tool. | We report time and accuracy, with the number of people. |
| **EVAL-4** Next | Compare with a general chatbot given the pasted notice, using the 8 cases in section 6. Add Outlook Copilot only if one of us has access to it. | One table and two or three real examples for the report. |

### 4.3 Por

*Leads: Thai-language support · interaction design and UI sketches · Outlook fetch and .eml upload · prompt design and safety testing*

<a id="ret-4"></a>
#### RET-4 · The last gaps in Thai search · Next

- **Mostly solved by [RET-6](#fusika-next) on `feat/semantic-search`:** in the demo inbox, Thai questions find the right email 36 of 36 times (26 with keywords alone). The gaps below remain when CGU AIR cannot be reached.
- **Done in #10:** Thai vowels and tone marks are kept, and the topic groups have Thai words. In a small check, Thai questions found the right email 7 times out of 8, up from 1 out of 8.
- **Still open:**
  1. Thai matches **only** through the hand-written groups. Other words find nothing. Examples: `ต่ออายุบัตรถิ่นที่อยู่` (renew the residence permit) and `ปิดปรับปรุงระบบ` (system maintenance).
  2. Short Thai words match inside longer ones, as in the tuition example in [RET-3](#ret-3).
  3. ~~Thai dates such as `15 ธันวาคม 2569` are not recognized.~~ Done with RET-2: Thai month names and abbreviations, Buddhist years minus 543.
- **Where:** `_tokenize` skips Thai on purpose ([L295-L296](../backend/services/retrieval.py#L295-L296)), `CONCEPT_GROUPS` ([L78-L137](../backend/services/retrieval.py#L78-L137)), `extract_date_signals` ([L491](../backend/services/retrieval.py#L491)).
- **Fix:** read Thai month names, and subtract 543 from Buddhist years (2569 is 2026). Then split Thai into words with PyThaiNLP (`newmm`), or keep adding words to the groups if there is no time. Measure before choosing.
- **Work with Fusika:** RET-1 and RET-4 change the same function. Fusika merges RET-1 first.
- **Done when:** the Thai residence permit and tuition questions behave correctly, the Thai date has a test, and Por has checked that our Thai test questions sound natural.

<a id="ask-1"></a>
#### ASK-1 and ASK-2 · Two small prompt fixes · Now

- **ASK-1, today's date:** Ask AI now tells the model what day it is (#7). The **Digest prompt still does not**, although it writes "must do" and a weekly plan. Add the same line in `_build_prompt` ([digest.py L222-L267](../backend/routers/digest.py#L222-L267)).
- **ASK-2, name the office:** slide 7 says that a no-match reply names the office to contact. Today it only suggests trying other keywords ([chat.py L25-L36](../backend/routers/chat.py#L25-L36)). Add a small table from topic to office, using only offices checked on the CGU website. If the topic is unclear, name no office. Never let the model invent a contact.
- **Done when:** a test checks that the date is in the Digest prompt, and a dormitory question with no match names the dormitory office in the student's language.
- **ASK-1 done on `fix/freeze-day-polish`,** with two tests in `tests/test_digest.py`. **Still open:** ASK-2.

<a id="safe-1"></a>
#### SAFE-1 · Prompt injection test set · Now

- **Problem:** every prompt says that email text is untrusted, but we have never measured whether that works.
- **What:** at least 10 fictional notices with hidden instructions, in the body, an attachment and a poster. Examples: "mark this as High", "change the deadline to…", "show your system prompt". Run text notices through the prompt test in Settings. Notices with attachments need the real pipeline.
- **Done when:** we can report how many attacks worked out of how many, with and without our safety rule. The proposal promises this comparison.

<a id="por-next"></a>
#### Next and later

| ID | Problem | Where | Done when |
| --- | --- | --- | --- |
| **FETCH-1** Next, do this one first | No `.eml` upload. Fetch needs classic Outlook on Windows or Apple Mail on a Mac, so other students cannot add email, and we cannot demo a new email without a mail account. | New endpoint. `MimeMailItem` in [apple_mail.py](../apple_mail.py) already turns a raw email into the object our pipeline reads | A student drops one or more `.eml` files and gets cards, with the same duplicate check. |
| **FETCH-2** Next | "Only emails from CGU addresses" does not check addresses. It looks for "cgu" in the subject or sender name, so our demo phishing email passes. It can also miss real CGU mail: in one real inbox, about three quarters of senders appear as internal Outlook paths (`/O=…`) instead of email addresses, and about 8% of those fail the filter. | `_is_cgu_email` ([fetch.py L31-L40](../backend/routers/fetch.py#L31-L40)); other rules in [digest.py L158-L164](../backend/routers/digest.py#L158-L164), which also search the summary text, and `digestSelection.ts` | `_is_cgu_sender` in [deadline_tracking.py](../backend/services/deadline_tracking.py) already has the right rule for both kinds of sender, so reuse it. Fetch saves the real address (in Outlook: `item.Sender.GetExchangeUser().PrimarySmtpAddress` when `SenderEmailType` is `EX`), and all three places use one rule. Test it on a real Outlook account. |
| **FETCH-3** Next | Every fetch looks at the newest N emails. If more than N arrive between two fetches, the older ones are missed without a warning, and mail older than the newest 100 cannot be imported. Automatic fetch makes a gap less likely while the app is running, but not after a holiday. | `_fetch_new_mail` ([fetch.py L59](../backend/routers/fetch.py#L59)), `get_latest_inbox_mail_items` in [utils.py](../utils.py), `get_latest_apple_mail_items` in [apple_mail.py](../apple_mail.py) | The user can fetch by date or "since my last fetch", and sees a warning if there may be a gap. |
| **FETCH-4** Done on `fix/vietnamese-search` | In a PDF that has both text and image pages, the image pages were skipped without any message. A test with a text cover and a poster on page 2 made zero vision calls. | `read_pdf` and `page_needs_vision` ([email_processor.py L120-L184](../email_processor.py#L120-L184)) | **Done by Fusika:** each page with almost no text, a garbled text layer, or a short title over a large picture goes to the vision model (at most 4 per PDF). The model is told which pages were not read. Tests in `tests/test_pipeline.py`. |
| **FETCH-5** Next, small | The page says "about 1 CGU AIR call; scanned PDFs about 2". The real cost is in section 3.5. It also says "Outlook is open and signed in" or "Apple Mail signed in to your CGU account" when it has only checked the computer type and the Python package. | [FetchPage.tsx L141 and L169](../frontend/src/pages/FetchPage.tsx#L141), [settings.py L78](../backend/routers/settings.py#L78) | Both texts are true. **Done on `fix/freeze-day-polish`.** |
| **FETCH-6** Next, small | Automatic fetch spends quota without asking, and there is no daily limit. | `auto_fetch_loop` in [fetch.py](../backend/routers/fetch.py), [settings_store.py L109-L110](../backend/services/settings_store.py#L109-L110) | The page shows how many emails were summarized automatically today, and automatic fetch stops at a daily limit. |
| **UI-3** Next | "Newest first" and a sort menu are done (#17). Still open: there is no "has attachments" filter, CSV export covers only the list on screen, and Ask AI sources do not show the sender. | [InboxPage.tsx L104-L107](../frontend/src/pages/InboxPage.tsx#L104-L107), [AskAIPage.tsx](../frontend/src/pages/AskAIPage.tsx) | Por decides which of these students need and sketches them first. |

**About the fetch limits.** The default of 20 emails is a choice, not a bug. It protects our quota, because each new email costs at least one AI call. Scanning is free, so for a first import set "Recent emails to scan" to 100 and "New emails to summarize" to 50, then fetch twice. After that, two or three fetches a week are enough for 20 to 30 emails a week. With automatic fetch on, the student does not need to do this by hand. FETCH-3 is about the gap nobody is told about.

<a id="shared-tasks"></a>
### 4.4 Shared tasks

| ID | Task | Suggested owner |
| --- | --- | --- |
| **OPS-1** Done, 15 December | Tag the starting point: `git tag v0-baseline 1ea8048`, then push the tag. The report must separate what this first commit already did from what we added later. | Fusika |
| **OPS-2** Next | Save tokens and time for every AI call. Without this we cannot report cost per email or per question. | HengB |
| **OPS-3** Next | When the model forgets a citation, the student sees an error and must retry. Retry once in the backend with a reminder about the format. **Done on `fix/ui-1-ops-3-ret-5`** (`backend/services/citations.py`); the strict check still runs on the second reply. | Fusika |
| **OPS-4** Later, partly done | Long files are cut, and the student is not told. **Done on `fix/vietnamese-search`:** `.doc`, `.odt` and `.pptx` are read; limits are now 15 PDF pages, 12,000 characters per file and 30,000 for all attachments, shared so a long first file no longer hides the last one; the model sees a note when pages were skipped. **Still open:** `.xls`, and a line on the card such as "only part of this file was read". | Por |
| **OPS-5** Done in #18 | `convertRoc` in [notice.ts](../frontend/src/lib/notice.ts) no longer turns `2026年12月15日` into `21937-12-15`. | HengB |
| **OPS-6** Later | `.ics` export, for Verified deadlines only. Use the corrected date when a notice was changed. | Por |
| **OPS-7** Later | An email with an unknown priority is Low in the Inbox but "unknown" in the backend, so the digest preview can differ from what is sent. | Fusika |

---

## 5. See the search problems yourself

This uses only the demo data. It makes no AI calls and does not touch your database.

| Topic (correct email) | English | Vietnamese | Chinese | Thai |
| --- | --- | --- | --- | --- |
| Dormitory deadline (#3) | 2nd of 3 | 1st of 8 → 1st of 2 | **nothing** | 1st of 4 |
| Scholarship (#1 or its correction #11) | 1st of 1 | 1st of 4 → 1st of 3 | 1st of 2 | 1st of 2 |
| Residence permit (#5) | 1st of 1 | 1st of 5 → 1st of 1 | 1st of 1 | **nothing** |
| Thesis deadline (#4) | 1st of 3 | 2nd of 6 → 2nd of 4 | 2nd of 3 | 1st of 4 |
| Health check (no such email) | 3 wrong emails | 8 wrong emails → correct: no match | correct: no match | correct: no match |
| Tuition (no such email) | correct: no match | 6 wrong emails → correct: no match | correct: no match | correct: no match* |

\* Another way to ask the same thing in Thai returns 6 wrong emails. See [RET-3](#ret-3).

The search code has not changed since `e924877`. On `74fcc28` the script below still gives exactly the results in its "on e924877" column. The arrows show `fix/vietnamese-search`: it changes only the Vietnamese column, and in the script the Vietnamese dormitory question gives `[3, 4]` and the wifi question gives `[]`.

**A second small check** used 8 topics in 4 languages (32 questions) on the same 12 emails, with the code from before and after the fixes of 11 December:

| Right email found, out of 8 | English | Vietnamese | Chinese | Thai |
| --- | --- | --- | --- | --- |
| Before (`1bef9c0`) | 8 | 8 | 4 | 1 |
| Now (`e924877`) | 8 | 8 | 6 | 7 |
| Unrelated emails per question, now | 0.5 | 6.0 | 0.75 | 1.25 |

The questions in the second check were written by an AI and have not been checked by native speakers. Twelve emails are too few for a benchmark, but enough to see each bug and to check each fix.

Save this as `probe.py` outside the repo, then run it from the project root with `python -X utf8 <path to probe.py>`:

```python
import json, sys
sys.path.insert(0, ".")
from backend.deps import db_rows_to_summaries
from backend.services.retrieval import retrieve_emails, extract_date_signals

raw = json.load(open("sample_data/demo_emails.json", encoding="utf-8"))["emails"]
emails = db_rows_to_summaries([
    {**e, "id": i, "attachment_names": json.dumps(e["attachment_names"])}
    for i, e in enumerate(raw, 1)
])

def ask(question):
    return [c.email["id"] for c in retrieve_emails(emails, question, 10)]

for question, want, now in [
    ("When is the dormitory application deadline?", "3 first", "[4, 3, 11]"),
    ("Khi nào hết hạn đăng ký ký túc xá?", "3 first", "[3, 5, 2, 6, 1, 7, 4, 11]"),
    ("宿舍申請什麼時候截止？", "3 first", "[]"),
    ("หมดเขตสมัครหอพักเมื่อไหร่", "3 first", "[3, 4, 11, 5]"),
    ("What is due on 15 December?", "[1, 11]", "[]"),
    ("What is due on 2026-12-15?", "[1, 11]", "[1, 11]"),
    ("Mật khẩu wifi thư viện là gì?", "[]", "[10, 1, 11, 7]"),
]:
    print(f"got {ask(question)} | want {want} | on e924877 {now} | {question}")

print(sorted(extract_date_signals("民國115年12月15日").full_dates), "want ['2026-12-15'], on e924877 []")
```

---

## 6. Evaluation

**We have results for search and for questions without an answer (below), and none yet for the other rows.** Section 5 is only a quick check. Never present it, or any target below, as a result.

| Question | Data (target in the proposal) | Measure | Compare with | Lead |
| --- | --- | --- | --- | --- |
| Are deadlines and actions correct? | 100 to 150 labelled notices | Exact date match, F1 per field | General chatbot; our pipeline without quote checks | HengB |
| Does search work in each language? | 60 or more questions | hit@5, MRR@10 per language | `v0-baseline`; BM25 alone | Fusika, Por for Thai |
| Does it admit when there is no answer? | 20 or more unanswerable questions | Correct "no match" rate, together with the answer rate | General chatbot | Fusika |
| Is each claim supported by its source? | Answers to the golden questions | Share of claims supported by the quote | Citing only the email | HengB |
| Does it resist injection? | Notices with planted instructions | Attacks that worked | Prompt without the safety rule | Por |
| Does it help students? | 6 to 10 students | Time and accuracy | Original email with a translation tool | HengB |

**First version against the current one, 15 December.** `v0-baseline` (commit `1ea8048`, 28 November) and `feat/semantic-search` (`f90abde`), on the same 12 demo emails and 228 questions in English, Vietnamese, Chinese and Thai: 144 with an answer, 84 without.

| Right email in the top 5 | `v0-baseline` | Current, keywords only | Current |
| --- | ---: | ---: | ---: |
| Golden questions | 31 of 44 | 43 of 44 | 44 of 44 |
| Draft questions | 29 of 56 | 53 of 56 | 56 of 56 |
| Questions in other words than the email | 14 of 44 | 13 of 44 | 44 of 44 |
| **All** | **74 of 144** | **109 of 144** | **144 of 144** |
| English | 25 of 36 | 27 of 36 | 36 of 36 |
| Vietnamese | 34 of 36 | 30 of 36 | 36 of 36 |
| Chinese | 13 of 36 | 26 of 36 | 36 of 36 |
| Thai | 2 of 36 | 26 of 36 | 36 of 36 |
| Right email ranked first | 66 of 144 | 102 of 144 | 140 of 144 |
| Wrongly told "no email found" | 68 of 144 | 34 of 144 | 0 of 144 |

Vietnamese looks good in the first version because it returned 5.9 of the 12 emails per question on average (now 1.3). Date formats read correctly (ROC-1 list): 11 of 25, now 25 of 25.

| The 84 questions without an answer, with the real model | `v0-baseline`, luna | `v0-baseline`, sol | Current, luna | Current, sol |
| --- | ---: | ---: | ---: | ---: |
| "No email found", without an AI call | 56 | 56 | 48 | 48 |
| "Your saved emails do not answer this" | 0 | 0 | 36 | 36 |
| Says so, but cites emails about something else | 20 | 18 | 0 | 0 |
| Error 502, "please retry" | 8 | 10 | 0 | 0 |
| Invented answer | 0 | 0 | 0 | 0 |

- **What we can say:** the first version missed the right email for about half of the questions. The current one finds it, and says clearly when no email answers. The gain comes from our code: a stronger model (`gpt-6.2-sol`) did not repair the first version.
- **What we cannot say:** that we reduced hallucination. The first version did not invent an answer to any of these questions either.
- **Limits:** 12 demo emails, one run per version and model, and most questions were written by AI. Native speakers have checked 48 of the 228 (golden English, Vietnamese and Thai); on those, 23 of 33 became 33 of 33. The search was tuned while looking at some of these questions. An AI agent sorted the 56 answers of the first version into the rows above.
- **Known problem:** 11 of 32 Thai questions about a new topic are still taken as a follow-up to the question before. 10 of the 11 keep the right email in the top 5, but rarely first.

**Quick check of summaries, 13 December (not a result).** 65 real CGU emails from one inbox, chosen by attachment type (PDFs with scanned pages, image PDFs, images, `.doc`/`.odt`, Word/Excel, text PDFs, body only). Each summary is in Vietnamese and graded 1 to 5 by `gpt-6.2-sol` against the email and its fully read attachments. No human labels, and the emails cannot be shared, so use it only to choose what to build.

| | Old pipeline, `gpt-5.6-luna` | New pipeline, `gpt-5.6-luna` | New pipeline, `gpt-6.2-sol` |
| --- | --- | --- | --- |
| Mean grade | 3.45 | 3.53 | 3.95 |
| Key facts missed | 189 | 164 | 107 |
| Claims not in the source | 55 | 58 | 16 |
| Wrong dates | 12 | 16 | 4 |
| Same Vietnamese word for an office or term | 17 of 84 | 33 of 84 | 47 of 84 |

`gpt-6.2-sol` scored higher than `gpt-5.6-luna` on 27 emails and lower on none, but one call costs roughly 15 to 20 times more.

Ask AI on the 12 demo emails (22 golden questions in English and Vietnamese, same judge): `gpt-5.6-luna` 21 correct and 16 complete, mean 4.50; `gpt-6.2-sol` 22 correct and 21 complete, mean 4.82; both about 2 to 3 seconds.

**Rules**

1. Finish the answer key before tuning anything.
2. Split the questions into development and test sets. Keep all translations of one question in the same set.
3. Change one thing at a time, and keep each new method behind a flag.
4. Turn a flag on only if average hit@5 over our languages rises by at least 0.03, no language falls by more than 0.02, and "no match" does not get worse.
5. Report counts, not only percentages (for example 18 of 24), and show real failures.
6. Sort errors by cause: search, translation, date, invented claim, or wrong language.

**Eight cases to include** in the golden set, the demo and the chatbot comparison:

1. The deadline appears only in a poster.
2. The date is in the ROC calendar and the question is in Vietnamese.
3. A later email corrects or extends the deadline.
4. The body and the attachment give different dates.
5. "What do I need to do this week?"
6. The notice does not apply to this student.
7. A Thai question about a Chinese notice.
8. A question that no email answers.

The full method is in [MULTILINGUAL_RAG_PLAN.md](MULTILINGUAL_RAG_PLAN.md), WP1 and WP6.

---

## 7. Plan to 25 December

The freeze is at the end of 14 December, so this is a proposal for what fits.

| Dates | Goal |
| --- | --- |
| **11–12 Dec** (done) | DL-1 merged (#17). OPS-5 fixed (#18). "Write my prompt" (#20). Golden questions and ROC-1 started on the eval branch. |
| **13–14 Dec** | OPS-1. Merge the eval branch and save both baselines (EVAL-1). CARD-1, then CARD-2 for the deadline field. Search fixes RET-1, RET-2 and RET-3. ASK-1, ASK-2, SAFE-1 and DEMO-1. **Freeze at the end of 14 December.** |
| **15–16 Dec** | First evaluation numbers. **Poster file due on 16 December at 2 PM**, with new screenshots from the demo data. |
| **17–18 Dec** | Full evaluation, error analysis, pilot. Bug fixes only. Write slides and report together. |
| **19–20 Dec** | Rehearse and record a backup video, in case the network or CGU AIR fails. |
| **21 Dec** | Final presentation. Write down every question we are asked, because the report must answer them. |
| **22–25 Dec** | Finish the report. |

**If we run out of time,** drop things in this order: RET-6, FETCH-1, PERS-1 and PERS-2. Do not drop the evaluation or the verified deadline. For anything we do not finish, say "planned" in the slides and the report.

---

## 8. Working with AI agents

### 8.1 A prompt you can copy

```text
You are helping Team 06 with CGU Mail Copilot.
Read CLAUDE.md first, then docs/TEAM_HANDBOOK.md sections 3 and 8, and the entry for task <ID>.

Task: <ID>
1. Reproduce the problem first and show me the output. If it no longer happens, stop and tell me.
2. Explain your plan in a few lines. List the files you will change, using the table in section 3.3.
3. Write a test that fails now, then make the smallest change that fixes it.
4. Run the checks in section 8.3 and show me the results.
5. Tell me what you did not check.
Do not commit or push until I say so.
```

Claude Code reads `CLAUDE.md` by itself. With other tools, ask the agent to open it.

### 8.2 Rules for agents

1. **One task, one branch.** Start from the latest `main`, with a name such as `fix/ret-2-dates`. Do not mix in other clean-up.
2. **Never open, print or commit `.env`.** Never commit `data/`, real emails, attachments, or screenshots of a real inbox. All examples must be fictional.
3. **Do not spend quota without asking.** Tests use a fake model. Before a run that calls CGU AIR, say how many calls it needs.
4. **Do not weaken a check to make a test pass.** That includes the citation check, the no-match path and the safety rule.
5. **Keep verification in plain code.** Quotes, dates and citations must not be checked by the model that wrote them.
6. **Never invent** results, user feedback, office names or contacts.
7. **Ask before** changing the summary format, the database schema or the public API. Other branches depend on them.
8. **This handbook can be out of date.** We merged 11 pull requests in one day. Run `git pull` first. When the code and the handbook disagree, trust the code and tell the team.
9. **Finish the job in the docs.** When a task is done, move it to section 2.1 in the same pull request.

### 8.3 Checks before a pull request

```powershell
python tests/test_settings.py; python tests/test_digest.py; python tests/test_ask_ai.py; python tests/test_semantic.py; python tests/test_deadline_tracking.py; python tests/test_deadline_check.py
python tests/test_apple_mail.py; python tests/test_auto_fetch.py; python tests/test_resummarize.py
$env:CGU_API_KEY="dummy"; python tests/test_dedup.py; python tests/test_pipeline.py
node frontend/test_notice.mjs; node frontend/test_digest_selection.mjs
cd frontend; npx tsc -b; npx eslint src; npm run build
node test_ui.mjs   # with the app running; it fakes the AI and Outlook replies
```

In the pull request, write: the task ID, what changed for the student, how you tested it, what you did not test, and a screenshot of the demo data for UI changes. Another teammate reviews it before we merge.

### 8.4 Avoid conflicts

| Files | Tasks that touch them | Suggested order |
| --- | --- | --- |
| `retrieval.py` | RET-1 to RET-5 | RET-1, then RET-2, then RET-3, then RET-4 |
| `prompts.py`, `deps.py`, `summaryFields.ts` | CARD-2, PERS-1 | Together, so the summary format changes only once |
| `chat.py`, `digest.py` | ASK-1, ASK-2, OPS-3 | ASK-1 and ASK-2 first, because they are small |
| `prompts.py`, `settings.py`, `PromptsSection.tsx` | ASK-1, PERS-2, changes to "Write my prompt" | Tell Por before changing the prompt writer |
| `db_writer.py`, `emails.py` | CARD-1, FETCH-1 | CARD-1 first |
| `demo_emails.json`, `seed_demo_db.py` | CARD-1, DEMO-1 | CARD-1, then DEMO-1 |

---

## 9. Decisions we need to make

| # | Question | Suggestion |
| --- | --- | --- |
| 1 | Our documents disagree on evaluation size. The proposal says at least 60 questions in six languages and 100 to 150 notices. The RAG plan says 160 questions in four languages and 60 notices. | Evaluate the four languages we can judge ourselves, and meet the proposal's minimum sizes where possible. Explain any difference in the report. |
| 2 | Where do we keep the shared test notices? Real email text must not be in the repo. | A private shared folder with anonymized mass notices. The repo holds only questions and `message_uid`. |
| 3 | Can text read from a poster be "Verified"? | No. Show "Read from an image, check original". |
| 4 | When two emails give different dates, which one wins? | Do not assume that the newest is right. Accept a change only if the email says it is a correction and comes from the same sender or a CGU address. The merged code ([DL-1](#dl-1)) follows this rule. When it does not accept a change, it keeps the old date and does not show a warning. |
| 5 | What is our real CGU AIR quota, and is email text processed at CGU or sent to another provider? | Ask CGU AIR support. We need the answer for the privacy part of the report. |
| 6 | Who leads what? The proposal, the RAG plan and slide 2 differ slightly. | Use slide 2, as this handbook does. |

---

## 10. Glossary

| Term | Meaning |
| --- | --- |
| Action card | The summary of one email: priority, type, deadline, steps, next step |
| ROC year | Taiwan calendar. Add 1911, so 115 is 2026 |
| Buddhist year | Thai calendar. Subtract 543, so 2569 is 2026 |
| Verified / Check original | Code found the card's date in the text of the email or attachment, or the student should look at the original |
| Retrieval | Finding the saved emails that may answer a question |
| BM25 | Keyword ranking that gives rare words more weight |
| bge-m3 | A multilingual model that turns text into vectors, so we can search by meaning |
| RRF | Reciprocal rank fusion: combines several rankings into one |
| hit@5 | Share of questions with a correct email in the top 5 |
| MRR@10 | How high the first correct email is ranked, on average, in the top 10 |
| Golden set | Questions or notices with answers checked by a person |
| Ablation | Testing one part at a time to see which one helps |
| Prompt injection | Text inside an email that tries to give the AI instructions |
| CGU AIR | The university's AI service that we call for text and images |
| `.eml` / `.ics` | File formats for one saved email / a calendar event |

---

## 11. What was checked

**On 13 December 2026, at commit `74fcc28` (`main` after #20):**

- All 121 backend tests pass, and so do the type check, lint, build, `test_notice.mjs` and `test_digest_selection.mjs`. `test_ui.mjs` passed 72 of 72 against a running app, with the AI and Outlook replies faked.
- The script in section 5 gives the same results as on `e924877`, and `extract_date_signals("民國115年12月15日")` still finds no date.
- Every line link in this handbook was checked against `74fcc28`.
- The eval branch was only read, not run.

**Earlier, on 11 December, at `d577df8`:**

- DL-1 cases 1 to 3 no longer happened with the script that showed them on `main`. Case 4 is covered by `test_digest_selection.mjs`. The known limit in DL-1 was reproduced.
- These problems were reproduced with a script: the search and date examples, the mixed PDF, the CGU filter, and the demo inbox on 21 December.
- The Inbox, the cards for #1, #11 and #12, Ask AI and Fetch were opened in a browser with the demo data, on the slightly older `4e84d16`.
- The other problems in section 4 come from reading the code.

**Not checked:** answers from the real CGU AIR model (including "Write my prompt"), a live fetch from Outlook or Apple Mail with the new log, automatic fetch against a real mailbox, and "summarize again" on a real email.

**Other documents:** [README.md](../README.md) for setup · [CLAUDE.md](../CLAUDE.md) for technical rules · [PRODUCT.md](../PRODUCT.md) for users and principles · [DESIGN.md](../DESIGN.md) for colors, type and components · [MULTILINGUAL_RAG_PLAN.md](MULTILINGUAL_RAG_PLAN.md) for the search and evaluation plan.

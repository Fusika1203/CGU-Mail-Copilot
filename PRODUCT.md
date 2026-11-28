# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

International students at Chang Gung University (CGU) who receive official university email mostly in Traditional Chinese, often with the key details buried in PDF, DOCX, XLSX or image attachments. Their Chinese ranges from none to fluent; their reading language is one of ten (Vietnamese, English, Traditional Chinese, Japanese, Korean, Thai, Indonesian, French, German, Hindi). The job: know which notices matter, what to do, and by when, without translating every message by hand. They check mail both at a laptop and on a phone.

Secondary audience: the course instructor and classmates evaluating the GenAI term project (Team 06) in a live final presentation, shown on a laptop/projector and on a phone.

## Product Purpose

Turn each university email into an action card: priority, type, deadline, required actions and next step, in the student's reading language plus English. Students can also ask questions across all saved emails and get answers that cite the exact source emails, and read a digest of what needs attention in a date range. Success means a student never misses a deadline or required action because a notice was in Chinese or hidden in an attachment.

## Positioning

Not a translator and not a generic mail client. It reads the attachments too (including scanned PDFs via vision), extracts the actionable parts into a fixed card format, and every AI answer is grounded in cited emails; the backend rejects answers without valid citations.

## Operating Context

- Runs locally: FastAPI backend, React frontend, SQLite. LLM and vision calls go to CGU AIR (OpenAI-compatible).
- Fetching real mail requires Windows + Outlook desktop; on other machines the app runs from the stored database (10 fictional demo notices for presentations).
- Pages: Inbox (list + email detail/action card), Ask AI (cited Q&A with follow-ups), Digest (cited summary over a date range), Fetch (live SSE progress from Outlook), Settings (student profile, prompts, languages, page defaults, connection status).
- Demo story centers on Inbox → action card: a Chinese notice in, a clear prioritized card with deadline and actions out.

## Capabilities and Constraints

- Summary fields are fixed `Label: value` lines parsed by backend and frontend; priority High / Medium / Low; types course, thesis, scholarship, internship, admin, event, visa-ARC, lab, research, awards, other.
- Dates are Gregorian `YYYY-MM-DD` (ROC years converted).
- Citations appear as `[Email #id]` and must link to the source email.
- Users can reclassify priority/type and delete emails.
- Ask AI, Digest, Fetch and Settings keep state across tab switches.
- Known gaps: lexical retrieval (Thai and unsegmented Chinese match poorly), no `.doc`/`.xls`, no `.eml` import.

## Brand Commitments

Name: "CGU Mail Copilot". No required logo, school colors, or course template.

Standing look (chosen 2026-11-29, after rejecting a playful notice-board world as too playful): a professional, conventional modern mail client. The quality bar is Outlook on the web and Linear: neutral surfaces, one blue accent, crisp list rows, a reading pane. Prefer the familiar professional convention over novelty.

## Evidence on Hand

- `sample_data/demo_emails.json`: 10 fictional notices (demo.cgu.edu.tw, example.com); the only email data that may appear in the repo, screenshots or demos.
- No user testimonials, usage metrics or study results exist; do not fabricate any.

## Product Principles

1. Action first: what to do and by when beats what the email says.
2. Never hide the source: every AI claim traces to a real email the student can open.
3. Two languages side by side: the reading language for understanding, English for confirmation.
4. Honest about limits: show when the API key, Outlook, or a match is missing instead of guessing.
5. Private by default: email content stays local; examples stay fictional.

## Accessibility & Inclusion

Multilingual content including CJK and Thai scripts must render well. Must work at phone width and on a projector. Priority must not rely on color alone.

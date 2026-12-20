"""Shared dependencies: DB path, LLM client, summary field parser."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from utils import load_env_file

# .env wins over any stale CGU_* value inherited from the shell; blank entries are skipped.
load_env_file(Path(__file__).resolve().parent.parent / ".env")

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "data" / "emails.db"


@contextmanager
def db_connection(path: Path | None = None):
    """Open a SQLite connection scoped to one request and always close it.

    ``with sqlite3.connect(DB_PATH) as conn:`` only wraps the transaction (commit on
    success, rollback on exception) — it never closes the underlying connection, so a
    long-running server leaks a file handle per request. This wraps both: the same
    commit/rollback behavior via the inner ``with conn:``, plus a guaranteed close.

    Takes ``path`` explicitly (defaulting to this module's DB_PATH) rather than always
    reading ``deps.DB_PATH``, so callers that import their own ``DB_PATH`` name — and
    tests that monkeypatch it — still control which database gets opened.
    """
    conn = sqlite3.connect(path if path is not None else DB_PATH)
    try:
        with conn:
            yield conn
    finally:
        conn.close()

CGU_BASE_URL = os.getenv("CGU_BASE_URL", "https://air.cgu.edu.tw/mercuryapi/v1")


# Shown instead of a connection error when the AI was asked for before a key was saved.
NO_KEY_MESSAGE = "No CGU AIR key yet. Add your key in Settings > Connection, then try again."


def cgu_api_key() -> str:
    """The CGU AIR key, read on every call so a key saved in Settings works without a restart."""
    return os.getenv("CGU_API_KEY", "")


def get_llm_client(api_key: str | None = None):
    """Return an OpenAI-compatible client pointed at CGU AIR (with the saved key unless one is given)."""
    key = cgu_api_key() if api_key is None else api_key
    import httpx
    import warnings
    from openai import OpenAI

    verify_ssl = os.getenv("CGU_VERIFY_SSL", "true").lower() != "false"
    if not verify_ssl:
        warnings.filterwarnings("ignore", message="Unverified HTTPS request")
        return OpenAI(api_key=key, base_url=CGU_BASE_URL,
                      http_client=httpx.Client(verify=False))
    return OpenAI(api_key=key, base_url=CGU_BASE_URL)


# ── Summary field parser ──────────────────────────────────────────────────────

SUMMARY_LABELS = [
    "Priority", "Email type", "Language detected", "Summary language",
    "English subject",
    "One-sentence summary", "Detailed summary",
    "Short English summary", "Required actions",
    "Required actions (English)",
    "Deadline or important date", "Deadline sources", "Deadline conflict",
    "People, office, or department to contact",
    "Links, forms, or document numbers", "Attachment summary",
    "Suggested next step",
    "Suggested next step (English)",
]

# Summaries saved before the reading language became a setting used these labels,
# and were always written in Vietnamese. They still parse, so old databases keep working.
LEGACY_LABELS = {
    "One-sentence summary": "One-sentence Vietnamese summary",
    "Detailed summary": "Detailed Vietnamese summary",
}
_ALL_LABELS = SUMMARY_LABELS + list(LEGACY_LABELS.values())
SUMMARY_LABEL_PATTERN = "|".join(re.escape(label) for label in _ALL_LABELS)


@lru_cache(maxsize=64)
def _summary_field_pattern(field: str) -> re.Pattern[str]:
    return re.compile(
        rf"{re.escape(field)}:\s*(.*?)(?=\n(?:{SUMMARY_LABEL_PATTERN}):|\Z)",
        re.DOTALL | re.IGNORECASE,
    )


def extract_field(summary: str, field: str) -> str:
    if not summary:
        return ""
    m = _summary_field_pattern(field).search(summary)
    if not m and field in LEGACY_LABELS:
        m = _summary_field_pattern(LEGACY_LABELS[field]).search(summary)
    return m.group(1).strip() if m else ""


def replace_field(summary: str, field: str, value: str) -> str:
    """Return the summary with one field's text replaced; unchanged when the field is missing."""
    m = _summary_field_pattern(field).search(summary or "")
    if not m:
        return summary
    return summary[:m.start(1)] + value.strip() + summary[m.end(1):]


def summary_language(summary: str) -> str:
    """Language of the student-facing fields: stamped on new summaries, Vietnamese on legacy ones."""
    stamped = extract_field(summary, "Summary language")
    if stamped:
        return stamped.splitlines()[0].strip()
    if summary and any(f"{label}:" in summary for label in LEGACY_LABELS.values()):
        return "Vietnamese"
    return "English"


# ── SQLite helpers ─────────────────────────────────────────────────────────────

def ensure_deadline_check_column(conn: sqlite3.Connection) -> None:
    """Add the column to a database created before the deadline check; old rows stay NULL."""
    if "deadline_check" not in {row[1] for row in conn.execute("PRAGMA table_info(processed_emails)")}:
        conn.execute("ALTER TABLE processed_emails ADD COLUMN deadline_check TEXT")


def _deadline_check(raw: str | None) -> list[dict]:
    """Saved deadline check; [] for an email saved before it existed."""
    try:
        entries = json.loads(raw or "[]")
    except ValueError:
        return []
    return [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) else []


def db_rows_to_summaries(rows: list[sqlite3.Row]) -> list[dict]:
    out = []
    for r in rows:
        d = dict(r)
        try:
            names = json.loads(d.get("attachment_names") or "[]")
        except Exception:
            names = []
        summary = d.get("summary", "")
        out.append({
            "id":               d["id"],
            "message_uid":      d["message_uid"],
            "subject":          d.get("subject", ""),
            "sender_name":      d.get("sender_name", ""),
            "sender_email":     d.get("sender_email", ""),
            "received_time":    d.get("received_time", ""),
            "has_attachments":  bool(d.get("has_attachments", 0)),
            "attachment_names": names,
            "summary":          summary,
            "processed_at":     d.get("processed_at", ""),
            "priority":         extract_field(summary, "Priority") or "Unknown",
            "email_type":       extract_field(summary, "Email type") or "other",
            "subject_en":       extract_field(summary, "English subject"),
            "summary_language": summary_language(summary),
            "one_sentence_summary": extract_field(summary, "One-sentence summary"),
            "detailed_summary":     extract_field(summary, "Detailed summary"),
            "short_english_summary": extract_field(summary, "Short English summary"),
            "deadline":         extract_field(summary, "Deadline or important date"),
            "deadline_sources": extract_field(summary, "Deadline sources"),
            "deadline_conflict": extract_field(summary, "Deadline conflict"),
            "deadline_check":   _deadline_check(d.get("deadline_check")),
            "conversation_id":  d.get("conversation_id") or "",
            "required_actions":    extract_field(summary, "Required actions"),
            "required_actions_en": extract_field(summary, "Required actions (English)"),
            "suggested_next_step":    extract_field(summary, "Suggested next step"),
            "suggested_next_step_en": extract_field(summary, "Suggested next step (English)"),
            "attachment_summary": extract_field(summary, "Attachment summary"),
        })
    return out

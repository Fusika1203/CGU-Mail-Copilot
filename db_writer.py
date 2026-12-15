from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from backend.deps import ensure_deadline_check_column
from backend.services.deadline_check import check_summary
from utils import clean_text, get_attachment_names, get_latest_inbox_mail_items, print_email_menu

from email_processor import (
    build_attachment_context,
    build_email_metadata_and_body,
    save_attachments,
    summarize_email_and_attachments,
)


PROJECT_DIR = Path(__file__).resolve().parent
DB_PATH = PROJECT_DIR / "data" / "emails.db"


@contextmanager
def db_connection():
    """Open a SQLite connection and always close it, unlike ``sqlite3.connect(...)``
    used directly as a context manager, which only wraps the transaction
    (commit on success, rollback on exception) and never closes the connection.
    Left open, the file handle lingers for the life of the process and, in tests,
    blocks Windows from deleting the temp directory that held the database.
    """
    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_database() -> None:
    """Create the local SQLite database and emails table if they do not exist."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS processed_emails (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_uid TEXT UNIQUE NOT NULL,
                subject TEXT,
                sender_name TEXT,
                sender_email TEXT,
                received_time TEXT,
                has_attachments INTEGER,
                attachment_names TEXT,
                summary TEXT,
                processed_at TEXT NOT NULL
            )
            """
        )

        # Migration for databases created before conversation-level dedup existed.
        # Old rows keep conversation_id = NULL and are backfilled on the next fetch
        # that sees the same Outlook item again.
        columns = {row[1] for row in conn.execute("PRAGMA table_info(processed_emails)")}
        if "conversation_id" not in columns:
            conn.execute("ALTER TABLE processed_emails ADD COLUMN conversation_id TEXT")
        ensure_deadline_check_column(conn)

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_processed_emails_conversation "
            "ON processed_emails (conversation_id)"
        )

        conn.commit()


def get_internet_message_id(item) -> str | None:
    """
    Try to get the Internet Message ID from Outlook.

    This ID is usually stable across mail clients.
    For internal Exchange messages, it may be unavailable, so we use EntryID as fallback.
    """
    try:
        property_accessor = item.PropertyAccessor
        internet_message_id = property_accessor.GetProperty(
            "http://schemas.microsoft.com/mapi/proptag/0x1035001F"
        )
        return str(internet_message_id)
    except Exception:
        return None


def get_message_uid(item) -> str:
    """Get a stable message identifier for caching."""
    internet_message_id = get_internet_message_id(item)

    if internet_message_id:
        return internet_message_id

    return str(getattr(item, "EntryID", ""))



def get_conversation_id(item) -> str:
    """Get the Outlook conversation identifier, shared by an email and its forwards/replies.

    Forwarding creates a brand new Internet Message ID, so message_uid cannot catch a
    duplicate. ConversationID survives the forward and does not collide across unrelated
    emails that merely share a subject line.
    """
    try:
        return str(getattr(item, "ConversationID", "") or "")
    except Exception:
        return ""


def normalize_subject(subject: str) -> str:
    """Strip forward/reply prefixes so "Fw: X" and "X" compare equal."""
    text = str(subject or "")
    previous = None

    while previous != text:
        previous = text
        text = re.sub(r"^\s*(fw|fwd|re|回覆|回复|轉寄|转寄)\s*[:：]\s*", "", text, flags=re.IGNORECASE)

    return re.sub(r"\s+", " ", text).strip().casefold()


def build_duplicate_key(subject: str, attachment_names: list[str]) -> tuple[str, frozenset[str]]:
    """Identity of an email's content: normalized subject plus its set of attachment names.

    Paired with conversation_id this separates a forwarded copy (same key) from a genuine
    follow-up in the same thread, such as a correction that changes the subject or adds files.
    """
    return normalize_subject(subject), frozenset(str(n).casefold() for n in attachment_names)


def find_conversation_duplicate(
    conversation_id: str,
    subject: str,
    attachment_names: list[str],
) -> dict | None:
    """Return an already-summarized email that this one is a forwarded copy of."""
    if not conversation_id:
        return None

    key = build_duplicate_key(subject, attachment_names)

    with db_connection() as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute(
            """
            SELECT *
            FROM processed_emails
            WHERE conversation_id = ?
            """,
            (conversation_id,),
        ).fetchall()

    for row in rows:
        record = dict(row)

        if not (record.get("summary") or "").strip():
            continue

        try:
            names = json.loads(record.get("attachment_names") or "[]")
        except Exception:
            names = []

        if build_duplicate_key(record.get("subject", ""), names) == key:
            return record

    return None


def backfill_conversation_id(record_id: int, conversation_id: str) -> None:
    """Fill in conversation_id for a row saved before this column existed."""
    if not conversation_id:
        return

    with db_connection() as conn:
        conn.execute(
            """
            UPDATE processed_emails
            SET conversation_id = ?
            WHERE id = ? AND (conversation_id IS NULL OR conversation_id = '')
            """,
            (conversation_id, record_id),
        )
        conn.commit()


def get_existing_summary(message_uid: str) -> dict | None:
    """Return an existing summary record if this email has already been processed.

    Records with empty summaries are treated as unprocessed so they will be
    retried on the next fetch.
    """
    with db_connection() as conn:
        conn.row_factory = sqlite3.Row

        row = conn.execute(
            """
            SELECT *
            FROM processed_emails
            WHERE message_uid = ?
            """,
            (message_uid,),
        ).fetchone()

    if row is None:
        return None

    record = dict(row)
    if not record.get("summary", "").strip():
        return None

    return record


def save_summary_record(item, message_uid: str, summary: str, deadline_check: str | None = None) -> None:
    """Save one email summary into SQLite, with its deadline check (see summarize_and_check)."""
    subject = clean_text(getattr(item, "Subject", ""))
    sender_name = clean_text(getattr(item, "SenderName", ""))
    sender_email = clean_text(getattr(item, "SenderEmailAddress", ""))
    received_time = str(getattr(item, "ReceivedTime", ""))
    attachment_names = get_attachment_names(item)

    with db_connection() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO processed_emails (
                message_uid,
                subject,
                sender_name,
                sender_email,
                received_time,
                has_attachments,
                attachment_names,
                summary,
                processed_at,
                conversation_id,
                deadline_check
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                message_uid,
                subject,
                sender_name,
                sender_email,
                received_time,
                1 if attachment_names else 0,
                json.dumps(attachment_names, ensure_ascii=False),
                summary,
                datetime.now().isoformat(timespec="seconds"),
                get_conversation_id(item),
                deadline_check,
            ),
        )

        conn.commit()


def summarize_selected_email(item) -> str:
    """The summary alone, for scripts that only print it."""
    return summarize_and_check(item)[0]


def summarize_and_check(item) -> tuple[str, str | None]:
    """Summarize one email and its attachments, then look for the deadline in their text.

    Returns (summary, deadline check as JSON). The check is plain code: no extra AI call.
    """
    print("\n=== Reading email body ===")
    email_context = build_email_metadata_and_body(item)
    print(f"Email context length: {len(email_context):,} characters.")

    print("\n=== Saving attachments ===")
    saved_paths = save_attachments(item)
    print(f"Saved {len(saved_paths)} attachment(s).")
    attachment_context = build_attachment_context(saved_paths)

    print("\n=== Calling CGU AIR API for final summary ===")
    final_summary = summarize_email_and_attachments(email_context, attachment_context)

    return final_summary, check_summary(final_summary, email_context, attachment_context)


def print_database_stats() -> None:
    """Print a short summary of the local email summary database."""
    with db_connection() as conn:
        total = conn.execute("SELECT COUNT(*) FROM processed_emails").fetchone()[0]

        latest_rows = conn.execute(
            """
            SELECT subject, processed_at
            FROM processed_emails
            ORDER BY processed_at DESC
            LIMIT 5
            """
        ).fetchall()

    print("\n=== Local database stats ===")
    print(f"Database path: {DB_PATH}")
    print(f"Processed email count: {total}")

    if latest_rows:
        print("\nLatest saved summaries:")
        for subject, processed_at in latest_rows:
            print(f"- {processed_at} | {subject}")


def main() -> None:
    """Select one email, summarize it if needed, and save the result into SQLite."""
    print("=== CGU Mail Copilot: Step 6 ===")
    print(f"Run time: {datetime.now().isoformat(timespec='seconds')}")

    init_database()
    print_database_stats()

    mail_items = get_latest_inbox_mail_items(limit=10)

    if not mail_items:
        print("No Outlook mail items were found.")
        return

    print_email_menu(mail_items)

    selected = input("Select one email number to save into SQLite, or press Enter for email 1: ").strip()

    if not selected:
        selected_index = 1
    else:
        selected_index = int(selected)

    if selected_index < 1 or selected_index > len(mail_items):
        raise ValueError(f"Invalid selection: {selected_index}")

    selected_item = mail_items[selected_index - 1]
    message_uid = get_message_uid(selected_item)

    if not message_uid:
        raise ValueError("Could not identify this Outlook email. Message UID is empty.")

    existing_record = get_existing_summary(message_uid)

    if existing_record:
        print("\n=== Email already processed ===")
        print("This email is already saved in the local database.")
        print(f"Processed at: {existing_record['processed_at']}")
        print("\n=== Existing summary ===")
        print(existing_record["summary"])
        return

    final_summary, deadline_check = summarize_and_check(selected_item)

    print("\n=== Final email summary ===")
    print(final_summary)

    save_summary_record(selected_item, message_uid, final_summary, deadline_check)

    print("\n=== Saved to SQLite ===")
    print(f"Database path: {DB_PATH}")

    print_database_stats()


if __name__ == "__main__":
    main()
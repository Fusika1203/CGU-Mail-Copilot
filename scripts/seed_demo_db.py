"""Create data/emails.db from sample_data/demo_emails.json so the UI works without Outlook.

Usage (from the project root):
    python scripts/seed_demo_db.py            # create the demo DB (refuses to touch an existing one)
    python scripts/seed_demo_db.py --force    # delete data/emails.db first, then seed

The schema matches db_writer.init_database(). It is repeated here on purpose: importing
db_writer pulls in the Outlook/COM helpers, which only work on Windows with Outlook.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_DIR / "data" / "emails.db"
SEED_PATH = PROJECT_DIR / "sample_data" / "demo_emails.json"

# Importable both as a script and from the tests.
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

SCHEMA = """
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
    processed_at TEXT NOT NULL,
    conversation_id TEXT,
    deadline_check TEXT
);
CREATE INDEX IF NOT EXISTS idx_processed_emails_conversation
    ON processed_emails (conversation_id);
"""


def demo_deadline_check(email: dict) -> str | None:
    """Run the app's own deadline check on a notice's fictional text; None when it has none."""
    from backend.services.deadline_check import Source, check_deadline

    original = email.get("original")
    if not original:
        return None
    sources = [Source("body", "text", original["body"]), Source("subject", "text", email["subject"])]
    sources += [Source(name, "text", text) for name, text in original.get("attachment_texts", {}).items()]
    received = date.fromisoformat(email["received_time"][:10])
    return json.dumps(check_deadline(email["summary"], sources, received), ensure_ascii=False)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="replace an existing data/emails.db")
    args = parser.parse_args()

    if DB_PATH.exists():
        if not args.force:
            print(f"{DB_PATH} already exists. Re-run with --force to replace it.")
            return 1
        DB_PATH.unlink()

    emails = json.loads(SEED_PATH.read_text(encoding="utf-8"))["emails"]
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now().isoformat(timespec="seconds")

    conn = sqlite3.connect(DB_PATH)
    try:
        with conn:
            conn.executescript(SCHEMA)
            conn.executemany(
                """
                INSERT INTO processed_emails (
                    message_uid, subject, sender_name, sender_email, received_time,
                    has_attachments, attachment_names, summary, processed_at, conversation_id,
                    deadline_check
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        e["message_uid"], e["subject"], e["sender_name"], e["sender_email"],
                        e["received_time"], int(bool(e["attachment_names"])),
                        json.dumps(e["attachment_names"], ensure_ascii=False),
                        e["summary"], now, e.get("conversation_id"),
                        demo_deadline_check(e),
                    )
                    for e in emails
                ],
            )
    finally:
        conn.close()

    print(f"Seeded {len(emails)} simulated emails into {DB_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""One-off backfill: fill conversation_id for emails saved before that column existed.

Rows written by older versions have conversation_id = NULL, so a forwarded copy of an
old email cannot be detected until the original is seen in Outlook again. This script
walks the Inbox once and copies each item's ConversationID onto its matching row.

Read-only on Outlook. In SQLite it only fills empty conversation_id values; summaries,
priorities, and every other column are left untouched.

Usage (from the project root, with Outlook open):
    python scripts/backfill_conversation_ids.py [scan_limit]
"""
from __future__ import annotations

import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from db_writer import (
    DB_PATH,
    backfill_conversation_id,
    build_duplicate_key,
    db_connection,
    get_conversation_id,
    get_message_uid,
    init_database,
)
from utils import get_latest_inbox_mail_items


def main() -> None:
    scan_limit = int(sys.argv[1]) if len(sys.argv) > 1 else 500

    init_database()

    with db_connection() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, message_uid, conversation_id FROM processed_emails"
        ).fetchall()

    by_uid = {r["message_uid"]: dict(r) for r in rows}
    missing = sum(1 for r in rows if not (r["conversation_id"] or ""))

    print(f"Database: {DB_PATH}")
    print(f"Rows: {len(rows)} | missing conversation_id: {missing}")
    print(f"Scanning the latest {scan_limit} Inbox item(s)...")

    items = get_latest_inbox_mail_items(limit=scan_limit)
    print(f"Scanned {len(items)} mail item(s).")

    filled = not_in_db = no_conversation = 0

    for item in items:
        uid = get_message_uid(item)
        record = by_uid.get(uid)

        if record is None:
            not_in_db += 1
            continue

        conversation_id = get_conversation_id(item)
        if not conversation_id:
            no_conversation += 1
            continue

        if not (record["conversation_id"] or ""):
            backfill_conversation_id(record["id"], conversation_id)
            filled += 1

    print(f"\nFilled: {filled} | already had one: {len(items) - filled - not_in_db - no_conversation}")
    print(f"Not in database: {not_in_db} | Outlook exposed no ConversationID: {no_conversation}")

    report_duplicates()


def report_duplicates() -> None:
    """List rows that are now recognisable as forwarded copies of each other."""
    with db_connection() as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, subject, attachment_names, conversation_id, received_time "
            "FROM processed_emails "
            "WHERE conversation_id IS NOT NULL AND conversation_id != ''"
        ).fetchall()

    import json

    groups: dict[tuple, list[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        try:
            names = json.loads(row["attachment_names"] or "[]")
        except Exception:
            names = []
        groups[(row["conversation_id"], build_duplicate_key(row["subject"], names))].append(row)

    duplicates = {k: v for k, v in groups.items() if len(v) > 1}

    print(f"\nExisting duplicate groups now detectable: {len(duplicates)}")
    for group in duplicates.values():
        kept = min(r["id"] for r in group)
        print(f"  keep #{kept} | duplicates: {[r['id'] for r in group if r['id'] != kept]}")
        for row in group:
            print(f"      #{row['id']:>4} {str(row['received_time'])[:16]}  {str(row['subject'])[:60]}")

    if duplicates:
        print("\nThese are existing rows; nothing was deleted. Remove the extra ones from the")
        print("Inbox tab if you want, future fetches will not create them again.")


if __name__ == "__main__":
    main()

"""Regression tests for forwarded-email deduplication.

Runs WITHOUT pytest (``python tests/test_dedup.py`` from the project root), and every
check is a plain ``test_*`` function so pytest also discovers them if installed.

No Outlook and no CGU AIR calls: mail items are fakes and each test gets a throwaway
SQLite file, so this never touches the real inbox, database, or token quota.
"""
from __future__ import annotations

import gc
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import db_writer
from db_writer import (
    backfill_conversation_id,
    build_duplicate_key,
    find_conversation_duplicate,
    get_conversation_id,
    init_database,
    normalize_subject,
    save_summary_record,
)

CONV = "0F1E2D3C4B5A69788796A5B4C3D2E1F0"  # fictional Outlook ConversationID (32 hex chars)
SUBJECT = "【示範學系】重要通知! 115學年度第一學期「教學助理工作」開放申請"  # fictional notice
FILES = ["助理聘用說明_115-1.pdf", "助理聘用說明_115-1.ppsx"]


# ── fakes ─────────────────────────────────────────────────────────────────────

class _FakeAttachments:
    def __init__(self, names):
        self._names = list(names)

    @property
    def Count(self):
        return len(self._names)

    def Item(self, index):  # Outlook collections are 1-based
        name = self._names[index - 1]

        class _A:
            FileName = name

        return _A()


class FakeItem:
    def __init__(self, subject=SUBJECT, conversation_id=CONV, files=FILES, sender="Department Office"):
        self.Subject = subject
        self.ConversationID = conversation_id
        self.SenderName = sender
        self.SenderEmailAddress = "dept-office@demo.cgu.edu.tw"
        self.ReceivedTime = "2026-08-17 15:22:54.719000+00:00"
        self.Attachments = _FakeAttachments(files)


def _release_sqlite_handles() -> None:
    """Drop lingering SQLite connections so the temp directory can be removed.

    ``with sqlite3.connect(...)`` commits the transaction but does not close the
    connection, and on Windows the still-open file handle makes TemporaryDirectory
    cleanup fail with PermissionError.
    """
    gc.collect()


def _with_temp_db(fn):
    """Run fn() against a fresh migrated database, then restore the real DB_PATH."""
    original = db_writer.DB_PATH
    with tempfile.TemporaryDirectory() as tmp:
        db_writer.DB_PATH = Path(tmp) / "emails.db"
        try:
            init_database()
            return fn()
        finally:
            db_writer.DB_PATH = original
            _release_sqlite_handles()


# ── subject normalisation ─────────────────────────────────────────────────────

def test_normalize_subject_strips_forward_and_reply_prefixes():
    base = normalize_subject(SUBJECT)
    for prefix in ("Fw: ", "FW:", "Fwd: ", "RE: ", "re:", "轉寄:", "回覆：", "Fw: RE: "):
        assert normalize_subject(prefix + SUBJECT) == base, prefix


def test_normalize_subject_keeps_distinct_subjects_distinct():
    assert normalize_subject("Fw: " + SUBJECT) != normalize_subject(SUBJECT + "（1150811更正）")


def test_duplicate_key_matches_forward_but_not_different_attachments():
    original = build_duplicate_key(SUBJECT, FILES)
    assert build_duplicate_key("Fw: " + SUBJECT, list(reversed(FILES))) == original
    assert build_duplicate_key("Fw: " + SUBJECT, FILES[:1]) != original


def test_get_conversation_id_survives_missing_attribute():
    class NoConv:
        pass

    class Raises:
        @property
        def ConversationID(self):
            raise RuntimeError("COM error")

    assert get_conversation_id(NoConv()) == ""
    assert get_conversation_id(Raises()) == ""
    assert get_conversation_id(FakeItem()) == CONV


# ── schema migration ──────────────────────────────────────────────────────────

def test_init_database_migrates_legacy_table_without_conversation_id():
    original = db_writer.DB_PATH
    with tempfile.TemporaryDirectory() as tmp:
        db_writer.DB_PATH = Path(tmp) / "legacy.db"
        try:
            with sqlite3.connect(db_writer.DB_PATH) as conn:
                conn.execute(
                    "CREATE TABLE processed_emails ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, message_uid TEXT UNIQUE NOT NULL,"
                    "subject TEXT, sender_name TEXT, sender_email TEXT, received_time TEXT,"
                    "has_attachments INTEGER, attachment_names TEXT, summary TEXT,"
                    "processed_at TEXT NOT NULL)"
                )
                conn.execute(
                    "INSERT INTO processed_emails (message_uid, subject, summary, processed_at)"
                    " VALUES ('<old@cgu>', 'legacy row', 'Priority: High', '2026-01-01T00:00:00')"
                )
                conn.commit()
            conn.close()  # this frame outlives _release_sqlite_handles(), so close explicitly

            init_database()   # migration
            init_database()   # idempotent

            with sqlite3.connect(db_writer.DB_PATH) as conn:
                columns = {row[1] for row in conn.execute("PRAGMA table_info(processed_emails)")}
                kept = conn.execute("SELECT COUNT(*) FROM processed_emails").fetchone()[0]
            conn.close()

            assert "conversation_id" in columns
            assert kept == 1, "migration must not drop existing rows"
        finally:
            db_writer.DB_PATH = original
            _release_sqlite_handles()


def test_save_summary_record_persists_conversation_id():
    def body():
        save_summary_record(FakeItem(), "<original@cgu>", "Priority: High")
        with sqlite3.connect(db_writer.DB_PATH) as conn:
            row = conn.execute(
                "SELECT conversation_id, attachment_names FROM processed_emails"
            ).fetchone()
        assert row[0] == CONV
        assert json.loads(row[1]) == FILES

    _with_temp_db(body)


# ── duplicate detection ───────────────────────────────────────────────────────

def test_forwarded_copy_is_detected_as_duplicate():
    def body():
        save_summary_record(FakeItem(), "<original@cgu>", "Priority: High\nEmail type: admin")
        forwarded = FakeItem(subject="Fw: " + SUBJECT, sender="A Classmate")
        found = find_conversation_duplicate(
            get_conversation_id(forwarded), forwarded.Subject, FILES
        )
        assert found is not None and found["message_uid"] == "<original@cgu>"

    _with_temp_db(body)


def test_reply_with_correction_subject_is_not_a_duplicate():
    # Same thread, but the department changed the subject: this is new information.
    def body():
        save_summary_record(FakeItem(), "<original@cgu>", "Priority: High")
        correction = FakeItem(subject=SUBJECT + "（1150811更正）")
        assert find_conversation_duplicate(CONV, correction.Subject, FILES) is None

    _with_temp_db(body)


def test_same_thread_with_different_attachments_is_not_a_duplicate():
    def body():
        save_summary_record(FakeItem(), "<original@cgu>", "Priority: High")
        assert find_conversation_duplicate(CONV, "Fw: " + SUBJECT, FILES + ["新表格.docx"]) is None

    _with_temp_db(body)


def test_different_conversation_is_not_a_duplicate():
    # Weekly newsletters share a subject but get their own ConversationID.
    def body():
        save_summary_record(FakeItem(), "<original@cgu>", "Priority: High")
        assert find_conversation_duplicate("OTHER_CONVERSATION_ID", SUBJECT, FILES) is None

    _with_temp_db(body)


def test_empty_conversation_id_never_matches():
    # Items that expose no ConversationID must fall back to message_uid dedup only.
    def body():
        save_summary_record(FakeItem(conversation_id=""), "<original@cgu>", "Priority: High")
        assert find_conversation_duplicate("", SUBJECT, FILES) is None

    _with_temp_db(body)


def test_failed_row_with_empty_summary_does_not_block_reprocessing():
    def body():
        save_summary_record(FakeItem(), "<original@cgu>", "")
        assert find_conversation_duplicate(CONV, "Fw: " + SUBJECT, FILES) is None

    _with_temp_db(body)


# ── backfill ──────────────────────────────────────────────────────────────────

def test_backfill_fills_legacy_row_and_preserves_existing_value():
    def body():
        save_summary_record(FakeItem(conversation_id=""), "<legacy@cgu>", "Priority: High")
        with sqlite3.connect(db_writer.DB_PATH) as conn:
            record_id = conn.execute("SELECT id FROM processed_emails").fetchone()[0]

        backfill_conversation_id(record_id, CONV)
        backfill_conversation_id(record_id, "SHOULD_NOT_OVERWRITE")
        backfill_conversation_id(record_id, "")  # no-op, must not clear

        with sqlite3.connect(db_writer.DB_PATH) as conn:
            stored = conn.execute("SELECT conversation_id FROM processed_emails").fetchone()[0]
        assert stored == CONV

        # After backfill the forwarded copy is catchable.
        assert find_conversation_duplicate(CONV, "Fw: " + SUBJECT, FILES) is not None

    _with_temp_db(body)


# ── standalone runner (no pytest needed) ──────────────────────────────────────

def _main():
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    passed = failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL  {name}: {type(exc).__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed, {passed + failed} total")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())

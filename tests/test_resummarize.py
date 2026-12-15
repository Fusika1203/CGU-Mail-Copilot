"""Tests for re-summarizing a saved email (POST /api/emails/{id}/resummarize).

Runs WITHOUT pytest (``python tests/test_resummarize.py`` from the project root).
The mail source and the summary call are faked: no Outlook, no Apple Mail, no CGU AIR calls,
and the database is a temp file.
"""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import HTTPException  # noqa: E402

from backend.routers import emails as emails_mod  # noqa: E402
from backend.routers import fetch as fetch_mod  # noqa: E402

CHECK = '[{"date": "2026-12-11", "status": "verified", "source": "body", "quote": "至12月11日止"}]'
OLD = "Priority: High\nEmail type: course\nEnglish subject: Course withdrawal\nOne-sentence summary: ยื่นคำร้อง停修\n"
NEW = "Priority: High\nEmail type: course\nEnglish subject: Course withdrawal\nOne-sentence summary: ยื่นคำร้องถอนรายวิชา\n"


def _temp_db(directory: str) -> Path:
    db_path = Path(directory) / "emails.db"
    conn = sqlite3.connect(db_path)
    try:
        with conn:
            conn.execute(
                """CREATE TABLE processed_emails (
                    id INTEGER PRIMARY KEY, message_uid TEXT, subject TEXT, sender_name TEXT,
                    sender_email TEXT, received_time TEXT, has_attachments INTEGER,
                    attachment_names TEXT, summary TEXT, processed_at TEXT, conversation_id TEXT
                )"""
            )
            conn.execute(
                "INSERT INTO processed_emails VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (7, "<7@demo>", "停修申請", "Office", "office@demo.cgu.edu.tw",
                 "2026-12-10", 0, "[]", OLD, "2026-12-10T00:00:00", ""),
            )
    finally:
        conn.close()
    return db_path


def test_route_replaces_the_summary_and_keeps_the_id():
    calls = []
    original = emails_mod.DB_PATH, emails_mod.resummarize_email
    with tempfile.TemporaryDirectory() as directory:
        emails_mod.DB_PATH = _temp_db(directory)
        emails_mod.resummarize_email = lambda uid: calls.append(uid) or (NEW, CHECK)
        try:
            email = emails_mod.resummarize(7)
            conn = sqlite3.connect(emails_mod.DB_PATH)
            try:
                count, = conn.execute("SELECT count(*) FROM processed_emails").fetchone()
            finally:
                conn.close()
        finally:
            emails_mod.DB_PATH, emails_mod.resummarize_email = original
    assert calls == ["<7@demo>"]
    assert email["id"] == 7 and count == 1
    # The database had no deadline_check column: it is added, and the new check is saved.
    assert email["deadline_check"][0]["quote"] == "至12月11日止"
    assert "停修" not in email["summary"] and "ถอนรายวิชา" in email["summary"]


def _with_fake_pipeline(items, fn):
    """Run fn with a fake mail source and a fake db_writer whose summary is NEW."""
    fake_db_writer = types.ModuleType("db_writer")
    fake_db_writer.get_message_uid = lambda item: item.uid
    fake_db_writer.summarize_and_check = lambda item: (NEW, CHECK)
    saved = fetch_mod._mail_source, fetch_mod.cgu_api_key, sys.modules.get("db_writer")
    fetch_mod._mail_source = lambda: ("Apple Mail", lambda limit: items)
    fetch_mod.cgu_api_key = lambda: "dummy"
    sys.modules["db_writer"] = fake_db_writer
    try:
        return fn()
    finally:
        fetch_mod._mail_source, fetch_mod.cgu_api_key = saved[0], saved[1]
        if saved[2] is None:
            sys.modules.pop("db_writer", None)
        else:
            sys.modules["db_writer"] = saved[2]


def test_finds_the_saved_email_in_the_mail_source():
    items = [SimpleNamespace(uid="<1@demo>"), SimpleNamespace(uid="<7@demo>")]
    assert _with_fake_pipeline(items, lambda: fetch_mod.resummarize_email("<7@demo>")) == (NEW, CHECK)
    assert not fetch_mod._FETCH_LOCK.locked()


def test_email_missing_from_mail_source_is_404_and_releases_the_lock():
    def run():
        try:
            fetch_mod.resummarize_email("<7@demo>")
        except HTTPException as exc:
            return exc.status_code
        return None
    assert _with_fake_pipeline([SimpleNamespace(uid="<1@demo>")], run) == 404
    assert not fetch_mod._FETCH_LOCK.locked()


def test_refused_while_a_fetch_runs():
    assert fetch_mod._FETCH_LOCK.acquire(blocking=False)
    try:
        def run():
            try:
                fetch_mod.resummarize_email("<7@demo>")
            except HTTPException as exc:
                return exc.status_code
            return None
        assert _with_fake_pipeline([], run) == 409
    finally:
        fetch_mod._FETCH_LOCK.release()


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

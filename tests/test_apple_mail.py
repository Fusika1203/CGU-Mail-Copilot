"""Tests for apple_mail.MimeMailItem, the Outlook-shaped wrapper around raw emails.

Runs WITHOUT pytest (``python tests/test_apple_mail.py`` from the project root).
Builds fictional emails in memory: no Apple Mail, no osascript, no CGU AIR calls.
"""
from __future__ import annotations

import base64
import sys
import tempfile
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apple_mail import MimeMailItem  # noqa: E402
from utils import get_attachment_names  # noqa: E402

THREAD_HEADER = bytes([1]) + bytes(5) + bytes(range(16))  # reserved + FILETIME + GUID


def _notice(thread_index: str | None = None) -> bytes:
    msg = EmailMessage()
    msg["Subject"] = "獎學金申請公告"
    msg["From"] = "教務處 <academic@demo.cgu.edu.tw>"
    msg["Date"] = "Thu, 10 Dec 2026 18:30:00 +0800"
    msg["Message-ID"] = "<notice-1@demo.cgu.edu.tw>"
    if thread_index:
        msg["Thread-Index"] = thread_index
    msg.set_content("請於 115年12月31日 前繳交。")
    msg.add_alternative("<p>請於 <b>115年12月31日</b> 前繳交。</p>", subtype="html")
    msg.add_attachment(b"%PDF-1.4 fake", maintype="application", subtype="pdf", filename="申請表.pdf")
    return msg.as_bytes()


def test_outlook_fields():
    item = MimeMailItem(_notice())
    assert item.Subject == "獎學金申請公告"
    assert item.SenderName == "教務處"
    assert item.SenderEmailAddress == "academic@demo.cgu.edu.tw"
    assert item.EntryID == "<notice-1@demo.cgu.edu.tw>"
    assert "115年12月31日" in item.Body
    assert "<b>115年12月31日</b>" in item.HTMLBody


def test_received_time_is_utc_iso():
    item = MimeMailItem(_notice())
    assert item.ReceivedTime == "2026-12-10 10:30:00+00:00"
    assert datetime.fromisoformat(item.ReceivedTime).utcoffset().total_seconds() == 0


def test_attachments_match_outlook_collection():
    item = MimeMailItem(_notice())
    assert item.Attachments.Count == 1
    assert get_attachment_names(item) == ["申請表.pdf"]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "out.pdf"
        item.Attachments.Item(1).SaveAsFile(str(path))
        assert path.read_bytes() == b"%PDF-1.4 fake"


def test_conversation_id_from_thread_index():
    thread_index = base64.b64encode(THREAD_HEADER + b"\x00" * 5).decode()  # header + one reply block
    assert MimeMailItem(_notice(thread_index)).ConversationID == bytes(range(16)).hex().upper()
    assert MimeMailItem(_notice()).ConversationID == ""
    assert MimeMailItem(_notice("not base64!!")).ConversationID == ""


def test_unknown_charset_does_not_crash():
    raw = (
        "Subject: test\nFrom: a@example.com\nMessage-ID: <x@example.com>\n"
        "Content-Type: text/plain; charset=x-unknown\n\nhello"
    )
    assert MimeMailItem(raw).Body == "hello"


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

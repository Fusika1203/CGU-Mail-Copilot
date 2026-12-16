"""Tests for the deadline check (CARD-1, CARD-2): is the card's date in the original email?

Runs WITHOUT pytest (``python tests/test_deadline_check.py`` from the project root).
Plain code only: no CGU AIR calls, no real email, nothing in data/.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.deps import db_rows_to_summaries, ensure_deadline_check_column  # noqa: E402
from backend.services.deadline_check import (  # noqa: E402
    QUOTE_MAX_CHARS, Source, check_deadline, check_summary, email_sources,
)

RECEIVED = date(2026, 12, 1)


def _check(deadline: str, *sources: Source | str, received: date | None = RECEIVED) -> list[dict]:
    given = [Source("body", "text", s) if isinstance(s, str) else s for s in sources]
    return check_deadline(f"Priority: High\nDeadline or important date: {deadline}\n", given, received)


def _status(deadline: str, *sources: Source | str, **kwargs) -> str:
    return _check(deadline, *sources, **kwargs)[0]["status"]


def test_the_sentence_with_the_date_is_kept():
    entry, = _check("2026-12-15, 17:00", "各位同學好：\n申請期間自即日起至115年12月15日17時止，逾期不受理。請洽承辦人。")
    assert entry == {"date": "2026-12-15", "status": "verified", "source": "body",
                     "quote": "申請期間自即日起至115年12月15日17時止，逾期不受理。"}


def test_ways_to_write_the_date():
    for text in ["民國115年12月15日", "115 年 12 月 15 日前", "115年12月\n15日前", "2026/12/15", "115.12.15", "12/15(二)前",
                 "12月15日截止", "Dec. 15", "報名：12/1-12/15"]:
        assert _status("2026-12-15", text) == "verified", text


def test_both_ends_of_a_range_are_found():
    for text in ["Dec 22-26, 2026", "December 22 to 26, 2026", "22-26 December 2026", "22–26 Dec 2026", "115年12月22日至26日",
                 "12月22~26日", "12/22-26", "2026/12/22–26"]:
        assert [entry["status"] for entry in _check("2026-12-22 to 2026-12-26", text)] == ["verified"] * 2, text
    assert _check("2026-12-26", "Join us Dec 22-26, 2026, in Taipei")[0]["quote"] == "Join us Dec 22-26, 2026, in Taipei"
    for text in ["Dec 22-26, 2025", "12/22 10-26", "12/22 - 26:00", "Dec 22, 26 seats", "第22-26頁，12月公告"]:
        assert _status("2026-12-26", text) == "not_found", text
    assert _status("2026-12-17", "12/10至17時") == "not_found"


def test_a_wrong_date_is_not_verified():
    assert _status("2026-12-16", "申請至115年12月15日止") == "not_found"
    assert _status("2025-12-15", "申請至115年12月15日止") == "not_found"  # wrong ROC year
    assert _status("2026-12-15", "申請至114年12月15日止") == "not_found"
    assert _status("2026-12-15", "請於下週二前繳交") == "not_found"
    assert _status("2026-12-15", "第12-15頁，共 1215 人") == "not_found"


def test_a_slash_date_is_month_first():
    # CGU writes 12/10 for 10 December. A card that says 12 October has swapped them.
    assert _status("2026-12-10", "12/10前繳交") == "verified"
    assert _status("2026-10-12", "12/10前繳交", received=date(2026, 9, 1)) == "not_found"


def test_a_date_without_a_year_must_be_near_the_email():
    assert _status("2026-12-15", "12/15前繳交") == "verified"
    assert _status("2028-12-15", "12/15前繳交") == "not_found"
    assert _status("2026-12-15", "12/15前繳交", received=None) == "not_found"


def test_the_sentence_about_the_limit_is_the_better_quote():
    entry, = _check("2026-12-15", "115年12月15日天氣晴。\n申請至12月15日截止。")
    assert entry["quote"] == "申請至12月15日截止。"


def test_a_poster_is_not_verified():
    poster = Source("poster.jpg", "image", "Deadline: 2026-12-15")
    entry, = _check("2026-12-15", "詳見海報", poster)
    assert entry["status"] == "image" and entry["source"] == "poster.jpg" and entry["quote"] == ""
    assert _status("2026-12-15", "至12/15止", poster) == "verified"


def test_every_date_gets_an_entry_and_no_date_gives_none():
    entries = _check("- 2027-01-09: application\n- 2027-01-31: defense", "申請至116年1月9日止")
    assert [(e["date"], e["status"]) for e in entries] == [("2027-01-09", "verified"), ("2027-01-31", "not_found")]
    assert _check("Not specified", "至115年12月15日止") == []


def test_a_long_row_is_cut_around_the_date():
    entry, = _check("2026-12-15", "說明" * 200 + "至115年12月15日止" + "備註" * 200)
    assert "115年12月15日" in entry["quote"] and len(entry["quote"]) <= QUOTE_MAX_CHARS + 2


EMAIL = """Email metadata:
Subject: 獎學金公告
From name: Office
From email: office@demo.cgu.edu.tw
Received time: 2026-12-15 09:00:00+00:00
Body source: HTML

Email body:
詳見附件。"""
ATTACHMENTS = ("\n\n" + "-" * 80 + "\n\n").join([
    "Attachment name: rules.pdf\nAttachment type: PDF, 2 page(s); page(s) 2 are scans\nExtracted text:\n"
    "[Page 1]\n申請至115年12月20日止\n\n[Page 2, read from the page image by the vision model]\nInterview: 2026-12-28",
    "Attachment name: poster.png\nAttachment type: image\nAttachment summary from vision model:\nTalk on 2026-12-30",
])


def test_a_very_long_row_is_cut_fast_and_never_inside_a_date():
    """A PDF without line breaks is one sentence of 12,000 characters or more."""
    filler = "報名資料 項目 說明 金額 1200 元 " * 300
    rows = " | ".join(f"115年12月{day}日 項目{day}" for day in range(10, 32))
    start = time.perf_counter()
    for text in (filler + "截止115年12月1日 " + filler, filler + rows + " | 115年12月1日 繳費截止" + filler):
        quote = check_deadline("Deadline or important date: 2026-12-01\n", [Source("a.pdf", "text", text)], RECEIVED)[0]["quote"]
        assert "115年12月1日" in quote and len(quote) <= QUOTE_MAX_CHARS + 2, (len(quote), quote)
    assert time.perf_counter() - start < 3


def test_sources_keep_text_and_pictures_apart():
    sources = email_sources(EMAIL, ATTACHMENTS)
    kinds = [(s.name, s.kind) for s in sources if "20" in s.text]
    assert ("rules.pdf", "text") in kinds and ("rules.pdf", "image") in kinds and ("poster.png", "image") in kinds

    def status(day: str) -> dict:
        return json.loads(check_summary(f"Deadline or important date: {day}", EMAIL, ATTACHMENTS))[0]
    assert status("2026-12-20")["status"] == "verified" and status("2026-12-20")["source"] == "rules.pdf"
    assert status("2026-12-28")["status"] == "image"
    assert status("2026-12-30")["source"] == "poster.png"
    # The day the email arrived is not evidence for a deadline.
    assert status("2026-12-15")["status"] == "not_found"


def test_old_rows_have_no_check_and_survive_the_new_column():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE processed_emails (id INTEGER PRIMARY KEY, message_uid TEXT, summary TEXT)")
    conn.execute("INSERT INTO processed_emails VALUES (1, 'a', 'Deadline or important date: 2026-12-15')")
    rows = lambda: db_rows_to_summaries(conn.execute("SELECT * FROM processed_emails").fetchall())
    assert rows()[0]["deadline_check"] == []
    ensure_deadline_check_column(conn)
    ensure_deadline_check_column(conn)  # safe to repeat
    assert rows()[0]["deadline_check"] == [] and rows()[0]["deadline"] == "2026-12-15"
    conn.execute("UPDATE processed_emails SET deadline_check = 'not json'")
    assert rows()[0]["deadline_check"] == []
    conn.close()


def test_demo_notices_are_checked_against_their_text():
    from scripts.seed_demo_db import demo_deadline_check
    emails = json.loads((ROOT / "sample_data" / "demo_emails.json").read_text(encoding="utf-8"))["emails"]
    checks = {i: json.loads(demo_deadline_check(e) or "null") for i, e in enumerate(emails, 1)}
    for number in (1, 2, 3, 11, 12):
        assert checks[number] and checks[number][0]["status"] == "verified", (number, checks[number])
    assert checks[12][0]["source"] == "115-1學位考試作業時程表.xlsx"
    assert checks[9] is None  # no original text in the demo file: no badge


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

"""Tests for deadline conflict detection and cross-email deadline tracking.

Run from the project root with ``python tests/test_deadline_tracking.py``. Uses a
temporary SQLite database and a fake LLM client: no CGU AIR calls, no quota, no data/.
"""
from __future__ import annotations

import logging
import sqlite3
import sys
import tempfile
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="backslashreplace")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.deps import extract_field
from backend.routers import chat as chat_mod
from backend.routers import digest as digest_mod
from backend.schemas import ChatRequest, DigestRequest
from backend.services.deadline_tracking import (
    annotate_deadline_updates,
    deadline_dates,
    deadline_update_note,
    is_correction_notice,
    subject_similarity,
    updates_earlier,
)
from backend.services.prompts import SUMMARY_OUTPUT_CONTRACT
from backend.services.retrieval import RetrievalCandidate

logging.getLogger("backend.routers.chat").setLevel(logging.CRITICAL)

ORIGINAL_SUBJECT = "【國際事務處公告】115學年度第2學期外籍學位生獎學金申請，即日起至115年12月15日（二）止"
CORRECTION_SUBJECT = "【更正】115學年度第2學期外籍學位生獎學金申請截止日延長至115年12月22日（二）"
SAME_TERM_OTHER_TOPIC = "【教務處公告】115學年度第2學期初選選課時間：115年12月22日至12月26日"


def _email(email_id, subject, deadline, received, *, email_type="scholarship",
           sender="announce@demo.cgu.edu.tw", subject_en="", conversation_id="", conflict="", summary_en=""):
    return {
        "id": email_id,
        "subject": subject,
        "subject_en": subject_en,
        "deadline": deadline,
        "received_time": received,
        "email_type": email_type,
        "priority": "High",
        "sender_name": "Office",
        "sender_email": sender,
        "conversation_id": conversation_id,
        "deadline_conflict": conflict,
        "short_english_summary": summary_en,
        "summary": f"Priority: High\nEmail type: {email_type}\nDeadline or important date: {deadline}\n",
    }


def _original():
    return _email(1, ORIGINAL_SUBJECT, "2026-12-15, 17:00", "2026-11-27 09:12:40+00:00")


def _correction():
    return _email(11, CORRECTION_SUBJECT, "2026-12-22, 17:00", "2026-11-30 10:05:00+00:00")


# ── Building blocks ───────────────────────────────────────────────────────────

def test_deadline_dates_sorted_unique():
    assert deadline_dates("- 2026-12-22 apply\n- 2026-12-15 old\n2026-12-22") == ["2026-12-15", "2026-12-22"]
    assert deadline_dates("Not specified") == []
    assert deadline_dates("") == []


def test_correction_keywords_zh_and_en():
    assert is_correction_notice(CORRECTION_SUBJECT)
    assert is_correction_notice("申請期限延期", "")
    assert is_correction_notice("", "Deadline extended for scholarship application")
    assert is_correction_notice("Updated: thesis defense schedule")
    assert not is_correction_notice(ORIGINAL_SUBJECT, "Spring 2027 scholarship application")
    # "update" must be a whole word, not part of another word.
    assert not is_correction_notice("Updatesoftware newsletter")


def test_topic_words_count_only_as_labels():
    # Adjusting or updating something is often the subject itself, not a correction.
    for subject in [
        "【總務處公告】本校中秋節餐廳營業時間調整事宜，請查照。", "【總務處餐廳及商店營業時間異動公告】",
        "【資訊中心公告】進行校園網路防火牆軟體更新作業", "校園網路更新作業時間：晚上",
        "【教務處公告】修正「學生選課辦法」條文", "Shuttle bus schedule changes", "DemoHack 2026 update",
    ]:
        assert not is_correction_notice(subject), subject
    for subject in [
        "【緊急更新】宿舍停水時間", "宿舍停水說明(更新)", "【改期通知】線上說明會", "報名延後至12月18日",
        "Re: Updated: lab safety training", "[Important update] Lab safety training", "說明會日期異動",
    ]:
        assert is_correction_notice(subject), subject


def test_subject_similarity_ignores_dates_tags_and_semester():
    assert subject_similarity(ORIGINAL_SUBJECT, CORRECTION_SUBJECT) >= 0.9
    # Same semester boilerplate alone must not make two notices look alike.
    assert subject_similarity(SAME_TERM_OTHER_TOPIC, CORRECTION_SUBJECT) < 0.6
    assert subject_similarity("", CORRECTION_SUBJECT) == 0.0


def test_subject_similarity_keeps_lookalike_notices_apart():
    # One different word: the master's and the PhD briefing are two events.
    assert subject_similarity("碩士班線上招生說明會", "博士班線上招生說明會") < 0.9
    # Unrelated English titles share letters and generic words, not topics.
    assert subject_similarity("Language Center English Test Registration", "DemoHack 2026 registration update") < 0.5
    assert subject_similarity("Scholarship application", "Scholarship application") == 0.0  # too generic
    # Issue and session numbers tell a series apart; a changed time or date range does not.
    assert subject_similarity("Demo Quantum Computing Newsletter Vol. 74", "Demo Quantum Computing Newsletter Vol. 75") == 0.0
    assert subject_similarity("實驗室安全教育訓練 第1場次 下午5時", "實驗室安全教育訓練 第1場次 中午12時") >= 0.9
    assert subject_similarity("實驗室安全教育訓練12月15-20日", "實驗室安全教育訓練12月22-25日") >= 0.9


# ── Linking rules ─────────────────────────────────────────────────────────────

def test_correction_supersedes_original():
    emails = annotate_deadline_updates([_original(), _correction()])
    by_id = {e["id"]: e for e in emails}
    assert by_id[1]["superseded_by"] == 11
    assert by_id[1]["latest_deadline"].startswith("2026-12-22")
    assert by_id[11]["updates_ids"] == [1]
    assert by_id[11]["superseded_by"] is None


def test_unrelated_notice_from_same_sender_is_not_linked():
    other = _email(2, SAME_TERM_OTHER_TOPIC, "2026-12-22", "2026-11-26 14:05:11+00:00", email_type="course")
    emails = annotate_deadline_updates([other, _correction()])
    assert all(e["superseded_by"] is None for e in emails)


def test_email_type_may_differ():
    # The type is the model's guess; the same notice can be "admin" once and "scholarship" later.
    original = _original()
    original["email_type"] = "admin"
    emails = annotate_deadline_updates([original, _correction()])
    assert emails[0]["superseded_by"] == 11


def test_outside_sender_cannot_correct_a_school_deadline():
    for sender in ["someone@example.com", "office@cgu.edu.tw.example.com", "office@fakecgu.edu.tw",
                   "/o=exchangelabs/x@example.com", ""]:
        fake = _correction()
        fake["sender_email"] = sender
        assert not updates_earlier(fake, _original()), sender
    for sender in ["office@cgu.edu.tw", "oia@mail.cgu.edu.tw", "/O=EXCHANGELABS/OU=GROUP/CN=RECIPIENTS/CN=DEMO"]:
        real = _correction()
        real["sender_email"] = sender
        assert updates_earlier(real, _original()), sender
    # An outside organizer may correct its own notice.
    original, correction = _original(), _correction()
    original["sender_email"] = correction["sender_email"] = "events@example.com"
    assert updates_earlier(correction, original)


def test_recurring_notice_is_not_a_correction_of_the_last_one():
    subject = "【資訊中心公告】【延期】校園網路防火牆軟體維護作業"
    june = _email(1, subject, "2026-06-13", "2026-06-04 08:00:00+00:00", email_type="admin")
    november = _email(2, subject, "2026-11-07", "2026-10-30 08:00:00+00:00", email_type="admin")
    assert not updates_earlier(november, june)
    # An extension announced a day after the old deadline still counts.
    late = _correction()
    late["received_time"] = "2026-12-16 08:00:00+00:00"
    assert updates_earlier(late, _original())


def test_older_correction_does_not_supersede_newer_notice():
    correction = _correction()
    correction["received_time"] = "2026-11-01 08:00:00+00:00"
    assert not updates_earlier(correction, _original())


def test_reminder_with_same_date_is_not_a_change():
    reminder = _email(5, "【更正】" + ORIGINAL_SUBJECT, "2026-12-15", "2026-12-01 08:00:00+00:00")
    emails = annotate_deadline_updates([_original(), reminder])
    assert emails[0]["superseded_by"] is None
    assert emails[1]["updates_ids"] == []


def test_reminder_with_only_some_of_the_dates_is_not_a_change():
    original = _original()
    original["deadline"] = "- 2026-12-15 application\n- 2026-12-28 interview"
    reminder = _email(5, "【更正】" + ORIGINAL_SUBJECT, "2026-12-15", "2026-12-01 08:00:00+00:00")
    emails = annotate_deadline_updates([original, reminder])
    assert emails[0]["superseded_by"] is None


def test_reply_links_only_when_it_says_the_date_changed():
    def thread(summary_en, deadline):
        original = _original()
        reply = _email(7, "Re: scholarship", deadline, "2026-11-28 08:00:00+00:00", conversation_id="CONV-A",
                       summary_en=summary_en)
        original["conversation_id"] = "CONV-A"
        return annotate_deadline_updates([original, reply])[0]["superseded_by"]

    # A meeting date in a reply is not a new deadline.
    assert thread("The office suggests meeting on 2026-12-04 to discuss the application.", "2026-12-04") is None
    assert thread("The application deadline has been extended to 2026-12-20.", "2026-12-20") == 7


def test_chain_resolves_to_newest_notice():
    second = _email(12, "【延長】外籍學位生獎學金申請截止日再延長至115年12月29日", "2026-12-29",
                    "2026-12-05 08:00:00+00:00")
    emails = annotate_deadline_updates([_original(), _correction(), second])
    by_id = {e["id"]: e for e in emails}
    assert by_id[1]["superseded_by"] == 12
    assert by_id[11]["superseded_by"] == 12
    assert sorted(by_id[12]["updates_ids"]) == [1, 11]


def test_deadline_changed_back_is_current_again():
    back = _email(12, "【更正】115學年度第2學期外籍學位生獎學金申請截止日為115年12月15日", "2026-12-15",
                  "2026-12-05 08:00:00+00:00")
    emails = annotate_deadline_updates([_original(), _correction(), back])
    assert [e["superseded_by"] for e in emails] == [None, 12, None]


def test_emails_without_dates_are_ignored():
    original = _original()
    original["deadline"] = "Not specified"
    emails = annotate_deadline_updates([original, _correction()])
    assert emails[0]["superseded_by"] is None


def test_update_notes_for_llm_context():
    emails = annotate_deadline_updates([_original(), _correction()])
    by_id = {e["id"]: e for e in emails}
    old_note = deadline_update_note(by_id[1], by_id)
    assert "OUTDATED" in old_note and "Email #11" in old_note and "2026-12-22" in old_note
    new_note = deadline_update_note(by_id[11], by_id)
    assert "updates Email #1" in new_note and "2026-12-15" in new_note
    conflict = _email(3, "x", "2026-12-13", "2026-11-29 00:00:00+00:00", conflict="Body says 2026-12-20, xlsx says 2026-12-13.")
    conflict.update(superseded_by=None, updates_ids=[])
    assert "Dates disagree" in deadline_update_note(conflict, {})
    conflict["deadline_conflict"] = "None"
    assert deadline_update_note(conflict, {}) == ""


# ── Summary format (in-email conflicts) ───────────────────────────────────────

def test_contract_asks_for_sources_and_conflict():
    assert "\nDeadline sources:\n" in SUMMARY_OUTPUT_CONTRACT
    assert "\nDeadline conflict:\n" in SUMMARY_OUTPUT_CONTRACT


def test_parser_keeps_sources_and_conflict_apart():
    summary = (
        "Deadline or important date: 2026-12-13\n"
        "Deadline sources:\n"
        "- 2026-12-20 | committee list | email body\n"
        "- 2026-12-13 | committee list | schedule.xlsx\n"
        "Deadline conflict: Body says 2026-12-20 but schedule.xlsx says 2026-12-13.\n"
        "People, office, or department to contact: Department office\n"
    )
    assert extract_field(summary, "Deadline or important date") == "2026-12-13"
    sources = extract_field(summary, "Deadline sources")
    assert sources.count("\n") == 1 and "schedule.xlsx" in sources
    assert extract_field(summary, "Deadline conflict").startswith("Body says")
    # Summaries written before this feature simply have no such fields.
    assert extract_field("Deadline or important date: 2026-12-13\n", "Deadline conflict") == ""


# ── Ask AI and Digest use the newer date ─────────────────────────────────────

def test_ask_ai_pulls_in_the_correction_email():
    emails = annotate_deadline_updates([_original(), _correction()])
    by_id = {e["id"]: e for e in emails}
    only_original = [RetrievalCandidate(email=by_id[1], score=9.0, matched_terms=("獎學金",),
                                        matched_fields=("subject",), exact_matches=1)]
    expanded = chat_mod._with_deadline_updates(only_original, by_id)
    assert [int(c.email["id"]) for c in expanded] == [1, 11]
    context = chat_mod._build_context(expanded)
    assert "Deadline tracking: OUTDATED" in context
    assert "This email updates Email #1" in context


class _FakeClient:
    def __init__(self, answer):
        self.calls = []
        outer = self

        class _Completions:
            def create(self, **kwargs):
                outer.calls.append(kwargs)
                message = type("M", (), {"content": answer})()
                return type("R", (), {"choices": [type("C", (), {"message": message})()]})()

        self.chat = type("Chat", (), {"completions": _Completions()})()


def _temp_db(directory: str, rows: list[tuple]) -> Path:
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
            conn.executemany("INSERT INTO processed_emails VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    finally:
        conn.close()
    return db_path


def _row(email_id, subject, subject_en, deadline, received):
    summary = (
        "Priority: High\nEmail type: scholarship\n"
        f"English subject: {subject_en}\n"
        f"Short English summary: {subject_en}\n"
        "Required actions (English): Submit the scholarship application\n"
        f"Deadline or important date: {deadline}\n"
        "Deadline conflict: None\n"
    )
    return (email_id, f"<{email_id}@demo>", subject, "Office", "announce@demo.cgu.edu.tw",
            received, 0, "[]", summary, "2026-12-01", "")


def test_ask_ai_endpoint_cites_correction_even_if_only_original_matches():
    rows = [
        _row(1, ORIGINAL_SUBJECT, "Scholarship application", "2026-12-15", "2026-11-27 09:12:40+00:00"),
        # The correction's English subject avoids the question's words on purpose.
        _row(11, CORRECTION_SUBJECT, "Correction notice", "2026-12-22", "2026-11-30 10:05:00+00:00"),
    ]
    client = _FakeClient("The deadline moved to 2026-12-22 [Email #11], replacing 2026-12-15 [Email #1].")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        original = chat_mod.DB_PATH, chat_mod.get_llm_client
        chat_mod.DB_PATH = _temp_db(directory, rows)
        chat_mod.get_llm_client = lambda: client
        try:
            response = chat_mod.ask_chat(ChatRequest(question="scholarship application deadline", top_k=1))
        finally:
            chat_mod.DB_PATH, chat_mod.get_llm_client = original
    assert response.email_ids_used == [1, 11]
    prompt = client.calls[0]["messages"][0]["content"]
    assert "OUTDATED" in prompt and "give the newer date" in prompt


def test_context_never_names_an_email_that_was_not_sent():
    # The citation check rejects any ID outside the request, so naming one invites a 502.
    correction = annotate_deadline_updates([_original(), _correction()])[1]
    alone = RetrievalCandidate(email=correction, score=9.0, matched_terms=(), matched_fields=(), exact_matches=0)
    for context in (chat_mod._build_context([alone]), digest_mod._build_context([correction])):
        assert "changes the deadline of an earlier notice" in context
        assert "#1 " not in context and "#1:" not in context and "#1]" not in context


def test_digest_selection_brings_the_newer_notice_along():
    # Mirrored by frontend/test_digest_selection.mjs.
    original, correction = _original(), _correction()
    correction["priority"] = "Low"
    newest_first = annotate_deadline_updates([correction, original])
    request = DigestRequest(digest_range="All", priorities=["High"], max_emails=1)
    assert [e["id"] for e in digest_mod._select_emails(newest_first, request)] == [1, 11]


def test_digest_context_marks_outdated_email():
    emails = annotate_deadline_updates([_original(), _correction()])
    by_id = {e["id"]: e for e in emails}
    context = digest_mod._build_context([by_id[1], by_id[11]])
    assert "Deadline tracking: OUTDATED: Email #11" in context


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

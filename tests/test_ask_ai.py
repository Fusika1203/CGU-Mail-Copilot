"""Regression tests for Ask AI retrieval and grounded chat.

Run from the project root with ``python tests/test_ask_ai.py``. The suite uses a
temporary SQLite database and a fake LLM client, so it never calls CGU AIR or
spends quota. The plain ``test_*`` functions are also compatible with pytest.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import statistics
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="backslashreplace")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import HTTPException
from pydantic import ValidationError

from backend.deps import db_rows_to_summaries
from backend.routers import chat as chat_mod
from backend.schemas import ChatHistoryItem, ChatRequest
from backend.services import retrieval
from backend.services.retrieval import (
    build_query_features,
    extract_date_signals,
    fold_accents,
    is_follow_up,
    normalize_text,
    retrieve_emails,
)

logging.getLogger("backend.routers.chat").setLevel(logging.CRITICAL)


def _summary(
    *,
    priority: str = "Low",
    email_type: str = "admin",
    subject_en: str = "Campus-wide Disinfection and Rodent Control Operation on July 19, 2026",
    vi: str = "Toàn trường khử trùng và kiểm soát chuột ngày 19 tháng 7 năm 2026.",
    short_en: str = "Campus-wide disinfection and rodent control takes place on July 19, 2026.",
    actions: str = "Nộp chìa khóa trước ngày 17/07/2026 nếu cần xử lý phòng khóa.",
    actions_en: str = "Submit keys by July 17, 2026 if a locked room needs treatment.",
    deadline: str = "Operation: 2026-07-19; key submission: 2026-07-17",
    next_step: str = "Xem lịch đính kèm và chờ 2 giờ sau khi xử lý.",
    next_step_en: str = "Check the attached schedule and wait two hours after treatment.",
) -> str:
    return (
        f"Priority: {priority}\n"
        f"Email type: {email_type}\n"
        "Language detected: Traditional Chinese\n"
        f"English subject: {subject_en}\n"
        f"One-sentence Vietnamese summary: {vi}\n"
        "Detailed Vietnamese summary: Khuôn viên được khử trùng và diệt chuột. "
        "Tòa nhà quản lý xử lý lúc 09:00; không vào khu vực trong 2 giờ.\n"
        f"Short English summary: {short_en}\n"
        f"Required actions: {actions}\n"
        f"Required actions (English): {actions_en}\n"
        f"Deadline or important date: {deadline}\n"
        "People, office, or department to contact: General Affairs Office\n"
        "Links, forms, or document numbers: None\n"
        "Attachment summary: Building schedule, including Administration Building at 09:00.\n"
        f"Suggested next step: {next_step}\n"
        f"Suggested next step (English): {next_step_en}\n"
    )


def _email(
    email_id: int,
    *,
    subject: str = "本校115年7月19日全校環境消毒暨滅鼠作業",
    summary: str | None = None,
    priority: str = "Low",
    received: str = "2026-07-15T08:00:00+00:00",
) -> dict:
    raw_summary = _summary(priority=priority) if summary is None else summary
    return {
        "id": email_id,
        "message_uid": f"uid-{email_id}",
        "subject": subject,
        "sender_name": "General Affairs Office",
        "sender_email": "general-affairs@demo.cgu.edu.tw",
        "received_time": received,
        "has_attachments": True,
        "attachment_names": ["schedule.pdf"],
        "summary": raw_summary,
        "processed_at": "2026-07-15T09:00:00+00:00",
        "priority": priority,
        "email_type": "admin",
        "subject_en": "Campus-wide Disinfection and Rodent Control Operation on July 19, 2026",
        "one_sentence_summary": "Toàn trường khử trùng và kiểm soát chuột ngày 19 tháng 7 năm 2026.",
        "short_english_summary": "Campus-wide disinfection and rodent control takes place on July 19, 2026.",
        "deadline": "Operation: 2026-07-19; key submission: 2026-07-17",
        "required_actions": "Nộp chìa khóa trước ngày 17/07/2026.",
        "required_actions_en": "Submit keys by July 17, 2026.",
        "suggested_next_step": "Xem lịch và chờ 2 giờ.",
        "suggested_next_step_en": "Check the schedule and wait two hours.",
    }


def _distractor(email_id: int, priority: str = "High", received: str = "2026-07-20T00:00:00+00:00") -> dict:
    summary = _summary(
        priority=priority,
        email_type="scholarship",
        subject_en="Research scholarship application reminder",
        vi="Nhắc nộp hồ sơ học bổng nghiên cứu.",
        short_en="A scholarship application reminder.",
        actions="Nộp hồ sơ học bổng.",
        actions_en="Submit the scholarship application.",
        deadline="2026-08-01",
        next_step="Chuẩn bị hồ sơ.",
        next_step_en="Prepare the application.",
    )
    item = _email(email_id, subject="Research scholarship deadline", summary=summary, priority=priority, received=received)
    item.update({
        "email_type": "scholarship",
        "subject_en": "Research scholarship application reminder",
        "one_sentence_summary": "Nhắc nộp hồ sơ học bổng nghiên cứu.",
        "short_english_summary": "A scholarship application reminder.",
        "deadline": "2026-08-01",
        "required_actions": "Nộp hồ sơ học bổng.",
        "required_actions_en": "Submit the scholarship application.",
    })
    return item


CORPUS = [_distractor(1), _email(158), _distractor(2, "Medium")]


def test_unicode_normalization_and_accent_folding():
    assert normalize_text("ＣＧＵ   CAMPUS") == "cgu campus"
    assert fold_accents("Khử trùng ĐẠI HỌC") == "khu trung dai hoc"


def test_relative_time_phrases_become_date_windows():
    july_15 = date(2026, 7, 15)  # email 158: key submission 07-17, operation 07-19
    for query in ["What deadlines do I have this week?", "本週有什麼截止日？", "Hạn chót tuần này là gì?", "สัปดาห์นี้มีอะไรต้องทำ"]:
        assert [c.email["id"] for c in retrieve_emails(CORPUS, query, 5, today=july_15)] == [158], query
    # Later in the month only the scholarship distractors (due 08-01) fall in "this week".
    assert {c.email["id"] for c in retrieve_emails(CORPUS, "what is due this week", 5, today=date(2026, 7, 28))} == {1, 2}
    assert [c.email["id"] for c in retrieve_emails(CORPUS, "anything tomorrow?", 5, today=date(2026, 7, 18))] == [158]
    assert retrieve_emails(CORPUS, "anything due today?", 5, today=date(2026, 7, 25)) == []

    # "next week" is the next Monday to Sunday, not today+7..14.
    def next_week(today):
        days = build_query_features("events next week", today).dates.full_dates
        return min(days), max(days), len(days)
    assert next_week(date(2026, 12, 11)) == ("2026-12-14", "2026-12-20", 7)  # Friday
    assert next_week(date(2026, 12, 14)) == ("2026-12-21", "2026-12-27", 7)  # Monday
    assert next_week(date(2026, 12, 13)) == ("2026-12-14", "2026-12-20", 7)  # Sunday
    # Friday 07-10: next week 07-13..07-19 holds both dates of 158; Monday 07-13: 07-20..26 holds none.
    assert [c.email["id"] for c in retrieve_emails(CORPUS, "anything next week?", 5, today=date(2026, 7, 10))] == [158]
    assert retrieve_emails(CORPUS, "anything next week?", 5, today=date(2026, 7, 13)) == []

    features = build_query_features("deadlines this month", july_15)
    assert "month" not in features.original_terms and features.time_window
    assert "2026-07-31" in features.dates.full_dates and "2026-08-01" not in features.dates.full_dates
    assert not build_query_features("campus disinfection", july_15).time_window


def test_token_and_phrase_deduplication():
    features = build_query_features("campus campus campus disinfection")
    assert list(features.original_terms).count("campus") == 1
    assert any(group[0] == "disinfection" for group in features.active_concepts)
    assert any(group[0] == "campus" for group in features.active_concepts)


def test_multilingual_phrase_expansion_retrieves_same_email():
    queries = [
        "campus disinfection and rodent control",
        "khử trùng và kiểm soát chuột trong khuôn viên",
        "khu trung diet chuot trong truong",
        "校園 消毒 滅鼠",
    ]
    assert all(retrieve_emails(CORPUS, query, 3)[0].email["id"] == 158 for query in queries)


def test_thai_questions_match_through_concept_phrases():
    # Thai marks must survive normalization, or Thai words fall apart.
    assert normalize_text("หอพัก สัปดาห์หน้า") == "หอพัก สัปดาห์หน้า"
    # Unspaced Thai: the concept phrase sits inside a longer run and still matches English fields.
    assert {c.email["id"] for c in retrieve_emails(CORPUS, "ตอนนี้มีทุนการศึกษาอะไรที่สมัครได้บ้าง", 5)} == {1, 2}
    july_10 = date(2026, 7, 10)  # next week = 07-17..07-24: key submission and operation of 158
    assert [c.email["id"] for c in retrieve_emails(CORPUS, "สัปดาห์หน้ามีอะไรต้องทำ", 5, today=july_10)] == [158]


def test_vietnamese_question_finds_email_summarized_in_another_language():
    dorm = _email(300, subject="【住宿組公告】期末退宿")
    dorm.update({
        "email_type": "admin",
        "subject_en": "Dormitory Move-Out Notice",
        "one_sentence_summary": "宿舍住宿生須於期末前退宿。",
        "short_english_summary": "Dormitory residents must move out before the term ends.",
        "deadline": "2027-01-09",
        "required_actions": "辦理退宿。",
        "required_actions_en": "Move out and return the key.",
    })
    ids = [c.email["id"] for c in retrieve_emails([dorm, *CORPUS], "Hạn chót dọn ra khỏi ký túc xá là khi nào?", 5)]
    assert ids == [300], ids


def _demo_inbox() -> list[dict]:
    """The 12 fictional demo notices, summarized in Vietnamese, with IDs 1 to 12."""
    raw = json.loads((ROOT / "sample_data" / "demo_emails.json").read_text(encoding="utf-8"))["emails"]
    return db_rows_to_summaries([
        {**email, "id": number, "attachment_names": json.dumps(email["attachment_names"])}
        for number, email in enumerate(raw, 1)
    ])


def test_vietnamese_question_searches_pairs_of_syllables():
    features = build_query_features("Khám sức khỏe cho tân sinh viên vào ngày nào?")
    assert {"sinh vien", "suc khoe"} <= features.original_terms, features.original_terms
    # Single syllables only help ranking; question words are skipped.
    assert not {"sinh", "vien", "ngay", "nao"} & features.original_terms
    assert "sinh" in features.weak_terms and "ngay" not in features.weak_terms
    # A phrase already found as a concept is not searched again as a pair.
    dorm = build_query_features("Khi nào hết hạn đăng ký ký túc xá?")
    assert not dorm.original_terms and {"ký túc xá", "đăng ký", "hết hạn"} <= dorm.original_phrases
    # Foreign words and acronyms inside a Vietnamese question are searched as they are.
    assert {"wifi"} <= build_query_features("Mật khẩu wifi thư viện là gì?").original_terms
    assert "ai" in build_query_features("Có hội thảo nào về AI không?").original_terms
    assert "ai" in build_query_features("Is there an AI talk?").original_terms
    # Typed without accents, a question is still recognised as Vietnamese.
    assert build_query_features("khi nao het han dang ky ky tuc xa").vietnamese


def test_vietnamese_questions_on_the_demo_inbox():
    emails = _demo_inbox()

    def ask(question: str) -> list[int]:
        return [c.email["id"] for c in retrieve_emails(emails, question, 10, today=date(2026, 12, 11))]

    # Before: 7 or 8 emails each, because "sinh", "học" or "ngày" is in every summary.
    assert ask("Khi nào hết hạn đăng ký ký túc xá?")[0] == 3
    assert ask("khi nao het han dang ky ky tuc xa")[0] == 3
    assert ask("Khi nào phải nộp danh sách hội đồng bảo vệ luận văn?")[0] == 12
    assert set(ask("Ngày 15/12 phải nộp những gì?")) == {1, 11}
    assert ask("Có hội thảo nào về AI không?")[0] == 6
    # No notice answers these, so Ask AI must say so instead of answering from unrelated emails.
    assert ask("Mật khẩu wifi thư viện là gì?") == []  # was the phishing email first
    assert ask("Khi nào phải đóng học phí?") == []
    assert ask("Khám sức khỏe cho tân sinh viên vào ngày nào?") == []
    assert ask("Làm sao để xin thẻ gửi xe trong trường?") == []


def test_chinese_question_searches_pairs_of_characters():
    # RET-1: the question is cut at question words, and concept phrases are taken out first.
    assert retrieval._chinese_runs("校務行政系統什麼時候暫停服務") == ["校務行政系統", "暫停服務"]
    assert retrieval._chinese_runs("12月15日要交什麼") == []
    assert retrieval._chinese_runs("會延長嗎") == ["延長"] and retrieval._chinese_runs("會議在哪裡") == ["會議"]
    features = build_query_features("宿舍申請什麼時候截止？")
    assert [topic.concept for topic in features.topics] == [
        index for index, group in enumerate(retrieval.CONCEPT_GROUPS) if "宿舍" in group
    ]
    # A Latin word next to Chinese is a word of its own, in the question and in a subject.
    assert "ai" in build_query_features("有沒有生成式AI醫療影像的演講？").original_terms
    assert normalize_text("2026全國AI創新競賽") == "2026全國 ai 創新競賽"


def test_chinese_questions_on_the_demo_inbox():
    emails = _demo_inbox()

    def ask(question: str) -> list[int]:
        return [c.email["id"] for c in retrieve_emails(emails, question, 10, today=date(2026, 12, 11))]

    assert ask("宿舍申請什麼時候截止？")[0] == 3  # found nothing before
    assert ask("校務行政系統什麼時候暫停服務？") == [8]  # found nothing before
    assert ask("口試委員名單要什麼時候繳交？")[0] == 12
    assert ask("外籍生申請宿舍有優先嗎？")[0] == 3
    assert ask("圖書館的wifi密碼是什麼？") == []
    assert ask("學費什麼時候要繳？") == []


def test_unrelated_emails_are_not_returned():
    # RET-3: an email must be about the question, not only share a word with it.
    emails = _demo_inbox()

    def ask(question: str) -> list[int]:
        return [c.email["id"] for c in retrieve_emails(emails, question, 10, today=date(2026, 12, 11))]

    for question in [
        # #7 only says "if you want an internship after graduation" in its next step.
        "When is the graduation ceremony?", "Lễ tốt nghiệp tổ chức vào ngày nào?", "畢業典禮是哪一天？", "งานรับปริญญาจัดวันไหน",
        # #8 is the "campus" admin system.
        "How do I apply for a campus parking permit?", "Làm sao để xin thẻ gửi xe trong trường?", "校園停車證要怎麼申請？", "ขอบัตรจอดรถในมหาลัยยังไง",
        "How do I connect to the campus VPN?", "When is the swimming class?",
        "ต้องจ่ายค่าเทอมเมื่อไหร่",  # tuition holds the Thai word for semester
    ]:
        assert ask(question) == [], (question, ask(question))
    # Broad words still work when the question has nothing else.
    assert 2 in ask("When can I register for next semester's courses?")
    # A plural finds the singular.
    assert set(ask("Are there any scholarships?")) == {1, 11}


def test_a_passing_mention_counts_only_when_no_email_is_about_the_topic():
    about, mention = _email(500), _email(501)
    for email, subject in ((about, "Parking rules"), (mention, "Open day")):
        email.update({key: "" for key in email if isinstance(email[key], str)})
        email.update({"summary": "Priority: Low", "subject": subject, "priority": "Low"})
    mention["detailed_summary"] = "The open day is on the lawn. Parking is free that day."
    assert [c.email["id"] for c in retrieve_emails([about, mention, *CORPUS], "Where is the parking?", 5)] == [500]
    assert [c.email["id"] for c in retrieve_emails([mention, *CORPUS], "Where is the parking?", 5)] == [501]
    # With a second topic that no email has, a mention is not enough.
    assert retrieve_emails([mention, *CORPUS], "Where is the motorcycle parking?", 5) == []


def test_the_topic_comes_first_inside_a_time_window():
    # Everything dated this month still counts, but not before what the question is about.
    emails = _demo_inbox()
    ids = [c.email["id"] for c in retrieve_emails(
        emails, "Do I have any dormitory housing paperwork due this month?", 10, today=date(2026, 12, 11))]
    assert ids[0] == 3 and len(ids) > 1, ids


def test_vietnamese_accents_tell_single_syllables_apart():
    # Alone, a syllable keeps its accents: "đóng" (pay) is not "đông" (winter).
    winter = _email(400, summary=_summary(vi="Văn phòng đóng cửa trong kỳ nghỉ đông."))
    winter["one_sentence_summary"] = "Ký túc xá mở cửa suốt kỳ nghỉ đông."
    paying = _email(401, summary=_summary(vi="Nhớ đóng tiền trước khi hết hạn."))
    paying["one_sentence_summary"] = "Nhớ đóng tiền trước khi hết hạn."
    assert [c.email["id"] for c in retrieve_emails([winter, paying], "Khi nào đóng?", 5)] == [401]
    # "thẻ" (card) is not the English "the".
    assert "the" not in build_query_features("Làm sao để làm lại thẻ?").original_terms
    # Old and new tone placement are the same word.
    assert retrieval._accent_key("hoà") == retrieval._accent_key("hòa")
    assert retrieval._accent_key("khoẻ") == retrieval._accent_key("khỏe")
    assert retrieval._accent_key("hoàn") != retrieval._accent_key("hòan")


def test_vietnamese_follow_up_needs_a_word_that_points_back():
    for question in ["Còn học bổng thì sao?", "Email đó gửi lúc nào?", "Vậy hạn là khi nào?", "Hạn chót?", "Cần giấy tờ gì?"]:
        assert is_follow_up(question), question
    # "bao giờ", "lúc" and "thì" start new questions too; "đó" is not the English "do".
    for question in [
        "Bao giờ hết hạn đăng ký ký túc xá?",
        "Lúc mấy giờ có xe buýt đến trường?",
        "Khi nào phải đóng học phí?",
        "When do I submit the thesis application form?",
    ]:
        assert not is_follow_up(question), question


def test_english_follow_up_names_no_topic_of_its_own():
    # RET-5: a short question with its own topic is a new question, not a follow-up.
    for question in [
        "When is the thesis deadline?", "When is the dormitory deadline?", "Is there a talk about AI?",
        "What is due on 15 December?", "What do I need to do this week?", "Are there any scholarships?",
    ]:
        assert not is_follow_up(question), question
    for question in [
        "When is the deadline?", "What documents do I need?", "How do I apply?", "When?", "Who should I contact?",
        "What about the scholarship?", "Where do I submit it?", "Can I go there by bus?", "And next week?", "Deadline?",
    ]:
        assert is_follow_up(question), question


def test_chinese_and_thai_follow_ups():
    # Every Chinese and Thai question used to count as a follow-up, so it was joined to the last one.
    for question in ["宿舍申請什麼時候截止？", "圖書館在哪裡？", "這週要交什麼？", "ทุนปิดรับสมัครวันไหน", "Ngày 15/12 phải nộp những gì?"]:
        assert not is_follow_up(question), question
    for question in ["那宿舍呢？", "什麼時候截止？", "它要交什麼文件？", "需要準備哪些文件？", "下週呢？", "หมดเขตวันไหน", "And next week?"]:
        assert is_follow_up(question), question


def test_date_extraction_en_vi_zh_roc_iso():
    samples = {
        "2026-07-19": "2026-07-19",
        "19/07/2026": "2026-07-19",
        "July 19, 2026": "2026-07-19",
        "19 tháng 7 năm 2026": "2026-07-19",
        "115年7月19日": "2026-07-19",
    }
    for text, expected in samples.items():
        signals = extract_date_signals(text)
        assert expected in signals.full_dates, (text, signals)
        assert "07-19" in signals.month_days
    assert "07-19" in extract_date_signals("7月19日").month_days
    # The "26-07" inside "2026-07-19" is not 26 July.
    assert extract_date_signals("2026-07-19").month_days == {"07-19"}
    # Vietnamese writes "ngày 19.07"; without "ngày" a dot is a number such as GPA 3.5.
    assert "2026-07-19" in extract_date_signals("ngày 19.07.2026").full_dates
    assert extract_date_signals("Ngày 19.7 có gì?").month_days == {"07-19"}
    assert not extract_date_signals("GPA 3.5 trở lên").month_days


def test_date_extraction_cgu_formats():
    # RET-2 / ROC-1: the ways CGU notices write one date, all 2026-12-15.
    for text in [
        "115年12月15日", "民國115年12月15日", "中華民國115年12月15日", "即日起至115年12月15日止",
        "繳費至115年12月15日止", "115年12月15日（星期二）下午5時前", "2026年12月15日",
        "115.12.15", "115/12/15", "115.12.15（二）", "2026/12/15", "2026.12.15", "2026-12-15",
        "一百一十五年十二月十五日", "Dec. 15, 2026", "December 15th, 2026", "15 Dec 2026",
        "15 ธันวาคม 2569", "15 ธ.ค. 2569",
    ]:
        signals = extract_date_signals(text)
        assert signals.full_dates == {"2026-12-15"}, (text, signals)
        assert signals.month_days == {"12-15"}, (text, signals)
    # Without a year, only the month and day.
    for text in ["12月15日（二）", "12/15(週二)17:00前", "十二月十五日", "วันที่ 15 ธ.ค.", "Dec 15"]:
        signals = extract_date_signals(text)
        assert not signals.full_dates and signals.month_days == {"12-15"}, (text, signals)
    # A range: the end keeps the year of the start, and moves to the next year after December.
    assert extract_date_signals("自115年12月1日起至12月15日止").full_dates == {"2026-12-01", "2026-12-15"}
    assert extract_date_signals("115年12月15日至19日").full_dates == {"2026-12-15", "2026-12-19"}
    assert extract_date_signals("115年12月28日至1月5日").full_dates == {"2026-12-28", "2027-01-05"}
    # "12/15-12/19" is two days, not 15 December 2012.
    signals = extract_date_signals("12/15-12/19")
    assert not signals.full_dates and signals.month_days == {"12-15", "12-19"}, signals
    # Not dates: a school year, a time, a version number, an address.
    for text in ["115學年度第2學期", "中午12:10", "version 1.12.3", "192.168.1.15", "08:00-18:00"]:
        signals = extract_date_signals(text)
        assert not signals.full_dates, (text, signals)


def test_a_written_date_finds_the_notice_due_that_day():
    emails = _demo_inbox()

    def ask(question: str) -> list[int]:
        return [c.email["id"] for c in retrieve_emails(emails, question, 10, today=date(2026, 12, 11))]

    # "December" was counted as a search word that did not match, so nothing came back.
    for question in ["What is due on 15 December?", "What do I need to submit on December 15?",
                     "截止日是115年12月15日的是什麼？", "Có gì hết hạn ngày 15 tháng 12 không?"]:
        assert set(ask(question)) == {1, 11}, (question, ask(question))
    # A date that no notice gives still finds nothing.
    assert ask("What is due on 3 March?") == []
    # The date words go; other words still count.
    features = build_query_features("What is due on 15 December 2026?")
    assert not {"december", "2026", "15"} & features.original_terms, features.original_terms


def test_incident_golden_queries_rank_email_158_first():
    queries = [
        "disinfection trong campus ngày 19/07",
        "Ngày 19/07 campus có hoạt động gì?",
        "khử trùng và kiểm soát chuột trong trường ngày 19 tháng 7",
        "khu trung diet chuot ngay 19 thang 7",
        "消毒 7月19日",
        "Campus-wide Disinfection and Rodent Control Operation on July 19, 2026",
        "本校115年7月19日全校環境消毒暨滅鼠作業",
    ]
    ranks = []
    for query in queries:
        ids = [candidate.email["id"] for candidate in retrieve_emails(CORPUS, query, 5)]
        assert 158 in ids[:3], (query, ids)
        ranks.append(ids.index(158) + 1)
    recall_at_1 = sum(rank <= 1 for rank in ranks) / len(ranks)
    recall_at_3 = sum(rank <= 3 for rank in ranks) / len(ranks)
    mrr = sum(1 / rank for rank in ranks) / len(ranks)
    assert recall_at_1 == 1.0
    assert recall_at_3 == 1.0
    assert mrr == 1.0


def test_negative_queries_return_no_match_with_perfect_precision_fixture():
    negatives = [
        "zzzxxyy completely unknown topic",
        "cafeteria vegan breakfast menu tomorrow",
        "parking ticket appeal for a red motorcycle",
    ]
    assert all(retrieve_emails(CORPUS, query, 5) == [] for query in negatives)


def test_priority_is_tiebreak_only_and_never_creates_relevance():
    result = retrieve_emails(CORPUS, "disinfection campus", 5)
    assert [candidate.email["id"] for candidate in result] == [158]

    same_low = _email(10, priority="Low", received="2026-07-22T00:00:00+00:00")
    same_high = _email(11, priority="High", received="2026-07-01T00:00:00+00:00")
    tied = retrieve_emails([same_low, same_high], "campus disinfection", 2)
    assert [candidate.email["id"] for candidate in tied] == [11, 10]
    assert tied[0].score == tied[1].score


def test_empty_summary_exclusion_and_top_k():
    empty = _email(999, summary="", priority="High")
    assert all(candidate.email["id"] != 999 for candidate in retrieve_emails([empty, *CORPUS], "campus", 10))
    assert len(retrieve_emails(CORPUS, "scholarship", 1)) == 1


def test_stable_ordering_when_scores_tie():
    a = _email(20, priority="Medium", received="2026-07-01T00:00:00+00:00")
    b = _email(21, priority="Medium", received="2026-07-02T00:00:00+00:00")
    first = [candidate.email["id"] for candidate in retrieve_emails([a, b], "campus disinfection", 2)]
    second = [candidate.email["id"] for candidate in retrieve_emails([a, b], "campus disinfection", 2)]
    assert first == second == [21, 20]


def test_warm_retrieval_p95_under_200ms_for_1000_emails():
    corpus = []
    for index in range(1000):
        source = CORPUS[index % len(CORPUS)]
        item = dict(source)
        item["id"] = 10_000 + index
        item["message_uid"] = f"perf-{index}"
        corpus.append(item)
    retrieve_emails(corpus, "warmup impossible token", 5)
    elapsed = []
    queries = [
        "campus disinfection July 19 2026",
        "scholarship deadline",
        "zzzxxyy unknown topic",
    ]
    for query in queries * 4:
        started = time.perf_counter()
        retrieve_emails(corpus, query, 5)
        elapsed.append((time.perf_counter() - started) * 1000)
    ordered = sorted(elapsed)
    p95 = ordered[int(len(ordered) * 0.95) - 1]
    assert statistics.median(elapsed) < 200, elapsed
    assert p95 < 200, elapsed


def test_chat_request_validation_boundaries():
    assert ChatRequest(question="valid").top_k == 10
    for bad in [0, -1, 11, 1000]:
        try:
            ChatRequest(question="valid", top_k=bad)
            raise AssertionError(f"top_k={bad} should fail")
        except ValidationError:
            pass
    for bad_question in ["", " ", "x", "x" * 1001]:
        try:
            ChatRequest(question=bad_question)
            raise AssertionError("invalid question should fail")
        except ValidationError:
            pass
    try:
        ChatRequest(question="valid", language="Klingon")
        raise AssertionError("unsupported language should fail")
    except ValidationError:
        pass


class _FakeMessage:
    def __init__(self, content):
        self.content = content


class _FakeChoice:
    def __init__(self, content):
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content, *, malformed: bool = False):
        self.choices = [] if malformed else [_FakeChoice(content)]


class APITimeoutError(Exception):
    pass


class _FakeCompletions:
    def __init__(self, mode: str):
        self.mode = mode
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.mode == "timeout":
            raise APITimeoutError("secret timeout details")
        if self.mode == "error":
            raise RuntimeError("secret gateway details")
        if self.mode == "malformed":
            return _FakeResponse(None, malformed=True)
        if self.mode == "empty":
            return _FakeResponse("")
        if self.mode == "fixed-on-retry" and len(self.calls) == 1:
            return _FakeResponse("The operation is on July 19.")
        if self.mode == "timeout-on-retry":
            if len(self.calls) > 1:
                raise APITimeoutError("secret timeout details")
            return _FakeResponse("The operation is on July 19.")
        if self.mode == "uncited":
            return _FakeResponse("The operation is on July 19.")
        if self.mode == "no-answer":
            return _FakeResponse("**NO_ANSWER** The ceremony is on June 5. [Email #158]")
        if self.mode == "no-answer-on-retry":
            return _FakeResponse("The emails do not say." if len(self.calls) == 1 else "NO_ANSWER")
        if self.mode == "bad-citation":
            return _FakeResponse("The operation is on July 19. [Email #999]")
        return _FakeResponse("The operation is on July 19, 2026. [Email #158]")


class _FakeClient:
    def __init__(self, mode: str):
        self.completions = _FakeCompletions(mode)
        self.chat = type("Chat", (), {"completions": self.completions})()


def _insert_email(conn: sqlite3.Connection, email: dict) -> None:
    conn.execute(
        "INSERT INTO processed_emails VALUES (?,?,?,?,?,?,?,?,?,?)",
        (
            email["id"], email["message_uid"], email["subject"], email["sender_name"],
            email["sender_email"], email["received_time"], int(email["has_attachments"]),
            "[\"schedule.pdf\"]", email["summary"], email["processed_at"],
        ),
    )


def _run_endpoint(mode: str, request: ChatRequest, emails: list[dict] | None = None):
    client = _FakeClient(mode)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        db_path = Path(directory) / "emails.db"
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """CREATE TABLE processed_emails (
                    id INTEGER PRIMARY KEY, message_uid TEXT, subject TEXT, sender_name TEXT,
                    sender_email TEXT, received_time TEXT, has_attachments INTEGER,
                    attachment_names TEXT, summary TEXT, processed_at TEXT
                )"""
            )
            for email in emails if emails is not None else CORPUS:
                _insert_email(conn, email)
        original_db, original_client = chat_mod.DB_PATH, chat_mod.get_llm_client
        chat_mod.DB_PATH = db_path
        chat_mod.get_llm_client = lambda: client
        try:
            response = chat_mod.ask_chat(request)
            return response, client
        finally:
            chat_mod.DB_PATH, chat_mod.get_llm_client = original_db, original_client


def _request(**kwargs) -> ChatRequest:
    values = {"question": "Ngày 19/07 campus có hoạt động gì?", "top_k": 5, "language": "Vietnamese"}
    values.update(kwargs)
    return ChatRequest(**values)


def test_endpoint_success_returns_grounded_metadata_and_compact_context():
    response, client = _run_endpoint("ok", _request())
    assert response.retrieval_status == "matched"
    assert response.email_ids_used == [158]
    assert response.retrieval[0].email_id == 158
    assert response.retrieval[0].matched_terms
    assert "[Email #158]" in response.answer
    prompt = client.completions.calls[0]["messages"][0]["content"]
    assert client.completions.calls[0]["max_completion_tokens"] == 5000
    assert "Email ID: 158" in prompt
    assert "Attachment summary:" in prompt
    assert "Full summary:" not in prompt  # context is structured, not duplicated


def test_endpoint_uses_the_ask_ai_model_from_settings():
    from backend.services.settings_store import AppSettings
    original = chat_mod.load_settings
    for preset, expected in (("balanced", "gpt-5.6-luna"), ("quality", "gpt-6.2-sol")):
        chat_mod.load_settings = lambda: AppSettings.model_validate({"models": {"preset": preset}})
        try:
            _, client = _run_endpoint("ok", _request())
        finally:
            chat_mod.load_settings = original
        assert client.completions.calls[0]["model"] == expected, preset


def test_endpoint_no_match_does_not_call_llm():
    response, client = _run_endpoint("error", _request(question="zzzxxyy completely unknown topic"))
    assert response.retrieval_status == "no_match"
    assert response.email_ids_used == []
    assert response.retrieval == []
    assert client.completions.calls == []


def test_endpoint_says_when_the_emails_do_not_answer():
    # RET-3: the search found an email on a neighbouring topic, and the model says it is no answer.
    response, client = _run_endpoint("no-answer", _request(language="English"))
    assert response.retrieval_status == "no_answer"
    assert response.answer == chat_mod.NO_ANSWER_MESSAGES["English"]  # nothing the model added is shown
    assert response.email_ids_used == [158] and len(client.completions.calls) == 1
    prompt = client.completions.calls[0]["messages"][0]["content"]
    assert "reply with the single word NO_ANSWER" in prompt
    # "The emails do not say" has no citation: the reminder offers NO_ANSWER instead of an error.
    response, client = _run_endpoint("no-answer-on-retry", _request())
    assert response.retrieval_status == "no_answer" and len(client.completions.calls) == 2
    assert "NO_ANSWER" in client.completions.calls[1]["messages"][2]["content"]
    assert set(chat_mod.NO_ANSWER_MESSAGES) == set(chat_mod.NO_MATCH_MESSAGES)


def test_no_answer_must_lead_the_reply_and_is_for_ask_ai_only():
    from backend.services.citations import complete_with_citations, is_no_answer
    assert is_no_answer("NO_ANSWER") and is_no_answer(" `no_answer`.") and is_no_answer("NO ANSWER")
    assert not is_no_answer("The deadline is 2026-12-29. [Email #3] NO_ANSWER for the fee.")
    assert not is_no_answer("") and not is_no_answer("No answers are given yet.")
    completions = _FakeCompletions("no-answer-on-retry")
    complete_with_citations(lambda messages: completions.create(messages=messages).choices[0].message.content, "prompt", {158})
    assert "NO_ANSWER" not in completions.calls[1]["messages"][2]["content"]  # the Digest


def test_endpoint_follow_up_uses_previous_topic_and_ids():
    history = [
        ChatHistoryItem(role="user", content="Ngày 19/07 campus có hoạt động gì?"),
        ChatHistoryItem(role="assistant", content="Có hoạt động khử trùng. [Email #158]", email_ids_used=[158]),
    ]
    response, client = _run_endpoint("ok", _request(question="Tòa nhà quản lý xử lý lúc mấy giờ?", history=history))
    assert response.email_ids_used[0] == 158
    prompt = client.completions.calls[0]["messages"][0]["content"]
    assert "Tòa nhà quản lý xử lý lúc mấy giờ?" in prompt
    assert "email IDs: [158]" in prompt


def test_endpoint_timeout_is_504_without_raw_error():
    try:
        _run_endpoint("timeout", _request())
        raise AssertionError("expected HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 504
        assert "secret" not in str(exc.detail)


def test_without_a_key_the_answer_says_where_to_add_it():
    original = chat_mod.cgu_api_key
    chat_mod.cgu_api_key = lambda: ""
    try:
        _run_endpoint("error", _request())
        raise AssertionError("expected HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 503 and "Settings > Connection" in exc.detail
    finally:
        chat_mod.cgu_api_key = original


def test_endpoint_api_error_is_502_without_raw_error():
    try:
        _run_endpoint("error", _request())
        raise AssertionError("expected HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 502
        assert "secret" not in str(exc.detail)


def test_endpoint_empty_malformed_and_invalid_citations_are_502():
    for mode in ["empty", "malformed", "uncited", "bad-citation"]:
        try:
            _run_endpoint(mode, _request())
            raise AssertionError(f"expected HTTPException for {mode}")
        except HTTPException as exc:
            assert exc.status_code == 502, mode


def test_endpoint_asks_once_more_when_the_citation_is_missing():
    # OPS-3: one reminder, then the same strict check.
    response, client = _run_endpoint("fixed-on-retry", _request())
    assert "[Email #158]" in response.answer
    assert len(client.completions.calls) == 2
    messages = client.completions.calls[1]["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "user"]
    assert messages[0] == client.completions.calls[0]["messages"][0]
    assert "#158" in messages[2]["content"]
    # A good first answer costs one call only.
    _, client = _run_endpoint("ok", _request())
    assert len(client.completions.calls) == 1
    try:
        _run_endpoint("timeout-on-retry", _request())
        raise AssertionError("expected HTTPException")
    except HTTPException as exc:
        assert exc.status_code == 504 and "secret" not in str(exc.detail)


def test_citation_retry_happens_only_once():
    from backend.services.citations import complete_with_citations
    for mode in ["uncited", "bad-citation"]:
        completions = _FakeCompletions(mode)
        complete_with_citations(lambda messages: completions.create(messages=messages).choices[0].message.content, "prompt", {158})
        assert len(completions.calls) == 2, mode
    # An empty reply is another problem (token budget): no second call.
    completions = _FakeCompletions("empty")
    assert complete_with_citations(lambda messages: completions.create(messages=messages).choices[0].message.content, "prompt", {158}) == ""
    assert len(completions.calls) == 1


def _main() -> int:
    tests = [(name, func) for name, func in sorted(globals().items()) if name.startswith("test_") and callable(func)]
    passed = failed = 0
    for name, func in tests:
        try:
            func()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL  {name}: {type(exc).__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed, {passed + failed} total")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())

"""Smoke-test the current Ask AI retriever with the same questions in zh-TW, vi, th and en.

Read-only: opens data/emails.db in read-only mode and makes no LLM calls.
Usage: python probe_4lang.py <repo_dir>
"""
import sqlite3
import sys
from pathlib import Path

repo = Path(sys.argv[1])
sys.path.insert(0, str(repo))

from backend.deps import db_rows_to_summaries  # noqa: E402
from backend.services.retrieval import _tokenize, build_query_features, is_follow_up, retrieve_emails  # noqa: E402

QUESTIONS = {
    "dorm deadline": {
        "en": "When is the dormitory application deadline?",
        "vi": "Khi nào hết hạn đăng ký ký túc xá?",
        "vi_noaccent": "khi nao het han dang ky ky tuc xa",
        "zh": "宿舍申請什麼時候截止？",
        "th": "หมดเขตสมัครหอพักเมื่อไหร่",
    },
    "scholarship": {
        "en": "Which scholarships can I apply for?",
        "vi": "Tôi có thể nộp đơn học bổng nào?",
        "vi_noaccent": "toi co the nop don hoc bong nao",
        "zh": "我可以申請哪些獎學金？",
        "th": "ฉันสมัครทุนการศึกษาอะไรได้บ้าง",
    },
    "residence permit": {
        "en": "Do I need to renew my residence permit (ARC)?",
        "vi": "Tôi có cần gia hạn thẻ cư trú không?",
        "vi_noaccent": "toi co can gia han the cu tru khong",
        "zh": "我需要辦理居留證延期嗎？",
        "th": "ฉันต้องต่ออายุบัตรถิ่นที่อยู่ไหม",
    },
    "health check": {
        "en": "When is the health check for new students?",
        "vi": "Khi nào khám sức khỏe cho sinh viên mới?",
        "vi_noaccent": "khi nao kham suc khoe cho sinh vien moi",
        "zh": "新生健康檢查是什麼時候？",
        "th": "ตรวจสุขภาพนักศึกษาใหม่เมื่อไหร่",
    },
    "tuition": {
        "en": "When do I have to pay tuition fees?",
        "vi": "Khi nào phải đóng học phí?",
        "vi_noaccent": "khi nao phai dong hoc phi",
        "zh": "學費什麼時候要繳？",
        "th": "ต้องจ่ายค่าเล่าเรียนเมื่อไหร่",
    },
    "thesis deadline": {
        "en": "What is the thesis submission deadline?",
        "vi": "Hạn nộp luận văn là khi nào?",
        "vi_noaccent": "han nop luan van la khi nao",
        "zh": "論文繳交期限是什麼時候？",
        "th": "กำหนดส่งวิทยานิพนธ์คือเมื่อไหร่",
    },
}

db = repo / "data" / "emails.db"
conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
rows = conn.execute(
    "SELECT * FROM processed_emails WHERE summary IS NOT NULL AND trim(summary) != '' ORDER BY received_time DESC"
).fetchall()
emails = db_rows_to_summaries(rows)
print(f"corpus: {len(emails)} emails with summaries\n")

summary = {lang: {"returned": 0, "overlap": 0, "follow_up": 0} for lang in ["en", "vi", "vi_noaccent", "zh", "th"]}
for topic, qs in QUESTIONS.items():
    en_ids = [c.email["id"] for c in retrieve_emails(emails, qs["en"], 10)]
    print(f"== {topic}")
    for lang, q in qs.items():
        ids = [c.email["id"] for c in retrieve_emails(emails, q, 10)]
        feats = build_query_features(q)
        overlap = len(set(ids) & set(en_ids))
        fu = is_follow_up(q)
        summary[lang]["returned"] += len(ids)
        summary[lang]["overlap"] += overlap if lang != "en" else len(ids)
        summary[lang]["follow_up"] += int(fu)
        print(f"  {lang:12s} returned={len(ids):2d}  overlap_with_en={overlap:2d}  follow_up={str(fu):5s}  "
              f"terms={sorted(_tokenize(q))}  concepts={[g[0] for g in feats.active_concepts]}")
    print()

print("== totals over 6 topics (top 10 each)")
for lang, v in summary.items():
    print(f"  {lang:12s} returned={v['returned']:3d}/60  overlap_with_en={v['overlap']:3d}  treated_as_follow_up={v['follow_up']}/6")

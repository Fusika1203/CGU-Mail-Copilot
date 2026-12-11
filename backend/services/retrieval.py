"""Deterministic multilingual retrieval for Ask AI.

The corpus is intentionally small (local Outlook summaries), so scoring every
valid email is fast and keeps the implementation transparent and testable. The
retriever treats priority as a tie-breaker only; it never makes an unrelated
email relevant merely because that email is marked High.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from typing import Iterable

from backend.deps import extract_field


MIN_RELEVANCE_SCORE = 3.0

STOPWORDS = {
    # English
    "a", "an", "and", "are", "at", "be", "do", "does", "for", "from",
    "i", "in", "is", "it", "me", "my", "of", "on", "or", "please", "the",
    "there", "to", "what", "when", "which", "with", "you",
    # Vietnamese (accent-folded form is added automatically below)
    "ai", "các", "cho", "có", "của", "gì", "không", "là", "mình", "nào",
    "những", "tôi", "trong", "và", "về",
}


# Thai is written without spaces and there is no Thai word segmenter here, so Thai
# questions match only through these phrases (and RELATIVE_WINDOWS). Each group
# carries English words, so a Thai phrase reaches every email through its English
# fields whatever the summary language.
# ponytail: dictionary-only Thai; a segmenter or embeddings (docs/MULTILINGUAL_RAG_PLAN.md)
# lifts this ceiling once questions outgrow the vocabulary below.
CONCEPT_GROUPS: tuple[tuple[str, ...], ...] = (
    (
        "deadline", "due date", "hạn chót", "hết hạn", "期限", "截止",
        "วันสุดท้าย", "กำหนดส่ง", "หมดเขต", "ภายในวัน",
    ),
    ("scholarship", "fellowship", "học bổng", "獎學金", "ทุน"),
    ("thesis", "dissertation", "luận văn", "論文", "วิทยานิพนธ์"),
    ("register", "registration", "enrollment", "đăng ký", "選課", "報名", "ลงทะเบียน"),
    ("visa", "arc", "residence permit", "居留證", "วีซ่า"),
    ("course", "class", "môn học", "khóa học", "課程", "วิชา"),
    ("tuition", "school fee", "học phí", "學費", "ค่าเล่าเรียน"),
    ("research", "nghiên cứu", "研究", "วิจัย"),
    ("semester", "học kỳ", "學期", "เทอม", "ภาคเรียน"),
    ("internship", "thực tập", "實習", "ฝึกงาน"),
    ("lab", "laboratory", "phòng thí nghiệm", "實驗室", "ห้องแล็บ"),
    ("extension", "extend", "gia hạn", "延期", "延長", "ขยายเวลา"),
    ("submit", "submission", "nộp", "繳交"),
    ("attachment", "attached file", "tệp đính kèm", "附件", "ไฟล์แนบ"),
    ("withdraw", "withdrawal", "drop a course", "rút môn", "停修", "ถอนรายวิชา", "ถอนวิชา"),
    ("pre-selection", "preselection", "course selection", "chọn môn", "預選", "เลือกรายวิชา", "เลือกวิชา"),
    ("dormitory", "dorm", "student housing", "ký túc xá", "宿舍", "หอพัก"),
    ("move out", "move-out", "dọn ra", "chuyển ra", "退宿", "ย้ายออก"),
    ("winter break", "winter vacation", "nghỉ đông", "寒假", "ฤดูหนาว"),
    ("holiday", "kỳ nghỉ", "假期", "วันหยุด"),
    ("new year", "năm mới", "元旦", "ปีใหม่"),
    ("shuttle", "shuttle bus", "xe đưa đón", "接駁車", "รถรับส่ง"),
    (
        "financial aid", "financial assistance", "grant", "subsidy", "trợ cấp",
        "助學", "補助", "เงินช่วยเหลือ", "เงินอุดหนุน",
    ),
    ("ministry of education", "moe", "bộ giáo dục", "教育部", "กระทรวงศึกษาธิการ"),
    ("study abroad", "du học", "學海", "出國", "เรียนต่างประเทศ"),
    (
        "international student", "international students", "foreign student",
        "sinh viên quốc tế", "境外生", "外籍生", "นักศึกษาต่างชาติ",
    ),
    (
        "event", "events", "workshop", "workshops", "lecture", "lectures", "seminar",
        "seminars", "sự kiện", "hội thảo", "活動", "講座", "演講", "工作坊",
        "กิจกรรม", "บรรยาย", "สัมมนา", "เวิร์กช็อป",
    ),
    ("artwork", "art", "arts", "tác phẩm", "nghệ thuật", "作品", "藝文", "ผลงาน", "ศิลปะ"),
    ("survey", "questionnaire", "khảo sát", "問卷", "แบบสอบถาม", "แบบสำรวจ"),
    (
        "gift card", "voucher", "raffle", "lucky draw", "thẻ quà tặng", "phiếu quà tặng",
        "bốc thăm", "禮券", "抽獎", "บัตรของขวัญ", "ลุ้น",
    ),
    (
        "disinfection", "disinfect", "sanitize", "sanitization", "sanitation",
        "khử trùng", "tiêu độc", "消毒",
    ),
    (
        "rodent control", "pest control", "rodent", "rat control",
        "diệt chuột", "kiểm soát chuột", "滅鼠",
    ),
    (
        "campus", "campus-wide", "school-wide", "khuôn viên", "toàn trường",
        "toàn bộ trường", "校園", "全校",
    ),
)


def _days_ahead(first: int, last: int):
    return lambda today: (today + timedelta(days=first), today + timedelta(days=last))


def _next_calendar_week(today: date) -> tuple[date, date]:
    monday = today + timedelta(days=7 - today.weekday())  # on a Sunday this is tomorrow
    return monday, monday + timedelta(days=6)


def _rest_of_month(today: date) -> tuple[date, date]:
    return today, date(today.year + today.month // 12, today.month % 12 + 1, 1) - timedelta(days=1)


# Relative time phrases and the (first, last) days they cover, given today. The days
# become date entities, so "what is due this week" matches emails whose deadline (or
# other dates) fall in it.
# ponytail: matches dates written in the summary, not the received time, so "emails I got
# today" only finds emails that mention today's date; add received_time if that comes up.
RELATIVE_WINDOWS = (
    (("today", "tonight", "hôm nay", "今天", "今日", "วันนี้"), _days_ahead(0, 0)),
    (("tomorrow", "ngày mai", "明天", "明日", "พรุ่งนี้"), _days_ahead(1, 1)),
    (("this week", "tuần này", "本週", "本周", "這週", "这周", "這星期", "这星期", "今週", "สัปดาห์นี้"), _days_ahead(0, 7)),
    (("next week", "tuần sau", "tuần tới", "下週", "下周", "下星期", "来週", "來週", "สัปดาห์หน้า"), _next_calendar_week),
    (("this month", "tháng này", "本月", "這個月", "这个月", "今月", "เดือนนี้"), _rest_of_month),
    (("upcoming", "coming up", "soon", "sắp tới", "即將", "近期"), _days_ahead(0, 14)),
)


FIELD_WEIGHTS: dict[str, float] = {
    "subject": 8.0,
    "subject_en": 8.0,
    "email_type": 6.0,
    "deadline": 6.0,
    "required_actions": 5.0,
    "required_actions_en": 5.0,
    "one_sentence_summary": 4.0,
    "detailed_summary": 2.0,
    "short_english_summary": 4.0,
    "suggested_next_step": 3.0,
    "suggested_next_step_en": 3.0,
    "attachment_summary": 3.0,
    "sender": 2.0,
}

STRONG_FIELDS = set(FIELD_WEIGHTS)
TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff]+", re.UNICODE)
# Scripts written without spaces (Chinese, Thai): phrases match as substrings.
CJK_RE = re.compile(r"[\u4e00-\u9fff\u0e00-\u0e7f]")
THAI_RE = re.compile(r"[\u0e00-\u0e7f]")


@dataclass(frozen=True)
class DateSignals:
    full_dates: frozenset[str]
    month_days: frozenset[str]


@dataclass(frozen=True)
class QueryFeatures:
    normalized: str
    folded: str
    original_terms: frozenset[str]
    expanded_terms: frozenset[str]
    original_phrases: frozenset[str]
    expanded_phrases: frozenset[str]
    active_concepts: tuple[tuple[str, ...], ...]
    active_concept_indices: tuple[int, ...]
    dates: DateSignals
    time_window: bool = False


@dataclass(frozen=True)
class FieldDocument:
    raw: str
    normalized: str
    folded: str
    tokens: frozenset[str]
    dates: DateSignals
    concept_matches: tuple[str, ...]


@dataclass(frozen=True)
class PreparedEmail:
    email: dict
    fields: dict[str, FieldDocument]
    combined_normalized: str
    combined_folded: str
    combined_tokens: frozenset[str]
    combined_dates: DateSignals
    combined_concept_matches: tuple[str, ...]


@dataclass(frozen=True)
class PreparedContent:
    fields: dict[str, FieldDocument]
    combined_normalized: str
    combined_folded: str
    combined_tokens: frozenset[str]
    combined_dates: DateSignals
    combined_concept_matches: tuple[str, ...]


@dataclass(frozen=True)
class RetrievalCandidate:
    email: dict
    score: float
    matched_terms: tuple[str, ...]
    matched_fields: tuple[str, ...]
    exact_matches: int

    def as_metadata(self) -> dict:
        return {
            "email_id": int(self.email["id"]),
            "score": round(self.score, 3),
            "matched_terms": list(self.matched_terms),
            "matched_fields": list(self.matched_fields),
        }


@lru_cache(maxsize=50_000)
def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    # Thai vowel and tone marks are not \w; keep them so Thai words stay whole.
    text = re.sub(r"[^\w\u4e00-\u9fff\u0e00-\u0e7f/-]+", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


@lru_cache(maxsize=50_000)
def fold_accents(text: str) -> str:
    text = normalize_text(text)
    text = text.replace("đ", "d")
    return "".join(
        char for char in unicodedata.normalize("NFKD", text)
        if unicodedata.category(char) != "Mn"
    )


FOLDED_STOPWORDS = {fold_accents(word) for word in STOPWORDS}


def _tokenize(text: str) -> set[str]:
    tokens: set[str] = set()
    for token in TOKEN_RE.findall(fold_accents(text)):
        if not token or token in FOLDED_STOPWORDS:
            continue
        if token.isdigit():
            continue  # numeric dates are handled as structured date entities
        if THAI_RE.search(token):
            continue  # an unsegmented Thai run is a whole clause, not a word; see CONCEPT_GROUPS
        if not CJK_RE.search(token) and len(token) < 3:
            continue
        tokens.add(token)
    return tokens


def _phrase_in_text(phrase: str, normalized: str, folded: str) -> bool:
    phrase_normalized, phrase_folded = _phrase_forms(phrase)
    if CJK_RE.search(phrase_normalized):
        return phrase_normalized in normalized
    pattern = rf"(?<!\w){re.escape(phrase_folded)}(?!\w)"
    return re.search(pattern, folded, flags=re.UNICODE) is not None


@lru_cache(maxsize=2_000)
def _phrase_forms(phrase: str) -> tuple[str, str]:
    return normalize_text(phrase), fold_accents(phrase)


@lru_cache(maxsize=None)
def _group_forms(group: tuple[str, ...]) -> frozenset[str]:
    return frozenset(normalize_text(phrase) for phrase in group)


def _safe_date(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


@lru_cache(maxsize=50_000)
def extract_date_signals(text: str) -> DateSignals:
    """Extract ISO and month/day signals from EN/VI/ZH/ROC date formats."""
    source = unicodedata.normalize("NFKC", text or "")
    lowered = source.casefold()
    folded_source = fold_accents(source)
    full_dates: set[str] = set()
    month_days: set[str] = set()

    def add(year: int | None, month: int, day: int) -> None:
        try:
            # Validate month/day with a leap-safe reference year when no year exists.
            date(year or 2000, month, day)
        except ValueError:
            return
        month_days.add(f"{month:02d}-{day:02d}")
        if year is not None:
            value = _safe_date(year, month, day)
            if value:
                full_dates.add(value)

    for match in re.finditer(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})\b", lowered):
        add(int(match.group(1)), int(match.group(2)), int(match.group(3)))

    for match in re.finditer(r"\b(\d{2,3})年\s*(\d{1,2})月\s*(\d{1,2})日", source):
        roc_year = int(match.group(1))
        add(roc_year + 1911 if roc_year < 1911 else roc_year, int(match.group(2)), int(match.group(3)))

    for match in re.finditer(r"(?<!\d)(\d{1,2})月\s*(\d{1,2})日", source):
        add(None, int(match.group(1)), int(match.group(2)))

    # DD/MM[/YYYY] and DD-MM[-YYYY]. ISO dates were already captured above;
    # requiring a non-digit on the left prevents starting at the ISO month.
    for match in re.finditer(r"(?<!\d)(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?(?!\d)", lowered):
        first, second = int(match.group(1)), int(match.group(2))
        year_text = match.group(3)
        year = int(year_text) if year_text else None
        if year is not None and year < 100:
            year += 2000
        if first > 12:
            day, month = first, second
        elif second > 12:
            month, day = first, second
        else:
            # CGU UI/user locale is DD/MM.
            day, month = first, second
        add(year, month, day)

    months = {
        "january": 1, "february": 2, "march": 3, "april": 4,
        "may": 5, "june": 6, "july": 7, "august": 8,
        "september": 9, "october": 10, "november": 11, "december": 12,
    }
    month_pattern = "|".join(months)
    for match in re.finditer(rf"\b({month_pattern})\s+(\d{{1,2}})(?:,?\s+(20\d{{2}}))?\b", lowered):
        add(int(match.group(3)) if match.group(3) else None, months[match.group(1)], int(match.group(2)))
    for match in re.finditer(rf"\b(\d{{1,2}})\s+({month_pattern})(?:\s+(20\d{{2}}))?\b", lowered):
        add(int(match.group(3)) if match.group(3) else None, months[match.group(2)], int(match.group(1)))

    for match in re.finditer(r"(?<!\d)(?:ngày\s+)?(\d{1,2})(?:\s+tháng\s+|[/-])(\d{1,2})(?:\s+năm\s+(20\d{2}))?", lowered):
        add(int(match.group(3)) if match.group(3) else None, int(match.group(2)), int(match.group(1)))
    for match in re.finditer(r"(?<!\d)(?:ngay\s+)?(\d{1,2})(?:\s+thang\s+|[/-])(\d{1,2})(?:\s+nam\s+(20\d{2}))?", folded_source):
        add(int(match.group(3)) if match.group(3) else None, int(match.group(2)), int(match.group(1)))

    return DateSignals(frozenset(full_dates), frozenset(month_days))


def _relative_window(query: str, today: date) -> tuple[set[date], set[str]]:
    """Days covered by phrases like "this week" or "下週", and the phrases found."""
    normalized, folded = normalize_text(query), fold_accents(query)
    days: set[date] = set()
    phrases: set[str] = set()
    for group, window in RELATIVE_WINDOWS:
        hits = {phrase for phrase in group if _phrase_in_text(phrase, normalized, folded)}
        if not hits:
            continue
        phrases |= hits
        first, last = window(today)
        days.update(first + timedelta(days=i) for i in range((last - first).days + 1))
    return days, phrases


def build_query_features(query: str, today: date | None = None) -> QueryFeatures:
    normalized = normalize_text(query)
    folded = fold_accents(query)
    original_terms = _tokenize(normalized)
    window_days, window_phrases = _relative_window(query, today or date.today())
    for phrase in window_phrases:
        # "this week" is now a date range; its words would only add noise as terms.
        original_terms -= _tokenize(phrase)
    original_phrases: set[str] = set()
    expanded_phrases: set[str] = set()
    active_concepts: list[tuple[str, ...]] = []
    active_concept_indices: list[int] = []

    for concept_index, group in enumerate(CONCEPT_GROUPS):
        matched = {phrase for phrase in group if _phrase_in_text(phrase, normalized, folded)}
        if matched:
            active_concepts.append(group)
            active_concept_indices.append(concept_index)
            original_phrases.update(matched)
            expanded_phrases.update(set(group) - matched)

    expanded_terms: set[str] = set()
    for phrase in expanded_phrases:
        expanded_terms.update(_tokenize(phrase))
    expanded_terms.difference_update(original_terms)
    explicit_dates = extract_date_signals(query)

    return QueryFeatures(
        normalized=normalized,
        folded=folded,
        original_terms=frozenset(original_terms),
        expanded_terms=frozenset(expanded_terms),
        original_phrases=frozenset(normalize_text(p) for p in original_phrases),
        expanded_phrases=frozenset(normalize_text(p) for p in expanded_phrases),
        active_concepts=tuple(active_concepts),
        active_concept_indices=tuple(active_concept_indices),
        dates=DateSignals(
            explicit_dates.full_dates | {day.isoformat() for day in window_days},
            explicit_dates.month_days | {day.strftime("%m-%d") for day in window_days},
        ),
        time_window=bool(window_days),
    )


def _document_fields(email: dict) -> dict[str, str]:
    summary = email.get("summary", "") or ""
    return {
        "subject": email.get("subject", "") or "",
        "subject_en": email.get("subject_en", "") or extract_field(summary, "English subject"),
        "email_type": email.get("email_type", "") or "",
        "sender": " ".join([email.get("sender_name", "") or "", email.get("sender_email", "") or ""]),
        "one_sentence_summary": email.get("one_sentence_summary", "") or extract_field(summary, "One-sentence summary"),
        "detailed_summary": email.get("detailed_summary", "") or extract_field(summary, "Detailed summary"),
        "short_english_summary": email.get("short_english_summary", "") or extract_field(summary, "Short English summary"),
        "required_actions": email.get("required_actions", "") or "",
        "required_actions_en": email.get("required_actions_en", "") or "",
        "deadline": email.get("deadline", "") or "",
        "suggested_next_step": email.get("suggested_next_step", "") or "",
        "suggested_next_step_en": email.get("suggested_next_step_en", "") or "",
        "attachment_summary": email.get("attachment_summary", "") or extract_field(summary, "Attachment summary"),
    }


@lru_cache(maxsize=20_000)
def _prepare_content_cached(values: tuple[tuple[str, str], ...]) -> PreparedContent:
    fields = {}
    for name, raw in values:
        normalized = normalize_text(raw)
        folded = fold_accents(raw)
        fields[name] = FieldDocument(
            raw=raw,
            normalized=normalized,
            folded=folded,
            tokens=frozenset(_tokenize(folded)),
            dates=extract_date_signals(raw),
            concept_matches=tuple(
                min(
                    (
                        phrase for phrase in group
                        if _phrase_in_text(phrase, normalized, folded)
                    ),
                    key=len,
                    default="",
                )
                for group in CONCEPT_GROUPS
            ),
        )
    combined_normalized = "\n".join(field.normalized for field in fields.values() if field.normalized)
    combined_folded = "\n".join(field.folded for field in fields.values() if field.folded)
    combined_tokens = frozenset(
        token for field in fields.values() for token in field.tokens
    )
    full_dates = frozenset(
        value for field in fields.values() for value in field.dates.full_dates
    )
    month_days = frozenset(
        value for field in fields.values() for value in field.dates.month_days
    )
    combined_concept_matches = tuple(
        next(
            (field.concept_matches[index] for field in fields.values() if field.concept_matches[index]),
            "",
        )
        for index in range(len(CONCEPT_GROUPS))
    )
    return PreparedContent(
        fields=fields,
        combined_normalized=combined_normalized,
        combined_folded=combined_folded,
        combined_tokens=combined_tokens,
        combined_dates=DateSignals(full_dates=full_dates, month_days=month_days),
        combined_concept_matches=combined_concept_matches,
    )


def prepare_email(email: dict) -> PreparedEmail:
    # The tuple is a content fingerprint. Manual reclassification or re-fetching
    # changes it automatically, while unchanged emails reuse their parsed index.
    values = tuple(_document_fields(email).items())
    content = _prepare_content_cached(values)
    return PreparedEmail(
        email=email,
        fields=content.fields,
        combined_normalized=content.combined_normalized,
        combined_folded=content.combined_folded,
        combined_tokens=content.combined_tokens,
        combined_dates=content.combined_dates,
        combined_concept_matches=content.combined_concept_matches,
    )


def _term_present(term: str, field: FieldDocument) -> bool:
    folded_term = fold_accents(term)
    if CJK_RE.search(term):
        return normalize_text(term) in field.normalized
    return folded_term in field.tokens


def _term_document_frequency(term: str, documents: list[PreparedEmail]) -> int:
    folded_term = fold_accents(term)
    if CJK_RE.search(term):
        return sum(normalize_text(term) in document.combined_normalized for document in documents)
    return sum(folded_term in document.combined_tokens for document in documents)


def _coarse_match_score(document: PreparedEmail, features: QueryFeatures) -> float:
    """Cheap broad filter before detailed per-field scoring.

    This does not decide relevance. It only removes documents that cannot match
    any query term, phrase, concept, or date, reducing work on large mailboxes.
    """
    score = 0.0
    score += 2.0 * sum(
        normalize_text(term) in document.combined_normalized
        if CJK_RE.search(term)
        else fold_accents(term) in document.combined_tokens
        for term in features.original_terms
    )
    if features.dates.full_dates & document.combined_dates.full_dates:
        score += 8.0
    elif features.dates.month_days & document.combined_dates.month_days:
        score += 5.0
    if features.normalized and _phrase_in_text(
        features.normalized, document.combined_normalized, document.combined_folded
    ):
        score += 10.0
    for phrase in features.original_phrases:
        if _phrase_in_text(phrase, document.combined_normalized, document.combined_folded):
            score += 4.0
    for concept_index in features.active_concept_indices:
        if document.combined_concept_matches[concept_index]:
            score += 3.0
    return score


def _received_timestamp(value: str) -> float:
    try:
        return datetime.fromisoformat((value or "").replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _score_document(
    document: PreparedEmail,
    features: QueryFeatures,
    idf: dict[str, float],
    preferred_ids: set[int],
) -> RetrievalCandidate | None:
    score = 0.0
    matched_terms: set[str] = set()
    matched_fields: set[str] = set()
    core_signals: set[str] = set()
    matched_original_terms: set[str] = set()
    matched_original_phrases: set[str] = set()
    matched_date = False
    exact_matches = 0
    strong_match = False

    for field_name, field in document.fields.items():
        if not field.raw:
            continue
        weight = FIELD_WEIGHTS[field_name]

        if features.normalized and len(features.normalized) >= 4:
            if _phrase_in_text(features.normalized, field.normalized, field.folded):
                score += weight * 2.0
                matched_terms.add(features.normalized)
                matched_fields.add(field_name)
                core_signals.add(f"query:{features.normalized}")
                exact_matches += 1
                strong_match = strong_match or field_name in STRONG_FIELDS

        for phrase in features.original_phrases:
            if _phrase_in_text(phrase, field.normalized, field.folded):
                score += weight * 1.25
                matched_terms.add(phrase)
                matched_fields.add(field_name)
                core_signals.add(f"phrase:{phrase}")
                matched_original_phrases.add(phrase)
                exact_matches += 1
                strong_match = strong_match or field_name in STRONG_FIELDS

        # Count each detected concept at most once per field. Counting every
        # synonym independently would let a generic concept such as "campus"
        # dominate the ranking simply because many translations are present.
        for concept_index, group in zip(features.active_concept_indices, features.active_concepts):
            representative = field.concept_matches[concept_index]
            if representative:
                score += weight * 0.55
                matched_terms.add(representative)
                matched_fields.add(field_name)
                core_signals.add(f"concept:{group[0]}")
                # A synonym hit in a headline field answers the query phrase across
                # languages ("หอพัก" or "ký túc xá" found as "dormitory" in the English
                # subject). Long fields (detailed summary, attachments) mention too much
                # in passing to count.
                if weight >= 4.0:
                    matched_original_phrases.update(features.original_phrases & _group_forms(group))
                strong_match = strong_match or field_name in STRONG_FIELDS

        for term in features.original_terms:
            if _term_present(term, field):
                score += weight * idf.get(term, 1.0)
                matched_terms.add(term)
                matched_fields.add(field_name)
                core_signals.add(f"term:{term}")
                matched_original_terms.add(term)
                strong_match = strong_match or field_name in STRONG_FIELDS

        full_date_matches = features.dates.full_dates & field.dates.full_dates
        month_day_matches = features.dates.month_days & field.dates.month_days
        if full_date_matches:
            score += weight * 1.5 * len(full_date_matches)
            for value in full_date_matches:
                matched_terms.add(value)
                core_signals.add(f"date:{value}")
            matched_fields.add(field_name)
            matched_date = True
            exact_matches += len(full_date_matches)
            strong_match = strong_match or field_name in STRONG_FIELDS
        elif month_day_matches:
            score += weight * 0.9 * len(month_day_matches)
            for value in month_day_matches:
                matched_terms.add(value)
                core_signals.add(f"month-day:{value}")
            matched_fields.add(field_name)
            matched_date = True
            exact_matches += len(month_day_matches)
            strong_match = strong_match or field_name in STRONG_FIELDS

    if not matched_terms:
        return None

    # Coverage rewards candidates matching several distinct query concepts.
    score += min(len(core_signals), 6) * 0.75

    email_id = int(document.email.get("id", 0))
    if email_id in preferred_ids:
        # Follow-up context is a tie-break-sized hint, never enough to make an
        # unrelated email pass the threshold on its own.
        score += 0.25

    if score < MIN_RELEVANCE_SCORE:
        return None
    if (features.dates.full_dates or features.dates.month_days) and not matched_date:
        return None
    if not strong_match and len(core_signals) < 2:
        return None
    query_signal_count = (
        len(features.original_terms)
        + len(features.original_phrases)
        + (1 if features.dates.full_dates or features.dates.month_days else 0)
    )
    matched_query_signals = (
        len(matched_original_terms)
        + len(matched_original_phrases)
        + (1 if matched_date else 0)
    )
    # A multi-concept query should not be considered relevant because one common
    # word happened to appear in an otherwise unrelated email. A date inside the
    # asked time window ("this week") is the point of such a question, so it suffices.
    if query_signal_count >= 3 and matched_query_signals < 2 and not (features.time_window and matched_date):
        return None

    return RetrievalCandidate(
        email=document.email,
        score=score,
        matched_terms=tuple(sorted(matched_terms)),
        matched_fields=tuple(sorted(matched_fields)),
        exact_matches=exact_matches,
    )


def retrieve_emails(
    emails: Iterable[dict],
    query: str,
    top_k: int,
    *,
    preferred_ids: Iterable[int] = (),
    today: date | None = None,
) -> list[RetrievalCandidate]:
    valid_emails = [email for email in emails if (email.get("summary", "") or "").strip()]
    if not valid_emails or top_k <= 0:
        return []

    features = build_query_features(query, today)
    documents = [prepare_email(email) for email in valid_emails]
    coarse_candidates = [
        (coarse_score, document)
        for document in documents
        if (coarse_score := _coarse_match_score(document, features)) > 0
    ]
    if not coarse_candidates:
        return []
    # Bound detailed per-field scoring for large mailboxes. The broad coarse
    # stage preserves phrase/date/concept coverage; the final stage still owns
    # relevance thresholding and exact ordering.
    priority_order = {"high": 0, "medium": 1, "low": 2, "unknown": 3}
    coarse_candidates.sort(key=lambda item: (
        -item[0],
        priority_order.get(str(item[1].email.get("priority", "")).lower(), 3),
        -_received_timestamp(str(item[1].email.get("received_time", ""))),
        int(item[1].email.get("id", 0)),
    ))
    pool_size = max(50, min(200, top_k * 20))
    possible_documents = [document for _, document in coarse_candidates[:pool_size]]
    all_terms = set(features.original_terms) | set(features.expanded_terms)
    idf = {
        term: math.log((len(documents) + 1) / (_term_document_frequency(term, documents) + 1)) + 1.0
        for term in all_terms
    }
    preferred = {int(value) for value in preferred_ids}
    candidates = [
        candidate
        for document in possible_documents
        if (candidate := _score_document(document, features, idf, preferred)) is not None
    ]

    candidates.sort(key=lambda candidate: (
        -candidate.score,
        -candidate.exact_matches,
        priority_order.get(str(candidate.email.get("priority", "")).lower(), 3),
        -_received_timestamp(str(candidate.email.get("received_time", ""))),
        int(candidate.email.get("id", 0)),
    ))
    return candidates[:top_k]


def is_follow_up(question: str) -> bool:
    features = build_query_features(question)
    follow_up_markers = {
        "it", "that", "those", "there", "them", "its",
        "đó", "nó", "vậy", "thì", "tòa", "lúc", "bao giờ",
        "これ", "それ", "いつ", "何時",
    }
    normalized = features.normalized
    has_marker = any(_phrase_in_text(marker, normalized, features.folded) for marker in follow_up_markers)
    return has_marker or len(features.original_terms) <= 3

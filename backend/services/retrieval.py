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
# Share of a full term's score that a weak term (one syllable of a Vietnamese pair) adds.
WEAK_TERM_WEIGHT = 0.3

ENGLISH_STOPWORDS = {
    "a", "an", "and", "are", "at", "be", "do", "does", "for", "from",
    "i", "in", "is", "it", "me", "my", "of", "on", "or", "please", "the",
    "there", "to", "what", "when", "which", "with", "you",
}
STOPWORDS = ENGLISH_STOPWORDS | {
    # Vietnamese (accent-folded form is added automatically below). Questions that
    # look Vietnamese use VIETNAMESE_STOPWORDS instead; this short list only matters
    # for mixed or unaccented questions that do not.
    "ai", "các", "cho", "có", "của", "gì", "không", "là", "mình", "nào",
    "những", "tôi", "trong", "và", "về",
}

# Words an English question can use without naming a topic: "When is the deadline?" needs the
# previous question, "When is the thesis deadline?" does not.
GENERIC_QUESTION_WORDS = frozenset("""
who why how where which did one ones first last
deadline deadlines due date dates time document documents paper papers need needed required require
requirement requirements apply application submit submission register registration form forms link links
contact office email emails sender attachment attachments file files detail details info information more
else place location room cost fee step steps next much long late start end open close eligible explain
should could would must can will have get send sent bring happen happens mean say
""".split())
# Words that name no topic of their own, on top of GENERIC_QUESTION_WORDS. A question still
# starts a new subject with them ("When does school start?"), but finding one of them in an
# email says nothing about whether the email answers the question.
BROAD_WORDS = GENERIC_QUESTION_WORDS | frozenset("""
campus university college school student students cgu chang gung new our your their his her this that these those
any some all other another each every both many most more same own about after before during because while until
since through into over under than then also only just still again ever already recently recent currently now here
soon day days week month year hour hours minutes morning afternoon evening today free available possible real really
have has had was were been being not don can doesn isn use used using make made take takes took give given know want
like look find found see ask asked tell told show go going come back put hold held provide provided offer offered
leave leaves start starts run runs someone anyone everyone people person thing things something anything way ways round kind type number list new
receive received got check answer question notice notices news announcement announcements update updates
""".split())

# Vietnamese is written one syllable at a time, and most words are two syllables
# (học bổng, sinh viên). Single syllables such as "sinh", "học" or "ngày" occur in
# almost every Vietnamese summary, so a Vietnamese question searches for pairs of
# syllables instead (see _vietnamese_terms). These words are skipped first. They are
# compared with their accents, so "vé" (ticket), "thẻ" (card) and "não" (brain) are
# not mistaken for "về", the English "the" or "nào".
VIETNAMESE_STOPWORDS = {
    "à", "á", "ạ", "ai", "anh", "bao", "bạn", "bị", "bởi", "các", "cái", "cần",
    "cho", "chị", "chưa", "chứ", "có", "còn", "của", "cũng", "đã", "đang", "đâu",
    "để", "đến", "đi", "đó", "được", "em", "gì", "giờ", "hả", "hay", "hãy", "hỏi",
    "hoặc", "khi", "không", "kia", "là", "làm", "lại", "lên", "lúc", "mà", "mấy",
    "mình", "muốn", "nào", "này", "nên", "nếu", "ngày", "nhé", "nhỉ", "nhiêu",
    "như", "nhưng", "những", "nữa", "ơi", "ở", "phải", "qua", "ra", "rằng", "rồi",
    "sao", "sau", "sẽ", "tại", "thế", "thì", "tôi", "trên", "trong", "trước", "từ",
    "tới", "vào", "vậy", "về", "với", "và", "vẫn", "vừa",
}
# The same for Vietnamese pairs and syllables, without accents.
VIETNAMESE_BROAD_WORDS = frozenset(
    "sinh vien|nha truong|truong minh|truong|dai hoc|thong tin|thoi gian|dia diem|giay to|ho so|tai lieu|chuan bi|"
    "bat dau|ket thuc|lien he|thong bao|gan day|hom truoc|bao lau|bao nhieu|email|mail|"
    "han|dot|buoi|lop|mon|nguoi|viec|cach|loai".split("|")
)
# Two-syllable words that say nothing about the topic ("is held", "takes place").
VIETNAMESE_STOP_PHRASES = ("tổ chức", "diễn ra", "có thể", "tất cả", "thế nào")
# Common Vietnamese words, used to recognise a question typed without accents.
VIETNAMESE_MARKERS = {
    "khi", "nao", "gi", "khong", "cua", "duoc", "phai", "nhung", "cac", "toi",
    "minh", "gio", "sao", "thi", "voi", "trong", "ngay", "bao", "la", "co", "va",
    "ve", "cho", "nay",
}
# One Vietnamese syllable without accents. A word that does not fit (wifi, ARC,
# email, thesis) is a foreign word and is searched on its own.
VIETNAMESE_SYLLABLE_RE = re.compile(
    r"(?:ngh|ng|nh|ch|gh|gi|kh|ph|qu|th|tr|[bcdghklmnprstvx])?[aeiouy]{1,3}(?:ng|nh|ch|[cmnpt])?"
)
# Hook above, dot below, horn and breve appear in Vietnamese but not in French or Spanish.
VIETNAMESE_MARKS = {"\u0309", "\u0323", "\u031b", "\u0306"}
ACRONYM_RE = re.compile(r"[A-Z]{2,5}")

# Chinese is written without spaces. A question is cut at these words, and each piece that is
# left is searched as pairs of characters (see _chinese_runs). Longest first, so 什麼時候 goes
# before 什麼. Like BROAD_WORDS, they say what is asked, not what it is about.
CHINESE_STOP_PHRASES = tuple(sorted(
    """什麼時候 甚麼時候 什麼 甚麼 為什麼 為何 何時 如何 怎麼辦 怎麼樣 怎麼 怎樣 哪一天 哪一個 哪天 哪些 哪裡 哪裏 哪個
    哪間 哪 誰 幾號 幾點 幾天 幾月 幾個 多少 多久 是否 有沒有 是不是 能不能 會不會 可不可以 可以 能夠 需不需要 需要 應該
    必須 一定 請問 請教 告訴 想要 知道 我們 你們 他們 自己 大家 最近 目前 現在 已經 還有 還是 或是 或者 以及 關於 有關
    相關 因為 所以 如果 時候 時間 日期 期間 之前 之後 以前 以後 在學校 不能用 不能 能用 沒有 收到 郵件 信件 通知 公告 消息
    訊息 申請 辦理 補辦 繳交 提交 準備 參加 進行 提供 開始 結束 舉行 舉辦 開放 公布 公佈 使用 預約 到期 過期 文件 資料
    表格 表單 地點 地方 費用 方式 流程 學生 同學 學校 大學 本校 校內 長庚 的 了 嗎 呢 吧 啊 是 我 你 您 他 她 它 和 與 跟
    或 也 都 就 很 個 些 這 那 每 要 有 不 沒 想 請問 封""".split(), key=len, reverse=True))
CHINESE_STOP_RE = re.compile("|".join(map(re.escape, CHINESE_STOP_PHRASES)))
# 12月, 二月, 15日, 星期三: dates are matched as dates.
CHINESE_DATE_WORD_RE = re.compile(r"[0-9〇零一二兩三四五六七八九十百]+\s*[年月日號點]|[星期週周]+[一二三四五六日天]|[0-9]+")
# 會, 在 and 到 at the start of a piece are grammar (會延長, 在宿舍), except in words such as 會議 or 在學.
CHINESE_LEADING_RE = re.compile(r"^(?:會(?![議計員場長考])|在(?![學職校])|到(?!校)|前|後|時|能|該|得(?!獎)|給|被|把|讓|對|從|辦|交|繳)+")
HAN_RE = re.compile(r"[\u4e00-\u9fff]")
KANA_RE = re.compile(r"[\u3040-\u30ff]")
# Share of the character pairs of one piece that must be in a field. Pairs across two words
# (政系 in 行政系統) are often missing, so not all of them.
CHINESE_RUN_SHARE = 0.5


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
    ("register", "registration", "enrollment", "đăng ký", "報名", "ลงทะเบียน"),
    ("visa", "arc", "residence permit", "居留證", "วีซ่า"),
    ("course", "class", "môn học", "khóa học", "課程", "วิชา"),
    ("tuition", "school fee", "học phí", "學費", "ค่าเล่าเรียน", "ค่าเทอม"),
    ("research", "nghiên cứu", "研究", "วิจัย"),
    ("semester", "học kỳ", "學期", "เทอม", "ภาคเรียน"),
    ("internship", "thực tập", "實習", "ฝึกงาน"),
    ("lab", "laboratory", "phòng thí nghiệm", "實驗室", "ห้องแล็บ"),
    ("extension", "extend", "gia hạn", "延期", "延長", "展延", "ขยายเวลา"),
    ("submit", "submission", "nộp", "繳交"),
    ("attachment", "attached file", "tệp đính kèm", "附件", "ไฟล์แนบ"),
    ("withdraw", "withdrawal", "drop a course", "rút môn", "停修", "ถอนรายวิชา", "ถอนวิชา"),
    (
        "pre-selection", "preselection", "course selection", "course registration", "chọn môn",
        "đăng ký môn", "選課", "預選", "เลือกรายวิชา", "เลือกวิชา",
    ),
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
    (
        "award", "prize", "competition", "contest", "giải thưởng", "đoạt giải", "cuộc thi",
        "得獎", "獲獎", "榮獲", "競賽", "比賽", "รางวัล", "การแข่งขัน", "ประกวด",
    ),
)
# Questions about this topic are answered by an email whose deadline is the asked date.
DEADLINE_CONCEPT = CONCEPT_GROUPS[0]


def _concepts(*names: str) -> frozenset[int]:
    return frozenset(i for i, group in enumerate(CONCEPT_GROUPS) if group[0] in names)


# What a question asks for (the deadline, how to register), not what it is about. An email is
# never relevant only because it has a deadline too.
ASKING_CONCEPTS = _concepts("deadline", "register", "submit", "attachment")
# True of most campus emails. They help ranking, but "campus" alone must not answer a question
# about a campus parking permit, nor "class" one about a swimming class.
BROAD_CONCEPTS = _concepts("semester", "campus", "international student", "course")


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

# From this weight on, a field says what the email is about (subject, short summaries, actions,
# deadline). The others (detailed summary, next step, attachments, sender) mention much in passing.
HEADLINE_WEIGHT = 4.0

STRONG_FIELDS = set(FIELD_WEIGHTS)
TOKEN_RE = re.compile(r"[\w\u4e00-\u9fff]+", re.UNICODE)
# Scripts written without spaces (Chinese, Thai): phrases match as substrings.
CJK_RE = re.compile(r"[\u4e00-\u9fff\u0e00-\u0e7f]")
THAI_RE = re.compile(r"[\u0e00-\u0e7f]")
SCRIPT_CHANGE_RE = re.compile(r"(?<=[A-Za-z])(?=[\u4e00-\u9fff\u0e00-\u0e7f])|(?<=[\u4e00-\u9fff\u0e00-\u0e7f])(?=[A-Za-z])")


@dataclass(frozen=True)
class DateSignals:
    full_dates: frozenset[str]
    month_days: frozenset[str]


@dataclass(frozen=True)
class Topic:
    """One thing a question is about: a concept, a word, or a Chinese piece (its character pairs)."""
    concept: int | None = None
    terms: frozenset[str] = frozenset()

    def is_in(self, field: FieldDocument) -> bool:
        if self.concept is not None:
            return bool(field.concept_matches[self.concept])
        return sum(_term_present(term, field) for term in self.terms) >= CHINESE_RUN_SHARE * len(self.terms)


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
    # Vietnamese syllables that are part of a searched pair. They only help ranking:
    # they never count as a match on their own.
    weak_terms: frozenset[str] = frozenset()
    # Vietnamese syllables searched alone ("đóng" in "Khi nào phải đóng học phí?").
    single_syllables: frozenset[str] = frozenset()
    # How many content words the question has (syllables for Vietnamese), for is_follow_up.
    content_words: int = 0
    vietnamese: bool = False
    # What the question is about, without question words and broad words (see _evidence).
    topics: tuple[Topic, ...] = ()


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
    # The email only mentions the topic, outside its headline fields.
    passing: bool = False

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
    # "生成式AI醫療" holds the word "ai": a Latin word next to Chinese or Thai stands alone.
    text = SCRIPT_CHANGE_RE.sub(" ", text)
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


FOLDED_VIETNAMESE_STOPWORDS = {fold_accents(word) for word in VIETNAMESE_STOPWORDS}

# Both "hòa" and "hoà" are in use (tone on the first or second vowel of an open
# oa, oe or uy). Accented words are compared in the first form.
_TONE_MARKS = "\u0300\u0301\u0303\u0309\u0323"  # grave, acute, tilde, hook above, dot below
_TONE_PLACEMENT = {
    first + unicodedata.normalize("NFC", second + tone): unicodedata.normalize("NFC", first + tone) + second
    for first, second in (("o", "a"), ("o", "e"), ("u", "y"))
    for tone in _TONE_MARKS
}
_TONE_PLACEMENT_RE = re.compile(rf"({'|'.join(_TONE_PLACEMENT)})(?!\w)")


@lru_cache(maxsize=50_000)
def _has_latin_accents(word: str) -> bool:
    return any(
        char == "đ" or (len(unicodedata.normalize("NFD", char)) > 1 and unicodedata.normalize("NFD", char)[0].isascii())
        for char in word
    )


@lru_cache(maxsize=50_000)
def _accent_key(word: str) -> str:
    """A word with its accents, for matching one Vietnamese syllable exactly."""
    word = unicodedata.normalize("NFC", word.casefold())
    return _TONE_PLACEMENT_RE.sub(lambda match: _TONE_PLACEMENT[match.group(1)], word)


def _token_in(term: str, tokens: frozenset[str]) -> bool:
    # A term written with accents is one Vietnamese syllable that must keep them:
    # "đóng" (pay) is not "đông" (winter) or "đồng" (council). Other terms match without.
    if _has_latin_accents(term):
        return _accent_key(term) in tokens
    return not tokens.isdisjoint(_word_forms(fold_accents(term)))


@lru_cache(maxsize=20_000)
def _word_forms(word: str) -> frozenset[str]:
    """An English word with and without its plural s: "grades" finds "grade"."""
    if not (word.isascii() and word.isalpha() and len(word) >= 4):
        return frozenset({word})
    forms = {word, f"{word}s"}
    if len(word) >= 5 and word.endswith("s") and not word.endswith("ss"):
        forms.add(word[:-1])  # from 5 letters, so "news" does not become "new"
    return frozenset(forms)


def _document_tokens(raw: str) -> set[str]:
    """Every word of a field without accents, short ones too, and each pair of neighbours.

    The question decides which words are worth searching, so nothing is dropped here:
    a Vietnamese question needs short syllables and pairs ("ky tuc", "tuc xa"). Words
    with accents are also kept with them, for _token_in.
    """
    tokens: set[str] = set()
    source = unicodedata.normalize("NFKC", raw or "").casefold()
    for chunk in re.split(r"[^\w\s]+", source):
        tokens.update(_accent_key(word) for word in TOKEN_RE.findall(chunk) if _has_latin_accents(word))
        previous = ""
        for word in TOKEN_RE.findall(fold_accents(chunk)):
            if word.isdigit() or CJK_RE.search(word):
                previous = ""
                continue
            tokens.add(word)
            if previous:
                tokens.add(f"{previous} {word}")
            previous = word
    return tokens


def _looks_vietnamese(query: str) -> bool:
    decomposed = unicodedata.normalize("NFD", (query or "").casefold())
    if "đ" in decomposed or any(mark in decomposed for mark in VIETNAMESE_MARKS):
        return True
    # Typed without accents: look for common Vietnamese words.
    return sum(word in VIETNAMESE_MARKERS for word in TOKEN_RE.findall(fold_accents(query))) >= 2


def _acronyms(query: str) -> set[str]:
    """AI, CV, ID, TA: short words in capitals, which the length rule would drop."""
    source = SCRIPT_CHANGE_RE.sub(" ", unicodedata.normalize("NFKC", query or ""))
    letters = [char for char in source if char.isalpha()]
    if letters and sum(char.isupper() for char in letters) * 2 > len(letters):
        return set()  # a question typed in capitals has no acronyms to tell apart
    return {
        word.casefold() for word in TOKEN_RE.findall(source)
        if ACRONYM_RE.fullmatch(word) and word.casefold() not in ENGLISH_STOPWORDS
    }


def _vietnamese_terms(
    query: str, concept_phrases: Iterable[str], time_phrases: Iterable[str], acronyms: set[str]
) -> tuple[set[str], set[str], set[str], int]:
    """Search terms for a Vietnamese question: pairs of neighbouring syllables.

    Stopwords end a pair. Words already found as a concept or time phrase ("đăng ký",
    "ký túc xá", "tuần này") are left to that phrase, so one word never counts twice.
    A syllable with no content neighbour is searched alone, and foreign words (wifi,
    ARC, AI) as they are. Returns the terms, the weak terms (syllables inside a pair,
    used only for ranking), the syllables searched alone, and how many content words
    (syllables and foreign words) the question has.
    """
    source = unicodedata.normalize("NFKC", query or "")
    typed: list[str] = []
    for chunk in re.split(r"[^\w\s]+", source):
        typed.extend(TOKEN_RE.findall(chunk))
        typed.append("")  # punctuation ends a pair
    folded = [fold_accents(word) if word else "" for word in typed]
    role = ["" if word else "break" for word in typed]

    def mark(phrases: Iterable[str], label: str) -> None:
        for phrase in phrases:
            if CJK_RE.search(phrase):
                continue
            parts = TOKEN_RE.findall(fold_accents(phrase))
            size = len(parts)
            for start in range(len(folded) - size + 1) if size else ():
                span = range(start, start + size)
                # Concept phrases may overlap ("kỳ nghỉ" and "nghỉ đông" in "kỳ nghỉ đông").
                if folded[start:start + size] == parts and all(role[i] in ("", label) for i in span):
                    for i in span:
                        role[i] = label

    mark(time_phrases, "skip")
    mark(VIETNAMESE_STOP_PHRASES, "skip")
    mark(sorted(concept_phrases, key=lambda p: len(p.split()), reverse=True), "concept")

    terms: set[str] = set()
    weak: set[str] = set()
    foreign: set[str] = set()
    for i, word in enumerate(typed):
        if role[i]:
            continue
        plain, lower = folded[i], word.casefold()
        if plain.isdigit() or CJK_RE.search(word):
            role[i] = "skip"  # dates are matched as dates
        elif lower in acronyms:
            role[i] = "foreign"
            foreign.add(lower)
        elif lower == plain and not VIETNAMESE_SYLLABLE_RE.fullmatch(plain):
            role[i] = "foreign"
            if len(plain) >= 3 and plain not in ENGLISH_STOPWORDS:
                foreign.add(plain)
        elif lower in VIETNAMESE_STOPWORDS or (lower == plain and plain in FOLDED_VIETNAMESE_STOPWORDS):
            role[i] = "skip"
        else:
            role[i] = "syllable"

    run: list[int] = []
    singles: set[str] = set()

    def flush() -> None:
        plain = [folded[i] for i in run]
        if len(run) == 1:
            word = typed[run[0]]
            if _has_latin_accents(word):
                singles.add(_accent_key(word))  # alone, a syllable without its accents means too many things
            elif len(plain[0]) >= 2 and plain[0] not in ENGLISH_STOPWORDS:
                singles.add(plain[0])
        else:
            terms.update(f"{first} {second}" for first, second in zip(plain, plain[1:]))
            weak.update(s for s in plain if len(s) >= 2 and s not in ENGLISH_STOPWORDS)
        run.clear()

    for i, label in enumerate(role):
        if label == "syllable":
            run.append(i)
        else:
            flush()
    flush()
    # Each content syllable counts as a word, as the single-syllable search did before.
    syllables = sum(label in ("syllable", "concept") for label in role)
    return terms | singles | foreign, weak - terms, singles, syllables + len(foreign)


def _chinese_runs(text: str) -> list[str]:
    """The pieces of a Chinese question that name its subject: 校務行政系統什麼時候暫停服務
    gives 校務行政系統 and 暫停服務. ``text`` no longer holds the concept phrases."""
    runs = []
    for piece in re.findall(r"[\u4e00-\u9fff]+", CHINESE_STOP_RE.sub(" ", CHINESE_DATE_WORD_RE.sub(" ", text))):
        piece = CHINESE_LEADING_RE.sub("", piece).rstrip("在")
        if len(piece) >= 2:  # one character alone (繳, 辦) means too many things
            runs.append(piece)
    return runs


def _character_pairs(run: str) -> frozenset[str]:
    return frozenset(run[i:i + 2] for i in range(len(run) - 1))


def _phrase_in_text(phrase: str, normalized: str, folded: str) -> bool:
    phrase_normalized, phrase_folded = _phrase_forms(phrase)
    if CJK_RE.search(phrase_normalized):
        return phrase_normalized in normalized
    plural = "(?:s|es)?" if phrase_normalized.isascii() and phrase_normalized[-1:].isalpha() else ""
    pattern = rf"(?<!\w){re.escape(phrase_folded)}{plural}(?!\w)"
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


ENGLISH_MONTHS = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8,
    "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12,
}
THAI_MONTHS = {
    name: number
    for number, names in enumerate([
        ("มกราคม", "ม.ค."), ("กุมภาพันธ์", "ก.พ."), ("มีนาคม", "มี.ค."), ("เมษายน", "เม.ย."),
        ("พฤษภาคม", "พ.ค."), ("มิถุนายน", "มิ.ย."), ("กรกฎาคม", "ก.ค."), ("สิงหาคม", "ส.ค."),
        ("กันยายน", "ก.ย."), ("ตุลาคม", "ต.ค."), ("พฤศจิกายน", "พ.ย."), ("ธันวาคม", "ธ.ค."),
    ], 1)
    for name in names
}


def _month_alternation(names: Iterable[str]) -> str:
    # Longest first, so "december" wins over "dec" and "มี.ค." over "ม.ค.".
    forms = {unicodedata.normalize("NFKC", n) for n in names}
    return "|".join(re.escape(n) for n in sorted(forms, key=len, reverse=True))


_EN_MONTH_PATTERN = _month_alternation(ENGLISH_MONTHS)
_TH_MONTH_PATTERN = _month_alternation(THAI_MONTHS)
_TH_MONTH_NUMBER = {unicodedata.normalize("NFKC", k): v for k, v in THAI_MONTHS.items()}
_ZH_DIGITS = {"〇": 0, "零": 0, "一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_ZH_NUMERAL = "[〇零一二兩三四五六七八九十百]"


def _zh_number(text: str) -> int | None:
    """一百一十五 -> 115, 十二 -> 12, 一一五 -> 115 (digit by digit)."""
    if not any(ch in "十百" for ch in text):
        digits = [_ZH_DIGITS.get(ch) for ch in text]
        return None if None in digits else int("".join(map(str, digits)))
    total = current = 0
    for ch in text:
        if ch in _ZH_DIGITS:
            current = _ZH_DIGITS[ch]
        elif ch == "十":
            total += (current or 1) * 10
            current = 0
        elif ch == "百":
            total += (current or 1) * 100
            current = 0
    return total + current


def _year_before_nian(year: int, digits: int) -> int | None:
    """The year written before 年: a ROC year (115 -> 2026) or a Gregorian one (2026)."""
    if digits >= 4:
        return year if 1900 <= year <= 2100 else None
    return year + 1911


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
    # 2026.12.15, and ROC 115.12.15 or 115/12/15. Neither side may continue the number,
    # so version numbers and addresses (1.12.3, 192.168.1.15) are not dates.
    for match in re.finditer(r"(?<![\d.])(20\d{2})\.(\d{1,2})\.(\d{1,2})(?!\d|\.\d)", lowered):
        add(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    for match in re.finditer(r"(?<![\d./])(1\d{2})([./])(\d{1,2})\2(\d{1,2})(?!\d|[./]\d)", lowered):
        add(int(match.group(1)) + 1911, int(match.group(3)), int(match.group(4)))

    # 115年12月15日 and 2026年12月15日, also right after Chinese text (民國115年, 至115年).
    # A range keeps the year of its start: 115年12月1日起至12月15日, 115年12月15日至19日.
    zh_range = r"(?:[^\d年月日]{0,8}?(?:至|到|~|-|—)\s*(?:(\d{1,2})月\s*)?(\d{1,2})日)?"
    for match in re.finditer(r"(?<!\d)(\d{2,4})年\s*(\d{1,2})月\s*(\d{1,2})日" + zh_range, source):
        year = _year_before_nian(int(match.group(1)), len(match.group(1)))
        if year is None:
            continue
        month = int(match.group(2))
        add(year, month, int(match.group(3)))
        if match.group(5):
            end_month = int(match.group(4) or month)
            add(year + (1 if end_month < month else 0), end_month, int(match.group(5)))
    # Written in Chinese numerals, as in formal letters: 一百一十五年十二月十五日.
    for match in re.finditer(rf"(?:({_ZH_NUMERAL}{{1,5}})年)?({_ZH_NUMERAL}{{1,3}})月({_ZH_NUMERAL}{{1,3}})日", source):
        year = _zh_number(match.group(1)) if match.group(1) else None
        month, day = _zh_number(match.group(2)), _zh_number(match.group(3))
        if month and day:
            add(_year_before_nian(year, len(str(year))) if year else None, month, day)

    for match in re.finditer(r"(?<!\d)(\d{1,2})月\s*(\d{1,2})日", source):
        add(None, int(match.group(1)), int(match.group(2)))

    # DD/MM[/YYYY] and DD-MM[-YYYY]. ISO dates were already captured above;
    # requiring a non-digit on the left prevents starting at the ISO month.
    # The year needs the same separator, so "12/15-12/19" is two days, not 2012.
    for match in re.finditer(r"(?<!\d)(\d{1,2})([/-])(\d{1,2})(?:\2(\d{2,4}))?(?!\d)", lowered):
        first, second = int(match.group(1)), int(match.group(3))
        year_text = match.group(4)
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

    # December 15, Dec. 15th, 2026, 15 Dec 2026.
    months = ENGLISH_MONTHS
    month_pattern = _EN_MONTH_PATTERN
    for match in re.finditer(rf"\b({month_pattern})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(20\d{{2}}))?\b", lowered):
        add(int(match.group(3)) if match.group(3) else None, months[match.group(1)], int(match.group(2)))
    for match in re.finditer(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({month_pattern})\b\.?(?:,?\s+(20\d{{2}}))?\b", lowered):
        add(int(match.group(3)) if match.group(3) else None, months[match.group(2)], int(match.group(1)))

    # Thai: 15 ธันวาคม 2569, 15 ธ.ค. Buddhist years are 543 ahead (2569 is 2026).
    for match in re.finditer(rf"(?<!\d)(\d{{1,2}})\s*({_TH_MONTH_PATTERN})\s*(?:(?:พ\.ศ\.|ค\.ศ\.)\s*)?(\d{{4}})?(?!\d)", source):
        year = int(match.group(3)) if match.group(3) else None
        if year is not None and year >= 2400:
            year -= 543
        add(year, _TH_MONTH_NUMBER[match.group(2)], int(match.group(1)))

    for match in re.finditer(r"(?<!\d)(?:ngày\s+)?(\d{1,2})(?:\s+tháng\s+|[/-])(\d{1,2})(?:\s+năm\s+(20\d{2}))?", lowered):
        add(int(match.group(3)) if match.group(3) else None, int(match.group(2)), int(match.group(1)))
    for match in re.finditer(r"(?<!\d)(?:ngay\s+)?(\d{1,2})(?:\s+thang\s+|[/-])(\d{1,2})(?:\s+nam\s+(20\d{2}))?", folded_source):
        add(int(match.group(3)) if match.group(3) else None, int(match.group(2)), int(match.group(1)))
    # "ngày 15.12" and "ngày 15.12.2026". A dot counts only after "ngày": "3.5" is usually a number.
    for match in re.finditer(r"(?<!\w)(?:ngày|ngay)\s+(\d{1,2})\.(\d{1,2})(?:\.(20\d{2}))?(?![\d.])", lowered):
        add(int(match.group(3)) if match.group(3) else None, int(match.group(2)), int(match.group(1)))

    return DateSignals(frozenset(full_dates), frozenset(month_days))


def _date_words(signals: DateSignals) -> set[str]:
    """Words that only spell a date found in the text: month names and its numbers."""
    numbers: set[int] = set()
    for value in signals.full_dates:
        year = int(value[:4])
        numbers.update({year, year - 1911, year + 543})
    for value in signals.month_days:
        numbers.update({int(value[:2]), int(value[3:])})
    words = set(ENGLISH_MONTHS)
    for n in numbers:
        words.update({str(n), f"{n:02d}", *(f"{n}{suffix}" for suffix in ("st", "nd", "rd", "th"))})
    return words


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
    acronyms = _acronyms(query)
    original_terms = _tokenize(normalized) | acronyms
    window_days, window_phrases = _relative_window(query, today or date.today())
    for phrase in window_phrases:
        # "this week" is now a date range; its words would only add noise as terms.
        original_terms -= _tokenize(phrase)
    original_phrases: set[str] = set()
    expanded_phrases: set[str] = set()
    active_concepts: list[tuple[str, ...]] = []
    active_concept_indices: list[int] = []

    # Chinese and Thai phrases match inside words, so the longest one wins and is taken out:
    # ค่าเทอม (tuition) holds เทอม (semester), and the question is not about the semester.
    unmatched = normalized
    unspaced: set[str] = set()
    for phrase in sorted((p for group in CONCEPT_GROUPS for p in group if CJK_RE.search(p)), key=len, reverse=True):
        if normalize_text(phrase) in unmatched:
            unspaced.add(phrase)
            unmatched = unmatched.replace(normalize_text(phrase), " ")

    for concept_index, group in enumerate(CONCEPT_GROUPS):
        matched = {
            phrase for phrase in group
            if (phrase in unspaced if CJK_RE.search(phrase) else _phrase_in_text(phrase, normalized, folded))
        }
        if matched:
            active_concepts.append(group)
            active_concept_indices.append(concept_index)
            original_phrases.update(matched)
            expanded_phrases.update(set(group) - matched)

    weak_terms: set[str] = set()
    single_syllables: set[str] = set()
    content_words = len(original_terms)
    vietnamese = _looks_vietnamese(query)
    if vietnamese:
        original_terms, weak_terms, single_syllables, content_words = _vietnamese_terms(
            query, original_phrases, window_phrases, acronyms
        )

    runs: list[str] = []
    if HAN_RE.search(normalized) and not KANA_RE.search(normalized):
        for phrase in window_phrases:
            unmatched = unmatched.replace(normalize_text(phrase), " ")
        runs = _chinese_runs(unmatched)
        original_terms = {term for term in original_terms if not HAN_RE.search(term)}
        content_words = len(original_terms) + len(runs) + len(active_concepts)

    expanded_terms: set[str] = set()
    for phrase in expanded_phrases:
        expanded_terms.update(_tokenize(phrase))
    expanded_terms.difference_update(original_terms)
    explicit_dates = extract_date_signals(query)
    if explicit_dates.month_days:
        # The date is its own signal. Its words ("December", "15", "2026") would only
        # count as search words that no summary contains, since summaries write
        # 2026-12-15, and the weak-match rule would then drop the right email.
        original_terms = set(original_terms) - _date_words(explicit_dates)

    # A word that is part of a concept phrase ("scholarship") is that concept, not a second topic.
    in_phrases = {form for phrase in original_phrases for word in _tokenize(phrase) for form in _word_forms(word)}
    broad = VIETNAMESE_BROAD_WORDS | BROAD_WORDS if vietnamese else BROAD_WORDS
    topics = [Topic(concept=i) for i in active_concept_indices if i not in ASKING_CONCEPTS | BROAD_CONCEPTS]
    topics += [
        Topic(terms=frozenset({term})) for term in sorted(original_terms)
        if fold_accents(term) not in broad and term not in in_phrases
    ]
    topics += [Topic(terms=_character_pairs(run)) for run in dict.fromkeys(runs)]
    original_terms = set(original_terms).union(*map(_character_pairs, runs))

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
        weak_terms=frozenset(weak_terms),
        single_syllables=frozenset(single_syllables),
        content_words=content_words,
        vietnamese=vietnamese,
        topics=tuple(topics),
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
            tokens=frozenset(_tokenize(folded) | _document_tokens(raw)),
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
    if CJK_RE.search(term):
        return normalize_text(term) in field.normalized
    return _token_in(term, field.tokens)


def _term_document_frequency(term: str, documents: list[PreparedEmail]) -> int:
    if CJK_RE.search(term):
        return sum(normalize_text(term) in document.combined_normalized for document in documents)
    return sum(_token_in(term, document.combined_tokens) for document in documents)


def _coarse_match_score(document: PreparedEmail, features: QueryFeatures) -> float:
    """Cheap broad filter before detailed per-field scoring.

    This does not decide relevance. It only removes documents that cannot match
    any query term, phrase, concept, or date, reducing work on large mailboxes.
    """
    score = 0.0
    score += 2.0 * sum(
        normalize_text(term) in document.combined_normalized
        if CJK_RE.search(term)
        else _token_in(term, document.combined_tokens)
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


def _evidence(document: PreparedEmail, features: QueryFeatures, matched_date: bool) -> tuple[str, float]:
    """Is the email about what is asked ("about"), does it mention it ("passing"), or neither ("")?

    "When is the graduation ceremony?" must not return the internship notice that says
    "if you want an internship after graduation" in its next step. With two topics, one is
    enough if it stands in a headline field; with three or more, two must be there. An
    email can pass this and still not hold the answer: Ask AI then says so (NO_ANSWER).
    Also returns the share of the topics found, for ranking.
    """
    best = [
        max((FIELD_WEIGHTS[name] for name, field in document.fields.items() if field.raw and topic.is_in(field)), default=0.0)
        for topic in features.topics
    ]
    found = [weight for weight in best if weight]
    asked = len(features.topics) + bool(features.dates.full_dates or features.dates.month_days)
    if len(found) + matched_date < (1 if asked <= 2 else 2):
        return "", 0.0
    share = (len(found) + matched_date) / asked
    if matched_date or max(found) >= HEADLINE_WEIGHT:
        return "about", share
    return ("passing", share) if len(found) == len(features.topics) or len(found) > 1 else ("", 0.0)


def _score_document(
    document: PreparedEmail,
    features: QueryFeatures,
    idf: dict[str, float],
    concept_idf: dict[int, float],
    preferred_ids: set[int],
) -> RetrievalCandidate | None:
    score = 0.0
    matched_terms: set[str] = set()
    matched_fields: set[str] = set()
    core_signals: set[str] = set()
    matched_original_terms: set[str] = set()
    matched_original_phrases: set[str] = set()
    matched_date = False
    deadline_on_date = False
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
                score += weight * (0.55 + concept_idf[concept_index])
                matched_terms.add(representative)
                matched_fields.add(field_name)
                core_signals.add(f"concept:{group[0]}")
                # A synonym hit in a headline field answers the query phrase across
                # languages ("หอพัก" or "ký túc xá" found as "dormitory" in the English
                # subject). Long fields (detailed summary, attachments) mention too much
                # in passing to count.
                if weight >= HEADLINE_WEIGHT:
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

        for term in features.weak_terms:
            if _term_present(term, field):
                score += weight * idf.get(term, 1.0) * WEAK_TERM_WEIGHT

        full_date_matches = features.dates.full_dates & field.dates.full_dates
        month_day_matches = features.dates.month_days & field.dates.month_days
        if full_date_matches:
            score += weight * 1.5 * len(full_date_matches)
            for value in full_date_matches:
                matched_terms.add(value)
                core_signals.add(f"date:{value}")
            matched_fields.add(field_name)
            matched_date = True
            deadline_on_date = deadline_on_date or field_name == "deadline"
            exact_matches += len(full_date_matches)
            strong_match = strong_match or field_name in STRONG_FIELDS
        elif month_day_matches:
            score += weight * 0.9 * len(month_day_matches)
            for value in month_day_matches:
                matched_terms.add(value)
                core_signals.add(f"month-day:{value}")
            matched_fields.add(field_name)
            matched_date = True
            deadline_on_date = deadline_on_date or field_name == "deadline"
            exact_matches += len(month_day_matches)
            strong_match = strong_match or field_name in STRONG_FIELDS

    if not matched_terms:
        return None
    # "What is due on 15 December?" is answered by an email whose deadline is that day,
    # even when it never says "deadline" (即日起至115年12月15日止).
    if deadline_on_date and DEADLINE_CONCEPT in features.active_concepts:
        matched_original_phrases.update(features.original_phrases & _group_forms(DEADLINE_CONCEPT))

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
    in_window = features.time_window and matched_date
    evidence = "about"
    if features.topics:
        evidence, share = _evidence(document, features, matched_date)
        if not evidence and not in_window:
            return None
        # "Lectures about medical AI": one that is about both comes before any lecture. "Safety
        # training this month": safety training comes before whatever else is due this month.
        score *= 0.5 + share / 2
    elif query_signal_count >= 3 and matched_query_signals < 2 and not in_window:
        return None
    # One Vietnamese syllable is not enough evidence for a question that asks more:
    # "đóng" (pay) alone must not answer "Khi nào phải đóng học phí?" (tuition).
    if (
        features.single_syllables
        and query_signal_count >= 2
        and not matched_original_phrases
        and not matched_date
        and matched_original_terms <= features.single_syllables
    ):
        return None

    return RetrievalCandidate(
        email=document.email,
        score=score,
        matched_terms=tuple(sorted(matched_terms)),
        matched_fields=tuple(sorted(matched_fields)),
        exact_matches=exact_matches,
        passing=evidence == "passing",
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
    all_terms = set(features.original_terms) | set(features.expanded_terms) | set(features.weak_terms)

    def rarity(frequency: int) -> float:
        return math.log((len(documents) + 1) / (frequency + 1)) + 1.0

    idf = {term: rarity(_term_document_frequency(term, documents)) for term in all_terms}
    # The pairs of one Chinese piece count as one word together, however long the piece is.
    for topic in features.topics:
        if len(topic.terms) > 1:
            idf.update({term: idf[term] / len(topic.terms) for term in topic.terms})
    # A concept is weighed like a word, or a rare side word ("Taipei") would outrank the
    # subject of the question ("shuttle bus").
    concept_idf = {
        index: rarity(sum(bool(document.combined_concept_matches[index]) for document in documents))
        for index in features.active_concept_indices
    }
    preferred = {int(value) for value in preferred_ids}
    candidates = [
        candidate
        for document in possible_documents
        if (candidate := _score_document(document, features, idf, concept_idf, preferred)) is not None
    ]
    # An email that only mentions the topic is worth reading when no email is about it.
    if not all(candidate.passing for candidate in candidates):
        candidates = [candidate for candidate in candidates if not candidate.passing]

    candidates.sort(key=lambda candidate: (
        -candidate.score,
        -candidate.exact_matches,
        priority_order.get(str(candidate.email.get("priority", "")).lower(), 3),
        -_received_timestamp(str(candidate.email.get("received_time", ""))),
        int(candidate.email.get("id", 0)),
    ))
    return candidates[:top_k]


ENGLISH_QUESTION_RE = re.compile(
    r"\b(?:what|when|where|which|who|why|how|is|are|do|does|did|can|could|should|will)\b", re.IGNORECASE
)


QUESTION_WORD_RE = re.compile(
    ENGLISH_QUESTION_RE.pattern + r"|(?<!\w)(?:gì|nào|mấy|không|đâu|ai|sao)(?!\w)|[什哪幾嗎誰怎何]|多少"
    r"|อะไร|ไหน|ไหม|เมื่อ|ใคร|เท่าไ|ยังไง|อย่างไร", re.IGNORECASE
)
# 那宿舍呢? 這個要交什麼? 它什麼時候截止?
CHINESE_FOLLOW_UP_RE = re.compile(r"^那|[那這][個些]|它|呢\s*[？?]?\s*$")


def is_follow_up(question: str) -> bool:
    features = build_query_features(question)
    follow_up_markers = {
        "it", "that", "those", "there", "them", "its", "what about", "how about",
        "これ", "それ", "いつ",
    }
    # Vietnamese words that point back to the last answer. They are matched with
    # their accents: without them "đó" would be the English "do" and "thì" would be
    # "thi" (exam). Question words such as "bao giờ" or "lúc" start new questions too.
    vietnamese_markers = ("đó", "nó", "vậy", "thì sao", "thế còn")
    normalized = features.normalized
    # "Is there a talk about AI?" starts a new question; "there" points back only elsewhere.
    pointing, pointing_folded = (
        re.sub(r"\b(is|are|was|were|will) there\b", r"\1", text) for text in (normalized, features.folded)
    )
    has_marker = any(_phrase_in_text(marker, pointing, pointing_folded) for marker in follow_up_markers)
    has_marker = has_marker or any(
        re.search(rf"(?<!\w){re.escape(marker)}(?!\w)", normalized) for marker in vietnamese_markers
    )
    if has_marker:
        return True
    if CHINESE_FOLLOW_UP_RE.search(question):
        return True
    if (features.dates.full_dates or features.dates.month_days) and QUESTION_WORD_RE.search(question):
        return False  # "What is due this week?" has its topic; "And next week?" does not
    if CJK_RE.search(question) and not KANA_RE.search(question):
        # Chinese and Thai have no spaces to count words by: ask whether the question names a topic.
        return not (features.topics or BROAD_CONCEPTS.intersection(features.active_concept_indices))
    if not features.vietnamese and not CJK_RE.search(question) and ENGLISH_QUESTION_RE.search(question):
        return features.original_terms <= GENERIC_QUESTION_WORDS
    # A Vietnamese word is usually two syllables, so two syllables ("Hạn chót?",
    # "Cần giấy tờ gì?") is about as short as three English words.
    return features.content_words <= (2 if features.vietnamese else 3)

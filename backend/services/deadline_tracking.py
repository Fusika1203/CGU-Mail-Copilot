"""Deadline tracking across emails: find later notices that change an earlier deadline.

Universities often send a correction ("【更正】", "延長", "deadline extended") as a new
email instead of editing the old one. If the student only reads the first notice, they
act on a stale date. This module links each later notice to the earlier one it updates
and records which deadline is current.

A wrong link is worse than a missed one: it replaces a real deadline with an unrelated
date. So every one of these must hold (deterministic, no LLM call, no quota):

1. The later email SAYS a date moved (see is_correction_notice). Words that are often the
   topic itself ("shuttle bus adjustments", "firewall update") only count as a label,
   such as "【更新】" or "Updated: ...".
2. It comes from the sender of the earlier notice or from a CGU address, so an outside
   address cannot "correct" a school deadline.
3. Both are about the same notice: the same Outlook conversation, or matching subjects once
   dates, tags and boilerplate are removed. The email type is not compared: the model may
   call a notice "event" and its extension "course".
4. It arrives while the old deadline still matters (CORRECTION_GRACE_DAYS), so a notice
   that comes back every month is not read as a correction of last month's.
5. It names a date the earlier email does not have. A reminder that repeats some of the
   old dates changes nothing.

Conflicts inside one email (body vs attachment) are reported by the summary model in
the "Deadline conflict" field instead; see SUMMARY_OUTPUT_CONTRACT.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache

# Phrases that say a date moved or a notice was wrong, wherever they appear in a subject.
CORRECTION_KEYWORDS_ZH = (
    "更正", "勘誤", "延長", "延期", "延後", "展延", "順延", "改期", "提前至", "提前截止",
    "日期變更", "日期異動", "日期調整", "時程變更", "時程調整", "期程變更", "期程調整", "期限調整",
)
CORRECTION_KEYWORDS_EN = (
    "correction", "corrected", "erratum", "extended", "extension", "postponed",
    "postponement", "rescheduled", "new deadline", "new date", "date change", "date changed",
    "deadline change", "deadline changed",
)
# Words that are just as often the topic of a notice. They count only as a label: inside
# brackets ("【緊急更新】", "(更新)") or before a colon ("Updated: ...").
LABEL_KEYWORDS_ZH = ("修正", "變更", "異動", "調整", "更新", "補充", "重新公告", "再次公告", "最新")
LABEL_KEYWORDS_EN = ("update", "updated", "revised", "revision", "changed", "change")


def _any_word(words: tuple[str, ...]) -> str:
    return r"\b(?:" + "|".join(re.escape(w) for w in words) + r")\b"


_CORRECTION_RE = re.compile("|".join(map(re.escape, CORRECTION_KEYWORDS_ZH)) + "|" + _any_word(CORRECTION_KEYWORDS_EN), re.IGNORECASE)
_LABEL_RE = re.compile("|".join(map(re.escape, LABEL_KEYWORDS_ZH)) + "|" + _any_word(LABEL_KEYWORDS_EN), re.IGNORECASE)
_BRACKETED_RE = re.compile(r"【([^】]*)】|\[([^\]]*)\]|（([^）]*)）|\(([^)]*)\)")
_LEADING_LABEL_RE = re.compile(r"^\s*([㐀-鿿]{1,4}|[a-z]+(?:\s+[a-z]+)?)\s*[:：]", re.IGNORECASE)
# A reply keeps the subject of the thread, so for those the summary has to say it.
_SUMMARY_SAYS_MOVED_RE = re.compile(
    r"\b(?:extend(?:s|ed)|postpone[sd]|reschedule[sd]|correct(?:s|ed)|moved (?:to|from|up)"
    r"|changed (?:to|from)|new deadline)\b",
    re.IGNORECASE,
)

_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")

# Parts of a subject that differ between an original notice and its correction even
# though both are about the same thing: dates, weekday marks, reply prefixes, tags.
_SUBJECT_NOISE = [
    re.compile(r"^\s*((fw|fwd|re|回覆|回复|轉寄|转寄)\s*[:：]\s*)+", re.IGNORECASE),
    re.compile(r"\d{2,4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日?"),        # 115年12月15日
    re.compile(r"\d{1,2}\s*月\s*\d{1,2}\s*日?"),                       # 12月15日
    re.compile(r"\d{3,4}[-/.]\d{1,2}[-/.]\d{1,2}"),                    # 2026-12-15, 115.12.15
    re.compile(r"(?<!\d)\d{1,2}/\d{1,2}(?!\d)"),                       # 12/15, also next to 至 or 止
    re.compile(r"[（(]\s*[一二三四五六日天]\s*[)）]"),                  # （二）
    re.compile(r"\d{1,2}:\d{2}"),                                      # 17:00
    re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}\b", re.IGNORECASE),
    # Academic-term boilerplate that almost every notice in a semester shares.
    re.compile(r"\d{2,3}\s*學年度"),
    re.compile(r"第\s*[\d一二]\s*學期"),
    re.compile(r"(?<!\d)\d{2,3}-[12](?!\d)"),
    re.compile(r"\b(spring|fall|autumn|winter|summer)\s+\d{4}\b|\bsemester\b", re.IGNORECASE),
]
# Generic announcement words: shared by unrelated notices, so they must not count as overlap.
_BOILERPLATE_ZH = (
    "公告", "通知", "敬請", "踴躍", "截止日", "截止", "期限", "即日起至", "即日起", "提醒",
    "請查照", "歡迎", "參加", "報名", "申請", "本校", "轉知", "辦理", "相關事宜",
)
_BOILERPLATE_EN = frozenset(
    "the and for from with now this that your our are has will "
    "notice announcement reminder registration register application apply deadline date open opens".split()
)
_TAG_RE = re.compile(r"【[^】]*】|\[[^\]]*\]")
_CJK_RUN_RE = re.compile(r"[㐀-鿿]+")
_WORD_RE = re.compile(r"[^\W\d_㐀-鿿]{3,}")
# "Vol. 74", "Session 3", "第六次": a different number means a different notice.
_SERIAL_RE = re.compile(
    r"\b(?:vol|volume|no|issue|session|part|round|week|batch)\b\.?\s*(\d+)"
    r"|第\s*([\d一二三四五六七八九十]+)\s*[次屆場期週梯回批]",
    re.IGNORECASE,
)

# Checked against about 700 real notices (kept on one machine, never in the repo) and the
# pairs in tests/test_deadline_tracking.py. One changed character costs two bigrams, so 0.9
# keeps notices apart that differ in one word, such as 碩士班 and 博士班.
MIN_SUBJECT_SIMILARITY = 0.9
# A Chinese bigram weighs 1 and a whole word 2; shorter subjects are too generic to match.
MIN_SUBJECT_WEIGHT = 6
WORD_WEIGHT = 2
# An extension is sometimes announced just after the old deadline passed.
CORRECTION_GRACE_DAYS = 7


def deadline_dates(deadline_text: str) -> list[str]:
    """Sorted unique YYYY-MM-DD dates in a summary's deadline field."""
    seen = {f"{y}-{m}-{d}" for y, m, d in _ISO_DATE_RE.findall(deadline_text or "")}
    return sorted(seen)


def _is_short(label: str) -> bool:
    """"【緊急更新】" labels a notice; "【餐廳及商店營業時間異動公告】" is its title."""
    return len(label) <= (8 if _CJK_RUN_RE.search(label) else 25)


def is_correction_notice(*subjects: str) -> bool:
    """True when any of the given subjects (original or English) says it changes a notice."""
    for subject in subjects:
        text = subject or ""
        if _CORRECTION_RE.search(text):
            return True
        labels = ["".join(groups) for groups in _BRACKETED_RE.findall(text)]
        labels += _LEADING_LABEL_RE.findall(_SUBJECT_NOISE[0].sub("", _TAG_RE.sub(" ", text)))
        if any(_LABEL_RE.search(label) and _is_short(label) for label in labels):
            return True
    return False


def _strip_subject_noise(subject: str) -> str:
    text = _TAG_RE.sub(" ", subject or "")
    for pattern in _SUBJECT_NOISE:
        text = pattern.sub(" ", text)
    return text


@lru_cache(maxsize=20_000)
def subject_fingerprint(subject: str) -> frozenset[str]:
    """What a subject is about: Chinese character bigrams plus whole words in other scripts.

    Dates, tags, boilerplate and correction words are removed. Bigrams need no tokenizer
    for Chinese; for alphabetic text they would match unrelated titles by their letters.
    """
    text = _strip_subject_noise(subject)
    for keyword in sorted(CORRECTION_KEYWORDS_ZH + LABEL_KEYWORDS_ZH + _BOILERPLATE_ZH, key=len, reverse=True):
        text = text.replace(keyword, " ")
    text = _LABEL_RE.sub(" ", _CORRECTION_RE.sub(" ", text)).casefold()
    features = {run[i:i + 2] for run in _CJK_RUN_RE.findall(text) for i in range(len(run) - 1)}
    features.update(w for w in _WORD_RE.findall(text) if w not in _BOILERPLATE_EN)
    return frozenset(features)


def _weight(features: frozenset[str]) -> int:
    return sum(1 if _CJK_RUN_RE.match(f) else WORD_WEIGHT for f in features)


def _serial_numbers(subject: str) -> frozenset[str]:
    return frozenset("".join(groups) for groups in _SERIAL_RE.findall(subject))


def _comparable(a: str | None, b: str | None) -> bool:
    """Whether two original subjects say enough, in the same script, to be compared."""
    if bool(_CJK_RUN_RE.search(a or "")) != bool(_CJK_RUN_RE.search(b or "")):
        return False
    return min(_weight(subject_fingerprint(a or "")), _weight(subject_fingerprint(b or ""))) >= MIN_SUBJECT_WEIGHT


def subject_similarity(a: str | None, b: str | None) -> float:
    """Overlap coefficient of two subject fingerprints (0..1); 0 when they are numbered differently."""
    fa, fb = subject_fingerprint(a or ""), subject_fingerprint(b or "")
    smaller = min(_weight(fa), _weight(fb))
    if smaller < MIN_SUBJECT_WEIGHT:
        return 0.0
    na, nb = _serial_numbers(a or ""), _serial_numbers(b or "")
    if na and nb and not na & nb:
        return 0.0
    return _weight(fa & fb) / smaller


def _received(value: str) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace(" ", "T", 1))
    except ValueError:
        try:
            parsed = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    return parsed.replace(tzinfo=None)


def _sender(email: dict) -> str:
    return str(email.get("sender_email") or "").strip().casefold()


def _is_cgu_sender(sender: str) -> bool:
    """A cgu.edu.tw address, or the internal directory name Outlook shows for campus senders."""
    if "@" not in sender:
        return sender.startswith("/o=exchangelabs/")
    domain = sender.rsplit("@", 1)[1]
    return domain == "cgu.edu.tw" or domain.endswith(".cgu.edu.tw")


@dataclass(frozen=True)
class _Notice:
    """The parts of an email the linking rules compare, parsed once per email."""
    email: dict
    received: datetime | None
    dates: frozenset[str]
    last_date: date | None
    sender: str
    conversation: str
    corrects: bool          # the subject says a date changed
    corrects_thread: bool   # the subject or the English summary says so


def _notice(email: dict) -> _Notice:
    dates = deadline_dates(email.get("deadline", ""))
    try:
        last_date = date.fromisoformat(dates[-1]) if dates else None
    except ValueError:  # a date the model made up, such as 2026-02-30
        last_date = None
    corrects = is_correction_notice(email.get("subject", ""), email.get("subject_en", ""))
    return _Notice(
        email=email,
        received=_received(email.get("received_time", "")),
        dates=frozenset(dates),
        last_date=last_date,
        sender=_sender(email),
        conversation=str(email.get("conversation_id") or ""),
        corrects=corrects,
        corrects_thread=corrects or bool(_SUMMARY_SAYS_MOVED_RE.search(email.get("short_english_summary") or "")),
    )


def _updates(later: _Notice, earlier: _Notice) -> bool:
    if later.received is None or earlier.received is None or later.received <= earlier.received:
        return False
    if earlier.last_date is None or later.received.date() > earlier.last_date + timedelta(days=CORRECTION_GRACE_DAYS):
        return False
    if not later.dates - earlier.dates:
        return False
    if not (_is_cgu_sender(later.sender) or (later.sender and later.sender == earlier.sender)):
        return False

    if later.conversation and later.conversation == earlier.conversation:
        return later.corrects_thread
    if not later.corrects:
        return False
    # The model's English titles are short and alike, so they only decide when the original
    # subjects cannot.
    field = "subject" if _comparable(later.email.get("subject"), earlier.email.get("subject")) else "subject_en"
    return subject_similarity(later.email.get(field), earlier.email.get(field)) >= MIN_SUBJECT_SIMILARITY


def updates_earlier(later: dict, earlier: dict) -> bool:
    """Whether `later` changes the deadline of the notice in `earlier`."""
    return _updates(_notice(later), _notice(earlier))


def annotate_deadline_updates(emails: list[dict]) -> list[dict]:
    """Add deadline-tracking keys to each email dict (in place) and return the list.

    Keys added to every email:
      superseded_by:   ID of the newest later email that changes this email's deadline, or None
      latest_deadline: that newer email's deadline text ("" when not superseded)
      updates_ids:     IDs of earlier emails whose deadline this email changes
    """
    for email in emails:
        email["superseded_by"] = None
        email["latest_deadline"] = ""
        email["updates_ids"] = []

    notices = [n for n in map(_notice, emails) if n.dates and n.received]
    notices.sort(key=lambda n: (n.received, int(n.email.get("id", 0))))
    # Few emails correct anything, so comparing only against those keeps a large inbox fast.
    corrections = [n for n in notices if n.corrects_thread]
    current: dict[int, _Notice] = {}  # email ID -> the notice that holds its current date

    # Newest first: when a correction was itself corrected, its own answer is already known.
    for earlier in reversed(notices):
        direct = next((n for n in reversed(corrections) if _updates(n, earlier)), None)
        if direct is None:
            continue
        newest = current.get(int(direct.email["id"]), direct)
        if not newest.dates - earlier.dates:
            continue  # changed and then changed back: the first date holds again
        email_id = int(earlier.email["id"])
        current[email_id] = newest
        earlier.email["superseded_by"] = int(newest.email["id"])
        earlier.email["latest_deadline"] = newest.email.get("deadline", "")
        newest.email["updates_ids"].insert(0, email_id)  # back to oldest first

    return emails


def deadline_update_note(email: dict, sent_by_id: dict[int, dict]) -> str:
    """One English line for LLM context (Ask AI, Digest); empty when nothing changed.

    `sent_by_id` holds the emails in this same request. The citation check rejects an
    answer that cites any other ID, so a note must not name one.
    """
    notes = []
    newer_id = email.get("superseded_by")
    if newer_id:
        newer = f"Email #{newer_id}" if newer_id in sent_by_id else "A newer email"
        notes.append(
            f"OUTDATED: {newer} (received later) changed this deadline to "
            f"{email.get('latest_deadline') or 'a new date'}. Use the newer date."
        )
    for old_id in email.get("updates_ids") or []:
        old = sent_by_id.get(old_id)
        if old is None:
            notes.append("This email changes the deadline of an earlier notice that is not included here.")
            continue
        notes.append(
            f"This email updates Email #{old_id}: deadline changed from "
            f"{old.get('deadline') or 'unknown'} to {email.get('deadline') or 'unknown'}."
        )
    conflict = (email.get("deadline_conflict") or "").strip()
    if conflict and conflict.lower() not in {"none", "no", "not specified", "n/a"}:
        notes.append(f"Dates disagree inside this email: {conflict}")
    return " ".join(notes)

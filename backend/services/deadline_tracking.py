"""Deadline tracking across emails: find later notices that change an earlier deadline.

Universities often send a correction ("【更正】", "延長", "deadline extended") as a new
email instead of editing the old one. If the student only reads the first notice, they
act on a stale date. This module links each later notice to the earlier one it updates
and records which deadline is current.

It is deterministic (no LLM call, no quota): two emails are linked when

1. they are in the same Outlook conversation, or
2. the later one reads like a correction or update (keywords in the original or
   English subject) AND the two subjects describe the same notice (character
   bigram overlap after removing dates, bracket tags, semester boilerplate and
   correction words) AND they have the same email type (and the same sender when the
   type is "other").

A link only counts as a deadline change when the two emails name different dates.
Conflicts inside one email (body vs attachment) are reported by the summary model in
the "Deadline conflict" field instead; see SUMMARY_OUTPUT_CONTRACT.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

# Words that mark a notice as a correction, extension or update of an earlier one.
CORRECTION_KEYWORDS_ZH = (
    "更正", "修正", "勘誤", "延長", "延期", "展延", "順延", "變更", "異動", "調整",
    "補充", "重新公告", "再次公告", "最新",
)
CORRECTION_KEYWORDS_EN = (
    "correction", "corrected", "erratum", "update", "updated", "revised", "revision",
    "extended", "extension", "postponed", "rescheduled", "changed", "change of",
    "new deadline",
)
_EN_KEYWORD_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k in CORRECTION_KEYWORDS_EN) + r")\b", re.IGNORECASE)

_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")

# Parts of a subject that differ between an original notice and its correction even
# though both are about the same thing: dates, weekday marks, reply prefixes, tags.
_SUBJECT_NOISE = [
    re.compile(r"^\s*((fw|fwd|re|回覆|回复|轉寄|转寄)\s*[:：]\s*)+", re.IGNORECASE),
    re.compile(r"\d{2,4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日?"),        # 115年12月15日
    re.compile(r"\d{1,2}\s*月\s*\d{1,2}\s*日?"),                       # 12月15日
    re.compile(r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"),                      # 2026-12-15
    re.compile(r"\b\d{1,2}/\d{1,2}\b"),                                # 12/15
    re.compile(r"[（(]\s*[一二三四五六日天]\s*[)）]"),                  # （二）
    re.compile(r"\d{1,2}:\d{2}"),                                      # 17:00
    re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2}\b", re.IGNORECASE),
    # Academic-term boilerplate that almost every notice in a semester shares.
    re.compile(r"\d{2,3}\s*學年度"),
    re.compile(r"第\s*[\d一二]\s*學期"),
    re.compile(r"\b\d{2,3}-[12]\b"),
    re.compile(r"\b(spring|fall|autumn|winter|summer)\s+\d{4}\b|\bsemester\b", re.IGNORECASE),
]
# Generic announcement words: shared by unrelated notices, so they must not count as overlap.
_BOILERPLATE_ZH = ("公告", "通知", "敬請", "踴躍", "截止日", "截止", "期限", "即日起至", "即日起", "提醒")
_TAG_RE = re.compile(r"【[^】]*】|\[[^\]]*\]")
_KEEP_RE = re.compile(r"[\w㐀-鿿]+")

# Defaults tuned on the demo data and hand-made pairs in tests/test_deadline_tracking.py.
MIN_SUBJECT_SIMILARITY = 0.6
MIN_FINGERPRINT_SIZE = 4
MAX_LINK_GAP_DAYS = 180


def deadline_dates(deadline_text: str) -> list[str]:
    """Sorted unique YYYY-MM-DD dates in a summary's deadline field."""
    seen = {f"{y}-{m}-{d}" for y, m, d in _ISO_DATE_RE.findall(deadline_text or "")}
    return sorted(seen)


def is_correction_notice(*subjects: str) -> bool:
    """True when any of the given subjects (original or English) reads like an update."""
    for subject in subjects:
        text = subject or ""
        if any(keyword in text for keyword in CORRECTION_KEYWORDS_ZH):
            return True
        if _EN_KEYWORD_RE.search(text):
            return True
    return False


def subject_fingerprint(subject: str) -> frozenset[str]:
    """Character bigrams of a subject with dates, tags and correction words removed.

    Bigrams work for unsegmented Chinese and still match English word fragments, so
    the same notice in both languages compares fairly without a tokenizer.
    """
    text = _TAG_RE.sub(" ", subject or "")
    for pattern in _SUBJECT_NOISE:
        text = pattern.sub(" ", text)
    for keyword in CORRECTION_KEYWORDS_ZH + _BOILERPLATE_ZH:
        text = text.replace(keyword, " ")
    text = _EN_KEYWORD_RE.sub(" ", text)
    text = " ".join(_KEEP_RE.findall(text.casefold()))
    grams: set[str] = set()
    for chunk in text.split():
        if len(chunk) == 1:
            continue
        grams.update(chunk[i:i + 2] for i in range(len(chunk) - 1))
    return frozenset(grams)


def subject_similarity(a: str, b: str) -> float:
    """Overlap coefficient of two subject fingerprints (0..1)."""
    fa, fb = subject_fingerprint(a), subject_fingerprint(b)
    if len(fa) < MIN_FINGERPRINT_SIZE or len(fb) < MIN_FINGERPRINT_SIZE:
        return 0.0
    return len(fa & fb) / min(len(fa), len(fb))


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


def updates_earlier(later: dict, earlier: dict) -> bool:
    """Whether `later` is an update of the same notice as `earlier`."""
    t_later, t_earlier = _received(later.get("received_time", "")), _received(earlier.get("received_time", ""))
    if t_later is None or t_earlier is None or t_later <= t_earlier:
        return False
    if t_later - t_earlier > timedelta(days=MAX_LINK_GAP_DAYS):
        return False

    conversation = str(later.get("conversation_id") or "")
    if conversation and conversation == str(earlier.get("conversation_id") or ""):
        return True

    if not is_correction_notice(later.get("subject", ""), later.get("subject_en", "")):
        return False
    # Many offices send through one announcement address, so the sender alone proves
    # little. The notices must be the same kind, and from the same sender when the
    # type is unknown.
    type_later, type_earlier = later.get("email_type") or "other", earlier.get("email_type") or "other"
    if type_later != type_earlier:
        return False
    if type_later == "other" and not (_sender(later) and _sender(later) == _sender(earlier)):
        return False
    similarity = max(
        subject_similarity(later.get("subject", ""), earlier.get("subject", "")),
        subject_similarity(later.get("subject_en", ""), earlier.get("subject_en", "")),
    )
    return similarity >= MIN_SUBJECT_SIMILARITY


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

    dated = [e for e in emails if deadline_dates(e.get("deadline", ""))]
    # Oldest first, so the last matching update wins and chains resolve to the newest notice.
    dated.sort(key=lambda e: (_received(e.get("received_time", "")) or datetime.min, int(e.get("id", 0))))

    for i, earlier in enumerate(dated):
        old_dates = deadline_dates(earlier.get("deadline", ""))
        newest = None
        for later in dated[i + 1:]:
            if not updates_earlier(later, earlier):
                continue
            if deadline_dates(later.get("deadline", "")) == old_dates:
                continue  # a reminder or re-send with the same date is not a change
            newest = later
        if newest is not None:
            earlier["superseded_by"] = int(newest["id"])
            earlier["latest_deadline"] = newest.get("deadline", "")
            newest["updates_ids"].append(int(earlier["id"]))

    return emails


def deadline_update_note(email: dict, by_id: dict[int, dict]) -> str:
    """One English line for LLM context (Ask AI, Digest); empty when nothing changed."""
    notes = []
    newer_id = email.get("superseded_by")
    if newer_id:
        notes.append(
            f"OUTDATED: Email #{newer_id} (received later) changed this deadline to "
            f"{email.get('latest_deadline') or 'a new date'}. Use the newer date."
        )
    for old_id in email.get("updates_ids") or []:
        old = by_id.get(old_id, {})
        notes.append(
            f"This email updates Email #{old_id}: deadline changed from "
            f"{old.get('deadline') or 'unknown'} to {email.get('deadline') or 'unknown'}."
        )
    conflict = (email.get("deadline_conflict") or "").strip()
    if conflict and conflict.lower() not in {"none", "no", "not specified", "n/a"}:
        notes.append(f"Dates disagree inside this email: {conflict}")
    return " ".join(notes)

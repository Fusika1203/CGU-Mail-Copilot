"""Check the dates on a card against the original email, in plain code (CARD-1, CARD-2, light version).

The model writes the deadline; this module looks for the same date in the text the model was
given and keeps the sentence it stands in. No AI call, and only that sentence is stored, not
the email. One entry per date of the deadline field:

    {"date": "2026-12-15", "status": "verified", "source": "body", "quote": "申請至115年12月15日止"}

- ``verified``: the date is written in the subject, the body or the text of an attachment.
- ``image``: only the vision model's reading of a picture or scan gives it. That proves that the
  model agrees with itself, so the student should look at the original.
- ``not_found``: the date is in none of them.

"verified" says that the date is in the original, not that it is the right deadline. That is why
the card shows the sentence.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import date
from typing import Iterable, NamedTuple

from backend.deps import extract_field
from backend.services.retrieval import extract_date_signals

logger = logging.getLogger("cgu.deadline_check")

MAX_DATES = 6
QUOTE_MAX_CHARS = 160


class Source(NamedTuple):
    name: str  # "subject", "body" or the attachment's file name
    kind: str  # "text", or "image" when the vision model wrote it
    text: str


_ATTACHMENT_BREAK_RE = re.compile(r"\n\n-{80}\n\n")
_ATTACHMENT_HEAD_RE = re.compile(r"\AAttachment name: (?P<name>.*)\nAttachment type: (?P<type>.*)\n(?P<rest>[\s\S]*)\Z")
_PAGE_RE = re.compile(r"^\[Page \d+(?P<vision>, read from the page image by the vision model)?\]$", re.MULTILINE)
# A sentence that talks about a limit is the better quote when the date is written twice.
_CUE_RE = re.compile(r"截止|期限|止|前|逾期|延長|deadline|due|until|before|no later than|\bby\b", re.IGNORECASE)


def email_sources(email_context: str, attachment_context: str) -> list[Source]:
    """Split the two texts the summary was written from. The received time is left out on
    purpose: a wrong deadline equal to it must not count as found in the email."""
    head, _, body = email_context.partition("\nEmail body:\n")
    subject = re.search(r"^Subject: (.*)$", head, re.MULTILINE)
    sources = [Source("body", "text", body), Source("subject", "text", subject.group(1) if subject else "")]
    name, kind = "attachment", "text"
    for block in _ATTACHMENT_BREAK_RE.split(attachment_context):
        match = _ATTACHMENT_HEAD_RE.match(block.strip())
        if match:
            name, kind, block = match["name"], "image" if match["type"] == "image" else "text", match["rest"]
        # A PDF can mix text pages with pages read from their picture.
        start, page_kind = 0, kind
        for page in _PAGE_RE.finditer(block):
            sources.append(Source(name, page_kind, block[start:page.start()]))
            start, page_kind = page.end(), "image" if page["vision"] else kind
        sources.append(Source(name, page_kind, block[start:]))
    return [source for source in sources if source.text.strip()]


def received_date(email_context: str) -> date | None:
    match = re.search(r"^Received time: (\d{4}-\d{2}-\d{2})", email_context, re.MULTILINE)
    return date.fromisoformat(match.group(1)) if match else None


_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_TO = r"\s*(?:-|–|—|~|～|至|to|and|、)\s*"
# "Mar 18-21, 2027", "18-21 March 2027", "12月22~26日", "2027/04/22–24"
_RANGES = [
    (re.compile(rf"\b({_MONTH})\s+(\d{{1,2}}){_TO}(\d{{1,2}})(?!\d|:)(,?\s+\d{{4}}\b)?", re.IGNORECASE),
     lambda m: f"{m[1]} {m[2]}{m[4] or ''} to {m[1]} {m[3]}{m[4] or ''}", (2, 3)),
    (re.compile(rf"(?<![\d:/.-])(\d{{1,2}}){_TO}(\d{{1,2}})\s+({_MONTH})(\s+\d{{4}}\b)?", re.IGNORECASE),
     lambda m: f"{m[1]} {m[3]}{m[4] or ''} to {m[2]} {m[3]}{m[4] or ''}", (1, 2)),
    (re.compile(rf"(?<!\d)((?:\d{{2,4}}年)?\d{{1,2}}月)(\d{{1,2}})日?{_TO}(\d{{1,2}})日"),
     lambda m: f"{m[1]}{m[2]}日 {m[1]}{m[3]}日", (2, 3)),
    (re.compile(rf"(?<![\d/])((?:\d{{4}}/)?\d{{1,2}}/)(\d{{1,2}}){_TO}(\d{{1,2}})(?![\d/:.月年時點])"),
     lambda m: f"{m[1]}{m[2]} {m[1]}{m[3]}", (2, 3)),
]


def _write_out_ranges(text: str) -> str:
    """"Mar 18-21, 2027" says two dates; the date reader needs both in full."""
    for pattern, full, (first, last) in _RANGES:
        text = pattern.sub(lambda m: full(m) if int(m[first]) < int(m[last]) <= 31 else m[0], text)
    return text


def _readable_dates(text: str) -> str:
    """Write dates the way the date reader expects them in a Taiwanese notice."""
    # "115 年 12 月 15 日", also when a PDF breaks the line inside the date.
    text = re.sub(r"(?<=\d)\s+(?=[年月日])|(?<=[年月])\s+(?=\d)", "", text)
    text = _write_out_ranges(text)

    # 12/10 is 10 December here. The search reads it as 12 October, as Vietnamese students write it.
    def month_first(match: re.Match) -> str:
        month, day = int(match.group(1)), int(match.group(2))
        return f"{month}月{day}日" if 1 <= month <= 12 and 1 <= day <= 31 else match.group(0)

    return re.sub(r"(?<![\d/.])(\d{1,2})/(\d{1,2})(?![\d/])", month_first, text)


def _has_date(text: str, target: date, with_year: bool) -> bool:
    readable = _readable_dates(text)
    if with_year:
        return target.isoformat() in extract_date_signals.__wrapped__(readable).full_dates
    # "10-12" without a year is more often a time or a count than a date.
    signals = extract_date_signals.__wrapped__(re.sub(r"(?<=\d)-(?=\d)", " ", readable))
    # A year that is written and differs is another date.
    other_years = {value for value in signals.full_dates if value[5:] == target.isoformat()[5:]}
    return not other_years and target.strftime("%m-%d") in signals.month_days


def _shorten(sentence: str, target: date, with_year: bool) -> str:
    """Cut a long sentence (a table row, a PDF without line breaks) around the date."""
    if len(sentence) <= QUOTE_MAX_CHARS:
        return sentence

    def edge(position: int, step: int) -> int:
        """Never cut inside a date: "12月1" is not what "12月15日" says."""
        while 0 < position < len(sentence) and sentence[position - 1 if step < 0 else position] in "0123456789年月日/-.":
            position += step
        return position

    # Halving, because one row can hold 12,000 characters. `end` and `start` always keep the date.
    low, end = 0, len(sentence)
    while end - low > 1:
        middle = (low + end) // 2
        cut = edge(middle, 1)
        if cut < end and _has_date(sentence[:cut], target, with_year):
            end = cut
        else:
            low = middle
    start, high = 0, end
    while high - start > 1:
        middle = (start + high) // 2
        cut = edge(middle, -1)
        if cut > start and _has_date(sentence[cut:end], target, with_year):
            start = cut
        else:
            high = middle
    # What the date is about mostly stands before it.
    spare = max(0, QUOTE_MAX_CHARS - (end - start))
    left = min(start, edge(max(0, start - spare * 2 // 3), 1))
    right = max(end, edge(min(len(sentence), end + spare // 3), -1))
    if not _has_date(sentence[left:right], target, with_year):
        left, right = start, end
    return ("…" if left else "") + sentence[left:right].strip() + ("…" if right < len(sentence) else "")


def _find(target: date, sources: Iterable[Source], received: date | None) -> tuple[Source, str] | None:
    """The best sentence that gives the date: one about a limit, then one with the year."""
    # Without a year, the date must be near the email: 12/15 in a 2024 email is not 2026.
    near = received is not None and -31 <= (target - received).days <= 330
    best: tuple[tuple[int, int], Source, str] | None = None
    for source in sources:
        # Join a date broken over two lines first, so the split below cannot separate it.
        text = re.sub(r"(?<=\d)\s*\n\s*(?=[年月日])|(?<=[年月])\s*\n\s*(?=\d)", "", source.text)
        for sentence in re.split(r"\n|(?<=[。！？；])", text):
            sentence = sentence.strip()
            if not re.search(r"\d|[一二三四五六七八九十]月", sentence):
                continue
            with_year = _has_date(sentence, target, True)
            if not with_year and not (near and _has_date(sentence, target, False)):
                continue
            rank = (int(bool(_CUE_RE.search(sentence))), int(with_year))
            if best is None or rank > best[0]:
                best = (rank, source, _shorten(sentence, target, with_year))
    return (best[1], best[2]) if best else None


def check_deadline(summary: str, sources: list[Source], received: date | None) -> list[dict]:
    """One entry for each date in the summary's deadline field; [] when it gives none."""
    values = sorted(extract_date_signals(extract_field(summary, "Deadline or important date")).full_dates)
    entries = []
    for value in values[:MAX_DATES]:
        target = date.fromisoformat(value)
        found = _find(target, [s for s in sources if s.kind == "text"], received)
        if found:
            entries.append({"date": value, "status": "verified", "source": found[0].name, "quote": found[1]})
            continue
        # The vision model's words are not a quote of the original, so they are not kept.
        seen = _find(target, [s for s in sources if s.kind == "image"], received)
        entries.append({"date": value, "status": "image" if seen else "not_found",
                        "source": seen[0].name if seen else "", "quote": ""})
    return entries


def check_summary(summary: str, email_context: str, attachment_context: str) -> str | None:
    """The check as stored in ``processed_emails.deadline_check``. A failure never loses the summary."""
    try:
        entries = check_deadline(summary, email_sources(email_context, attachment_context), received_date(email_context))
        return json.dumps(entries, ensure_ascii=False)
    except Exception as error:  # the check is an extra; type only, never email text
        logger.warning("deadline_check_failed error=%s", type(error).__name__)
        return None

"""Fetch mail on macOS through Apple Mail, shaped like Outlook MailItems.

New Outlook for Mac does not support AppleScript, but Apple Mail does and can sign in to
the CGU Microsoft 365 mailbox itself. Each message's raw RFC 822 source is wrapped in
MimeMailItem, which exposes the Outlook attributes the rest of the pipeline reads
(Subject, SenderName, HTMLBody, Attachments, ...), so db_writer and email_processor
run unchanged on both platforms.
"""
from __future__ import annotations

import base64
import binascii
import email
import json
import subprocess
from datetime import timezone
from email import policy
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from pathlib import Path

# Newest `limit` messages from the Inbox of the first account with an address at `domain`.
_JXA_LATEST_SOURCES = r"""
function run(argv) {
  const limit = parseInt(argv[0], 10);
  const domain = argv[1].toLowerCase();
  const atDomain = e => { e = e.toLowerCase(); return e.endsWith('@' + domain) || e.endsWith('.' + domain); };
  const Mail = Application('Mail');
  const account = Mail.accounts().find(a => a.emailAddresses().some(atDomain));
  if (!account) throw new Error('No Apple Mail account with an address at ' + domain +
    '. Add it in System Settings > Internet Accounts > Microsoft Exchange.');
  const inbox = account.mailboxes().find(m => m.name().toLowerCase() === 'inbox');
  if (!inbox) throw new Error('No Inbox in Apple Mail account ' + account.name());
  const dates = inbox.messages.dateReceived();
  const newest = dates.map((d, i) => [d.getTime(), i]).sort((a, b) => b[0] - a[0]).slice(0, limit);
  return JSON.stringify(newest.map(([, i]) => inbox.messages[i].source() || ''));
}
"""


class _Attachment:
    def __init__(self, part: EmailMessage):
        self._part = part
        self.FileName = part.get_filename()

    def SaveAsFile(self, path: str) -> None:
        Path(path).write_bytes(self._part.get_payload(decode=True) or b"")


class _Attachments(list):
    """List with Outlook's collection API: .Count and 1-based .Item(i)."""

    @property
    def Count(self) -> int:
        return len(self)

    def Item(self, index: int) -> _Attachment:
        return self[index - 1]


def _conversation_id(thread_index: str | None) -> str:
    """Conversation GUID from the Exchange Thread-Index header (bytes 6-21 of its 22-byte
    header block), which a forward or reply keeps. Without it, forward dedup is skipped,
    the same as an Outlook item with no ConversationID."""
    try:
        header = base64.b64decode(str(thread_index or ""), validate=False)
    except (binascii.Error, ValueError):
        return ""
    return header[6:22].hex().upper() if len(header) >= 22 else ""


def _received_time(msg: EmailMessage) -> str:
    # ponytail: Date header (sent time), not Apple Mail's received time; off by seconds to minutes.
    try:
        dt = parsedate_to_datetime(str(msg["Date"]))
    except (TypeError, ValueError):
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return str(dt.astimezone(timezone.utc))


def _body(msg: EmailMessage, subtype: str) -> str:
    part = msg.get_body(preferencelist=(subtype,))
    if part is None:
        return ""
    try:
        return part.get_content()
    except (LookupError, UnicodeError):  # unknown or mislabeled charset
        return (part.get_payload(decode=True) or b"").decode("utf-8", "replace")


class MimeMailItem:
    """A raw RFC 822 email with the Outlook MailItem attributes the pipeline reads."""

    def __init__(self, raw: str | bytes):
        parse = email.message_from_bytes if isinstance(raw, bytes) else email.message_from_string
        msg: EmailMessage = parse(raw, policy=policy.default)
        sender = (getattr(msg["From"], "addresses", None) or [None])[0]

        self.Subject = str(msg["Subject"] or "")
        self.SenderName = sender.display_name if sender else ""
        self.SenderEmailAddress = sender.addr_spec if sender else ""
        self.ReceivedTime = _received_time(msg)
        # Same value Outlook reports as the Internet Message ID, so message_uid matches across OSes.
        self.EntryID = str(msg["Message-ID"] or "").strip()
        self.ConversationID = _conversation_id(msg["Thread-Index"])
        self.HTMLBody = _body(msg, "html")
        self.Body = _body(msg, "plain")
        # Every named leaf part, inline images included, like Outlook's Attachments.
        self.Attachments = _Attachments(
            _Attachment(part) for part in msg.walk() if not part.is_multipart() and part.get_filename()
        )


def get_latest_apple_mail_items(limit: int = 10, domain: str = "cgu.edu.tw") -> list[MimeMailItem]:
    """Return the newest Inbox messages of the Apple Mail account at `domain`, newest first."""
    result = subprocess.run(
        ["osascript", "-l", "JavaScript", "-e", _JXA_LATEST_SOURCES, str(limit), domain],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "osascript failed")
    return [MimeMailItem(raw) for raw in json.loads(result.stdout) if raw]

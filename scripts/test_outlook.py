from __future__ import annotations

import html
from datetime import datetime

import win32com.client


def clean_text(value: str | None, max_length: int = 500) -> str:
    """Clean and shorten text for terminal preview."""
    if not value:
        return ""

    value = html.unescape(str(value))
    value = value.replace("\r", " ").replace("\n", " ")
    value = " ".join(value.split())

    if len(value) > max_length:
        return value[:max_length] + "..."

    return value


def get_inbox_messages(limit: int = 5):
    """Read the latest messages from the default Outlook Inbox."""
    outlook = win32com.client.Dispatch("Outlook.Application")
    namespace = outlook.GetNamespace("MAPI")

    inbox = namespace.GetDefaultFolder(6)  # 6 = olFolderInbox
    messages = inbox.Items

    # Sort newest first.
    messages.Sort("[ReceivedTime]", True)

    results = []

    count = min(limit, messages.Count)

    for index in range(1, count + 1):
        item = messages.Item(index)

        # 43 = olMail. Skip calendar invites or other item types.
        if getattr(item, "Class", None) != 43:
            continue

        results.append(
            {
                "subject": clean_text(getattr(item, "Subject", "")),
                "sender_name": clean_text(getattr(item, "SenderName", "")),
                "sender_email": clean_text(getattr(item, "SenderEmailAddress", "")),
                "received_time": str(getattr(item, "ReceivedTime", "")),
                "has_attachments": getattr(item, "Attachments", None).Count > 0,
                "body_preview": clean_text(getattr(item, "Body", ""), max_length=300),
            }
        )

    return results


def main() -> None:
    """Test whether Python can read local Outlook Inbox messages."""
    print("=== Testing local Outlook access ===")
    print(f"Run time: {datetime.now().isoformat(timespec='seconds')}")

    messages = get_inbox_messages(limit=5)

    if not messages:
        print("No email messages were found.")
        return

    print(f"Found {len(messages)} email messages.\n")

    for idx, message in enumerate(messages, start=1):
        print(f"--- Email {idx} ---")
        print(f"Subject: {message['subject']}")
        print(f"From: {message['sender_name']} <{message['sender_email']}>")
        print(f"Received: {message['received_time']}")
        print(f"Has attachments: {message['has_attachments']}")
        print(f"Preview: {message['body_preview']}")
        print()


if __name__ == "__main__":
    main()
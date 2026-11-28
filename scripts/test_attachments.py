from __future__ import annotations

import html
import os
import re
from datetime import datetime
from pathlib import Path

import win32com.client
from docx import Document
from pypdf import PdfReader


PROJECT_DIR = Path(__file__).resolve().parent
ATTACHMENT_DIR = PROJECT_DIR / "data" / "attachments"


def clean_text(value: str | None, max_length: int | None = None) -> str:
    """Clean text for terminal display and processing."""
    if not value:
        return ""

    text = html.unescape(str(value))
    text = text.replace("\r", "\n")
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()

    if max_length is not None and len(text) > max_length:
        return text[:max_length] + "\n\n[Content truncated.]"

    return text


def safe_filename(filename: str) -> str:
    """Create a Windows-safe filename."""
    filename = str(filename).strip()
    filename = re.sub(r'[<>:"/\\|?*]', "_", filename)
    filename = re.sub(r"\s+", " ", filename)

    if not filename:
        filename = "attachment"

    return filename


def get_latest_inbox_mail_items(limit: int = 10):
    """Return the latest Outlook mail items from the default Inbox."""
    outlook = win32com.client.Dispatch("Outlook.Application")
    namespace = outlook.GetNamespace("MAPI")

    inbox = namespace.GetDefaultFolder(6)  # 6 = olFolderInbox
    messages = inbox.Items
    messages.Sort("[ReceivedTime]", True)

    mail_items = []
    current_index = 1

    while len(mail_items) < limit and current_index <= messages.Count:
        item = messages.Item(current_index)
        current_index += 1

        # 43 = olMail. Skip calendar invites, tasks, meeting responses, etc.
        if getattr(item, "Class", None) != 43:
            continue

        mail_items.append(item)

    return mail_items


def print_email_menu(mail_items) -> None:
    """Print a short menu of available emails."""
    print("\n=== Latest Outlook emails ===")

    for index, item in enumerate(mail_items, start=1):
        subject = clean_text(getattr(item, "Subject", ""), max_length=120)
        sender_name = clean_text(getattr(item, "SenderName", ""), max_length=80)
        received_time = str(getattr(item, "ReceivedTime", ""))
        attachment_count = getattr(item, "Attachments", None).Count

        print(f"{index}. {subject}")
        print(f"   From: {sender_name}")
        print(f"   Received: {received_time}")
        print(f"   Attachment count: {attachment_count}")
        print()


def build_email_folder_name(item) -> str:
    """Build a local folder name for one email's attachments."""
    received_time = getattr(item, "ReceivedTime", None)
    subject = clean_text(getattr(item, "Subject", ""), max_length=80)

    if received_time:
        # Outlook COM datetime is usually convertible to string.
        timestamp = str(received_time).replace(":", "-").replace("/", "-")
    else:
        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

    folder_name = safe_filename(f"{timestamp}_{subject}")
    return folder_name[:150]


def save_attachments(item) -> list[Path]:
    """Save all attachments from one Outlook email to a local folder."""
    attachments = getattr(item, "Attachments", None)

    if not attachments or attachments.Count == 0:
        return []

    email_folder = ATTACHMENT_DIR / build_email_folder_name(item)
    email_folder.mkdir(parents=True, exist_ok=True)

    saved_paths: list[Path] = []

    for index in range(1, attachments.Count + 1):
        attachment = attachments.Item(index)
        filename = safe_filename(attachment.FileName)
        save_path = email_folder / filename

        # Avoid overwriting duplicate attachment names.
        if save_path.exists():
            stem = save_path.stem
            suffix = save_path.suffix
            save_path = email_folder / f"{stem}_{index}{suffix}"

        attachment.SaveAsFile(str(save_path))
        saved_paths.append(save_path)

    return saved_paths


def extract_text_from_pdf(path: Path, max_pages: int = 10) -> str:
    """Extract text from a PDF file."""
    reader = PdfReader(str(path))
    text_parts = []

    for page_index, page in enumerate(reader.pages[:max_pages], start=1):
        page_text = page.extract_text() or ""
        page_text = page_text.strip()

        if page_text:
            text_parts.append(f"[Page {page_index}]\n{page_text}")

    text = "\n\n".join(text_parts)

    if not text.strip():
        return "[No readable text extracted. This may be a scanned PDF or image-based poster.]"

    return clean_text(text, max_length=8000)


def extract_text_from_docx(path: Path) -> str:
    """Extract text from a DOCX file."""
    doc = Document(str(path))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    text = "\n".join(paragraphs)

    if not text.strip():
        return "[No readable text extracted from DOCX.]"

    return clean_text(text, max_length=8000)


def extract_text_from_txt(path: Path) -> str:
    """Extract text from a TXT file."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        text = path.read_text(encoding="big5", errors="ignore")

    return clean_text(text, max_length=8000)


def extract_text_from_attachment(path: Path) -> str:
    """Extract text from a supported attachment type."""
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return extract_text_from_pdf(path)

    if suffix == ".docx":
        return extract_text_from_docx(path)

    if suffix in [".txt", ".csv"]:
        return extract_text_from_txt(path)

    return f"[Unsupported attachment type: {suffix}]"


def main() -> None:
    """Select one Outlook email, save attachments, and extract readable text."""
    print("=== CGU Mail Copilot: Step 4 ===")
    print(f"Run time: {datetime.now().isoformat(timespec='seconds')}")
    print(f"Attachment directory: {ATTACHMENT_DIR}")

    mail_items = get_latest_inbox_mail_items(limit=10)

    if not mail_items:
        print("No Outlook mail items were found.")
        return

    print_email_menu(mail_items)

    selected = input("Select one email number to process attachments, or press Enter for email 1: ").strip()

    if not selected:
        selected_index = 1
    else:
        selected_index = int(selected)

    if selected_index < 1 or selected_index > len(mail_items):
        raise ValueError(f"Invalid selection: {selected_index}")

    selected_item = mail_items[selected_index - 1]

    print("\n=== Saving attachments ===")
    saved_paths = save_attachments(selected_item)

    if not saved_paths:
        print("This email has no attachments.")
        return

    print(f"Saved {len(saved_paths)} attachment(s):")
    for path in saved_paths:
        print(f"- {path}")

    print("\n=== Extracting attachment text ===")

    for path in saved_paths:
        print("\n" + "=" * 80)
        print(f"Attachment: {path.name}")
        print(f"File type: {path.suffix.lower()}")
        print("-" * 80)

        extracted_text = extract_text_from_attachment(path)
        print(extracted_text[:3000])

        if len(extracted_text) > 3000:
            print("\n[Preview truncated in terminal. Full extracted text was longer.]")


if __name__ == "__main__":
    main()
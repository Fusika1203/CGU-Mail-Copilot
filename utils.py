from __future__ import annotations

import html
import os
import re
import warnings
from pathlib import Path

import httpx
from dotenv import dotenv_values
from openai import OpenAI



def load_env_file(path) -> None:
    """Load .env so it wins over values inherited from the shell, skipping blank entries.

    .env is the single source of truth, but a blank line such as ``CGU_API_KEY=`` must
    not wipe a value set on purpose in the shell (e.g. the dummy key the tests use).
    """
    for key, value in dotenv_values(path).items():
        if value:
            os.environ[key] = value

def write_env_value(path, key: str, value: str, template=None) -> None:
    """Set ``KEY=value`` in a .env file and keep every other line as it was.

    A missing file starts as a copy of ``template`` (.env.example). Duplicate lines for
    the key are dropped. The caller must validate ``value``: a newline would add a variable.
    """
    path = Path(path)
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
    elif template is not None and Path(template).exists():
        lines = Path(template).read_text(encoding="utf-8").splitlines()
    else:
        lines = []
    is_key = re.compile(rf"^\s*(?:export\s+)?{re.escape(key)}\s*=")
    out: list[str] = []
    written = False
    for line in lines:
        if is_key.match(line):
            if not written:
                out.append(f"{key}={value}")
                written = True
            continue
        out.append(line)
    if not written:
        out.append(f"{key}={value}")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def create_cgu_client(api_key: str, base_url: str) -> OpenAI:
    """
    Create an OpenAI client pointed at the CGU AIR API.

    If CGU_VERIFY_SSL=false is set in .env, SSL certificate verification is
    disabled. Use this when the CGU server certificate is not trusted by the
    local machine (common off-campus or without CGU VPN).
    """
    verify_ssl = os.getenv("CGU_VERIFY_SSL", "true").lower() != "false"

    if not verify_ssl:
        warnings.filterwarnings("ignore", message="Unverified HTTPS request")
        return OpenAI(
            api_key=api_key,
            base_url=base_url,
            http_client=httpx.Client(verify=False),
        )

    return OpenAI(api_key=api_key, base_url=base_url)


def clean_text(value: str | None, max_length: int | None = None) -> str:
    """Clean text for terminal display and LLM input."""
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
        filename = "file"

    return filename


def contains_chinese(text: str) -> bool:
    """Detect whether the text likely contains Chinese characters."""
    return bool(re.search(r"[一-鿿]", text))


def get_attachment_names(item) -> list[str]:
    """Return attachment file names from an Outlook mail item."""
    attachments = getattr(item, "Attachments", None)

    if not attachments or attachments.Count == 0:
        return []

    names = []

    for index in range(1, attachments.Count + 1):
        attachment = attachments.Item(index)
        names.append(str(attachment.FileName))

    return names


def get_latest_inbox_mail_items(limit: int = 10):
    """Return the latest Outlook mail items from the default Inbox."""
    # Imported here so the rest of the pipeline also loads on macOS/Linux (no Outlook there).
    import win32com.client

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
    """Print a short menu of recent Outlook emails."""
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


_COMPAT_CJK: dict[int, str] | None = None


def fold_compat_cjk(text: str) -> str:
    """Turn Kangxi radicals and CJK compatibility ideographs into the usual characters.

    Many Taiwanese PDFs store 日 and 月 as the look-alike radicals ⽇ (U+2F47) and ⽉ (U+2F49),
    so "12⽉15⽇" is not the date "12月15日" for a search or a date check. One PDF in five
    in a CGU inbox had them.
    """
    global _COMPAT_CJK
    if _COMPAT_CJK is None:
        import unicodedata

        table = {}
        for start, end in ((0x2E80, 0x2FDF), (0xF900, 0xFAFF)):
            for code in range(start, end + 1):
                folded = unicodedata.normalize("NFKC", chr(code))
                if folded != chr(code) and len(folded) == 1:
                    table[code] = folded
        # Radical look-alikes that NFKC leaves alone; ⺠ turns up in 民國 dates.
        table.update({0x2EA0: "民", 0x2EC4: "西", 0x2ED1: "長", 0x2ED8: "青", 0x2EDD: "食"})
        _COMPAT_CJK = table
    return text.translate(_COMPAT_CJK)

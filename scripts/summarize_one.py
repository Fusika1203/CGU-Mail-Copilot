"""Summarize one recent Outlook email with the real pipeline, without saving it.

Uses the same prompt, settings (data/settings.json) and attachment handling as the
Fetch tab, so it is the quickest way to check a prompt change on a real email.
Windows + Outlook only. Run from the project root:

    python scripts/summarize_one.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from db_writer import summarize_selected_email  # noqa: E402  (loads .env, needs CGU_API_KEY)
from backend.services.model_routing import model_for  # noqa: E402
from utils import get_latest_inbox_mail_items, print_email_menu  # noqa: E402


def main() -> None:
    print(f"Summary model: {model_for('summary')} · Vision model: {model_for('vision')}")
    mail_items = get_latest_inbox_mail_items(limit=10)
    if not mail_items:
        print("No Outlook mail items were found.")
        return

    print_email_menu(mail_items)
    selected = input("Email number to summarize (Enter = 1): ").strip() or "1"
    index = int(selected)
    if not 1 <= index <= len(mail_items):
        raise ValueError(f"Invalid selection: {index}")

    summary = summarize_selected_email(mail_items[index - 1])
    print("\n=== Summary (not saved to the database) ===")
    print(summary)


if __name__ == "__main__":
    main()

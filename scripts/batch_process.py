from __future__ import annotations

import os
import sys
import pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import requests
from datetime import datetime
from dotenv import load_dotenv

from email_processor import (
    clean_text,
    get_latest_inbox_mail_items,
    print_email_menu,
)

from db_writer import (
    DB_PATH,
    get_attachment_names,
    get_existing_summary,
    get_message_uid,
    init_database,
    print_database_stats,
    save_summary_record,
    summarize_and_check,
)


load_dotenv()

CGU_API_KEY = os.getenv("CGU_API_KEY")
CGU_BASE_URL = os.getenv("CGU_BASE_URL", "https://air.cgu.edu.tw/mercuryapi/v1")


def check_cgu_usage() -> None:
    """Print current CGU AIR API usage if the usage endpoint is available."""
    if not CGU_API_KEY:
        print("CGU_API_KEY is missing. Usage check skipped.")
        return

    try:
        response = requests.get(
            f"{CGU_BASE_URL}/me/usage",
            headers={"Authorization": f"Bearer {CGU_API_KEY}"},
            timeout=30,
        )

        if not response.ok:
            print(f"Usage check failed: {response.status_code}")
            print(response.text[:500])
            return

        data = response.json()

        print("\n=== CGU AIR usage snapshot ===")
        print(data)

    except Exception as error:
        print(f"Usage check failed: {error}")


def get_email_preview(item) -> dict:
    """Build a safe preview dictionary for one Outlook email."""
    subject = clean_text(getattr(item, "Subject", ""), max_length=120)
    sender_name = clean_text(getattr(item, "SenderName", ""), max_length=80)
    sender_email = clean_text(getattr(item, "SenderEmailAddress", ""), max_length=100)
    received_time = str(getattr(item, "ReceivedTime", ""))
    body_preview = clean_text(getattr(item, "Body", ""), max_length=250)
    attachment_names = get_attachment_names(item)

    return {
        "subject": subject,
        "sender_name": sender_name,
        "sender_email": sender_email,
        "received_time": received_time,
        "has_attachments": bool(attachment_names),
        "attachment_names": attachment_names,
        "body_preview": body_preview,
    }


def collect_new_email_candidates(scan_limit: int = 20) -> list:
    """
    Collect recent Outlook emails that have not been processed yet.

    Emails already found in SQLite will be skipped.
    """
    mail_items = get_latest_inbox_mail_items(limit=scan_limit)

    candidates = []

    for item in mail_items:
        message_uid = get_message_uid(item)

        if not message_uid:
            continue

        existing_record = get_existing_summary(message_uid)

        if existing_record:
            continue

        candidates.append(item)

    return candidates


def print_candidate_menu(candidates: list) -> None:
    """Print new email candidates for batch processing."""
    print("\n=== New email candidates not yet saved in SQLite ===")

    if not candidates:
        print("No new email candidates found.")
        return

    for index, item in enumerate(candidates, start=1):
        preview = get_email_preview(item)

        print(f"{index}. {preview['subject']}")
        print(f"   From: {preview['sender_name']} <{preview['sender_email']}>")
        print(f"   Received: {preview['received_time']}")
        print(f"   Has attachments: {preview['has_attachments']}")

        if preview["attachment_names"]:
            print("   Attachments:")
            for name in preview["attachment_names"]:
                print(f"   - {name}")

        print(f"   Preview: {preview['body_preview']}")
        print()


def ask_processing_limit(max_available: int) -> int:
    """Ask the user how many new emails to process."""
    if max_available <= 0:
        return 0

    print("Safety recommendation:")
    print("- Start with 1 to 3 emails while testing.")
    print("- Image-based PDF attachments may require an extra vision API call.")
    print("- Cached emails will not be processed again.\n")

    raw_value = input(
        f"How many new emails do you want to process now? "
        f"Enter 0 to cancel. Max available: {max_available}. Default: 3: "
    ).strip()

    if not raw_value:
        limit = min(3, max_available)
    else:
        limit = int(raw_value)

    if limit < 0:
        limit = 0

    if limit > max_available:
        limit = max_available

    return limit


def confirm_batch_run(limit: int) -> bool:
    """Ask for final confirmation before spending CGU API quota."""
    if limit <= 0:
        return False

    answer = input(
        f"\nThis will process {limit} new email(s) and may call CGU AIR API. Continue? [y/N]: "
    ).strip().lower()

    return answer == "y"


def process_batch(candidates: list, limit: int) -> None:
    """Summarize and save multiple new email candidates."""
    selected_items = candidates[:limit]

    success_count = 0
    failure_count = 0

    for batch_index, item in enumerate(selected_items, start=1):
        preview = get_email_preview(item)
        message_uid = get_message_uid(item)

        print("\n" + "=" * 90)
        print(f"Processing email {batch_index}/{limit}")
        print(f"Subject: {preview['subject']}")
        print(f"From: {preview['sender_name']} <{preview['sender_email']}>")
        print("=" * 90)

        if get_existing_summary(message_uid):
            print("Skipped: this email was already processed.")
            continue

        try:
            final_summary, deadline_check = summarize_and_check(item)

            print("\n=== Final email summary ===")
            print(final_summary)

            save_summary_record(item, message_uid, final_summary, deadline_check)

            print("\nSaved to SQLite.")
            success_count += 1

        except Exception as error:
            print("\nFailed to process this email.")
            print(f"Error: {error}")
            failure_count += 1

    print("\n=== Batch processing completed ===")
    print(f"Successful: {success_count}")
    print(f"Failed: {failure_count}")
    print(f"Database path: {DB_PATH}")


def main() -> None:
    """Batch process recent Outlook emails safely with SQLite caching."""
    print("=== CGU Mail Copilot: Step 7 ===")
    print(f"Run time: {datetime.now().isoformat(timespec='seconds')}")

    init_database()
    print_database_stats()

    check_cgu_usage()

    print("\n=== Scanning recent Outlook emails ===")
    scan_limit_input = input("How many recent emails should be scanned? Default: 20: ").strip()

    if not scan_limit_input:
        scan_limit = 20
    else:
        scan_limit = int(scan_limit_input)

    candidates = collect_new_email_candidates(scan_limit=scan_limit)

    print_candidate_menu(candidates)

    if not candidates:
        print("\nNo new emails to process.")
        return

    process_limit = ask_processing_limit(max_available=len(candidates))

    if process_limit <= 0:
        print("Batch processing cancelled.")
        return

    if not confirm_batch_run(process_limit):
        print("Batch processing cancelled.")
        return

    check_cgu_usage()

    process_batch(candidates, process_limit)

    check_cgu_usage()

    print_database_stats()


if __name__ == "__main__":
    main()
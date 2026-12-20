"""POST /api/fetch — scan Outlook (Windows) or Apple Mail (macOS), summarize new emails, stream SSE progress."""
from __future__ import annotations

import asyncio
import json
import logging
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from backend.deps import NO_KEY_MESSAGE, PROJECT_DIR, cgu_api_key
from backend.schemas import FetchRequest
from backend.services.settings_store import load_settings

router = APIRouter(prefix="/api/fetch", tags=["fetch"])
logger = logging.getLogger("cgu.fetch")

# One fetch at a time: a manual fetch and an auto-fetch over the same inbox would both
# see an email as new and summarize it twice.
_FETCH_LOCK = threading.Lock()

# Last automatic run, for the Fetch page: {"at": ISO time, "result": final message}.
AUTO_FETCH_LAST: dict[str, str] = {}
AUTO_FETCH_CHECK_SECONDS = 60

_CGU_KEYWORDS = ["cgu.edu.tw", "chang gung", "長庚", "cgu"]


def _is_cgu_email(item) -> bool:
    text = " ".join([
        str(getattr(item, "Subject", "")),
        str(getattr(item, "SenderName", "")),
        str(getattr(item, "SenderEmailAddress", "")),
    ]).lower()
    return any(k in text for k in _CGU_KEYWORDS)


def _sync_fetch(req: FetchRequest, loop: asyncio.AbstractEventLoop, queue: "asyncio.Queue[dict | None]"):
    """Run one fetch, or report that another one is still running."""
    if not _FETCH_LOCK.acquire(blocking=False):
        for event in (
            {"type": "error", "message": "Another fetch is already running. Try again when it finishes.", "progress": None},
            {"type": "done", "message": "Fetch skipped: another fetch is running.", "progress": 100},
            None,
        ):
            loop.call_soon_threadsafe(queue.put_nowait, event)
        return
    try:
        _fetch_new_mail(req, loop, queue)
    finally:
        _FETCH_LOCK.release()


def _fetch_new_mail(req: FetchRequest, loop: asyncio.AbstractEventLoop, queue: "asyncio.Queue[dict | None]"):
    """
    Runs in a dedicated thread (with COM initialized on Windows).
    Emits FetchLogEvent dicts into the async queue; puts None as the sentinel when done.
    """
    on_windows = sys.platform == "win32"

    def emit(type_: str, message: str, progress: int | None = None) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, {"type": type_, "message": message, "progress": progress})

    if not cgu_api_key():
        # Every summary would fail with a connection error that does not say why.
        emit("error", NO_KEY_MESSAGE)
        emit("done", "Fetch stopped: add your CGU AIR key first.", 100)
        loop.call_soon_threadsafe(queue.put_nowait, None)
        return

    if on_windows:
        import pythoncom

        pythoncom.CoInitialize()
    try:
        # Make project root importable (email_processor/db_writer/utils live there)
        root = str(PROJECT_DIR)
        if root not in sys.path:
            sys.path.insert(0, root)

        from db_writer import (
            backfill_conversation_id,
            build_duplicate_key,
            find_conversation_duplicate,
            get_conversation_id,
            get_existing_summary,
            get_message_uid,
            init_database,
            save_summary_record,
            summarize_and_check,
        )
        from utils import clean_text, get_attachment_names

        source, get_mail_items = _mail_source()

        import email_processor

        # Which models this run uses (Settings > Connection > AI models).
        from backend.services.model_routing import model_for
        emit("log", f"Models: summary={model_for('summary')}, pictures={model_for('vision')}")

        emit("log", "Initializing database...")
        init_database()

        emit("log", f"Scanning last {req.scan_limit} emails from {source} Inbox...")
        try:
            all_items = get_mail_items(limit=req.scan_limit)
        except Exception as exc:
            emit("error", f"Cannot access {source}: {exc}")
            emit("done", f"Fetch stopped: could not access {source}.", 100)
            return

        newest = max((str(getattr(i, "ReceivedTime", "") or "")[:16] for i in all_items), default="")
        emit("log", f"Found {len(all_items)} mail item(s) in scan window, the newest from {newest or 'an unknown time'}.")

        if req.cgu_only:
            items = [i for i in all_items if _is_cgu_email(i)]
            emit("log", f"{len(items)} email(s) match the CGU filter.")
        else:
            items = all_items

        to_process: list[tuple] = []
        skipped = 0
        # Forwarded copies queued in this same batch are not in the database yet,
        # so remember what we already accepted: (conversation_id, duplicate key).
        accepted_keys: dict[tuple, str] = {}

        for item in items:
            if len(to_process) >= req.max_to_process:
                break
            uid = get_message_uid(item)
            if not uid:
                continue

            subject = clean_text(getattr(item, "Subject", ""))[:60]
            conversation_id = get_conversation_id(item)

            existing = get_existing_summary(uid)
            if existing:
                # Rows saved before the conversation_id column existed have it empty.
                backfill_conversation_id(existing["id"], conversation_id)
                emit("skip", f"Already in database: {subject}")
                skipped += 1
                continue

            attachment_names = get_attachment_names(item)

            duplicate = find_conversation_duplicate(
                conversation_id, getattr(item, "Subject", ""), attachment_names
            )
            if duplicate:
                emit(
                    "skip",
                    f"Forwarded copy of #{duplicate['id']} (same conversation and attachments), "
                    f"skipping to save quota: {subject}",
                )
                skipped += 1
                continue

            batch_key = (conversation_id, build_duplicate_key(getattr(item, "Subject", ""), attachment_names))
            if conversation_id and batch_key in accepted_keys:
                emit(
                    "skip",
                    f"Duplicate of '{accepted_keys[batch_key]}' already queued in this batch: {subject}",
                )
                skipped += 1
                continue

            if conversation_id:
                accepted_keys[batch_key] = subject
            to_process.append((item, uid))

        if not to_process:
            # When Outlook has only just started, it still shows the mailbox of its last run.
            hint = f" The newest email in {source} is from {newest}. If that looks old, let {source} finish syncing and fetch again." if newest else ""
            emit("done", f"Nothing new to process. ({skipped} email(s) already in database.){hint}", 100)
            return

        emit("log", f"Processing {len(to_process)} new email(s)...")

        saved = 0
        for idx, (item, uid) in enumerate(to_process, start=1):
            subject = clean_text(getattr(item, "Subject", ""))[:80]
            progress = int((idx - 1) / len(to_process) * 88)
            emit("processing", f"[{idx}/{len(to_process)}] {subject}", progress)
            try:
                summary, deadline_check = summarize_and_check(item)
                if not summary or not summary.strip():
                    emit("error", f"Empty summary for '{subject}' (LLM returned no content)")
                    continue
                save_summary_record(item, uid, summary, deadline_check)
                saved += 1
                emit("success", f"Saved: {subject}", int(idx / len(to_process) * 90))
            except Exception as exc:
                emit("error", f"Failed on '{subject}': {exc}")

        failed = len(to_process) - saved
        problem = f" {failed} failed and will be tried again by the next fetch." if failed else ""
        emit("done", f"Complete. Saved {saved} email(s), skipped {skipped}.{problem}", 100)

    except Exception as exc:
        emit("error", f"Unexpected error: {exc}")
        emit("done", "Fetch stopped due to an unexpected error.", 100)
    finally:
        if on_windows:
            pythoncom.CoUninitialize()
        loop.call_soon_threadsafe(queue.put_nowait, None)  # sentinel → generator exits


# ponytail: scans the newest 100 Inbox messages for the saved Message-ID; older mail would
# need a lookup by Message-ID in Outlook (Restrict) and Apple Mail (whose messageId).
RESUMMARIZE_SCAN_LIMIT = 100


def _mail_source():
    """(source name, get_mail_items) for this platform."""
    if sys.platform == "win32":
        from utils import get_latest_inbox_mail_items
        return "Outlook", get_latest_inbox_mail_items
    from apple_mail import get_latest_apple_mail_items
    return "Apple Mail", get_latest_apple_mail_items


def resummarize_email(message_uid: str) -> tuple[str, str | None]:
    """Summarize one saved email again from the mail source, with the current prompt and settings.

    Holds the fetch lock, so it never runs alongside a fetch. Returns the new summary and its deadline check.
    """
    if not cgu_api_key():
        raise HTTPException(status_code=503, detail=NO_KEY_MESSAGE)
    if not _FETCH_LOCK.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A fetch is running. Try again when it finishes.")
    on_windows = sys.platform == "win32"
    if on_windows:
        import pythoncom

        pythoncom.CoInitialize()
    try:
        root = str(PROJECT_DIR)
        if root not in sys.path:
            sys.path.insert(0, root)
        from db_writer import get_message_uid, summarize_and_check

        source, get_mail_items = _mail_source()
        try:
            items = get_mail_items(limit=RESUMMARIZE_SCAN_LIMIT)
        except Exception as exc:
            raise HTTPException(status_code=503, detail=f"Cannot access {source}: {exc}") from exc
        item = next((i for i in items if get_message_uid(i) == message_uid), None)
        if item is None:
            raise HTTPException(
                status_code=404,
                detail=f"This email is not in the newest {RESUMMARIZE_SCAN_LIMIT} {source} Inbox messages, so it cannot be read again.",
            )
        summary, deadline_check = summarize_and_check(item)
        if not summary or not summary.strip():
            raise HTTPException(status_code=502, detail="The AI returned an empty summary. The old summary is kept.")
        return summary, deadline_check
    finally:
        if on_windows:
            pythoncom.CoUninitialize()
        _FETCH_LOCK.release()


async def _run_fetch(req: FetchRequest) -> tuple[str, int]:
    """Run one fetch with nobody watching; return its final message and error count."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict | None] = asyncio.Queue()
    worker = loop.run_in_executor(None, _sync_fetch, req, loop, queue)
    result, errors = "", 0
    while (event := await queue.get()) is not None:
        if event["type"] == "error":
            errors += 1
        elif event["type"] == "done":
            result = event["message"]
    await worker
    return result, errors


async def auto_fetch_loop() -> None:
    """Fetch on the interval set in Settings for as long as the backend runs.

    Settings are re-read every minute, so turning auto-fetch on or off needs no restart,
    and the first run comes within a minute of turning it on.
    """
    last_started: float | None = None
    while True:
        await asyncio.sleep(AUTO_FETCH_CHECK_SECONDS)
        try:
            fetch_settings = load_settings().fetch
            if not fetch_settings.auto_fetch or not cgu_api_key():
                continue
            now = time.monotonic()
            if last_started is not None and now - last_started < fetch_settings.auto_interval_minutes * 60:
                continue
            last_started = now
            result, errors = await _run_fetch(FetchRequest(
                scan_limit=fetch_settings.scan_limit,
                max_to_process=fetch_settings.max_to_process,
                cgu_only=fetch_settings.cgu_only,
            ))
            if errors:
                result += f" {errors} error(s): run a fetch from this page to see them."
            AUTO_FETCH_LAST.update(at=datetime.now().isoformat(timespec="seconds"), result=result)
            logger.info("auto_fetch %s", result)  # counts only, never email text
        except Exception as exc:  # keep the loop alive; CancelledError still stops it
            logger.warning("auto_fetch failed: %s", type(exc).__name__)


@router.get("/auto")
def auto_fetch_status() -> dict[str, str]:
    return AUTO_FETCH_LAST


@router.post("")
async def start_fetch(req: FetchRequest):
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[dict | None] = asyncio.Queue()

    executor = ThreadPoolExecutor(max_workers=1)
    bg = loop.run_in_executor(executor, _sync_fetch, req, loop, queue)

    async def event_generator():
        while True:
            event = await asyncio.wait_for(queue.get(), timeout=600.0)
            if event is None:
                break
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        try:
            await bg
        except Exception as exc:
            yield f"data: {json.dumps({'type': 'error', 'message': str(exc), 'progress': None}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

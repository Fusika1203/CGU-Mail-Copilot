"""GET /api/emails — list all processed email summaries from SQLite."""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime

from fastapi import APIRouter, HTTPException

from backend.deps import DB_PATH, db_connection, db_rows_to_summaries, ensure_deadline_check_column
from backend.schemas import EmailPatchRequest
from backend.routers.fetch import resummarize_email
from backend.services.deadline_tracking import annotate_deadline_updates

router = APIRouter(prefix="/api/emails", tags=["emails"])

# Canonical values the summary text may hold. Priority/type are parsed from the
# summary text by db_rows_to_summaries(), so rewriting these lines propagates the
# change to Inbox, Digest, and Chat at once.
VALID_PRIORITIES = {"high": "High", "medium": "Medium", "low": "Low"}
VALID_TYPES = {
    "course", "thesis", "scholarship", "internship", "admin", "event",
    "visa-arc", "lab", "research", "awards", "other",
}


def _replace_summary_line(summary: str, label: str, value: str) -> str:
    """Replace the value on the `Label: ...` line in a summary, preserving the label.

    If the line is missing (some legacy records), prepend it so the field parses.
    """
    pattern = re.compile(rf"^({re.escape(label)}:).*$", re.IGNORECASE | re.MULTILINE)
    if pattern.search(summary):
        return pattern.sub(lambda m: f"{m.group(1)} {value}", summary, count=1)
    return f"{label}: {value}\n{summary}"


def _load_annotated() -> list[dict]:
    """All summarized emails, newest first, with cross-email deadline updates marked."""
    if not DB_PATH.exists():
        return []
    with db_connection(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT * FROM processed_emails
            WHERE summary IS NOT NULL AND trim(summary) != ''
            ORDER BY received_time DESC
            """
        ).fetchall()
    return annotate_deadline_updates(db_rows_to_summaries(rows))


@router.get("")
def list_emails():
    return _load_annotated()


@router.get("/{email_id}")
def get_email(email_id: int):
    if not DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Database not found")
    # Deadline updates depend on the other emails, so annotate the whole set.
    email = next((e for e in _load_annotated() if e["id"] == email_id), None)
    if email is None:
        raise HTTPException(status_code=404, detail="Email not found")
    return email


@router.patch("/{email_id}")
def reclassify_email(email_id: int, req: EmailPatchRequest):
    """Manually override the priority and/or email type chosen by the LLM.

    The change is written back into the summary text in SQLite, so it persists
    across restarts and is reflected everywhere priority/type are read.
    """
    if req.priority is None and req.email_type is None:
        raise HTTPException(status_code=422, detail="Nothing to update")
    if not DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Database not found")

    with db_connection(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM processed_emails WHERE id = ?", (email_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Email not found")

        summary = row["summary"] or ""

        if req.priority is not None:
            key = req.priority.strip().lower()
            if key not in VALID_PRIORITIES:
                raise HTTPException(status_code=422, detail=f"Invalid priority: {req.priority}")
            summary = _replace_summary_line(summary, "Priority", VALID_PRIORITIES[key])

        if req.email_type is not None:
            key = req.email_type.strip().lower().replace(" ", "-")
            if key not in VALID_TYPES:
                raise HTTPException(status_code=422, detail=f"Invalid email type: {req.email_type}")
            summary = _replace_summary_line(summary, "Email type", key)

        conn.execute(
            "UPDATE processed_emails SET summary = ? WHERE id = ?", (summary, email_id)
        )
        conn.commit()

    # Return the same shape as GET, including the cross-email deadline fields.
    return next(e for e in _load_annotated() if e["id"] == email_id)


@router.post("/{email_id}/resummarize")
def resummarize(email_id: int):
    """Summarize a saved email again with the current prompt and settings (one CGU AIR call).

    The original email is read again from Outlook or Apple Mail; the row keeps its id.
    """
    if not DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Database not found")
    with db_connection(DB_PATH) as conn:
        row = conn.execute(
            "SELECT message_uid FROM processed_emails WHERE id = ?", (email_id,)
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Email not found")

    summary, deadline_check = resummarize_email(row[0])

    with db_connection(DB_PATH) as conn:
        # The check belongs to the summary: an old badge must not sit next to a new date.
        ensure_deadline_check_column(conn)
        conn.execute(
            "UPDATE processed_emails SET summary = ?, deadline_check = ?, processed_at = ? WHERE id = ?",
            (summary, deadline_check, datetime.now().isoformat(timespec="seconds"), email_id),
        )
        conn.commit()
    return next(e for e in _load_annotated() if e["id"] == email_id)


@router.delete("/{email_id}")
def delete_email(email_id: int):
    if not DB_PATH.exists():
        raise HTTPException(status_code=404, detail="Database not found")
    with db_connection(DB_PATH) as conn:
        cursor = conn.execute(
            "DELETE FROM processed_emails WHERE id = ?", (email_id,)
        )
        if cursor.rowcount == 0:
            raise HTTPException(status_code=404, detail="Email not found")
        conn.commit()
    return {"detail": "Email deleted", "id": email_id}

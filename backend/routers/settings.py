"""/api/settings — read and save user settings, preview prompts, write and test the summary prompt."""
from __future__ import annotations

import importlib.util
import logging
import sqlite3
import sys
import time

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.deps import (
    CGU_API_KEY, CGU_BASE_URL, CGU_MODEL, CGU_VISION_MODEL, DB_PATH, PROJECT_DIR,
    SUMMARY_LABELS, db_connection, extract_field, get_llm_client,
)
from backend.services.prompts import (
    PROMPT_VARIABLES, SUMMARY_OUTPUT_CONTRACT, SUMMARY_SAFETY_RULE,
    build_extra_block, build_prompt_writer_request, build_summary_prompt,
    clean_written_prompt, stamp_summary_language,
)
from backend.services.settings_store import (
    MAX_DESCRIPTION_CHARS, MAX_EXTRA_CHARS, MAX_PROMPT_CHARS, SETTINGS_PATH, AppSettings,
    default_settings, load_settings, save_settings,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])
logger = logging.getLogger("cgu.settings")

PREVIEW_EMAIL_CONTEXT = "[The email's metadata and body are inserted here when an email is processed.]"
PREVIEW_ATTACHMENT_CONTEXT = "[Text and image summaries of the attachments are inserted here.]"
# Same budget as email_processor.SUMMARY_MAX_COMPLETION_TOKENS (reasoning + answer).
TEST_MAX_COMPLETION_TOKENS = 8000


class PreviewRequest(BaseModel):
    settings: AppSettings


class TestSummaryRequest(BaseModel):
    settings: AppSettings
    email_text: str = Field(min_length=20, max_length=15000)


class WritePromptRequest(BaseModel):
    description: str = Field(min_length=10, max_length=MAX_DESCRIPTION_CHARS)


def _email_count() -> int:
    if not DB_PATH.exists():
        return 0
    try:
        with db_connection(DB_PATH) as conn:
            return int(conn.execute("SELECT COUNT(*) FROM processed_emails").fetchone()[0])
    except sqlite3.Error:
        return 0


def _display_path(path) -> str:
    try:
        return path.relative_to(PROJECT_DIR).as_posix()
    except ValueError:  # outside the project, e.g. a test's temp folder
        return str(path)


def _status() -> dict:
    """Read-only facts a teammate needs when the app misbehaves. Never includes the key."""
    return {
        "api_key_configured": bool(CGU_API_KEY),
        "base_url": CGU_BASE_URL,
        "text_model": CGU_MODEL,
        "vision_model": CGU_VISION_MODEL,
        "db_file": _display_path(DB_PATH),
        "email_count": _email_count(),
        "settings_file": _display_path(SETTINGS_PATH),
        "settings_file_exists": SETTINGS_PATH.exists(),
        # Where Fetch reads mail on this machine; None means fetching cannot work here.
        "mail_source": (
            "Outlook" if sys.platform == "win32" and importlib.util.find_spec("win32com") is not None
            else "Apple Mail" if sys.platform == "darwin"
            else None
        ),
    }


def _envelope(settings: AppSettings) -> dict:
    return {
        "settings": settings.model_dump(),
        "defaults": default_settings().model_dump(),
        "status": _status(),
        "prompt_meta": {
            "variables": [{"name": k, "description": v} for k, v in PROMPT_VARIABLES.items()],
            "locked_safety_rule": SUMMARY_SAFETY_RULE,
            "locked_output_contract": SUMMARY_OUTPUT_CONTRACT.replace(
                "{{reading_language_terms}}", "(For some reading languages, a fixed list of words goes here.)"
            ),
            "max_prompt_chars": MAX_PROMPT_CHARS,
            "max_extra_chars": MAX_EXTRA_CHARS,
            "max_description_chars": MAX_DESCRIPTION_CHARS,
        },
    }


@router.get("")
def get_settings():
    return _envelope(load_settings())


@router.put("")
def put_settings(settings: AppSettings):
    save_settings(settings)
    logger.info("settings_saved")
    return _envelope(settings)


@router.post("/preview")
def preview_prompts(req: PreviewRequest):
    """Assemble the prompts from unsaved settings, without calling the LLM."""
    summary_prompt = build_summary_prompt(req.settings, PREVIEW_EMAIL_CONTEXT, PREVIEW_ATTACHMENT_CONTEXT)
    return {
        "summary_prompt": summary_prompt,
        "ask_ai_block": build_extra_block(req.settings.prompts.ask_ai_extra, req.settings, "Additional instructions"),
        "digest_block": build_extra_block(req.settings.prompts.digest_extra, req.settings, "Additional instructions"),
        "summary_chars": len(summary_prompt),
    }


def _is_timeout_error(exc: Exception) -> bool:
    return isinstance(exc, TimeoutError) or exc.__class__.__name__ in {
        "APITimeoutError", "ConnectTimeout", "ReadTimeout", "WriteTimeout", "PoolTimeout",
    }


def _ask_cgu_air(prompt: str, log_event: str, reject_truncated: bool = False) -> str:
    """One CGU AIR call; failures become the HTTP errors the Settings page shows.

    reject_truncated: fail when the reply hit the token budget (finish_reason "length"),
    for answers that must be complete to be usable.
    """
    try:
        response = get_llm_client().chat.completions.create(
            model=CGU_MODEL,
            messages=[{"role": "user", "content": prompt}],
            max_completion_tokens=TEST_MAX_COMPLETION_TOKENS,
        )
        choices = getattr(response, "choices", None)
        text = choices[0].message.content if choices and getattr(choices[0], "message", None) else ""
        finish_reason = getattr(choices[0], "finish_reason", None) if choices else None
    except Exception as exc:
        if _is_timeout_error(exc):
            raise HTTPException(status_code=504, detail="CGU AIR timed out. Please retry.") from exc
        logger.exception(log_event)
        raise HTTPException(status_code=502, detail="CGU AIR could not answer right now. Please retry shortly.") from exc
    if reject_truncated and finish_reason == "length":
        logger.warning("%s_truncated", log_event)
        raise HTTPException(status_code=502, detail="CGU AIR ran out of room before finishing. Please retry, or shorten your description.")
    return (text or "").strip()


@router.post("/write-prompt")
def write_prompt(req: WritePromptRequest):
    """Write the summary instructions from the student's own short description. Uses CGU AIR quota.

    Returns the prompt only; it reaches settings.json when the student saves.
    """
    if not CGU_API_KEY:
        raise HTTPException(status_code=400, detail="CGU_API_KEY is not set in .env, so the AI cannot write a prompt.")
    started = time.perf_counter()
    prompt = clean_written_prompt(_ask_cgu_air(build_prompt_writer_request(req.description), "settings_write_prompt_error", reject_truncated=True))
    if not prompt:
        raise HTTPException(status_code=502, detail="CGU AIR returned an empty prompt. Please retry.")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise HTTPException(status_code=502, detail="The AI wrote a prompt over the length limit. Try a shorter description.")
    return {"prompt": prompt, "model": CGU_MODEL, "latency_ms": round((time.perf_counter() - started) * 1000)}


@router.post("/test-summary")
def test_summary(req: TestSummaryRequest):
    """Run the summary prompt (unsaved settings) on pasted notice text. Uses CGU AIR quota."""
    if not CGU_API_KEY:
        raise HTTPException(status_code=400, detail="CGU_API_KEY is not set in .env, so the prompt cannot be tested.")

    email_context = (
        "Email metadata:\n"
        "Subject: (not given, read it from the body)\n"
        "Body source: pasted in Settings for a prompt test\n\n"
        f"Email body:\n{req.email_text.strip()}"
    )
    prompt = build_summary_prompt(req.settings, email_context, "No attachments.")

    started = time.perf_counter()
    summary = _ask_cgu_air(prompt, "settings_test_summary_error")
    if not summary:
        raise HTTPException(status_code=502, detail="CGU AIR returned an empty summary. Try a shorter prompt or notice.")
    summary = stamp_summary_language(summary, req.settings.languages.summary_language)

    fields = {label: extract_field(summary, label) for label in SUMMARY_LABELS}
    return {
        "summary": summary,
        "fields": fields,
        "missing_fields": [label for label, value in fields.items() if not value],
        "model": CGU_MODEL,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "prompt_chars": len(prompt),
    }

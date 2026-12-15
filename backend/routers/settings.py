"""/api/settings — read and save user settings, the CGU AIR key and models, preview prompts, write and test the summary prompt."""
from __future__ import annotations

import importlib.util
import logging
import os
import re
import sqlite3
import sys
import time
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from backend.deps import (
    CGU_BASE_URL, DB_PATH, PROJECT_DIR,
    SUMMARY_LABELS, cgu_api_key, db_connection, extract_field, get_llm_client,
)
from backend.services.model_routing import (
    DEFAULT_PRESET, PRESETS, TASKS, describe_models, model_for, models_for,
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
from utils import write_env_value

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


class ApiKeyRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=300)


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
        "api_key_configured": bool(cgu_api_key()),
        "base_url": CGU_BASE_URL,
        # The model each job uses now, from the saved settings.
        "models": models_for(),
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
        "model_meta": {
            "tasks": [{"id": k, "label": label, "description": text} for k, (label, text) in TASKS.items()],
            "presets": PRESETS,
            "default_preset": DEFAULT_PRESET,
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


# ── CGU AIR key: saved to .env on this computer, never sent back to the browser ──

ENV_PATH = PROJECT_DIR / ".env"
ENV_TEMPLATE = PROJECT_DIR / ".env.example"
# Mercury API keys look like "sk-mercury-…": letters, digits, dots, dashes, underscores.
# Anything else is refused, so a pasted value can never add a second line to .env.
API_KEY_PATTERN = re.compile(r"[A-Za-z0-9._-]{16,200}")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
KEY_REJECTED = "CGU AIR did not accept this key. Copy it again from the Mercury API page (Copy the key) and paste it here."


def _require_local(request: Request) -> None:
    """Only the app on this computer may change the key: the Host check stops DNS rebinding,
    the Origin check stops other websites open in the same browser."""
    origin = request.headers.get("origin")
    if (request.url.hostname or "").lower() not in LOCAL_HOSTS or (
        origin and (urlsplit(origin).hostname or "").lower() not in LOCAL_HOSTS
    ):
        raise HTTPException(status_code=403, detail="Only the app on this computer can change the CGU AIR key.")


def _list_models(api_key: str) -> list[str]:
    """CGU AIR's model list for this key: no AI call, no quota."""
    return [m.id for m in get_llm_client(api_key).with_options(timeout=20, max_retries=0).models.list()]


def _missing_models_warning(available: set[str]) -> str | None:
    missing = sorted(set(models_for().values()) - available)
    if not missing:
        return None
    return (f"This key works, but it cannot use {', '.join(missing)}. "
            "Pick another model under AI models, or the jobs that use it will fail.")


def _check_key(api_key: str) -> str | None:
    """Ask CGU AIR for its model list with this key: no AI call, nothing is summarized.

    Raises 400 when CGU AIR refuses the key. Returns a warning when the check could not
    finish (no network) or a chosen model is missing from the list, else None.
    """
    from openai import AuthenticationError, PermissionDeniedError

    try:
        models = set(_list_models(api_key))
    except (AuthenticationError, PermissionDeniedError) as exc:
        logger.info("api_key_rejected")
        raise HTTPException(status_code=400, detail=KEY_REJECTED) from exc
    except Exception as exc:  # network, SSL, timeout: the key may still be fine
        logger.warning("api_key_check_failed: %s", type(exc).__name__)
        return "Could not reach CGU AIR to check the key. Check your connection and use Check key later."
    return _missing_models_warning(models)


def _use_key(api_key: str) -> None:
    """Make the key live in this process without a restart."""
    if api_key:
        os.environ["CGU_API_KEY"] = api_key
    else:
        os.environ.pop("CGU_API_KEY", None)
    processor = sys.modules.get("email_processor")  # only loaded once a fetch has run
    if processor is not None and api_key:
        processor.set_api_key(api_key)


@router.put("/api-key")
def save_api_key(req: ApiKeyRequest, request: Request):
    """Check the key with CGU AIR, then save it to .env. The key is never returned."""
    _require_local(request)
    api_key = req.api_key.strip()
    if not API_KEY_PATTERN.fullmatch(api_key):
        raise HTTPException(status_code=400, detail="That does not look like a CGU AIR key. On the Mercury API page, click Copy the key and paste it here.")
    warning = _check_key(api_key)
    write_env_value(ENV_PATH, "CGU_API_KEY", api_key, template=ENV_TEMPLATE)
    _use_key(api_key)
    logger.info("api_key_saved")
    return {"warning": warning, "status": _status()}


@router.post("/api-key/check")
def check_api_key(request: Request):
    """Check the saved key again (no AI call)."""
    _require_local(request)
    if not cgu_api_key():
        raise HTTPException(status_code=400, detail="No CGU AIR key yet. Add it in Settings > Connection.")
    return {"warning": _check_key(cgu_api_key())}


@router.delete("/api-key")
def remove_api_key(request: Request):
    """Remove the key from .env and from this process."""
    _require_local(request)
    write_env_value(ENV_PATH, "CGU_API_KEY", "", template=ENV_TEMPLATE)
    _use_key("")
    logger.info("api_key_removed")
    return {"status": _status()}


@router.get("/models")
def list_models(request: Request):
    """The chat models this key can use, for the AI models card. No AI call, no quota.

    Never fails: without a key or a connection it returns an empty list and a reason,
    and the page still offers the preset models.
    """
    _require_local(request)
    if not cgu_api_key():
        return {"models": [], "error": "Add your CGU AIR key to see every model it can use."}
    try:
        available = _list_models(cgu_api_key())
    except Exception as exc:
        logger.warning("model_list_failed: %s", type(exc).__name__)
        return {"models": [], "error": "Could not reach CGU AIR to list the models. Check your connection and try again."}
    return {"models": describe_models(available), "error": None}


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


def _ask_cgu_air(prompt: str, log_event: str, model: str, reject_truncated: bool = False) -> str:
    """One CGU AIR call; failures become the HTTP errors the Settings page shows.

    reject_truncated: fail when the reply hit the token budget (finish_reason "length"),
    for answers that must be complete to be usable.
    """
    try:
        response = get_llm_client().chat.completions.create(
            model=model,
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
    if not cgu_api_key():
        raise HTTPException(status_code=400, detail="No CGU AIR key yet. Add it in Settings > Connection.")
    started = time.perf_counter()
    model = model_for("summary")
    prompt = clean_written_prompt(_ask_cgu_air(build_prompt_writer_request(req.description), "settings_write_prompt_error", model, reject_truncated=True))
    if not prompt:
        raise HTTPException(status_code=502, detail="CGU AIR returned an empty prompt. Please retry.")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise HTTPException(status_code=502, detail="The AI wrote a prompt over the length limit. Try a shorter description.")
    return {"prompt": prompt, "model": model, "latency_ms": round((time.perf_counter() - started) * 1000)}


@router.post("/test-summary")
def test_summary(req: TestSummaryRequest):
    """Run the summary prompt (unsaved settings) on pasted notice text. Uses CGU AIR quota."""
    if not cgu_api_key():
        raise HTTPException(status_code=400, detail="No CGU AIR key yet. Add it in Settings > Connection.")

    email_context = (
        "Email metadata:\n"
        "Subject: (not given, read it from the body)\n"
        "Body source: pasted in Settings for a prompt test\n\n"
        f"Email body:\n{req.email_text.strip()}"
    )
    prompt = build_summary_prompt(req.settings, email_context, "No attachments.")

    started = time.perf_counter()
    model = model_for("summary", req.settings)  # the unsaved choice, like the prompt
    summary = _ask_cgu_air(prompt, "settings_test_summary_error", model)
    if not summary:
        raise HTTPException(status_code=502, detail="CGU AIR returned an empty summary. Try a shorter prompt or notice.")
    summary = stamp_summary_language(summary, req.settings.languages.summary_language)

    fields = {label: extract_field(summary, label) for label in SUMMARY_LABELS}
    return {
        "summary": summary,
        "fields": fields,
        "missing_fields": [label for label, value in fields.items() if not value],
        "model": model,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "prompt_chars": len(prompt),
    }

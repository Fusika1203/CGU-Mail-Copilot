"""User settings: student profile, editable prompts and per-page defaults.

Stored per machine in data/settings.json (git-ignored with the rest of data/), so each
teammate keeps their own profile and prompt experiments. A missing or broken file falls
back to the defaults below, and unknown keys are ignored, so old files keep loading.
"""
from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, field_validator

from backend.deps import PROJECT_DIR
from backend.services.prompts import DEFAULT_SUMMARY_INSTRUCTIONS

logger = logging.getLogger("cgu.settings")

SETTINGS_PATH = PROJECT_DIR / "data" / "settings.json"

# Kept in sync with backend.schemas.SUPPORTED_LANGUAGES / SUPPORTED_DIGEST_RANGES.
Language = Literal[
    "Vietnamese", "English", "Traditional Chinese", "Japanese", "Korean",
    "Thai", "Indonesian", "French", "German", "Hindi",
]
DigestRange = Literal["Today", "Last 3 days", "Last 7 days", "Last 30 days", "All"]

MAX_PROMPT_CHARS = 12000
MAX_EXTRA_CHARS = 3000
MAX_DESCRIPTION_CHARS = 1000
MAX_LIST_ITEMS = 20
MAX_ITEM_CHARS = 80


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


def _clean_list(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        value = " ".join(str(value).split())[:MAX_ITEM_CHARS]
        if value and value.lower() not in {s.lower() for s in seen}:
            seen.append(value)
    return seen[:MAX_LIST_ITEMS]


class StudentProfile(_Model):
    degree_level: Literal["Bachelor's", "Master's", "PhD", "Exchange / visiting"] = "Master's"
    program: str = Field(default="", max_length=120)
    study_stage: Literal["Coursework", "Thesis / research", "Graduating this semester"] = "Coursework"
    chinese_level: Literal["None", "Basic", "Intermediate", "Fluent"] = "Basic"
    international_student: bool = True
    lives_in_dorm: bool = False
    interests: list[str] = Field(default_factory=lambda: ["artificial intelligence", "data science"])
    priority_contacts: list[str] = Field(default_factory=list)
    low_priority_topics: list[str] = Field(default_factory=lambda: ["sports events", "alumni news"])
    notes: str = Field(default="", max_length=500)

    @field_validator("interests", "priority_contacts", "low_priority_topics")
    @classmethod
    def _clean_lists(cls, value: list[str]) -> list[str]:
        return _clean_list(value)


class PromptSettings(_Model):
    summary_instructions: str = Field(default=DEFAULT_SUMMARY_INSTRUCTIONS, max_length=MAX_PROMPT_CHARS)
    # The student's own words that "Create prompt" turned into summary_instructions.
    summary_description: str = Field(default="", max_length=MAX_DESCRIPTION_CHARS)
    ask_ai_extra: str = Field(default="", max_length=MAX_EXTRA_CHARS)
    digest_extra: str = Field(default="", max_length=MAX_EXTRA_CHARS)

    @field_validator("summary_instructions")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The summary prompt cannot be empty. Use 'Restore sample prompt' to start again.")
        return value


class LanguageSettings(_Model):
    # Language of the student-facing summary fields written for each new email
    # (English versions are always stored too).
    summary_language: Language = "English"
    # Starting answer language for Ask AI and Digest.
    answer_language: Language = "English"


class AskAISettings(_Model):
    top_k: int = Field(default=10, ge=1, le=10)


class DigestSettings(_Model):
    default_range: DigestRange = "Last 7 days"
    include_low_priority: bool = True  # matches the Digest page, which starts with every priority
    cgu_only: bool = False


class FetchSettings(_Model):
    scan_limit: int = Field(default=20, ge=1, le=100)
    max_to_process: int = Field(default=10, ge=1, le=50)
    cgu_only: bool = False
    # Background fetch while the backend runs, with the three values above. Off by
    # default: it spends CGU AIR quota without asking each time.
    auto_fetch: bool = False
    auto_interval_minutes: int = Field(default=30, ge=10, le=720)


ModelPreset = Literal["saver", "balanced", "quality", "custom"]
# A model id as CGU AIR lists it ("gpt-6.2-sol"); empty means "use the preset's model".
ModelId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._:/-]{0,100}$")]


class ModelSettings(_Model):
    """Which CGU AIR model does each job. The preset decides unless it is "custom";
    the four ids are read only then. See backend.services.model_routing."""
    preset: ModelPreset = "balanced"
    summary: ModelId = ""
    vision: ModelId = ""
    ask_ai: ModelId = ""
    digest: ModelId = ""


class AppSettings(_Model):
    version: int = 1
    profile: StudentProfile = Field(default_factory=StudentProfile)
    prompts: PromptSettings = Field(default_factory=PromptSettings)
    languages: LanguageSettings = Field(default_factory=LanguageSettings)
    ask_ai: AskAISettings = Field(default_factory=AskAISettings)
    digest: DigestSettings = Field(default_factory=DigestSettings)
    fetch: FetchSettings = Field(default_factory=FetchSettings)
    models: ModelSettings = Field(default_factory=ModelSettings)


def default_settings() -> AppSettings:
    return AppSettings()


def load_settings(path: Path | None = None) -> AppSettings:
    """Read settings from disk; any problem falls back to defaults instead of failing a fetch."""
    path = path or SETTINGS_PATH
    if not path.exists():
        return default_settings()
    try:
        return AppSettings.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, ValidationError) as exc:
        logger.warning("settings_unreadable path=%s error=%s; using defaults", path, exc)
        return default_settings()


def save_settings(settings: AppSettings, path: Path | None = None) -> None:
    """Write atomically, so a crash mid-write never leaves a half-written settings file."""
    path = path or SETTINGS_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(settings.model_dump(), ensure_ascii=False, indent=2)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".settings-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise

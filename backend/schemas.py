from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

# Allowed values for digest requests — kept here so both the schema validation and
# any callers share one source of truth.
SUPPORTED_DIGEST_RANGES = {"Today", "Last 3 days", "Last 7 days", "Last 30 days", "All"}
SUPPORTED_LANGUAGES = {
    "Vietnamese", "English", "Traditional Chinese", "Japanese", "Korean",
    "Thai", "Indonesian", "French", "German", "Hindi",
}
VALID_PRIORITIES = {"High", "Medium", "Low"}
VALID_EMAIL_TYPES = {
    "thesis", "scholarship", "course", "admin", "event", "visa-arc",
    "internship", "lab", "research", "awards", "other",
}


class EmailSummary(BaseModel):
    id: int
    message_uid: str
    subject: str
    sender_name: str
    sender_email: str
    received_time: str
    has_attachments: bool
    attachment_names: list[str]
    summary: str
    processed_at: str
    # parsed fields (derived from summary text)
    priority: str
    email_type: str
    subject_en: str = ''
    summary_language: str = 'English'
    one_sentence_summary: str = ''
    detailed_summary: str = ''
    deadline: str
    required_actions: str
    required_actions_en: str = ''
    suggested_next_step: str
    suggested_next_step_en: str = ''


class EmailPatchRequest(BaseModel):
    """Manual re-classification of an email's priority and/or type."""
    priority: Optional[str] = None
    email_type: Optional[str] = None


class ChatHistoryItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)
    email_ids_used: list[int] = Field(default_factory=list, max_length=10)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=10, ge=1, le=10)
    language: str = "English"
    history: list[ChatHistoryItem] = Field(default_factory=list, max_length=20)  # 10 turns, matches MEMORY_TURNS in AskAIPage.tsx

    @field_validator("question")
    @classmethod
    def _check_question(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Question must contain at least 2 non-space characters")
        return value

    @field_validator("language")
    @classmethod
    def _check_language(cls, value: str) -> str:
        if value not in SUPPORTED_LANGUAGES:
            raise ValueError(f"Unsupported language: {value!r}. Allowed: {sorted(SUPPORTED_LANGUAGES)}")
        return value


class RetrievalMatch(BaseModel):
    email_id: int
    score: float
    matched_terms: list[str]
    matched_fields: list[str]


class ChatResponse(BaseModel):
    answer: str
    email_ids_used: list[int]
    # no_match: the search found nothing, so the model was not called. no_answer: the model read
    # the closest emails and none answers the question.
    retrieval_status: Literal["matched", "no_match", "no_answer"] = "matched"
    retrieval: list[RetrievalMatch] = Field(default_factory=list)


class DigestRequest(BaseModel):
    digest_range: str = "Last 7 days"
    language: str = "English"
    cgu_only: bool = False
    include_low_priority: bool = False
    # Never let a caller exceed the model's safe input size (DIGEST_MAX_EMAILS=20),
    # even by hitting the API directly.
    max_emails: int = Field(default=20, ge=1, le=20)
    priorities: list[str] = []
    email_types: list[str] = []

    @field_validator("digest_range")
    @classmethod
    def _check_range(cls, v: str) -> str:
        if v not in SUPPORTED_DIGEST_RANGES:
            raise ValueError(f"Unsupported digest_range: {v!r}. Allowed: {sorted(SUPPORTED_DIGEST_RANGES)}")
        return v

    @field_validator("language")
    @classmethod
    def _check_language(cls, v: str) -> str:
        if v not in SUPPORTED_LANGUAGES:
            raise ValueError(f"Unsupported language: {v!r}. Allowed: {sorted(SUPPORTED_LANGUAGES)}")
        return v

    @field_validator("priorities")
    @classmethod
    def _check_priorities(cls, v: list[str]) -> list[str]:
        # De-duplicate while preserving order, and reject unknown values.
        seen: list[str] = []
        for p in v:
            if p not in VALID_PRIORITIES:
                raise ValueError(f"Unknown priority: {p!r}. Allowed: {sorted(VALID_PRIORITIES)}")
            if p not in seen:
                seen.append(p)
        return seen

    @field_validator("email_types")
    @classmethod
    def _check_email_types(cls, v: list[str]) -> list[str]:
        seen: list[str] = []
        for t in v:
            key = t.lower()
            if key not in VALID_EMAIL_TYPES:
                raise ValueError(f"Unknown email type: {t!r}. Allowed: {sorted(VALID_EMAIL_TYPES)}")
            if key not in seen:
                seen.append(key)
        return seen


class DigestResponse(BaseModel):
    digest: str
    email_ids_used: list[int] = []
    email_count: int = 0


class FetchRequest(BaseModel):
    scan_limit: int = Field(default=20, ge=1, le=100)
    max_to_process: int = Field(default=10, ge=1, le=50)
    cgu_only: bool = False


class FetchLogEvent(BaseModel):
    type: str          # "info" | "success" | "error" | "done"
    message: str
    progress: Optional[int] = None   # 0–100

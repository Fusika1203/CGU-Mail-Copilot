"""Which CGU AIR model does each job: email summaries, pictures, Ask AI and Digest.

Students pick a preset in Settings > Connection; "custom" lets them pick a model per job.
The choice lives in data/settings.json and is read on every call, so a saved change applies
to the next email or question without a restart. CGU_MODEL in .env is no longer read.

Why these presets: on 65 real CGU emails graded by an AI judge, gpt-6.2-sol summaries
beat gpt-5.6-luna on 27 and lost on none (fewer missed facts, invented claims and wrong
dates). One sol call uses roughly 15 to 20 times the quota of a luna call. A summary is
written once per email, while Ask AI is asked again and again and luna already answers
it well, so "balanced" spends sol on summaries and pictures only.
"""
from __future__ import annotations

from backend.services.settings_store import AppSettings, load_settings

LUNA = "gpt-5.6-luna"
SOL = "gpt-6.2-sol"

# Job id -> what the Settings page calls it. Job ids match the ModelSettings fields.
TASKS = {
    "summary": ("Email summaries", "Summarizes each new email once, with its attachments. Also used by Write my prompt and Test the prompt."),
    "vision": ("Pictures and scanned pages", "Reads posters, photos and scanned PDF pages attached to an email."),
    "ask_ai": ("Ask AI", "Answers your questions about saved emails."),
    "digest": ("Digest", "Writes the digest of recent emails."),
}

PRESETS = {
    "saver": {"summary": LUNA, "vision": LUNA, "ask_ai": LUNA, "digest": LUNA},
    "balanced": {"summary": SOL, "vision": SOL, "ask_ai": LUNA, "digest": LUNA},
    "quality": {"summary": SOL, "vision": SOL, "ask_ai": SOL, "digest": SOL},
}
DEFAULT_PRESET = "balanced"

# Not chat models: never offered for any job.
NOT_CHAT = {"bge-m3"}
# Chat models that cannot read a picture (CGU AIR refused an image, or the model said so).
NO_PICTURES = {"gemma-4-e4b", "nemotron-3-super-120b-a12b", "gpt-oss-120b"}
# What we saw when we tried a model with this app, shown next to its name.
MODEL_NOTES = {
    LUNA: "Uses the least quota. Its summaries missed more details than gpt-6.2-sol in our tests.",
    SOL: "Most accurate in our tests. Uses about 15 to 20 times more quota per call than gpt-5.6-luna.",
    "gemma-4-26b-a4b-it": "Wrote 115年 as 0115 in a test: not for summaries.",
    "mistral-small-4-119b-2603": "Wrote 115年 as 2032 in a test: not for summaries.",
    "gemma-4-e4b": "Cannot read pictures, and refused a simple date question in a test.",
    "nemotron-3-super-120b-a12b": "Cannot read pictures.",
    "gpt-oss-120b": "Cannot read pictures.",
}


def models_for(settings: AppSettings | None = None) -> dict[str, str]:
    """The model each job uses with these settings (saved settings when None)."""
    chosen = (settings or load_settings()).models
    if chosen.preset != "custom":
        return dict(PRESETS[chosen.preset])
    fallback = PRESETS[DEFAULT_PRESET]
    return {task: getattr(chosen, task) or fallback[task] for task in TASKS}


def model_for(task: str, settings: AppSettings | None = None) -> str:
    """The model one job uses: "summary", "vision", "ask_ai" or "digest"."""
    return models_for(settings)[task]


def describe_models(available: list[str]) -> list[dict]:
    """Chat models from CGU AIR's list for the Settings page: tested ones first, then by name."""
    ids = sorted({m for m in available if m and m not in NOT_CHAT and "embed" not in m.lower()})
    tested = [m for m in (LUNA, SOL) if m in ids]
    return [
        {"id": m, "pictures": m not in NO_PICTURES, "note": MODEL_NOTES.get(m, "Not tested with this app yet.")}
        for m in tested + [m for m in ids if m not in tested]
    ]

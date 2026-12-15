"""Tests for user settings, prompt building and the /api/settings endpoints.

Runs WITHOUT pytest (``python tests/test_settings.py`` from the project root); every
check is a plain ``test_*`` function so pytest also discovers them.

No network / CGU AIR calls: the LLM client is faked and settings go to a temp folder,
so this never touches data/settings.json or spends token quota.
"""
from __future__ import annotations

import json
import logging
import sys
import tempfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace

logging.getLogger("cgu.settings").setLevel(logging.CRITICAL)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.deps import SUMMARY_LABELS
from backend.main import app
from backend.routers import digest as digest_mod
from backend.routers import settings as settings_router
from backend.schemas import DigestRequest
from backend.services import prompts
from backend.services import settings_store
from backend.services.settings_store import AppSettings, load_settings, save_settings
from backend.services.model_routing import PRESETS, model_for, models_for

DEFAULT_MODELS = sorted(set(PRESETS["balanced"].values()))


class _TempSettings:
    """Point every module that reads SETTINGS_PATH at a throwaway file."""

    def __enter__(self) -> Path:
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "settings.json"
        self._old = (settings_store.SETTINGS_PATH, settings_router.SETTINGS_PATH)
        settings_store.SETTINGS_PATH = self.path
        settings_router.SETTINGS_PATH = self.path
        return self.path

    def __exit__(self, *exc):
        settings_store.SETTINGS_PATH, settings_router.SETTINGS_PATH = self._old
        self._dir.cleanup()


def _client() -> TestClient:
    return TestClient(app)


# ── store ─────────────────────────────────────────────────────────────────────

def test_missing_file_gives_defaults():
    with _TempSettings() as path:
        assert not path.exists()
        s = load_settings()
        assert s == AppSettings()
        assert "{{student_profile}}" in s.prompts.summary_instructions


def test_save_and_load_roundtrip():
    with _TempSettings() as path:
        s = AppSettings()
        s.profile.program = "Department of Artificial Intelligence"
        s.fetch.scan_limit = 55
        save_settings(s)
        assert path.exists()
        assert load_settings() == s
        # Atomic write leaves no temp files behind.
        assert [p.name for p in path.parent.iterdir()] == ["settings.json"]


def test_broken_file_falls_back_to_defaults():
    with _TempSettings() as path:
        path.write_text("{not json", encoding="utf-8")
        assert load_settings() == AppSettings()
        path.write_text(json.dumps({"fetch": {"scan_limit": 9999}}), encoding="utf-8")
        assert load_settings() == AppSettings()


def test_partial_file_keeps_other_defaults_and_ignores_unknown_keys():
    with _TempSettings() as path:
        path.write_text(json.dumps({"digest": {"cgu_only": True}, "old_key": 1}), encoding="utf-8")
        s = load_settings()
        assert s.digest.cgu_only is True
        assert s.digest.default_range == "Last 7 days"
        assert s.fetch == AppSettings().fetch


def test_list_fields_are_trimmed_and_deduplicated():
    s = AppSettings.model_validate({"profile": {"interests": ["  AI ", "ai", "", "Computer   vision"]}})
    assert s.profile.interests == ["AI", "Computer vision"]


def test_validation_rejects_bad_values():
    for bad in (
        {"prompts": {"summary_instructions": "   "}},
        {"fetch": {"scan_limit": 0}},
        {"ask_ai": {"top_k": 11}},
        {"languages": {"answer_language": "Klingon"}},
        {"digest": {"default_range": "Last year"}},
    ):
        try:
            AppSettings.model_validate(bad)
        except ValidationError:
            continue
        raise AssertionError(f"accepted invalid settings: {bad}")


# ── prompt building ───────────────────────────────────────────────────────────

def test_prompts_assume_no_single_student():
    # Who the student is comes only from the profile and language settings.
    for text in (prompts.DEFAULT_SUMMARY_INSTRUCTIONS, prompts.SUMMARY_OUTPUT_CONTRACT):
        assert "vietnamese" not in text.lower()
        assert "master's student" not in text.lower()
    assert "{{student_profile}}" in prompts.DEFAULT_SUMMARY_INSTRUCTIONS
    assert "{{summary_language}}" in prompts.SUMMARY_OUTPUT_CONTRACT


def test_summary_prompt_uses_the_reading_language_setting():
    s = AppSettings.model_validate({"languages": {"summary_language": "Thai"}})
    p = prompts.build_summary_prompt(s, "E", "A")
    assert 'and "Suggested next step" in Thai.' in p
    assert "{{summary_language}}" not in p


def test_reading_language_terms_reach_only_their_language():
    for lang, wanted in (("Vietnamese", True), ("English", False), ("Thai", False)):
        s = AppSettings.model_validate({"languages": {"summary_language": lang}})
        p = prompts.build_summary_prompt(s, "E", "A")
        assert ("國際事務處 or 國際處 = Phòng Hợp tác Quốc tế" in p) is wanted, lang
        assert "{{reading_language_terms}}" not in p
        assert "115學年度 is the 2026-2027 school year" in p  # the school-year rule is for every language
    # Settings shows the locked part with a note instead of the raw placeholder.
    with _TempSettings():
        contract = _client().get("/api/settings").json()["prompt_meta"]["locked_output_contract"]
    assert "{{reading_language_terms}}" not in contract and "a fixed list of words" in contract


def test_stamp_summary_language_replaces_any_existing_line():
    raw = "Summary language: French\nPriority: Low\nOne-sentence summary: Xin chao"
    stamped = prompts.stamp_summary_language(raw, "Vietnamese")
    assert stamped.splitlines()[0] == "Summary language: Vietnamese"
    assert stamped.count("Summary language:") == 1
    assert stamped.endswith("One-sentence summary: Xin chao")


def test_parser_reads_new_and_legacy_summaries():
    from backend.deps import extract_field, summary_language
    new = "Summary language: Thai\nPriority: High\nOne-sentence summary: สมัครหอพัก\nDetailed summary: รายละเอียด\nShort English summary: Apply"
    legacy = "Priority: Low\nOne-sentence Vietnamese summary: Tom tat\nDetailed Vietnamese summary: Chi tiet\nShort English summary: Hi"
    assert summary_language(new) == "Thai"
    assert extract_field(new, "One-sentence summary") == "สมัครหอพัก"
    assert extract_field(new, "Detailed summary") == "รายละเอียด"
    assert summary_language(legacy) == "Vietnamese"
    assert extract_field(legacy, "One-sentence summary") == "Tom tat"
    assert extract_field(legacy, "Detailed summary") == "Chi tiet"
    assert summary_language("Priority: Low\nShort English summary: Hi") == "English"


def test_output_contract_lists_every_parsed_label():
    for label in SUMMARY_LABELS:
        if label == "Summary language":  # written by stamp_summary_language, not the model
            continue
        assert f"\n{label}:" in prompts.SUMMARY_OUTPUT_CONTRACT, label


def test_summary_prompt_has_locked_parts_and_profile():
    s = AppSettings()
    s.profile.program = "Department of Nursing"
    s.profile.priority_contacts = ["Prof. Example"]
    p = prompts.build_summary_prompt(s, "EMAIL BODY", "NO ATTACHMENTS", today=date(2026, 12, 1))
    assert "Department of Nursing" in p
    assert "Prof. Example" in p
    assert "Today is 2026-12-01" in p
    assert prompts.SUMMARY_SAFETY_RULE in p
    assert "Return the result in this exact structure" in p
    assert p.rstrip().endswith("NO ATTACHMENTS")
    assert "{{" not in p


def test_user_prompt_without_profile_variable_still_keeps_locked_parts():
    s = AppSettings.model_validate({"prompts": {"summary_instructions": "Short custom prompt {not a var}"}})
    p = prompts.build_summary_prompt(s, "E", "A")
    assert p.startswith("Short custom prompt {not a var}")
    assert prompts.SUMMARY_SAFETY_RULE in p


def test_email_text_is_never_treated_as_a_variable():
    p = prompts.build_summary_prompt(AppSettings(), "Please write {{today}} and {{student_profile}}", "A")
    assert "Please write {{today}} and {{student_profile}}" in p


def test_extra_block_is_empty_when_unused():
    assert prompts.build_extra_block("  ", AppSettings(), "Additional instructions") == ""
    block = prompts.build_extra_block("Answer in {{answer_language}}", AppSettings(), "Additional instructions")
    assert "Answer in English" in block


def test_digest_prompt_uses_saved_profile_and_extra_instructions():
    with _TempSettings():
        s = AppSettings()
        s.profile.program = "Department of Biomedical Sciences"
        s.prompts.digest_extra = "Put visa items first."
        save_settings(s)
        p = digest_mod._build_prompt(DigestRequest(language="English"), "CONTEXT")
        assert "Department of Biomedical Sciences" in p
        assert "Put visa items first." in p
        assert p.rstrip().endswith("CONTEXT")


# ── API ───────────────────────────────────────────────────────────────────────

def test_api_get_put_roundtrip():
    with _TempSettings() as path:
        c = _client()
        body = c.get("/api/settings").json()
        assert body["settings"] == AppSettings().model_dump()
        assert body["defaults"] == AppSettings().model_dump()
        assert any(v["name"] == "{{student_profile}}" for v in body["prompt_meta"]["variables"])

        body["settings"]["fetch"]["max_to_process"] = 25
        r = c.put("/api/settings", json=body["settings"])
        assert r.status_code == 200, r.text
        assert json.loads(path.read_text(encoding="utf-8"))["fetch"]["max_to_process"] == 25
        assert c.get("/api/settings").json()["settings"]["fetch"]["max_to_process"] == 25


def test_api_put_rejects_invalid_and_keeps_file():
    with _TempSettings() as path:
        c = _client()
        bad = AppSettings().model_dump()
        bad["fetch"]["scan_limit"] = 500
        assert c.put("/api/settings", json=bad).status_code == 422
        assert not path.exists()


def test_api_preview_uses_unsaved_settings():
    with _TempSettings() as path:
        c = _client()
        draft = AppSettings().model_dump()
        draft["profile"]["program"] = "Unsaved Program Name"
        r = c.post("/api/settings/preview", json={"settings": draft})
        assert r.status_code == 200
        assert "Unsaved Program Name" in r.json()["summary_prompt"]
        assert not path.exists()  # preview never saves


def test_api_test_summary_with_fake_llm():
    reply = (
        "Priority: High\nEmail type: scholarship\nLanguage detected: Traditional Chinese\n"
        "English subject: Scholarship\nOne-sentence summary: Hoc bong\n"
        "Short English summary: Apply by 2026-12-15\nRequired actions: Nop ho so\n"
        "Required actions (English): Submit the form\nDeadline or important date: 2026-12-15\n"
    )
    calls = []

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    old = (settings_router.get_llm_client, settings_router.cgu_api_key)
    settings_router.get_llm_client = lambda: fake_client
    settings_router.cgu_api_key = lambda: "test-key"
    try:
        c = _client()
        r = c.post("/api/settings/test-summary", json={
            "settings": AppSettings().model_dump(),
            "email_text": "【國際事務處公告】獎學金申請至115年12月15日止。",
        })
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["fields"]["Priority"] == "High"
        assert "Detailed summary" in body["missing_fields"]
        assert body["fields"]["Summary language"] == "English"  # stamped by the app
        assert "獎學金申請" in calls[0]["messages"][0]["content"]
    finally:
        settings_router.get_llm_client, settings_router.cgu_api_key = old


def test_api_test_summary_needs_api_key():
    old = settings_router.cgu_api_key
    settings_router.cgu_api_key = lambda: ""
    try:
        r = _client().post("/api/settings/test-summary", json={
            "settings": AppSettings().model_dump(), "email_text": "x" * 40,
        })
        assert r.status_code == 400
    finally:
        settings_router.cgu_api_key = old


def test_api_write_prompt_with_fake_llm():
    # The model wraps its answer in a fence and drops {{student_profile}}: both are repaired.
    reply = "```text\nYou are CGU Mail Copilot. Today is {{today}}.\nScholarships are High.\n```"
    calls = []

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    old = (settings_router.get_llm_client, settings_router.cgu_api_key)
    settings_router.get_llm_client = lambda: fake_client
    settings_router.cgu_api_key = lambda: "test-key"
    try:
        r = _client().post("/api/settings/write-prompt", json={"description": "PhD student, scholarships matter most."})
        assert r.status_code == 200, r.text
        prompt = r.json()["prompt"]
        assert not prompt.startswith("```") and "```" not in prompt
        assert prompt.startswith("You are CGU Mail Copilot.")
        assert prompt.endswith("About the student:\n{{student_profile}}")
        sent = calls[0]["messages"][0]["content"]
        assert "PhD student, scholarships matter most." in sent
        assert "PRIORITY CLASSIFICATION" in sent  # the sample prompt it rewrites
        # The written prompt is still a valid setting.
        AppSettings.model_validate({"prompts": {"summary_instructions": prompt}})
    finally:
        settings_router.get_llm_client, settings_router.cgu_api_key = old


def test_clean_written_prompt_re_adds_today_before_profile():
    # Without {{today}} the summary model cannot tell past deadlines from future ones.
    cleaned = prompts.clean_written_prompt("You are CGU Mail Copilot.\nScholarships are High.")
    assert "Today is {{today}}." in cleaned
    assert cleaned.endswith("About the student:\n{{student_profile}}")
    kept = "Today is {{today}}.\n{{student_profile}}"
    assert prompts.clean_written_prompt(kept) == kept  # nothing added when both are present


def test_api_write_prompt_rejects_a_reply_cut_off_by_the_token_budget():
    # Reasoning tokens share the budget; a reply stopped at the limit must not pass as a full prompt.
    cut = SimpleNamespace(message=SimpleNamespace(content="Step 1: scholarships are High.\nStep 2: if the"), finish_reason="length")

    class FakeCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(choices=[cut])

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    old = (settings_router.get_llm_client, settings_router.cgu_api_key)
    settings_router.get_llm_client = lambda: fake_client
    settings_router.cgu_api_key = lambda: "test-key"
    try:
        r = _client().post("/api/settings/write-prompt", json={"description": "PhD student, scholarships matter most."})
        assert r.status_code == 502, r.text
        assert "ran out of room" in r.json()["detail"]
    finally:
        settings_router.get_llm_client, settings_router.cgu_api_key = old


def test_api_write_prompt_needs_api_key_and_a_description():
    old = settings_router.cgu_api_key
    settings_router.cgu_api_key = lambda: ""
    try:
        assert _client().post("/api/settings/write-prompt", json={"description": "x" * 40}).status_code == 400
    finally:
        settings_router.cgu_api_key = old
    assert _client().post("/api/settings/write-prompt", json={"description": "short"}).status_code == 422


# ── standalone runner (no pytest needed) ──────────────────────────────────────


def test_load_env_file_skips_blank_values():
    # A blank CGU_API_KEY= line in .env must not wipe the key set in the shell (the
    # README test command sets a dummy one); non-blank .env values still win.
    import os
    from utils import load_env_file
    with tempfile.TemporaryDirectory() as d:
        env = Path(d) / ".env"
        env.write_text("ZZ_TEST_KEY=\nZZ_TEST_MODEL=from-env\n", encoding="utf-8")
        old = {k: os.environ.get(k) for k in ("ZZ_TEST_KEY", "ZZ_TEST_MODEL")}
        os.environ["ZZ_TEST_KEY"] = "dummy"
        os.environ["ZZ_TEST_MODEL"] = "from-shell"
        try:
            load_env_file(env)
            assert os.environ["ZZ_TEST_KEY"] == "dummy"
            assert os.environ["ZZ_TEST_MODEL"] == "from-env"
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


# ── CGU AIR key saved from Settings > Connection ─────────────────────────────

def test_write_env_value_keeps_other_lines():
    from utils import write_env_value
    with tempfile.TemporaryDirectory() as d:
        env, template = Path(d) / ".env", Path(d) / ".env.example"
        template.write_text("# comment\nCGU_API_KEY=\nCGU_MODEL=m1\n", encoding="utf-8")
        write_env_value(env, "CGU_API_KEY", "sk-first-0000000000", template=template)
        assert env.read_text(encoding="utf-8") == "# comment\nCGU_API_KEY=sk-first-0000000000\nCGU_MODEL=m1\n"
        env.write_text("CGU_MODEL=m2\nCGU_API_KEY=old\nexport CGU_API_KEY=older\n", encoding="utf-8")
        write_env_value(env, "CGU_API_KEY", "sk-second-000000000")
        assert env.read_text(encoding="utf-8") == "CGU_MODEL=m2\nCGU_API_KEY=sk-second-000000000\n"


class _FakeModels:
    def __init__(self, outcome):
        self.outcome = outcome

    def list(self):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return [SimpleNamespace(id=m) for m in self.outcome]


def _key_client(outcome, seen):
    def make(api_key=None):
        seen.append(api_key)
        client = SimpleNamespace(models=_FakeModels(outcome))
        client.with_options = lambda **_: client
        return client
    return make


def _auth_error():
    import httpx
    from openai import AuthenticationError
    response = httpx.Response(401, request=httpx.Request("GET", "https://example.com/v1/models"))
    return AuthenticationError("invalid_api_key", response=response, body=None)


def _with_temp_env(fn, outcome):
    """Run fn(client, env_path, seen) with a temp .env, a fake CGU AIR and the real key restored after."""
    import os
    seen: list = []
    old = (settings_router.ENV_PATH, settings_router.ENV_TEMPLATE, settings_router.get_llm_client, os.environ.get("CGU_API_KEY"))
    with tempfile.TemporaryDirectory() as d, _TempSettings():
        settings_router.ENV_PATH = Path(d) / ".env"
        settings_router.ENV_TEMPLATE = Path(d) / ".env.example"
        settings_router.ENV_TEMPLATE.write_text("CGU_API_KEY=\nCGU_MODEL=x\n", encoding="utf-8")
        settings_router.get_llm_client = _key_client(outcome, seen)
        try:
            return fn(TestClient(app, base_url="http://localhost"), settings_router.ENV_PATH, seen)
        finally:
            settings_router.ENV_PATH, settings_router.ENV_TEMPLATE, settings_router.get_llm_client = old[:3]
            if old[3] is None:
                os.environ.pop("CGU_API_KEY", None)
            else:
                os.environ["CGU_API_KEY"] = old[3]


KEY = "sk-mercury-test-0123456789abcdef"


def test_api_key_is_checked_saved_and_never_returned():
    import os

    def run(c, env, seen):
        r = c.put("/api/settings/api-key", json={"api_key": f"  {KEY}\n"})
        assert r.status_code == 200, r.text
        assert KEY not in r.text
        assert r.json()["status"]["api_key_configured"] is True and r.json()["warning"] is None
        assert seen == [KEY]  # checked with the new key before saving
        assert env.read_text(encoding="utf-8") == f"CGU_API_KEY={KEY}\nCGU_MODEL=x\n"
        assert os.environ["CGU_API_KEY"] == KEY  # live without a restart
        assert KEY not in c.get("/api/settings").text
        r = c.delete("/api/settings/api-key")
        assert r.status_code == 200 and r.json()["status"]["api_key_configured"] is False
        assert env.read_text(encoding="utf-8").startswith("CGU_API_KEY=\n")
    _with_temp_env(run, DEFAULT_MODELS)


def test_api_key_rejected_by_cgu_air_is_not_saved():
    def run(c, env, _):
        r = c.put("/api/settings/api-key", json={"api_key": KEY})
        assert r.status_code == 400 and "did not accept" in r.json()["detail"]
        assert not env.exists()
    _with_temp_env(run, _auth_error())


def test_api_key_that_cannot_be_checked_is_saved_with_a_warning():
    def run(c, env, _):
        r = c.put("/api/settings/api-key", json={"api_key": KEY})
        assert r.status_code == 200 and "Could not reach" in r.json()["warning"]
        assert KEY in env.read_text(encoding="utf-8")
    _with_temp_env(run, ConnectionError("offline"))


def test_api_key_with_a_newline_or_odd_characters_is_refused():
    def run(c, env, seen):
        for bad in [KEY + "\nCGU_BASE_URL=https://evil.example", "short", "sk-mercury key with spaces 12345", 'sk-"quoted"-0123456789']:
            r = c.put("/api/settings/api-key", json={"api_key": bad})
            assert r.status_code == 400, bad
        assert not env.exists() and seen == []
    _with_temp_env(run, DEFAULT_MODELS)


def test_api_key_can_only_be_changed_from_this_computer():
    def run(_, env, seen):
        other_host = TestClient(app, base_url="http://attacker.example")  # DNS rebinding
        assert other_host.put("/api/settings/api-key", json={"api_key": KEY}).status_code == 403
        local = TestClient(app, base_url="http://localhost")
        r = local.put("/api/settings/api-key", json={"api_key": KEY}, headers={"Origin": "https://attacker.example"})
        assert r.status_code == 403
        assert local.delete("/api/settings/api-key", headers={"Origin": "https://attacker.example"}).status_code == 403
        r = local.put("/api/settings/api-key", json={"api_key": KEY}, headers={"Origin": "http://localhost:5173"})
        assert r.status_code == 200
        assert seen == [KEY]
    _with_temp_env(run, DEFAULT_MODELS)


def test_api_key_missing_model_gives_a_warning():
    def run(c, env, _):
        r = c.put("/api/settings/api-key", json={"api_key": KEY})
        warning = r.json()["warning"]
        assert r.status_code == 200 and "gpt-6.2-sol" in warning and "gpt-5.6-luna" in warning
    _with_temp_env(run, ["some-other-model"])

    def every_model_there(c, env, _):
        assert c.put("/api/settings/api-key", json={"api_key": KEY}).json()["warning"] is None
    _with_temp_env(every_model_there, DEFAULT_MODELS)


# ── AI models per job ─────────────────────────────────────────────────────────

def test_model_presets_and_custom_choice():
    assert models_for(AppSettings()) == PRESETS["balanced"] == {
        "summary": "gpt-6.2-sol", "vision": "gpt-6.2-sol", "ask_ai": "gpt-5.6-luna", "digest": "gpt-5.6-luna"}
    saver = AppSettings.model_validate({"models": {"preset": "saver", "summary": "ignored-unless-custom"}})
    assert set(models_for(saver).values()) == {"gpt-5.6-luna"}
    custom = AppSettings.model_validate({"models": {"preset": "custom", "summary": "gpt-6.1-sol", "ask_ai": "gpt-6.2-sol"}})
    # A job left empty in custom falls back to the balanced choice.
    assert models_for(custom) == {"summary": "gpt-6.1-sol", "vision": "gpt-6.2-sol", "ask_ai": "gpt-6.2-sol", "digest": "gpt-5.6-luna"}
    assert model_for("ask_ai", custom) == "gpt-6.2-sol"


def test_old_settings_file_without_models_uses_balanced():
    with _TempSettings() as path:
        path.write_text(json.dumps({"version": 1, "profile": {"program": "Demo"}}), encoding="utf-8")
        loaded = load_settings()
        assert loaded.profile.program == "Demo" and loaded.models.preset == "balanced"
        assert model_for("summary") == "gpt-6.2-sol"  # read from the saved file


def test_model_choice_refuses_odd_values():
    for bad in ({"preset": "fastest"}, {"preset": "custom", "summary": "gpt\nCGU_API_KEY=x"}, {"preset": "custom", "vision": "a b"}):
        try:
            AppSettings.model_validate({"models": bad})
        except ValidationError:
            continue
        raise AssertionError(f"accepted {bad}")


def test_status_and_envelope_show_the_models():
    with _TempSettings():
        c = _client()
        body = c.get("/api/settings").json()
        assert body["status"]["models"] == PRESETS["balanced"]
        meta = body["model_meta"]
        assert [t["id"] for t in meta["tasks"]] == ["summary", "vision", "ask_ai", "digest"]
        assert meta["presets"]["quality"]["ask_ai"] == "gpt-6.2-sol" and meta["default_preset"] == "balanced"
        settings = body["settings"]
        settings["models"] = {"preset": "custom", "summary": "gpt-6.1-sol", "vision": "", "ask_ai": "", "digest": ""}
        r = c.put("/api/settings", json=settings)
        assert r.status_code == 200 and r.json()["status"]["models"]["summary"] == "gpt-6.1-sol"


def test_model_list_shows_chat_models_with_notes():
    import os

    def run(c, env, seen):
        os.environ["CGU_API_KEY"] = KEY
        body = c.get("/api/settings/models").json()
        assert body["error"] is None
        ids = [m["id"] for m in body["models"]]
        assert ids == ["gpt-5.6-luna", "gpt-6.2-sol", "gemma-4-26b-a4b-it", "gpt-6.1-sol", "nemotron-3-super-120b-a12b"]
        by_id = {m["id"]: m for m in body["models"]}
        assert by_id["nemotron-3-super-120b-a12b"]["pictures"] is False and by_id["gpt-6.2-sol"]["pictures"] is True
        assert "not for summaries" in by_id["gemma-4-26b-a4b-it"]["note"]
        assert "Not tested" in by_id["gpt-6.1-sol"]["note"]
        assert KEY not in json.dumps(body) and seen == [KEY]
        assert TestClient(app, base_url="http://attacker.example").get("/api/settings/models").status_code == 403
        os.environ.pop("CGU_API_KEY")
        body = c.get("/api/settings/models").json()
        assert body["models"] == [] and "Add your CGU AIR key" in body["error"]
    _with_temp_env(run, ["nemotron-3-super-120b-a12b", "bge-m3", "gpt-6.1-sol", "gpt-6.2-sol", "gemma-4-26b-a4b-it", "gpt-5.6-luna"])

    def offline(c, env, _):
        os.environ["CGU_API_KEY"] = KEY
        body = c.get("/api/settings/models").json()
        assert body["models"] == [] and "Could not reach" in body["error"]
    _with_temp_env(offline, ConnectionError("offline"))


def test_prompt_tools_use_the_summary_model():
    calls = []

    class FakeCompletions:
        def create(self, **kwargs):
            calls.append(kwargs)
            text = "You are CGU Mail Copilot. Today is {{today}}." if len(calls) == 1 else "Priority: Low"
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text), finish_reason="stop")])

    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))
    old = (settings_router.get_llm_client, settings_router.cgu_api_key)
    settings_router.get_llm_client = lambda: fake_client
    settings_router.cgu_api_key = lambda: "test-key"
    try:
        with _TempSettings():
            save_settings(AppSettings.model_validate({"models": {"preset": "saver"}}))
            c = _client()
            r = c.post("/api/settings/write-prompt", json={"description": "Master's student, courses first."})
            assert r.status_code == 200 and r.json()["model"] == "gpt-5.6-luna"
            # Test the prompt uses the unsaved choice on the page, like the unsaved prompt.
            unsaved = AppSettings.model_validate({"models": {"preset": "quality"}}).model_dump()
            r = c.post("/api/settings/test-summary", json={"settings": unsaved, "email_text": "x" * 40})
            assert r.status_code == 200 and r.json()["model"] == "gpt-6.2-sol"
        assert [k["model"] for k in calls] == ["gpt-5.6-luna", "gpt-6.2-sol"]
    finally:
        settings_router.get_llm_client, settings_router.cgu_api_key = old


def _main():
    fns = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    passed = failed = 0
    for name, fn in fns:
        try:
            fn()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL  {name}: {type(exc).__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed, {passed + failed} total")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())

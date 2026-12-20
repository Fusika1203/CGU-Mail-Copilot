"""Regression tests for the Digest feature.

Runs WITHOUT pytest (``python tests/test_digest.py`` from the project root) since
pytest is not a project dependency, but every check is a plain ``test_*`` function
so ``pytest`` also discovers them if it is ever installed.

No network / CGU AIR calls: the LLM client is faked and a throwaway SQLite file is
used, so this never spends token quota.
"""
from __future__ import annotations

import logging
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

# The digest error paths call logger.exception(); silence it so the intentional
# error-path tests don't print scary (but expected) tracebacks.
logging.getLogger("cgu.digest").setLevel(logging.CRITICAL)

# Make the project root importable when run as a script.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pydantic import ValidationError

from backend.deps import db_rows_to_summaries
from backend.schemas import DigestRequest, FetchRequest
from backend.routers import digest as digest_mod
from backend.routers.digest import (
    _parse_received, _in_range, _select_emails, _needs_action, RANGE_DAYS, DIGEST_MAX_EMAILS,
)
from fastapi import HTTPException

NOW = datetime(2026, 7, 22, 12, 0, 0, tzinfo=timezone.utc)


def _summary(priority="High", etype="admin", deadline="2026-07-25", short_en="Do the thing"):
    return (
        f"Priority: {priority}\n"
        f"Email type: {etype}\n"
        f"Language detected: English\n"
        f"English subject: Test subject\n"
        f"One-sentence Vietnamese summary: Tom tat\n"
        f"Short English summary: {short_en}\n"
        f"Required actions: Lam viec\n"
        f"Required actions (English): Do the task\n"
        f"Deadline or important date: {deadline}\n"
        f"Suggested next step: Buoc tiep theo\n"
    )


def _mk(id, days_ago, priority="High", etype="admin", summary=None, subject="Subject",
        sender_email="prof@cgu.edu.tw", sender_name="Prof"):
    dt = NOW.replace(microsecond=123456) - _timedelta(days_ago)
    return {
        "id": id,
        "message_uid": f"uid{id}",
        "subject": subject,
        "sender_name": sender_name,
        "sender_email": sender_email,
        "received_time": dt.isoformat(),
        "has_attachments": False,
        "attachment_names": [],
        "summary": _summary(priority, etype) if summary is None else summary,
        "processed_at": "2026-07-22T00:00:00",
        "priority": priority,
        "email_type": etype,
        "subject_en": "Test subject",
        "one_sentence_summary": "Tom tat",
        "short_english_summary": "Do the thing",
        "deadline": "2026-07-25",
        "required_actions": "Lam viec",
        "required_actions_en": "Do the task",
        "suggested_next_step": "Buoc tiep theo",
        "suggested_next_step_en": "Next step",
    }


def _timedelta(days):
    from datetime import timedelta
    return timedelta(days=days)


def _req(**kw):
    base = dict(digest_range="All", language="English", cgu_only=False,
               include_low_priority=True, max_emails=20, priorities=[], email_types=[])
    base.update(kw)
    return DigestRequest(**base)


# ── Phase 1.1: timestamp parsing ──────────────────────────────────────────────

def test_needs_action_tolerates_model_wording():
    no_action = [
        "No action required", "No action required.", "No required action. Registration is optional.",
        "No action required because the scholarship is for R.O.C. students.",
        "No mandatory action is required; registration is optional.",
        "Optional: register at https://forms.example.com if interested.", "None", "",
    ]
    for text in no_action:
        assert not digest_mod._needs_action({"required_actions_en": text}), text
    assert digest_mod._needs_action({"required_actions_en": "Submit the form by 2026-12-14."})
    assert digest_mod._needs_action({"required_actions_en": "- Optional: attend the talk\n- Submit the form"})
    # The English copy decides; a reading-language "nothing to do" in Vietnamese does not hide it.
    assert not digest_mod._needs_action({"required_actions": "Không cần làm gì", "required_actions_en": "No action required"})
    assert digest_mod._needs_action({"required_actions": "Nộp đơn", "required_actions_en": ""})


def test_parse_received_microseconds_and_tz():
    dt = _parse_received("2026-06-26 18:33:43.674000+00:00")
    assert dt is not None and dt.tzinfo is not None
    assert (dt.year, dt.month, dt.day, dt.hour) == (2026, 6, 26, 18)


def test_parse_received_trailing_z():
    dt = _parse_received("2026-06-26T18:33:43Z")
    assert dt is not None and dt.utcoffset().total_seconds() == 0


def test_parse_received_naive_assumed_utc():
    dt = _parse_received("2026-06-26 18:33:43")
    assert dt is not None and dt.tzinfo is not None


def test_parse_received_invalid_returns_none():
    assert _parse_received("not-a-date") is None
    assert _parse_received("") is None


def test_in_range_excludes_unparseable_in_bounded_range():
    assert _in_range("garbage", 7, NOW) is False       # bounded range → excluded
    assert _in_range("garbage", None, NOW) is True      # no date filter → kept


# ── Phase 1.1/1.2: range boundaries ───────────────────────────────────────────

def test_range_boundaries():
    # Undated emails, so only the received date decides (deadlines are tested separately).
    emails = [{**_mk(i, d), "deadline": "Not specified"} for i, d in [(1, 0), (2, 2), (3, 5), (4, 10), (5, 40)]]
    def ids(rng):
        return [e["id"] for e in _select_emails(emails, _req(digest_range=rng), NOW)]
    assert ids("Today") == [1]                       # within 24h
    assert set(ids("Last 3 days")) == {1, 2}         # within 72h
    assert set(ids("Last 7 days")) == {1, 2, 3}
    assert set(ids("Last 30 days")) == {1, 2, 3, 4}
    assert set(ids("All")) == {1, 2, 3, 4, 5}


# ── Phase 1.2: selection order + cap ──────────────────────────────────────────

def test_due_or_overdue_emails_join_the_window():
    now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
    old = "2026-10-01 09:00:00+00:00"  # received well before a 7-day window
    base = {"summary": "x", "priority": "High", "email_type": "admin", "received_time": old}
    due_soon = {**base, "id": 1, "deadline": "2026-12-03", "required_actions": "No action required"}
    overdue_open = {**base, "id": 2, "deadline": "2026-11-20", "required_actions": "- Apply online"}
    overdue_info = {**base, "id": 3, "deadline": "2026-11-20", "required_actions": "No action required"}
    far_future = {**base, "id": 4, "deadline": "2027-02-01", "required_actions": "- Apply"}
    long_overdue = {**base, "id": 5, "deadline": "2026-09-01", "required_actions": "- Apply"}
    no_date = {**base, "id": 6, "deadline": "Not specified", "required_actions": "- Apply"}
    req = DigestRequest(digest_range="Last 7 days")
    got = {e["id"] for e in _select_emails([due_soon, overdue_open, overdue_info, far_future, long_overdue, no_date], req, now)}
    assert got == {1, 2}, got


def test_priority_order_then_newest_within_priority():
    # id order (newest-first input): 1 Low(newest), 2 High, 3 High(older), 4 Medium
    emails = [_mk(1, 0, "Low"), _mk(2, 1, "High"), _mk(3, 2, "High"), _mk(4, 3, "Medium")]
    ids = [e["id"] for e in _select_emails(emails, _req(), NOW)]
    assert ids == [2, 3, 4, 1]  # High(newest→older), Medium, Low


def test_cap_at_20():
    emails = [_mk(i, i % 25, "High") for i in range(1, 41)]
    sel = _select_emails(emails, _req(max_emails=20), NOW)
    assert len(sel) == DIGEST_MAX_EMAILS == 20


def test_cgu_only_filter():
    emails = [
        _mk(1, 0, sender_email="prof@cgu.edu.tw"),
        _mk(2, 0, sender_email="news@kaggle.com", sender_name="Kaggle", subject="Newsletter",
            summary=_summary().replace("Test subject", "external")),
    ]
    on = [e["id"] for e in _select_emails(emails, _req(cgu_only=True), NOW)]
    off = {e["id"] for e in _select_emails(emails, _req(cgu_only=False), NOW)}
    assert on == [1]
    assert off == {1, 2}


def test_priority_and_type_filters():
    emails = [_mk(1, 0, "High", "thesis"), _mk(2, 0, "Low", "event"), _mk(3, 0, "Medium", "thesis")]
    only_high = {e["id"] for e in _select_emails(emails, _req(priorities=["High"]), NOW)}
    only_thesis = {e["id"] for e in _select_emails(emails, _req(email_types=["thesis"]), NOW)}
    assert only_high == {1}
    assert only_thesis == {1, 3}


def test_exclude_low_when_no_priority_selected():
    emails = [_mk(1, 0, "High"), _mk(2, 0, "Low")]
    excl = {e["id"] for e in _select_emails(emails, _req(include_low_priority=False), NOW)}
    incl = {e["id"] for e in _select_emails(emails, _req(include_low_priority=True), NOW)}
    assert excl == {1}
    assert incl == {1, 2}


def test_empty_summary_excluded():
    emails = [_mk(1, 0), _mk(2, 0, summary="   ")]
    ids = {e["id"] for e in _select_emails(emails, _req(), NOW)}
    assert ids == {1}


# ── Phase 2.1: request validation ─────────────────────────────────────────────

def test_validation_rejects_bad_values():
    for bad in [{"max_emails": 0}, {"max_emails": -1}, {"max_emails": 21},
                {"digest_range": "Yesterday"}, {"language": "Klingon"},
                {"priorities": ["Urgent"]}, {"email_types": ["spam"]}]:
        try:
            _req(**bad)
            raise AssertionError(f"expected ValidationError for {bad}")
        except ValidationError:
            pass


def test_validation_dedup_and_normalize():
    r = _req(priorities=["High", "High", "Low"], email_types=["Thesis", "thesis", "LAB"])
    assert r.priorities == ["High", "Low"]
    assert r.email_types == ["thesis", "lab"]


def test_cgu_domain_filter_defaults_off():
    assert DigestRequest().cgu_only is False
    assert FetchRequest().cgu_only is False


# ── Phase 2.2 / endpoint: fake LLM, temp DB ───────────────────────────────────

class _FakeMsg:
    def __init__(self, content): self.content = content
class _FakeChoice:
    def __init__(self, content): self.message = _FakeMsg(content)
class _FakeResp:
    def __init__(self, content): self.choices = [_FakeChoice(content)]
class _APITimeoutError(Exception):
    pass
class _FakeCompletions:
    def __init__(self, mode): self.mode = mode
    def create(self, **kw):
        if self.mode == "timeout": raise _APITimeoutError("timed out")
        if self.mode == "error": raise RuntimeError("gateway boom")
        if self.mode == "empty": return _FakeResp("")
        if self.mode == "no_citation":
            return _FakeResp("# CGU Mail Digest\n\n## Executive summary\nAll good, nothing urgent.")
        if self.mode == "bad_citation":
            return _FakeResp("# CGU Mail Digest\n\n## Must do\n- Submit form [Email #999]")
        return _FakeResp("# CGU Mail Digest\n\n## Executive summary\nAll good.\n\n## Must do\n- Submit form by the deadline [Email #1]")
class _FakeClient:
    def __init__(self, mode): self.chat = type("C", (), {"completions": _FakeCompletions(mode)})()


def _with_temp_db_and_client(mode, rows_summaries, run):
    """Point digest at a throwaway DB + fake client, run `run(req)`, then restore."""
    tmp = Path(tempfile.mkdtemp()) / "emails.db"
    conn = sqlite3.connect(tmp)
    conn.execute("""CREATE TABLE processed_emails (
        id INTEGER PRIMARY KEY, message_uid TEXT, subject TEXT, sender_name TEXT,
        sender_email TEXT, received_time TEXT, has_attachments INTEGER,
        attachment_names TEXT, summary TEXT, processed_at TEXT)""")
    for i, s in enumerate(rows_summaries, start=1):
        conn.execute(
            "INSERT INTO processed_emails VALUES (?,?,?,?,?,?,?,?,?,?)",
            (i, f"uid{i}", "Subject", "Prof", "prof@cgu.edu.tw",
             NOW.isoformat(), 0, "[]", s, "2026-07-22T00:00:00"),
        )
    conn.commit(); conn.close()

    orig_db, orig_client = digest_mod.DB_PATH, digest_mod.get_llm_client
    digest_mod.DB_PATH = tmp
    digest_mod.get_llm_client = lambda: _FakeClient(mode)
    try:
        return run()
    finally:
        digest_mod.DB_PATH, digest_mod.get_llm_client = orig_db, orig_client


def test_endpoint_uses_the_digest_model_from_settings():
    from backend.services import model_routing
    from backend.services.settings_store import AppSettings
    models = []

    class Recording(_FakeCompletions):
        def create(self, **kw):
            models.append(kw["model"])
            return super().create(**kw)

    client = _FakeClient("ok")
    client.chat.completions = Recording("ok")
    original = model_routing.load_settings
    model_routing.load_settings = lambda: AppSettings.model_validate({"models": {"preset": "custom", "digest": "gpt-6.1-sol"}})
    try:
        def run():
            digest_mod.get_llm_client = lambda: client
            return digest_mod.generate_digest(_req())
        _with_temp_db_and_client("ok", [_summary("High")], run)
    finally:
        model_routing.load_settings = original
    assert models == ["gpt-6.1-sol"]


def test_prompt_states_todays_date():
    # ASK-1: "Must do" and the weekly plan need today's date, as Ask AI already has.
    from datetime import date
    assert "Today's date: 2026-12-14." in digest_mod._build_prompt(_req(), "ctx", today=date(2026, 12, 14))
    assert f"Today's date: {date.today().isoformat()}." in digest_mod._build_prompt(_req(), "ctx")


def test_endpoint_sends_todays_date_to_the_model():
    from datetime import date
    prompts = []

    class Recording(_FakeCompletions):
        def create(self, **kw):
            prompts.append(kw["messages"][-1]["content"])
            return super().create(**kw)

    client = _FakeClient("ok")
    client.chat.completions = Recording("ok")

    def run():
        digest_mod.get_llm_client = lambda: client
        return digest_mod.generate_digest(_req())
    _with_temp_db_and_client("ok", [_summary("High")], run)
    assert len(prompts) == 1 and f"Today's date: {date.today().isoformat()}." in prompts[0]


def test_endpoint_success_returns_ids_and_count():
    resp = _with_temp_db_and_client(
        "ok", [_summary("High"), _summary("Low"), _summary("Medium")],
        lambda: digest_mod.generate_digest(_req()),
    )
    assert resp.email_count == 3
    assert set(resp.email_ids_used) == {1, 2, 3}
    assert "CGU Mail Digest" in resp.digest


def test_endpoint_empty_response_is_handled_not_crash():
    resp = _with_temp_db_and_client(
        "empty", [_summary("High")],
        lambda: digest_mod.generate_digest(_req()),
    )
    assert "empty response" in resp.digest.lower()
    assert resp.email_ids_used == [1]  # still reports what it tried


def test_endpoint_timeout_raises_504():
    try:
        _with_temp_db_and_client("timeout", [_summary("High")],
                                 lambda: digest_mod.generate_digest(_req()))
        raise AssertionError("expected HTTPException")
    except HTTPException as e:
        assert e.status_code == 504


def test_without_a_key_the_digest_says_where_to_add_it():
    original = digest_mod.cgu_api_key
    digest_mod.cgu_api_key = lambda: ""
    try:
        _with_temp_db_and_client("error", [_summary("High")], lambda: digest_mod.generate_digest(_req()))
        raise AssertionError("expected HTTPException")
    except HTTPException as e:
        assert e.status_code == 503 and "Settings > Connection" in e.detail
    finally:
        digest_mod.cgu_api_key = original


def test_endpoint_api_error_raises_502():
    try:
        _with_temp_db_and_client("error", [_summary("High")],
                                 lambda: digest_mod.generate_digest(_req()))
        raise AssertionError("expected HTTPException")
    except HTTPException as e:
        assert e.status_code == 502


def test_endpoint_asks_once_more_when_the_citation_is_missing():
    # OPS-3: the first digest cites nothing, the second one does.
    calls = []

    class FixedOnRetry(_FakeCompletions):
        def create(self, **kw):
            calls.append(kw["messages"])
            return _FakeCompletions("no_citation" if len(calls) == 1 else "ok").create(**kw)

    client = _FakeClient("ok")
    client.chat.completions = FixedOnRetry("ok")

    def run():
        digest_mod.get_llm_client = lambda: client
        return digest_mod.generate_digest(_req())
    resp = _with_temp_db_and_client("ok", [_summary("High")], run)
    assert "[Email #1]" in resp.digest and len(calls) == 2
    assert "#1" in calls[1][-1]["content"]


def test_endpoint_missing_citation_raises_502():
    # Mirrors chat.py's grounding guarantee: a digest with zero [Email #ID]
    # citations is rejected rather than shown to the user as if it were grounded.
    try:
        _with_temp_db_and_client("no_citation", [_summary("High")],
                                 lambda: digest_mod.generate_digest(_req()))
        raise AssertionError("expected HTTPException")
    except HTTPException as e:
        assert e.status_code == 502
        assert "citation" in e.detail.lower()


def test_endpoint_invalid_citation_raises_502():
    # Citing an ID that was never sent to the model must also be rejected.
    try:
        _with_temp_db_and_client("bad_citation", [_summary("High")],
                                 lambda: digest_mod.generate_digest(_req()))
        raise AssertionError("expected HTTPException")
    except HTTPException as e:
        assert e.status_code == 502
        assert "citation" in e.detail.lower()


def test_endpoint_no_matches_returns_message_no_llm_call():
    # cgu_only with a non-CGU email → nothing selected → no LLM call, friendly message.
    resp = _with_temp_db_and_client(
        "error",  # would raise if the LLM were called
        [_summary("High")],
        lambda: digest_mod.generate_digest(
            DigestRequest(digest_range="All", language="English", cgu_only=True,
                          include_low_priority=True, max_emails=20,
                          priorities=["High"], email_types=["scholarship"])),  # type won't match 'admin'
    )
    assert "No emails found" in resp.digest
    assert resp.email_count == 0


# ── standalone runner (no pytest needed) ──────────────────────────────────────


def test_needs_action_ignores_translated_no_action():
    # The reading language may be Chinese, Vietnamese or Thai; "no action" in any of them
    # must not count as a to-do (it used to, because only the English text was matched).
    for v in ["No action required", "No action required.", "不需要採取行動", "無需採取任何行動。",
              "Không cần hành động", "ไม่ต้องดำเนินการ", "", None]:
        assert not _needs_action({"required_actions": v}), v
    assert _needs_action({"required_actions": "- Submit the form by Dec 22"})
    assert _needs_action({"required_actions": "繳交申請表"})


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

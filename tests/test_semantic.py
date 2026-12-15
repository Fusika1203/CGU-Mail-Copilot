"""Tests for the search by meaning (backend/services/semantic.py).

Run from the project root with ``python tests/test_semantic.py``. A fake client returns
hand-made vectors, and the databases are temporary files: no CGU AIR calls, no quota.
"""
from __future__ import annotations

import logging
import sqlite3
import sys
import tempfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="backslashreplace")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

from backend.services import semantic
from backend.services.llm_calls import create_embeddings

logging.getLogger("cgu.semantic").setLevel(logging.CRITICAL)
TODAY = date(2026, 12, 15)


def _email(email_id: int, subject_en: str, summary: str = "", deadline: str = "") -> dict:
    return {
        "id": email_id, "subject": "", "subject_en": subject_en, "summary": "Priority: Low",
        "short_english_summary": summary, "deadline": deadline, "received_time": f"2026-12-{email_id:02d}T08:00:00",
    }


SCHOLARSHIP = _email(1, "Scholarship application for international students", "Apply by 2026-12-22.", "2026-12-22")
DORM = _email(2, "Dormitory application for next semester", "Apply online by 2026-12-29.", "2026-12-29")
LECTURE = _email(3, "Lecture on medical imaging", "The lecture is on 2026-12-17.", "2026-12-17")
INBOX = [SCHOLARSHIP, DORM, LECTURE]


class _FakeClient:
    """Embeds a text as the axis of the first topic word it holds; ``fail`` raises instead."""

    AXES = {"scholarship": 0, "money": 0, "dormitory": 1, "room": 1, "lecture": 2, "x-ray": 2}

    def __init__(self, fail: Exception | None = None):
        self.fail = fail
        self.calls: list[list[str]] = []
        self.embeddings = SimpleNamespace(create=self._create)

    def _create(self, *, model, input, timeout):
        self.calls.append(list(input))
        if self.fail:
            raise self.fail
        return SimpleNamespace(data=[SimpleNamespace(embedding=self._vector(text.lower())) for text in input])

    def _vector(self, text: str) -> list[float]:
        vector = [0.0, 0.0, 0.0, 3.0]  # not unit length on purpose; a shared part keeps texts a little similar
        axis = next((axis for word, axis in self.AXES.items() if word in text), None)
        if axis is not None:
            vector[axis] = 6.0
        return vector


def _with_db(check) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        check(Path(directory) / "emails.db")


def _search(db: Path, question: str, client: _FakeClient, emails: list[dict] = INBOX, top_k: int = 5) -> list[int]:
    results = semantic.search_emails(emails, question, top_k, db_path=db, get_client=lambda: client, today=TODAY)
    return [candidate.email["id"] for candidate in results]


def test_finds_an_email_that_shares_no_word_with_the_question():
    def check(db):
        client = _FakeClient()
        results = semantic.search_emails(
            INBOX, "Does the school give money to newcomers?", 5, db_path=db, get_client=lambda: client, today=TODAY
        )
        assert [c.email["id"] for c in results] == [1]
        assert results[0].matched_terms == () and results[0].matched_fields == ("meaning",)
        assert 0.8 < results[0].score <= 1.0  # a cosine: the vectors are made unit length
    _with_db(check)


def test_keywords_alone_when_cgu_air_fails():
    def check(db):
        down = _FakeClient(fail=ConnectionError("secret address"))
        assert _search(db, "When is the dormitory application deadline?", down)[0] == 2
        assert _search(db, "Where can I get a room?", down) == []
        assert len(down.calls) == 2  # the question fails first, so no email is sent
    _with_db(check)


def test_vectors_are_saved_once_and_follow_the_text():
    def check(db):
        client = _FakeClient()
        _search(db, "Where can I get a room?", client)
        assert [len(call) for call in client.calls] == [1, 3]
        _search(db, "Where can I get a room?", client)
        assert [len(call) for call in client.calls] == [1, 3, 1]  # only the question again

        # Summarized again: the new text gets its own vector and the old one is deleted.
        changed = [SCHOLARSHIP, _email(2, "Lecture moved to another hall"), LECTURE]
        assert _search(db, "Where can I get a room?", client, changed) == []
        assert client.calls[-1] == [semantic.email_text(changed[1])]
        # A deleted email leaves no vector behind.
        _search(db, "Where can I get a room?", client, [SCHOLARSHIP])
        with sqlite3.connect(db) as conn:
            count = conn.execute("SELECT COUNT(*) FROM email_vectors").fetchone()[0]
        conn.close()
        assert count == 1
    _with_db(check)


def test_a_question_waits_for_a_few_emails_only():
    def check(db):
        started = []
        original, semantic.index_in_background = semantic.index_in_background, started.append
        try:
            many = [_email(i, f"Lecture number {i}") for i in range(1, semantic.INLINE_LIMIT + 11)]
            client = _FakeClient()
            _search(db, "Where can I get a room?", client, many)
            assert sum(map(len, client.calls)) == 1 + semantic.INLINE_LIMIT and started == [db]
        finally:
            semantic.index_in_background = original
    _with_db(check)


def test_only_close_emails_are_returned():
    from backend.services.retrieval import RetrievalCandidate

    emails = [_email(i, f"Notice {i}") for i in range(1, 7)]
    word = RetrievalCandidate(email=emails[4], score=20.0, matched_terms=("notice",), matched_fields=("subject_en",), exact_matches=0)
    side = RetrievalCandidate(email=emails[5], score=9.0, matched_terms=("notice",), matched_fields=("subject_en",), exact_matches=0)
    similarity = {1: 0.70, 2: 0.66, 3: 0.58, 4: 0.30, 5: 0.40, 6: 0.41}
    ids = lambda found, sims, k=10: [c.email["id"] for c in semantic.combine(found, emails, sims, k)]
    # 3 is too far below the best; of the far keyword matches only the first stays, at the end.
    assert ids([word, side], similarity) == [1, 2, 5]
    assert ids([word, side], similarity, 2) == [1, 2]
    # Nothing is close: the keyword results stay as they are, and without any there is no match.
    far = {email_id: 0.49 for email_id in similarity}
    assert ids([word, side], far) == [5, 6] and ids([], far) == [] and ids([], {}) == []
    # A keyword match breaks a tie between two equally close emails.
    assert ids([word], {**similarity, 5: 0.70}) == [5, 1, 2]
    # An email saved a moment ago has no vector yet: its keywords still find it.
    assert 5 in ids([word], {k: v for k, v in similarity.items() if k != 5})


def test_questions_about_a_date():
    def check(db):
        client = _FakeClient()
        # No topic: a vector cannot compare dates, so nothing is sent.
        assert _search(db, "What is due on 2026-12-22?", client) == [1] and client.calls == []
        assert _search(db, "What is due on 2026-03-03?", client) == [] and client.calls == []
        # A topic and a date: the email with the date first, then the closest in meaning.
        others = INBOX + [_email(4, "Lecture on sleep", "The lecture is on 2026-11-02.", "2026-11-02")]
        assert _search(db, "Which lecture is on 2026-12-17?", client, others) == [3, 4]
    _with_db(check)


def test_empty_values_are_not_embedded():
    text = semantic.email_text({**DORM, "required_actions_en": "No action required.", "attachment_summary": "None"})
    assert text == "Dormitory application for next semester\nApply online by 2026-12-29."


def test_embeddings_wait_out_a_rate_limit():
    class Busy(Exception):
        status_code = 429

    class Client(_FakeClient):
        def _create(self, **kwargs):
            if not self.calls:
                self.calls.append([])
                raise Busy("請 2 秒後再試")
            return super()._create(**kwargs)

    waits: list[float] = []
    response = create_embeddings(Client(), sleep=waits.append, model="bge-m3", input=["room"], timeout=1)
    assert waits == [3.0] and len(response.data) == 1
    try:
        create_embeddings(Client(), max_wait=1, sleep=waits.append, model="bge-m3", input=["room"], timeout=1)
        raise AssertionError("a longer wait than allowed must fail")
    except Busy:
        pass


def test_background_index_never_raises_and_needs_a_key():
    def check(db):
        semantic.index_saved_emails(db)  # no database yet
        assert not db.exists()
        sqlite3.connect(db).close()
        original_key, original_client = semantic.cgu_api_key, semantic.get_llm_client
        semantic.get_llm_client = lambda: (_ for _ in ()).throw(AssertionError("no client without a key"))
        try:
            semantic.cgu_api_key = lambda: ""
            semantic.index_saved_emails(db)
            semantic.cgu_api_key = lambda: "dummy"
            semantic.index_saved_emails(db)  # no table: logged, not raised
            assert not semantic._INDEX_LOCK.locked()
        finally:
            semantic.cgu_api_key, semantic.get_llm_client = original_key, original_client
    _with_db(check)


def _main() -> int:
    tests = [(name, func) for name, func in sorted(globals().items()) if name.startswith("test_") and callable(func)]
    passed = failed = 0
    for name, func in tests:
        try:
            func()
            print(f"  PASS  {name}")
            passed += 1
        except Exception as exc:
            print(f"  FAIL  {name}: {type(exc).__name__}: {exc}")
            failed += 1
    print(f"\n{passed} passed, {failed} failed, {passed + failed} total")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(_main())

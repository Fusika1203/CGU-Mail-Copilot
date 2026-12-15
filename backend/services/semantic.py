"""Search by meaning for Ask AI (RET-6): one bge-m3 vector per saved email.

The keyword search (retrieval.py) finds an email only when the question uses words of its
summary. "Does the school give foreign students money?" shares no word with a scholarship
notice, but the two texts have close vectors, in any language.

- What is embedded: subject, summaries, required actions and attachment summary of the card.
  One vector per email; a card is short, so it is not cut into chunks.
- Where: table ``email_vectors``, keyed by a hash of that text. A new summary has a new hash,
  so an old vector can never be used for it, and unused vectors are deleted.
- When: at startup and before a question, for emails that have no vector yet.
- If CGU AIR does not answer, Ask AI uses the keyword search alone, as before.

How the two searches are combined. On 640 questions about 80 emails of a 736-email inbox, the
similarity alone ranked better than reciprocal rank fusion, which lets a weak keyword match
push the right email down. So the similarity decides and the keyword score adds a little. A
vector cannot compare dates: "What is due this week?" is left to the keyword search, and for
"Which talks are there this week?" the two lists take turns. An email that is close in meaning may still not hold the answer: the model
then replies NO_ANSWER (citations.py).
"""
from __future__ import annotations

import hashlib
import logging
import sqlite3
import threading
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Callable, Iterable

import numpy as np

from backend.deps import cgu_api_key, db_connection, db_rows_to_summaries, get_llm_client
from backend.services.llm_calls import create_embeddings
from backend.services.retrieval import RetrievalCandidate, build_query_features, retrieve_emails

logger = logging.getLogger("cgu.semantic")

EMBEDDING_MODEL = "bge-m3"
BATCH_SIZE = 32
# New emails embedded while the student waits (about 3 seconds); the rest is done in the background.
INLINE_LIMIT = 64

# Cosine similarity below which no email is close enough to send to the model. Set low on
# purpose: the model can still say NO_ANSWER, but nothing repairs a missed email.
MIN_SIMILARITY = 0.50
# Emails this close to the best one are read too. A keyword match further away shares a word,
# not the topic; only the best keyword match is kept anyway (a form number, a name).
NEAR_BEST = 0.08
# What the best keyword match adds to its similarity. Above 0.04 it started to hurt.
KEYWORD_BONUS = 0.03

_INDEX_LOCK = threading.Lock()


def _is_set(value: str) -> bool:
    return value.strip().lower().rstrip(".") not in {"", "none", "not specified", "no action required"}


def email_text(email: dict) -> str:
    """The part of a card that says what the email is about."""
    fields = (
        "subject", "subject_en", "one_sentence_summary", "detailed_summary",
        "short_english_summary", "required_actions_en", "attachment_summary",
    )
    return "\n".join(value for name in fields if _is_set(value := str(email.get(name) or "")))


def _key(text: str) -> str:
    return hashlib.sha256(f"{EMBEDDING_MODEL}\n{text}".encode("utf-8")).hexdigest()


def _embed(client, texts: list[str], max_wait: float) -> np.ndarray:
    """Unit-length vectors, so that a dot product is the cosine similarity."""
    response = create_embeddings(client, max_wait=max_wait, model=EMBEDDING_MODEL, input=texts, timeout=30)
    vectors = np.array([item.embedding for item in response.data], dtype=np.float32)
    if len(vectors) != len(texts):
        raise ValueError("CGU AIR returned another number of vectors than texts")
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def load_vectors(
    db_path: Path, emails: list[dict], client, *, limit: int | None = None, max_wait: float = 120.0
) -> tuple[dict[int, np.ndarray], int]:
    """Vectors by email ID, after embedding up to ``limit`` emails that have none (newest first).

    ``emails`` must be all saved emails: vectors of other texts are deleted. Also returns how
    many emails are still without a vector.
    """
    texts = {int(email["id"]): email_text(email) for email in emails}
    keys = {email_id: _key(text) for email_id, text in texts.items() if text}
    with db_connection(db_path) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS email_vectors (text_hash TEXT PRIMARY KEY, vector BLOB NOT NULL)")
        stored = {key: np.frombuffer(blob, dtype=np.float32) for key, blob in conn.execute("SELECT text_hash, vector FROM email_vectors")}
        unused = stored.keys() - set(keys.values())
        conn.executemany("DELETE FROM email_vectors WHERE text_hash = ?", [(key,) for key in unused])

    missing = {key: texts[email_id] for email_id, key in keys.items() if key not in stored}
    todo = list(missing.items())[:limit]
    for start in range(0, len(todo), BATCH_SIZE):
        batch = todo[start:start + BATCH_SIZE]
        vectors = _embed(client, [text for _, text in batch], max_wait)
        # Saved batch by batch: an interrupted run continues where it stopped.
        with db_connection(db_path) as conn:
            conn.executemany(
                "INSERT OR REPLACE INTO email_vectors VALUES (?, ?)",
                [(key, vector.tobytes()) for (key, _), vector in zip(batch, vectors)],
            )
        stored.update({key: vector for (key, _), vector in zip(batch, vectors)})
    return {email_id: stored[key] for email_id, key in keys.items() if key in stored}, len(missing) - len(todo)


def index_saved_emails(db_path: Path) -> None:
    """Embed every saved email that has no vector yet. Runs in the background and never raises."""
    if not db_path.exists() or not cgu_api_key() or not _INDEX_LOCK.acquire(blocking=False):
        return
    try:
        with db_connection(db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM processed_emails WHERE summary IS NOT NULL AND trim(summary) != '' ORDER BY received_time DESC"
            ).fetchall()
        vectors, _ = load_vectors(db_path, db_rows_to_summaries(rows), get_llm_client())
        logger.info("semantic_index vectors=%d", len(vectors))  # counts only, never email text
    except Exception as exc:
        logger.warning("semantic_index failed: %s", type(exc).__name__)
    finally:
        _INDEX_LOCK.release()


def index_in_background(db_path: Path) -> None:
    threading.Thread(target=index_saved_emails, args=(db_path,), daemon=True, name="semantic-index").start()


def combine(
    found: list[RetrievalCandidate], emails: Iterable[dict], similarity: dict[int, float], top_k: int
) -> list[RetrievalCandidate]:
    """Merge keyword results with the emails closest in meaning, best first."""
    best = max(similarity.values(), default=0.0)
    if best < MIN_SIMILARITY:
        return found[:top_k]
    top_score = found[0].score if found else 1.0
    keep: dict[int, RetrievalCandidate] = {}
    for position, candidate in enumerate(found):
        email_id = int(candidate.email["id"])
        # An email without a vector yet is judged by its keywords alone.
        close = similarity.get(email_id, best - NEAR_BEST)
        if position == 0 or close >= best - NEAR_BEST:
            keep[email_id] = replace(candidate, score=close + KEYWORD_BONUS * candidate.score / top_score)
    for email in emails:
        email_id = int(email["id"])
        close = similarity.get(email_id, 0.0)
        if email_id not in keep and close >= max(MIN_SIMILARITY, best - NEAR_BEST):
            keep[email_id] = RetrievalCandidate(
                email=email, score=close, matched_terms=(), matched_fields=("meaning",), exact_matches=0,
            )
    return sorted(keep.values(), key=lambda candidate: (-candidate.score, int(candidate.email["id"])))[:top_k]


def _take_turns(*lists: list[RetrievalCandidate]) -> list[RetrievalCandidate]:
    merged: dict[int, RetrievalCandidate] = {}
    for position in range(max(map(len, lists))):
        for candidates in lists:
            if position < len(candidates):
                merged.setdefault(int(candidates[position].email["id"]), candidates[position])
    return list(merged.values())


def search_emails(
    emails: list[dict],
    query: str,
    top_k: int,
    *,
    db_path: Path,
    get_client: Callable[[], object],
    preferred_ids: Iterable[int] = (),
    today: date | None = None,
) -> list[RetrievalCandidate]:
    """Emails for a question: by meaning and by keywords, or by keywords alone when CGU AIR fails."""
    found = retrieve_emails(emails, query, top_k, preferred_ids=preferred_ids, today=today)
    features = build_query_features(query, today)
    dated = bool(features.dates.full_dates or features.dates.month_days)
    if dated and not features.topics:
        return found
    try:
        client = get_client()
        # The question first: when CGU AIR is down, it fails before any email is embedded.
        question = _embed(client, [query], max_wait=5)[0]
        vectors, left = load_vectors(db_path, emails, client, limit=INLINE_LIMIT, max_wait=10)
        if left:
            index_in_background(db_path)
        similarity = {email_id: float(vector @ question) for email_id, vector in vectors.items()}
    except Exception as exc:
        logger.warning("semantic_search unavailable, keywords only: %s", type(exc).__name__)
        return found
    combined = combine(found, emails, similarity, top_k)
    return _take_turns(found, combined)[:top_k] if dated else combined

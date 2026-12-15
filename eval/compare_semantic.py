"""Keyword search against keyword search plus search by meaning, on the 12 demo emails (RET-6).

    python -X utf8 eval/compare_semantic.py                         # drafts.jsonl and paraphrases.jsonl
    python -X utf8 eval/compare_semantic.py path/to/golden.jsonl    # any file in the same format

Needs the CGU AIR key: it embeds the emails and the questions with bge-m3, but calls no chat
model. Vectors go to a temporary database, so data/ is never touched. "Emails for a question
without an answer" are not errors: Ask AI then lets the model reply NO_ANSWER.
"""
from __future__ import annotations

import json
import sys
import tempfile
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.deps import db_rows_to_summaries, get_llm_client  # noqa: E402
from backend.services import semantic  # noqa: E402
from backend.services.retrieval import retrieve_emails  # noqa: E402

TODAY = date(2026, 12, 11)  # fixed, so that "this week" gives the same result every time
TOP_K = 10


def load_questions(path: Path) -> list[dict]:
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [json.loads(line) for line in lines if line and not line.startswith("//")]


def demo_emails() -> list[dict]:
    raw = json.loads((ROOT / "sample_data" / "demo_emails.json").read_text(encoding="utf-8"))["emails"]
    return db_rows_to_summaries([
        {**email, "id": i, "attachment_names": json.dumps(email["attachment_names"])} for i, email in enumerate(raw, 1)
    ])


def main() -> None:
    files = [Path(arg) for arg in sys.argv[1:]] or [ROOT / "eval" / "drafts.jsonl", ROOT / "eval" / "paraphrases.jsonl"]
    emails, client = demo_emails(), get_llm_client()
    failed: list[str] = []
    semantic.logger.warning = lambda *args: failed.append(str(args))  # a silent fallback would fake the result
    print(f"{'file':<20}{'lang':<6}{'search':<10}{'hit@1':>8}{'hit@5':>8}{'MRR@10':>8}{'emails for a question without an answer':>42}")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        db = Path(directory) / "vectors.db"
        searches = {
            "keywords": lambda q: retrieve_emails(emails, q, TOP_K, today=TODAY),
            "both": lambda q: semantic.search_emails(emails, q, TOP_K, db_path=db, get_client=lambda: client, today=TODAY),
        }
        for path in files:
            by_language = defaultdict(list)
            for question in load_questions(path):
                by_language[question["lang"]].append(question)
            for language, questions in sorted(by_language.items()):
                for name, search in searches.items():
                    ranks, unanswerable, returned = [], 0, 0
                    for question in questions:
                        got = [candidate.email["message_uid"] for candidate in search(question["question"])]
                        if question["expected"]:
                            ranks.append(next((i for i, uid in enumerate(got, 1) if uid in question["expected"]), 99))
                        else:
                            unanswerable += 1
                            returned += bool(got)
                    n = len(ranks) or 1
                    hits = [f"{sum(rank <= k for rank in ranks)}/{len(ranks)}" for k in (1, 5)]
                    mrr = sum(1 / rank for rank in ranks if rank <= 10) / n
                    print(f"{path.stem:<20}{language:<6}{name:<10}{hits[0]:>8}{hits[1]:>8}{mrr:>8.2f}{f'{returned}/{unanswerable}':>42}")
    if failed:
        raise SystemExit(f"CGU AIR failed {len(failed)} times, so these numbers are not valid: {failed[0]}")


if __name__ == "__main__":
    main()

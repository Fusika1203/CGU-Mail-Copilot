"""Score Ask AI retrieval on the golden questions (EVAL-1). No CGU AIR calls, no quota.

    python -X utf8 eval/run_retrieval.py                       # demo emails, code in this checkout
    python -X utf8 eval/run_retrieval.py --label e924877 --save
    python -X utf8 eval/run_retrieval.py --code ../v0 --label v0-baseline --save
    python -X utf8 eval/run_retrieval.py --db path/to/notices.db --golden path/to/golden.jsonl

Questions name emails by `message_uid`, never by `id`, because IDs differ per computer.
An empty `expected` list means no email answers the question: the right result is "no match"
(retrieval returns nothing), which is what makes Ask AI say so instead of guessing.

Metrics per language (answerable questions): hit@5, hit@10, MRR@10.
No match (all questions): precision and recall of "returned nothing" against "nothing to find".
`--code` points at another checkout so the same questions score an older version of retrieval.py.
"""
from __future__ import annotations

import argparse
import importlib
import inspect
import json
import sqlite3
import subprocess
import sys
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LANGS = ("zh", "en", "vi", "th")


def load_golden(path: Path, split: str, verified_only: bool) -> list[dict]:
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        q = json.loads(line)
        for key in ("qid", "lang", "question", "expected", "split"):
            if key not in q:
                raise SystemExit(f"{path.name} line {n}: missing '{key}'")
        if split != "all" and q["split"] != split:
            continue
        if verified_only and not q.get("verified"):
            continue
        rows.append(q)
    return rows


def load_emails(code_root: Path, db: Path | None) -> list[dict]:
    """Emails in the shape retrieval expects, built by the checked-out code's own parser."""
    deps = importlib.import_module("backend.deps")
    if db is None:
        raw = json.loads((ROOT / "sample_data" / "demo_emails.json").read_text(encoding="utf-8"))["emails"]
        rows = [{**e, "id": i, "attachment_names": json.dumps(e["attachment_names"], ensure_ascii=False)}
                for i, e in enumerate(raw, 1)]
        return deps.db_rows_to_summaries(rows)
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM processed_emails ORDER BY received_time DESC").fetchall()
    finally:
        conn.close()
    return deps.db_rows_to_summaries(rows)


def git_commit(path: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def score(questions: list[dict], emails: list[dict], retrieve, today: date, top_k: int) -> tuple[dict, list[dict]]:
    uid_of = {int(e["id"]): (e.get("message_uid") or "") for e in emails}
    known = set(uid_of.values())
    takes_today = "today" in inspect.signature(retrieve).parameters
    per_lang: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    details = []
    for q in questions:
        missing = [u for u in q["expected"] if u not in known]
        if missing:
            raise SystemExit(f"{q['qid']}/{q['lang']}: expected email not in this inbox: {missing}")
        kwargs = {"today": today} if takes_today else {}
        got = [uid_of[int(c.email["id"])] for c in retrieve(emails, q["question"], top_k, **kwargs)]
        want = set(q["expected"])
        rank = next((i for i, u in enumerate(got, 1) if u in want), None)
        s = per_lang[q["lang"]]
        if want:
            s["answerable"] += 1
            s["hit@5"] += rank is not None and rank <= 5
            s["hit@10"] += rank is not None and rank <= 10
            s["mrr@10"] += 1 / rank if rank and rank <= 10 else 0
            s["no_match_wrong"] += not got           # said "no match" but an answer exists
        else:
            s["unanswerable"] += 1
            s["no_match_right"] += not got
        s["no_match_said"] += not got
        s["returned"] += len(got)
        details.append({"qid": q["qid"], "lang": q["lang"], "question": q["question"],
                        "expected": q["expected"], "got": got, "rank": rank,
                        "ok": (rank is not None and rank <= 5) if want else not got})
    table = {}
    for lang, s in per_lang.items():
        a, u = s["answerable"], s["unanswerable"]
        table[lang] = {
            "questions": int(a + u), "answerable": int(a), "unanswerable": int(u),
            "hit@5": round(s["hit@5"] / a, 3) if a else None,
            "hit@10": round(s["hit@10"] / a, 3) if a else None,
            "mrr@10": round(s["mrr@10"] / a, 3) if a else None,
            "hit@5_count": f"{int(s['hit@5'])}/{int(a)}",
            "no_match_recall": round(s["no_match_right"] / u, 3) if u else None,
            "no_match_recall_count": f"{int(s['no_match_right'])}/{int(u)}",
            "no_match_precision": round(s["no_match_right"] / s["no_match_said"], 3) if s["no_match_said"] else None,
            "no_match_on_answerable": f"{int(s['no_match_wrong'])}/{int(a)}",
            "avg_returned": round(s["returned"] / (a + u), 2),
        }
    return table, details


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--golden", type=Path, default=HERE / "golden.jsonl")
    ap.add_argument("--db", type=Path, help="SQLite inbox to search (default: sample_data/demo_emails.json)")
    ap.add_argument("--code", type=Path, default=ROOT, help="checkout whose backend/ is evaluated (default: this one)")
    ap.add_argument("--split", choices=("dev", "test", "all"), default="all")
    ap.add_argument("--verified-only", action="store_true", help="skip questions a native speaker has not checked")
    ap.add_argument("--today", default="2026-12-11", help="fixed 'today' so date questions are repeatable")
    ap.add_argument("--top-k", type=int, default=10)
    ap.add_argument("--label", default="", help="name for the run, e.g. v0-baseline")
    ap.add_argument("--save", action="store_true", help="write eval/runs/<label>.json")
    ap.add_argument("--failures", action="store_true", help="print every question that missed")
    args = ap.parse_args()

    code_root = args.code.resolve()
    sys.path.insert(0, str(code_root))
    retrieve = importlib.import_module("backend.services.retrieval").retrieve_emails
    today = datetime.strptime(args.today, "%Y-%m-%d").date()

    questions = load_golden(args.golden, args.split, args.verified_only)
    emails = load_emails(code_root, args.db)
    table, details = score(questions, emails, retrieve, today, args.top_k)

    commit = git_commit(code_root)
    label = args.label or commit
    print(f"run {label} | code {commit} | {len(questions)} questions ({args.split}"
          f"{', verified only' if args.verified_only else ''}) | {len(emails)} emails | today {today}\n")
    head = f"{'lang':<5}{'n':>4}{'hit@5':>14}{'hit@10':>8}{'MRR@10':>8}{'no-match recall':>18}{'precision':>11}{'no-match on answerable':>24}{'avg returned':>14}"
    print(head)
    for lang in sorted(table, key=lambda x: LANGS.index(x) if x in LANGS else 9):
        r = table[lang]
        fmt = lambda v: "-" if v is None else f"{v:.2f}"
        print(f"{lang:<5}{r['questions']:>4}{fmt(r['hit@5']):>7} ({r['hit@5_count']:>5}){fmt(r['hit@10']):>8}"
              f"{fmt(r['mrr@10']):>8}{fmt(r['no_match_recall']):>10} ({r['no_match_recall_count']:>5})"
              f"{fmt(r['no_match_precision']):>11}"
              f"{r['no_match_on_answerable']:>24}{r['avg_returned']:>14}")

    if args.failures:
        print("\nMisses:")
        for d in details:
            if not d["ok"]:
                print(f"  {d['qid']}/{d['lang']}: want {d['expected'] or 'no match'} got {d['got'][:5]} | {d['question']}")

    if args.save:
        out = HERE / "runs" / f"{label}.json"
        out.write_text(json.dumps({"label": label, "code_commit": commit, "today": str(today),
                                   "split": args.split, "verified_only": args.verified_only,
                                   "emails": len(emails), "inbox": str(args.db or "demo"),
                                   "results": table, "questions": details},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nsaved {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

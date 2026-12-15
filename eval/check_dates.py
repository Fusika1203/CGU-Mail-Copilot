"""Check the date formats in eval/date_formats.jsonl against the search's date parser (ROC-1).

    python -X utf8 eval/check_dates.py            # code in this checkout
    python -X utf8 eval/check_dates.py --code ../v0

A case passes when every expected date is found, and a trap (nothing expected) finds nothing.
It reports, it does not fail the build: the misses are the to-do list for RET-2.
"""
from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", type=Path, default=HERE.parent)
    args = ap.parse_args()
    sys.path.insert(0, str(args.code.resolve()))
    extract = importlib.import_module("backend.services.retrieval").extract_date_signals

    cases = [json.loads(line) for line in (HERE / "date_formats.jsonl").read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("//")]
    passed = 0
    for c in cases:
        got = extract(c["text"])
        trap = not c["full"] and not c["month_day"]
        ok = (not got.full_dates and not got.month_days) if trap else (
            set(c["full"]) <= got.full_dates and set(c["month_day"]) <= got.month_days)
        passed += ok
        want = "no date" if trap else ", ".join(c["full"] + c["month_day"])
        found = ", ".join(sorted(got.full_dates) + sorted(f"--{m}" for m in got.month_days - {d[5:] for d in got.full_dates})) or "nothing"
        print(f"{'PASS' if ok else 'MISS'}  {c['text']:<34} want {want:<26} found {found}")
    print(f"\n{passed}/{len(cases)} formats parsed correctly")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

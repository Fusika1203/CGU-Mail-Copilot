# Evaluation (EVAL-1, ROC-1)

Offline checks of Ask AI search. No CGU AIR calls, no quota, no real email text in the repo.

| File | What it is |
| --- | --- |
| `golden.jsonl` | Golden questions with the emails that answer them (by `message_uid`) |
| `run_retrieval.py` | Scores search on the golden questions: hit@5, hit@10, MRR@10 and "no match" per language |
| `date_formats.jsonl` | ROC-1: ways CGU emails write dates, with the right answer |
| `check_dates.py` | Runs the date formats through the search's date parser |
| `runs/` | Saved results (`--save`), one JSON file per run |

## Run

```powershell
python -X utf8 eval/run_retrieval.py --failures          # current code, demo emails
python -X utf8 eval/run_retrieval.py --split dev         # only the development questions
python -X utf8 eval/run_retrieval.py --verified-only     # only questions a native speaker checked
python -X utf8 eval/check_dates.py
```

**Score an older version** with the same questions (for example the first commit, `v0-baseline`):

```powershell
git worktree add ..\v0 1ea8048
python -X utf8 eval/run_retrieval.py --code ..\v0 --label v0-baseline --save
git worktree remove ..\v0
```

**Use a shared inbox** instead of the 12 demo emails: `--db path\to\notices.db --golden path\to\golden.jsonl`. Keep real notices and any question file that quotes them outside the repo.

## Add questions

One JSON object per line:

```json
{"qid": "q12", "lang": "zh", "question": "…", "expected": ["<demo-003@demo.cgu.edu.tw>"], "split": "test", "verified": true, "author": "HengB"}
```

- `qid` is the base question. Its translations share the `qid` and must be in the same `split`.
- `expected` lists `message_uid`s, never `id` (IDs differ per computer). Any one of them counts as a hit. `[]` means no email answers it, so the right result is "no match".
- Write questions in your own language, the way a student would ask. **No machine translation.** Set `verified: true` only after a native speaker wrote or checked the line.
- Target from the proposal: at least 60 answerable and 20 unanswerable questions. Split about 40% dev, 60% test. Tune only on dev.

## Rules (Team Handbook, section 6)

- Never present numbers from unverified questions as results. Report counts as well as rates (for example 9 of 11).
- A change is adopted only if mean hit@5 rises by at least 0.03, no language drops by more than 0.02, and no-match does not get worse.

## Status on 11 December 2026

- `golden.jsonl` holds a starter set of 16 base questions (11 answerable, 5 unanswerable) in English and Chinese on the demo emails, drafted by an AI agent. All lines are `verified: false` until checked: zh by HengB, en and vi by Fusika, th by Por.
- 13 December: 16 Vietnamese (vi) lines added as drafts, one per base question, `verified: false` until Fusika checks them. On the code of `main` they score hit@5 11/11 and no match 0/5 (7 emails per question); on `fix/vietnamese-search` 11/11 and 4/5 (1.9 per question).
- `date_formats.jsonl` holds 25 formats; `check_dates.py` finds 11 correct on `a3d860c`. The misses are the test list for RET-2.

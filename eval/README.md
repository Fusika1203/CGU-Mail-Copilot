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

## Status on 16 December 2026

- `golden.jsonl` holds 16 base questions (11 answerable, 5 unanswerable) on the demo emails, in English, Chinese, Vietnamese and Thai: 64 lines, first drafted by an AI agent.
- Checked: th by Por and vi by Fusika, both native speakers (12 and 14 December); en by Fusika (14 December). Five English lines were reworded to match the Vietnamese and Chinese meaning: q01 (international student scholarship), q04 and q09 (thesis defense), q08 (down for maintenance), q11 ("December 15" instead of `2026-12-15`). zh checked by HengB, a native speaker (16 December); two lines were reworded to sound like a student: q06 (關於…應用在) and q11 (`12/15` instead of `115年12月15日`).
- With `--today 2026-12-11` on all 64 lines, `fix/vietnamese-search` changes only Vietnamese: no match 0/5 to 4/5, and 7.0 to 1.94 emails per question; hit@5 stays 11/11. The Vietnamese search was built while looking at the dev questions, so quote the test split.
- On `main` after #28 (`5c3a669`), all 64 lines with `--today 2026-12-11`: hit@5 zh 11/11, en 11/11, vi 11/11, th 10/11 (miss: q08, system maintenance); no match 5/5 in every language. These are 16 questions on 12 demo emails: a regression check, not a benchmark.
- `date_formats.jsonl` holds 25 formats; `check_dates.py` found 11 correct on `a3d860c` and 25 on `5c3a669` (after RET-2).
- `eval/runs/` is ignored by git, so a run on a real inbox (`--db`) stays on your computer. To share a run on the demo emails, add it with `git add -f`.

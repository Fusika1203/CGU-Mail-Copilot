# Multilingual RAG plan (zh-TW · vi · th · en)

Team 06 turns Mail Copilot's Ask AI into a hybrid multilingual RAG pipeline that works equally well in the team's four languages: Traditional Chinese, Vietnamese, Thai and English. Every change sits behind a feature flag and is switched on only if it beats the baseline on a four-language golden set.

Course rubric: novelty 15%, technical strength 60% (soundness, completeness, depth), presentation and report 25%. The plan therefore favours a complete pipeline with a baseline, ablations and error analysis over extra features.

| Milestone | Date | What the course asks | What this plan delivers |
| --- | --- | --- | --- |
| Progress check | TBC | 5-minute talk: state of the art, methodology, resources; input/output conditions; architecture with GenAI parts marked | Survey, architecture (section 4), golden set v0, baseline v0 and v1 per language |
| Final presentation | 2026-12-21 | Demo, results, Q&A | Four-language demo, ablation table, error analysis, backup video |
| Final report | 2026-12-25 | Members and contributions, problem, motivation, state of the art, technical details with code links, data annotation and preprocessing, results, demo, references, answers to presentation questions | Sections 5 to 8 of this plan; record the questions asked on 12-21 |

## 1. Diagnosis of the current retriever

A read-only smoke test asked the same 6 questions (dorm deadline, scholarship, residence permit, health check, tuition, thesis deadline) in each language against a private development inbox of about 600 summarized emails, with `top_k=10` and no LLM calls (`scripts/probe_4lang.py`, since removed; `eval/run_retrieval.py` replaces it).

| Question language | Results returned (/60) | Overlap with the English results (/60) | Treated as follow-up (/6) |
| --- | ---: | ---: | ---: |
| English | 60 | 60 (reference) | 5 |
| Vietnamese | 60 | 13 | 0 |
| Vietnamese without accents | 60 | 13 | 0 |
| Traditional Chinese | 26 | 11 | 6 |
| Thai | 0 | 0 | 0 |

This is a smoke test, not a benchmark: overlap with English is not correctness. It shows that the same question gives very different results depending on its language. Measuring properly needs the labelled golden set (WP1).

Root causes, with locations in the current code:

1. **Vietnamese syllables are dropped.** `_tokenize` in `backend/services/retrieval.py` discards non-CJK tokens shorter than 3 characters after accent folding, so `ký túc xá` keeps only `tuc`, and `thẻ` folds to `the`, an English stopword.
2. **Vietnamese never returns no-match.** Common syllables (`khi`, `han`, `hoc`, `dang`) pass the threshold, so Vietnamese questions always get 10 mostly irrelevant emails.
3. **Chinese and Thai are not segmented.** `TOKEN_RE` splits on whitespace, so `宿舍申請什麼時候截止` is one token that only matches through `CONCEPT_GROUPS`.
4. **Thai breaks in accent folding.** `fold_accents` removes every Unicode `Mn` character, which deletes Thai vowels and tone marks (`ทุน` becomes `ทน`).
5. **Hand-written synonyms, 17 groups.** `CONCEPT_GROUPS` covers vi/en/zh only, with no Thai and gaps such as dorm, health check, insurance.
6. **Only summaries are indexed.** The database keeps the summary, not the email body or attachment text, so Thai questions have nothing to match and citations point at summaries, not source sentences.
7. **Follow-up detection is too broad.** `is_follow_up` returns true for any question with 3 terms or fewer, so earlier questions get merged into new ones.
8. ~~**Summary prompt written for one student.**~~ Fixed: the prompt now reads a student profile from Settings, and the reading language of each summary is a setting (`Summary language`).
9. **The UI promises more than retrieval delivers.** Ask AI offers 10 answer languages; retrieval understands English and part of Vietnamese.
10. **An earlier decision rested on one case.** Embeddings and reranking were left off because lexical retrieval passed a single incident test. The golden set re-tests that fairly.

## 2. Problem as input and output

- **Input:** a university email (usually Traditional Chinese, often with PDF, DOCX, XLSX or poster attachments); a student question in zh-TW, vi, th or en; a short profile (program, stage, languages, dorm and visa status).
- **Output:** (a) priority and email type; (b) summary, actions and deadline in the student's language; (c) an answer grounded only in saved emails, each claim cited to its source passage, or "not found" when there is no support.

Development targets (to confirm after the baseline):

| Metric | Target |
| --- | --- |
| Thai hit@5 (test split) | from 0 to ≥ 0.70 |
| Gap in hit@5 between best and worst language | ≤ 0.10 |
| Unanswerable questions answered "not found" | ≥ 0.80, with answerable questions wrongly "not found" ≤ 0.10 |
| Deadline extracted with the correct date | ≥ 0.90 |
| Answer in the requested language | ≥ 0.95 |

If a target is missed, report the real number with its error analysis.

Out of scope: evaluating more than the four team languages (the UI keeps 10), fine-tuning, Microsoft Graph import, graph expansion.

## 3. Target architecture

```mermaid
flowchart LR
    subgraph Ingest
      A[Fetch email] --> B[Extract body, PDF, DOCX, XLSX]
      B --> V[Vision OCR for posters · GenAI]
      B --> C[Store source chunks + metadata prefix]
      V --> C
      C --> S[Structured summary · GenAI]
      C --> E[Embed with bge-m3]
      C --> K[Language-aware BM25 tokens]
    end
    subgraph Ask
      Q[Question zh/vi/th/en] --> D[Date parser · code]
      Q --> X[Query understanding: zh+en keywords, rewrites, HyDE · GenAI]
      X --> R1[Dense search]
      X --> R2[BM25]
      D --> R3[Current scorer: dates/ROC]
      R1 --> F[RRF k=60, pool 30]
      R2 --> F
      R3 --> F
      F --> RR[LLM rerank, RRF fallback · GenAI]
      RR --> G{Enough evidence?}
      G -- no --> N[No-match in the asker's language]
      G -- yes --> AN[Answer + chunk citations · GenAI]
      AN --> CK[Citation check · code]
    end
```

GenAI parts: vision OCR, structured summary, query understanding, rerank, answer. Checks (date parsing, citation check, no-match threshold) stay in plain code so they do not share the model's mistakes.

## 4. Work packages

**WP0 Baseline.** First commit tagged `v0-baseline`, marking what existed before the semester. Record the model and parameters for every comparison. Done: CGU AIR serves `bge-m3` for embeddings (dimension 1024; the name `bge-m3:latest` returns 404), see `scripts/probe_bge.py`.

**WP1 Golden set.** 40 base questions with expected email IDs, translated by native speakers (no machine translation) into the four languages (160), plus 10 unanswerable questions per language (40). Topics: deadlines, eligibility, procedures (dorm, ARC, tuition, scholarships, health check, course registration, thesis), ROC dates, attachment-only facts, follow-ups. Split 15 dev / 25 test by base question so translations stay in one split. Fields: `id`, `lang`, `question`, `expected_email_ids`, `expected_evidence`, `verified`. Runner `eval/run_retrieval.py` writes hit@5, hit@10, MRR@10 and no-match precision/recall per language to `eval/runs/`. Use only mass notices; the file holds questions and IDs, never email text.

**WP2 Keyword retrieval fixes (baseline v1).** Language-aware tokenizer: Vietnamese keeps 2-letter syllables, adds syllable bigrams and its own stopwords; Chinese character bigrams; Thai word segmentation with PyThaiNLP (`newmm`), character-trigram fallback. Fold accents for Latin script only. Follow-up detection from explicit markers plus history, not term count. Four-language concept groups for about 10 common topics.

**WP3 Source store and chunking.** New table `email_chunks(email_id, chunk_id, source, page_or_sheet, lang, text, prefix, embedding)`; keep the extracted body and attachment text that the pipeline currently discards. Prefix each chunk with subject (original and English), sender and date.

**WP4 Hybrid retrieval.** *Done in a smaller form (15 December): one bge-m3 vector per email card plus the keyword search, without BM25, RRF, query rewriting or reranking. The reasons and numbers are in TEAM_HANDBOOK.md, RET-6. The original plan was:* Dense bge-m3 vectors stored as SQLite blobs (batch 32); BM25 (`rank_bm25`) with the WP2 tokenizer; the current scorer as a third arm for dates; RRF `k=60`, pool 30; one LLM call for query understanding (`{lang, keywords_zh, keywords_en, rewrites, hyde}`, always including Chinese keywords); LLM rerank of the top 30 with RRF fallback; no-match threshold tuned on the unanswerable questions. Flags: `USE_DENSE`, `USE_BM25_LANG`, `USE_QUERY_EXPANSION`, `USE_RERANK`, `USE_SOURCE_CHUNKS`. An earlier RAG prototype from a team member supplies the embedding batching, vector store, RRF, query rewrite and rerank patterns; its tokenizer keeps only `[a-z0-9]` and must not be reused.

**WP5 Four-language summaries and answers.** Done: neutral summary prompt driven by the student profile; summary language chosen in Settings and stamped on each summary. Remaining: answers quote source sentences in their original language with a code-checked citation (quoted text must be a substring of a retrieved chunk); detect the question language while letting the user override it; optionally translate stored summaries on demand.

**WP6 Evaluation.** Ablation per language on the test split: v0, v1, +language BM25, +dense, +hybrid RRF, +query expansion, +rerank. Answer quality on 20 questions per language (correct, grounded, valid citations, right language), judged by native speakers. Extraction accuracy for deadlines and actions on 60 labelled emails. Cost and latency per question. Small user test with 6 to 10 students. Error categories: retrieval, translation, date extraction, unsupported claims, wrong language.

ADOPT/HOLD rule: a flag is adopted when mean hit@5 over the four languages rises by ≥ 0.03 on the test split, no language drops by more than 0.02, and no-match precision does not fall. The runner records results; it never switches flags itself.

**WP7 Demo and report.** Feature freeze one week before the demo. Slides, backup video, a demo script with one answerable and one unanswerable question per language.

## 5. Roles (proposed)

| Member | Language | Main responsibilities |
| --- | --- | --- |
| Thanh Dat Nguyen | vi | Retrieval and index code (WP2 to WP4), evaluation runner, Vietnamese translations and grading |
| Guan-Heng (Brian) Liu | zh-TW | Answer key for Chinese source emails, Chinese prompts and review, demo flow and UI |
| Natthakrit Benjapa | th | Thai translations and grading, Thai tokenizer tests, related-work survey, user test with Thai students |
| Everyone | en | Base questions, report, slides; two check-ins a week; shared decision log |

## 6. Risks

| Risk | Mitigation |
| --- | --- |
| bge-m3 removed from CGU AIR | Local multilingual embedding model (check licence and CPU speed), or rely on zh+en query expansion and BM25 |
| CGU AIR quota (10M tokens/month) | Cache embeddings; rerank only the top 30; estimate tokens before each evaluation run |
| Old emails cannot be re-fetched for chunking | Golden set uses only emails that have chunks |
| Personal data in inboxes | Mass notices only; no email content in the repo or report |
| PyThaiNLP install problems | Character-trigram fallback |
| Too much scope | Priority order WP1 → WP2 → WP4 → WP6; minimal WP5 if short of time |

## 7. References for the survey (verify before citing)

- Lewis et al., 2020. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. NeurIPS.
- Robertson & Zaragoza, 2009. The Probabilistic Relevance Framework: BM25 and Beyond.
- Cormack, Clarke & Büttcher, 2009. Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods. SIGIR.
- Chen et al., 2024. BGE M3-Embedding. arXiv:2402.03216.
- Gao et al., 2023. Precise Zero-Shot Dense Retrieval without Relevance Labels (HyDE). ACL.
- Sun et al., 2023. Is ChatGPT Good at Search? LLMs as Re-Ranking Agents. EMNLP.
- Zhang et al., 2023. MIRACL: A Multilingual Retrieval Dataset Covering 18 Diverse Languages. TACL.
- Asai et al., 2021. XOR QA: Cross-lingual Open-Retrieval Question Answering. NAACL.
- Es et al., 2024. RAGAS: Automated Evaluation of Retrieval Augmented Generation. EACL demo.
- Phatthiyaphaibun et al., 2023. PyThaiNLP: Thai Natural Language Processing in Python. NLP-OSS.
- Anthropic, 2024. Introducing Contextual Retrieval (blog).

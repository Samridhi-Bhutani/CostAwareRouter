# Project history and handover

**Project:** Cost-Aware Local Model Router for Agentic Workflows (Indian finance and banking)
**Team:** Samridhi Bhutani, Spriha Shrivastava, Shaik Khaja Mastan
**Last updated:** 2026-11-18

On 2026-11-18, the Workbench bootstrap schema was generated from SQLAlchemy metadata and
MySQL startup was switched to a provisioned database. The schema drift check and 119 local tests
passed. Ollama reported both configured Qwen models at the shared host. The shared MySQL
schema comparison is pending its Workbench table definitions.

This file explains what has been done, what the current state is, and how to continue on another PC.
Give it to Claude (or a teammate) at the start of a new session: "Read PROJECT_HISTORY.md, README.md and
docs/RUNBOOK.md, then continue from 'What is left'."

---

## 1. Files in this work folder

| File | What it is |
|---|---|
| `project/` | the code (this folder). Also packed as `project/cost-aware-ai-router.zip` |
| `Literature_Survey.docx` → `Literature_Survey_Updated.docx` | survey; updated version adds Sapkota, FrugalGPT, RouteLLM etc. and fixes inconsistencies |
| `Cost-Aware_Local_Model_Router_Paper_Updated_3.docx` → `_Updated_4.docx` → **`_Updated_5.docx`** | paper; Updated_4 rewrote methodology/status for the new system; **Updated_5 adds the measured dev results (Tables III–VI)** |
| `RAI_REVIEW_1.pptx` → `RAI_REVIEW_2.pptx` → **`RAI_REVIEW_3.pptx`** | review deck; v2 fixed diagrams/slides, v3 adds the dev results slide |

The originals were never overwritten. Always continue from the newest version (Updated_5, RAI_REVIEW_3).

---

## 2. What was done (in order)

### 2.1 Audit of the old project (Flask version)
Problems found and later fixed:
* Out-of-range calculator input crashed the server (`KeyError`).
* `results/latest_eval_results.json` was produced with a **mocked** model (stub script) — fake numbers. Deleted.
* The browser simulator produced canned answers and invented figures, and those were synced into MySQL. Now only behind an explicit DEMO toggle, never logged.
* Calibrated retrieval thresholds (0.68/0.46) were not the ones the code used (0.50/0.45).
* Held-out labels were rule-generated (κ = 1.0 claimed), and rules were tuned after looking at them.
* Off-topic queries (money laundering, dengue, smartwatches) went to Small Qwen; a non-existent attached file bypassed DOC-404.
* θ was 42 in one place and 60 elsewhere.
* Routing accuracy on 36 new queries was only 56%.
* PPT and paper did not match the code (confidence, energy proxy, 4 vs 5 baselines, TF-IDF, Flask, etc.).

### 2.2 Rebuild to the master-prompt architecture (decided by the user)
* **Backend:** Flask monolith replaced by modular **FastAPI** (`backend/app/`: api, router, models, rag, financial, telemetry, evaluation, schemas, data, tests).
* **Routing:** guardrails (VAL-001, SAFE-501, SEC-701, MATH-301, DOC-404, DOM-102 finance allow-list, AMB-201); feature extraction; one complexity score s(q); two-stage decision (pre-retrieval, post-retrieval); every decision records reason, θ, alternative route and why it was rejected.
* **Bounded loop:** Plan → Act → Observe → Reassess → Stop; at most one Small→Large escalation on objective validation failure, then abstain.
* **Tools:** Decimal EMI / simple / compound interest; no default inputs (asks for missing ones, including compounding frequency); range validation; independent recomputation; Hinglish units (saal, mahine, rupaye).
* **RAG:** ChromaDB (embedded, persistent) + all-MiniLM-L6-v2; collections `user_docs`, `rbi_kb`, `external_cache`; PDF (page numbers), CSV/XLSX (row groups with repeated headers), TXT; SHA-256 duplicate detection; 18 RBI PDFs → 314 chunks; evidence validation (citations must map to retrieved chunk IDs, numbers must appear with units in the cited chunk, no citation-only answers); period-coverage check; cross-source conflict check.
* **External official sources** (user chose to build it, with offline fallback): allow-list rbi.org.in, dbie.rbi.org.in, finmin.gov.in, fbil.org.in; pages cached in `backend/storage/external_cache/` with fetch date; offline → cached copy, labelled. dbie and finmin were unreachable; fbil returned too little text. 3 RBI pages are cached and shipped in the ZIP.
* **Telemetry:** SQLAlchemy tables `query_logs`, `trace_steps`, `documents`, `eval_runs`, `eval_items`; MySQL with automatic SQLite fallback; logged in all cases incl. failures/cancellations; peak RSS, **peak VRAM via NVML**, CPU seconds (proxy, not energy), Ollama timings/tokens.
* **API:** health, route (+SSE stream with cancel), logs (+SSE), stats, documents, retrieve, sources, tools, guardrails, config (GET/PUT), eval (run/status/results/datasets). Port 8000.
* **Frontend:** all pages rewired to the real API (Vite proxy `/api` → 8000); live trace + token streaming + cancel; real status in header; fake numbers removed; new Architecture & Status page; DEMO mode clearly labelled.
* **Evaluation:** five baselines (`fixed_small`, `fixed_large`, `threshold`, `tools_rag_rules`, `full`) + ablations; warm-up; repeats; run IDs; environment record; routing-only mode clearly labelled; refuses to run if a model is missing.
* **Scripts:** `calibrate.py`, `merge_labels.py`, `record_environment.py`, `run_eval.py`, `smoke_test.py`, `results_to_tables.py`, `package_zip.py`.
* **Datasets:** dev (100), heldout (65), bench150 (150) — all inspected during development, not blind. New **frozen test set** `local_documents/test_queries.json` (50 queries, **unlabelled**) + `local_documents/annotation/GUIDELINES.md`.
* **Tests:** 116 pytest tests pass (`pytest`).

### 2.3 Calibration (dev set, routing only)
θ = **46**, high similarity **0.68**, low similarity **0.46**, floor 0.28 → `backend/calibration.json`, `CALIBRATION.md`.

### 2.4 Experiment machine setup (this PC)
AMD Ryzen 7 7840HS, RTX 4060 Laptop 8 GB, 15.2 GB RAM, Windows 11. Ollama 0.40.16 installed (winget);
`qwen2.5:1.5b` and `qwen2.5:7b` (both Q4_K_M), both loaded at once on 100% GPU
(`OLLAMA_MAX_LOADED_MODELS=2`). Project `.venv` created. `.env` created (MySQL user `router`, password
placeholder; `EXTERNAL_OFFLINE_ONLY=true` after refreshing the cache at 18:23).

Fixed after the first real runs: output limit 512 → 1,024 tokens (large answers were truncated); concise
prompts; citation-only answers rejected; VRAM measured; evaluation runner validates the model's text without
system notes; `--limit` stratified across routes.

### 2.5 Measured development results (run `eval-20261117-183628-a997`)
100 dev queries × 3 repeats × 5 baselines = 1,500 runs, telemetry in **SQLite fallback**. Development results
(rules and θ tuned on this set → routing accuracy optimistic). Full tables: `results/dev_tables.md`.

| Baseline | Routing | Numerical | Evidence | Median latency | Unnecessary large calls |
|---|---|---|---|---|---|
| Fixed Small | 39% | 10.7% | — | 941 ms | 0 |
| Fixed Large | 39% | 20.0% | — | 9,557 ms | 123 (41%) |
| Threshold | 59% | 4.0% | — | 1,077 ms | 0 |
| Tools + RAG | 60% | 92% | 28% | 420 ms | 0 |
| **Full router** | **93%** | **92%** | **100%** | **840 ms** | **0** |

Notes: tools were exact on every calculation (the 2 numeric misses are retrieval questions that abstained);
full router's retrieval routing is 65% because the top-3 chunks lacked the fact and it abstained (retrieval-recall
limitation); peak VRAM ≈ 6.1 GB for every baseline (both models resident, device-wide reading); CPU time full
962 s vs Fixed Large 2,526 s; answer quality is only a token-F1 proxy (0.11–0.21).

---

## 3. What is left

1. **MySQL** (needs admin): `start_mysql_service.bat`, create user `router` (SQL in `docs/RUNBOOK.md` Step 2), put the password in `.env`. Restart backend; header must show "MySQL".
2. **Label the test set** (two people, independently): `python scripts/merge_labels.py export` → fill CSVs → `merge` (gives agreement + Cohen's κ) → resolve disagreements → `adjudicate` → set `frozen_on`. Also fill `expected_numeric` and `reference_answer`. After this, **do not change rules or thresholds**.
3. **Final test evaluation:** `python scripts/run_eval.py --dataset test --repeats 5` (~1.5 h) → `python scripts/results_to_tables.py > results/test_tables.md`.
4. Optional: ablations (`--baselines full ablate_tools ablate_rag ablate_threshold ablate_validation ablate_escalation`), θ sensitivity (36/46/56).
5. Optional: rubric-based answer-quality scoring of `eval_items.answer` (blind to baseline).
6. Paper/PPT: replace dev results with **test** results as the headline (keep dev as development evidence); fill Table III storage type (SSD/NVMe); check Updated_5 tables in Word (the docx was not re-rendered after editing).

---

## 4. Continue on another PC

**Copy:** the whole `KM_RAI` folder, or just `project/cost-aware-ai-router.zip` + the three newest documents.
Not needed: `node_modules`, `.venv`, `backend/storage/chroma`, `telemetry.sqlite3` (all rebuilt).
To keep the dev-run telemetry, also copy `project/backend/storage/telemetry.sqlite3` (or use the JSON in `results/`, which has everything for the tables).

**Setup (Windows):**
```
winget install --id Ollama.Ollama --source winget
setx OLLAMA_MAX_LOADED_MODELS 2        (then restart Ollama)
ollama pull qwen2.5:1.5b
ollama pull qwen2.5:7b
cd project
python -m venv .venv
.venv\Scripts\activate
pip install -r backend/requirements.txt
npm install
copy .env.example .env                 (set MYSQL_PASSWORD; set EXTERNAL_OFFLINE_ONLY=true)
python -m uvicorn backend.app.main:app --port 8000
python scripts/smoke_test.py           (must print ALL CHECKS PASSED)
```
Then follow `docs/RUNBOOK.md` from Step 6. **Results from a different PC are a different hardware setup:**
run all final baselines on one machine and re-record Table III (`python scripts/record_environment.py`).
`backend/calibration.json` is hardware-independent (routing only) and travels with the code.

---

## 5. Rules we followed (keep following them)

* Never report a number that is not in a results file produced by `run_eval.py` with real models.
* Dev / heldout / bench150 are not blind; only the frozen, two-annotator test set gives final results.
* CPU seconds are a resource proxy, not energy; no monetary savings are claimed.
* DEMO mode output is illustrative and never logged.
* No personalised investment advice; guardrails are rule-based and can miss phrasings (stated as a limitation).

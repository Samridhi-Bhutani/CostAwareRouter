# Cost-Aware Local Model Router for Agentic Workflows

A local research prototype for **Indian banking and finance questions**. For every query it selects the
least expensive suitable execution path and records why:

| Outcome | What runs |
|---|---|
| `deterministic_tool` | EMI, simple-interest or compound-interest calculator (Python `Decimal`) |
| `small_qwen` | direct answer from the small local model (default `qwen2.5:1.5b`) |
| `large_qwen` | direct answer from the large local model (default `qwen2.5:7b`) |
| `rag_generation` | retrieval (user documents → RBI knowledge base → approved external sources) + Small or Large Qwen |
| `refusal_abstention` | refusal of invalid / unsafe / out-of-scope requests, or abstention when evidence is insufficient |

Execution follows a bounded loop, **Plan → Act → Observe → Reassess → Stop**, with at most one escalation
from Small to Large Qwen when an objective validation check fails. Everything runs on one machine; no
external model API is used. This system does **not** provide personalised financial or investment advice.

> Experimental validation is pending until benchmark runs are completed on the experiment machine.
> The snapshot includes measured development runs and result tables under `results/`.

---

## 1. Architecture

```
React + Vite (port 3000) ──/api, SSE──▶ FastAPI (port 8000)
                                         ├─ input validation & guardrails
                                         ├─ feature extraction · complexity s(q) · threshold θ
                                         ├─ deterministic tools | Ollama Qwen (small / large) | retrieval (ChromaDB)
                                         ├─ output validation · bounded escalation · abstention
                                         └─ telemetry ──▶ MySQL (query_logs, trace_steps, documents, eval_runs, eval_items)
```

* **ChromaDB** (embedded, persistent, `backend/storage/chroma`) stores embeddings for retrieval.
  Collections: `user_docs`, `rbi_kb`, `external_cache`; cosine distance; embeddings from
  `sentence-transformers/all-MiniLM-L6-v2` everywhere.
* **MySQL** stores what happened (telemetry and evaluation records). It never generates answers.
  If MySQL is unreachable, a local SQLite file is used instead and the UI header says so.

Backend layout (`backend/app/`):

| Package | Responsibility |
|---|---|
| `api/` | FastAPI routers (health, routing + SSE, logs + SSE, stats, documents, retrieval, tools, guardrails, config, evaluation) |
| `router/` | guardrails & domain gate, features, complexity, two-stage decisions, the bounded execution loop, output validation |
| `models/` | async Ollama client (streaming, timeouts, cancellation, metadata), small/large model tiers |
| `rag/` | ingestion (PDF/CSV/XLSX/TXT), chunking, embeddings, vector store, retrieval, evidence validation, external source registry |
| `financial/` | parser and Decimal calculators |
| `telemetry/` | query logger (+ live SSE), psutil resource monitor, environment record |
| `evaluation/` | datasets, baselines, metrics, benchmark runner |
| `data/` | `guardrail_rules.json`, `finance_anchors.json`, `approved_sources.json` (editable policy files) |
| `tests/` | pytest suite |

Details of every design decision: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 2. Setup

Prerequisites: Python 3.10+, Node.js 18+, [Ollama](https://ollama.com), MySQL 8 (optional; SQLite fallback otherwise).

```bash
# 1. Python environment (repository root)
python -m venv .venv
.venv\Scripts\activate            # Windows   (macOS/Linux: source .venv/bin/activate)
pip install -r backend/requirements.txt

# 2. Local models
ollama pull qwen2.5:1.5b
ollama pull qwen2.5:7b
ollama list                       # copy the exact tags into .env if they differ

# 3. Configuration
copy .env.example .env            # (cp on macOS/Linux) then set MYSQL_PASSWORD etc.

# 4. Provision MySQL using the instructions below.

# 5. Frontend
npm install
```

For a **new, empty** MySQL database, have the owner provision the database, select it as the default
schema in Workbench, and run [mysql_workbench_schema.sql](mysql_workbench_schema.sql) once. For an
existing database, compare its `SHOW CREATE TABLE` output with the script before planning changes.
Backend startup checks for the five application tables and their required columns.

The shared setup in `.env.example` uses `router_dev` on `cost_aware_router_dev`. Set
`MYSQL_PASSWORD` locally in `project/.env` or the process environment. Process environment variables
take precedence, then `backend/.env`, then the project-root `.env`. Set `ALLOW_SQLITE_FALLBACK=true`
to use local SQLite if MySQL cannot be reached. On ORM edits, regenerate the SQL with
`python scripts/export_mysql_schema.py` and verify it with `python scripts/export_mysql_schema.py --check`.

The first backend start downloads `all-MiniLM-L6-v2` (~90 MB) once if it is not cached, then indexes the
18 RBI publications in `local_documents/rbi_kb/` (about 20 seconds). Later starts skip unchanged documents.

## 3. Run

```bash
# terminal 1 — Ollama (if it is not already running as a service)
ollama serve

# terminal 2 — backend
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000

# terminal 3 — frontend
npm run dev
```

Open http://localhost:3000. API documentation: http://127.0.0.1:8000/docs. Health: http://127.0.0.1:8000/api/health.
On Windows, `start_all.bat` opens the backend and frontend in two windows.

## 4. Tests

```bash
pytest
```

The suite uses a temporary SQLite database, a temporary Chroma store and a two-document fixture knowledge
base. Tests of the model path replace Ollama with a scripted fake **inside the tests only**; the application
and the evaluation runner never use it. MiniLM must be available locally (it is after the first backend start).

## 5. Evaluation

Five baselines run on the same queries, hardware, model tags and decoding settings, with a warm-up request
per model and 3–5 repeats:

| Baseline | Tools | Retrieval | θ tiering | Escalation |
|---|---|---|---|---|
| `fixed_small` | – | – | – | – |
| `fixed_large` | – | – | – | – |
| `threshold` | – | – | ✓ | – |
| `tools_rag_rules` (fixed rule order) | ✓ | ✓ | – | – |
| `full` | ✓ | ✓ | ✓ | ✓ |

```bash
python scripts/run_eval.py --dataset dev --repeats 3                 # needs Ollama + both models
python scripts/run_eval.py --dataset test --repeats 5                # final results (after labelling)
python scripts/run_eval.py --dataset dev --routing-only              # routing decisions only, no model calls
python scripts/record_environment.py                                 # hardware table for the paper
```

or use the Benchmarks page. A full run refuses to start if a required model is missing (no silent fallback).
Results go to `results/<run_id>.json` and the `eval_runs` / `eval_items` tables; every query is also in
`query_logs` with `source='eval'`, the run ID and the baseline.

Metrics: routing accuracy (overall and per expected outcome), numerical correctness (within ₹1 of the
independently computed value), evidence support (citations map to retrieved chunk IDs and numbers appear in
the cited text), refusal precision/recall, an automatic answer-quality proxy (token F1 vs reference),
median/p95 latency, median peak RAM, CPU seconds, tokens/s, unnecessary large-model calls, routing overhead
and failure rate. CPU seconds are a resource proxy, not energy. No monetary saving is reported.

### Datasets and labels

| Dataset | Use |
|---|---|
| `router_benchmark_dataset.json` (100) | development; rules and thresholds were tuned on it |
| `heldout_queries.json` (65), `benchmark_150_dataset.json` (150) | inspected during development; not blind |
| `test_queries.json` (50, **unlabelled**) | frozen test set: label with two annotators (`scripts/merge_labels.py`, `local_documents/annotation/GUIDELINES.md`) |

### Threshold calibration

`python scripts/calibrate.py` fits θ and the retrieval similarity thresholds on the dev set (routing only)
and writes `backend/calibration.json` (used automatically) and `CALIBRATION.md`. Current values:
θ = 46, high similarity 0.68, low similarity 0.46, floor 0.28.

---

## 6. Measurement notes

* Timings and token counts come from Ollama's response metadata (`total_duration`, `load_duration`,
  `prompt_eval_duration`, `eval_duration`, `prompt_eval_count`, `eval_count`).
* RAM, VRAM and CPU time are measured only when Ollama is configured on a loopback address.
  For a remote Ollama endpoint these metrics are unavailable. Collect them on the Ollama host.
* Peak RAM = peak of the summed RSS of every process whose name contains `ollama` (server and model runners,
  with children) plus the FastAPI process, sampled every 50 ms during generation.
* Peak VRAM = peak device-wide GPU memory in use during generation, read through NVML (`nvidia-ml-py`).
  Windows does not expose per-process GPU memory, so this includes every resident model (with
  `OLLAMA_MAX_LOADED_MODELS=2` both Qwen models stay loaded, about 6.1 GB on an RTX 4060). RSS alone would
  understate memory for GPU inference.
* CPU seconds = user + system CPU time of the same processes during the request.
* Generation uses temperature 0, seed 42 and at most 1,024 output tokens; system prompts ask for concise answers
  (Small Qwen ≤150 words, Large ≤350, grounded answers ≤200). An answer that hits the token limit fails validation.
* Telemetry is written after the total latency has been measured, so logging does not inflate latency.

## 7. Responsible-AI behaviour and limitations

* Guardrails are rule-based (`backend/app/data/*.json`). They can miss phrasings, languages or obfuscations
  that are not listed.
* The router is feature-based; queries whose difficulty is not visible in surface features can be mis-routed.
  Thresholds were calibrated on author-written data.
* Deterministic calculations reduce dependence on LLM-generated arithmetic; they cover EMI, simple and compound
  interest only.
* Retrieval answers are checked for citation validity and number support, which reduces but does not
  eliminate unsupported statements; small local models can still be wrong.
* External sources are fetched only from the allow-list in `approved_sources.json`. Pages are cached; answers
  based on a cached copy state its fetch date. dbie.rbi.org.in and finmin.gov.in were not reachable from the
  development machine; their pages are used only if they become reachable or are cached.
* Local-first processing supports privacy-conscious use; uploaded files stay on the machine.
* DEMO mode (header toggle) uses an in-browser simulator with illustrative data. Its output is labelled DEMO
  and is never sent to or stored by the backend.

## 8. API summary

`GET /api/health` · `POST /api/route/stream` (SSE: `trace_step`, `token`, `result`, `error`) · `POST /api/route` ·
`GET /api/logs` · `GET /api/logs/stream` · `GET /api/logs/{id}` · `GET /api/stats` · `POST|GET /api/documents` ·
`DELETE /api/documents/{id}` · `POST /api/retrieve` · `GET /api/sources` · `POST /api/sources/refresh` ·
`POST /api/tools/emi` · `POST /api/tools/simple-interest` · `POST /api/tools/compound-interest` ·
`GET /api/guardrails` · `POST /api/guardrails/check` · `GET|PUT /api/config` · `POST /api/eval/run` ·
`GET /api/eval/results` · `GET /api/eval/status/{run_id}` · `GET /api/eval/datasets`

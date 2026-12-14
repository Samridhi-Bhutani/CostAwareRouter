# Experiment runbook

Step-by-step procedure to produce the measured results for the paper. Run every step on **one machine**
(the "experiment machine") and do not change hardware, model tags or settings between baselines.

Reference machine checked on 2026-11-17 (Ollama 0.40.16, both models Q4_K_M, both loaded at once, 100% GPU): AMD Ryzen 7 7840HS, NVIDIA RTX 4060 Laptop GPU (8 GB VRAM),
15.2 GB RAM, Windows 11. `qwen2.5:7b` (4-bit, ~4.7 GB) and `qwen2.5:1.5b` (~1 GB) both fit in 8 GB VRAM.

All commands run from the repository root (`project/`) in a terminal.

---

## Step 0 — Prepare the machine (every measurement session)

1. Plug the laptop in; Windows power mode **Best performance**.
2. Close browsers, games, other GPU users. Note the date, power mode and whether anything else was running.
3. Do not let the machine sleep during a run (Settings → Power → Screen and sleep → Never while plugged in).

## Step 1 — Install Ollama and the models (once)

1. Download and install Ollama from https://ollama.com/download (Windows installer). It runs as a background service.
2. Pull the models and confirm the exact tags:

```
ollama pull qwen2.5:1.5b
ollama pull qwen2.5:7b
ollama list
```

3. If `ollama list` shows different tags (e.g. `qwen2.5:7b-instruct`), put the exact tags in `.env`
   (`SMALL_MODEL=…`, `LARGE_MODEL=…`). The router matches tags exactly.
4. Quick check that the GPU is used: `ollama run qwen2.5:7b "Say OK"`, then `ollama ps` should show
   `100% GPU` in the PROCESSOR column. If it shows CPU, update the NVIDIA driver and restart Ollama.

Keep both models loaded during runs so the large model is not evicted between queries:
set the Windows environment variable `OLLAMA_MAX_LOADED_MODELS=2` (System → Environment Variables) and
restart Ollama. The backend also sends `keep_alive=10m`.

## Step 2 — Start MySQL and create the database user (once)

1. Start the service: double-click `start_mysql_service.bat` (asks for administrator rights), or in an
   administrator terminal: `net start MySQL80`.
2. Open the MySQL client (`"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysql.exe" -u root -p`) and run
   (choose your own password):

```sql
CREATE DATABASE IF NOT EXISTS cost_aware_router CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'router'@'localhost' IDENTIFIED BY 'choose-a-password';
GRANT ALL PRIVILEGES ON cost_aware_router.* TO 'router'@'localhost';
FLUSH PRIVILEGES;
```

3. For the new local schema, use `USE cost_aware_router;` and execute
   [mysql_workbench_schema.sql](../mysql_workbench_schema.sql) in Workbench. For an existing shared
   schema, obtain its table definitions for comparison and have its owner review any proposed migration.
4. `copy .env.example .env`, then set `MYSQL_PASSWORD` for the selected account. For the local
   example above, also set `MYSQL_HOST=127.0.0.1`, `MYSQL_DATABASE=cost_aware_router`,
   `MYSQL_USER=router` and `OLLAMA_HOST=http://127.0.0.1:11434`.

For a live check, submit a query with Demo mode off, then inspect the latest records in Workbench.

```sql
SELECT id, `query`, decision, model_used, status, response, total_ms
FROM cost_aware_router_dev.query_logs
WHERE source = 'live'
ORDER BY `timestamp` DESC
LIMIT 10;
```

The November 18 smoke tests verified both Qwen paths and the streamed EMI path against the shared
MySQL schema. Reviewers must complete and adjudicate the frozen annotation worksheets before using
the `test` dataset for final results. The published development run uses the original scoring rules.

In live full mode, guardrails run before scoring. An exact calculation with all its inputs in
the query uses the calculator when it does not depend on the attachment. For other questions,
the router searches the selected attachment first. For a general
question that the attachment cannot answer, it may search the RBI index, then disclose the change
of source and cite only the RBI evidence used. Questions about what a specific file says still
use that file. The assistant abstains when the retrieved passages cannot establish the answer.
Attachment candidates must match the query topic. Citation validation also checks that the
cited passage matches both the question and the claim before accepting any quantities from it.
This is a conservative topic and quantity check. A paraphrase with very different wording can
lead to abstention, and semantic support still requires review.

Users can ask in plain language. For live questions that need a model, the router checks the
local RBI index automatically and prefers passages covering the requested month. It cites
supporting passages without adding a routine source banner. General questions can fall back
to a labelled Qwen answer when evidence is insufficient. A document-dependent question with
no relevant local evidence asks for the source instead of searching external sites or guessing.
For an indexed RBI source, use its exact filename to restrict the search, for example
`LendingDepositingRates_Dec2024.pdf`. Put filenames containing spaces in quotes. When a named file
is missing, the assistant asks for an upload. Detach a file before returning to general questions.

For the existing single-user demo, bind the HTTP services to loopback. The app's HTTP endpoints
currently rely on this local boundary for access to query logs, document uploads and runtime
configuration. A multi-user deployment needs an authenticated front door and a deployment owner
to authorize access. Have the database owner provision the schema with a separate account and
grant the runtime account only the table-level permissions it requires. The shared `router_dev`
account currently has schema-wide privileges.

## Step 3 — Python and Node environments (once)

```
python -m venv .venv
.venv\Scripts\activate
pip install -r backend/requirements.txt
npm install
```

## Step 4 — Start the system

Terminal 1 (backend; keep it open):

```
.venv\Scripts\activate
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Wait for the log line that indexing finished (first start: about 20 s plus the one-time MiniLM download).
Optional terminal 2 (UI): `npm run dev`, then open http://localhost:3000. The header must show
**Backend online · both model tags · MySQL · ChromaDB 314 RBI chunks**.

## Step 5 — Smoke test (every session, before measuring)

Terminal 2:

```
.venv\Scripts\activate
python scripts/smoke_test.py
```

It checks Ollama, both model tags, MySQL (not the SQLite fallback), the real embedder and the knowledge base,
then sends one real query per route and checks that decisions, statuses, timings, tokens and memory came back
and were logged. **Do not continue until it prints `ALL CHECKS PASSED`.** Each failure line says what to fix.

Optional, while online: refresh the external-source cache once (`curl -X POST http://127.0.0.1:8000/api/sources/refresh`
or the "Fetch now" button on the Knowledge Base page). For reproducibility, then set `EXTERNAL_OFFLINE_ONLY=true`
in `.env` and restart the backend, so every baseline sees the same cached pages. Note the fetch dates for the paper.

## Step 6 — Record the environment (Table III)

```
python scripts/record_environment.py
```

Fill in the storage type (SSD/NVMe) by hand. The same record is stored automatically with every run.

## Step 7 — Pilot run (measures how long the full run will take)

```
python scripts/run_eval.py --dataset dev --repeats 1 --limit 10
```

Check the printout: no failures, sensible latencies, `valid_for_comparison` true. Estimate the full run time as
`(queries × repeats) × (sum of the five baselines' median latency)`. The dev set is 100 queries; with 3 repeats
that is 1,500 routed queries per baseline set.

## Step 8 — Development run (dev set, 3 repeats)

```
python scripts/run_eval.py --dataset dev --repeats 3
python scripts/results_to_tables.py > results/dev_tables.md
```

This is **development** evidence: the rules and thresholds were tuned on this set. Report it as such.

## Step 9 — Label and freeze the test set (two people, independently)

1. `python scripts/merge_labels.py export` → `local_documents/annotation/annotator_A.csv` and `annotator_B.csv`.
2. Each annotator fills the `label` column alone, following `local_documents/annotation/GUIDELINES.md`.
   Also fill `expected_numeric` (calculations) and `reference_answer` in `test_queries.json` (one or two sentences).
3. `python scripts/merge_labels.py merge` → prints raw agreement and Cohen's kappa (report both in the paper).
4. Resolve disagreements together; put them in `adjudication.csv` (`query_id,final_label,note`) and run
   `python scripts/merge_labels.py adjudicate adjudication.csv`.
5. Set `"frozen_on"` in `test_queries.json` to today's date. From now on **do not change** the routing rules,
   guardrail lists or thresholds; if you must, say so in the paper and re-run everything.

## Step 10 — Final run (test set, 5 repeats)

```
python scripts/run_eval.py --dataset test --repeats 5
python scripts/results_to_tables.py > results/test_tables.md
```

`results/test_tables.md` contains Tables III–VI in the paper's format. Answer quality there is an automatic
proxy (token F1); if you also score answers with a rubric, export the answers from the `eval_items` table
(column `answer`) and score them blind to the baseline name.

## Step 11 — Optional ablations and sensitivity

```
python scripts/run_eval.py --dataset test --repeats 3 --baselines full ablate_tools ablate_rag ablate_threshold ablate_validation ablate_escalation
```

For θ sensitivity, set `COMPLEXITY_THRESHOLD` in `.env` (e.g. 36, 46, 56), restart the backend and re-run `full`.

---

## What to keep for the paper

* `results/*.json` and `results/*_tables.md` (raw and formatted results, environment, configuration)
* `CALIBRATION.md` and `backend/calibration.json`
* the agreement/kappa printout from Step 9
* the session notes from Step 0 (date, power mode, background load, external-cache fetch dates)

## Troubleshooting

| Symptom | Fix |
|---|---|
| Header shows "SQLite fallback" | MySQL not running or wrong credentials in `.env`; `net start MySQL80`, check `/api/health` → `database.error`. Results from a SQLite session are still valid but say so. |
| `large model missing` although pulled | Tag mismatch: copy the exact tag from `ollama list` into `LARGE_MODEL`. |
| Very slow 7B answers, `ollama ps` shows CPU | GPU not used: update the NVIDIA driver, restart Ollama; close other GPU programs. |
| Large-model latency includes long `load_ms` repeatedly | Model eviction: set `OLLAMA_MAX_LOADED_MODELS=2` and restart Ollama. |
| `DEGRADED_FALLBACK` in results | The large model was not available; that baseline is marked invalid. Fix and re-run. |
| Many retrieval answers `ABSTAINED` | Expected sometimes (validation is strict). Inspect a few in the Logs page: if numbers are copied correctly but formatted differently, report it; do not loosen validation mid-study. |
| Run interrupted | Start it again; each run has its own `run_id`, and incomplete runs stay marked RUNNING/FAILED and are not reported. |

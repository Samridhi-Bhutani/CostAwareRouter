# CostAwareRouter

A research prototype for routing Indian banking and finance questions to the least expensive
execution path that can answer them safely and reliably. It combines deterministic financial
calculations, local language models, document retrieval, validation, and explicit refusal or
abstention.

> **Research prototype:** This is not personalised financial or investment advice. Routing and
> evidence checks are rule-based and cannot guarantee that every answer is correct.

## What it does

| Route | What happens |
| --- | --- |
| `deterministic_tool` | Calculates EMI, simple interest, or compound interest using Python `Decimal`. |
| `small_qwen` | Sends a suitable direct question to the configured small Qwen model through Ollama. |
| `large_qwen` | Sends a more complex direct question to the configured large Qwen model through Ollama. |
| `rag_generation` | Retrieves relevant passages, then uses a Qwen model to answer with citations. |
| `refusal_abstention` | Refuses unsafe, invalid, or out-of-scope requests, or abstains when evidence is insufficient. |

The backend follows a bounded **Plan → Act → Observe → Reassess → Stop** workflow. It checks
guardrails before execution, scores query complexity to select an initial model, validates
outputs, and can escalate from Small to Large Qwen when validation fails. It records routing
decisions and execution traces for review.

## Architecture

```text
React + TypeScript + Vite
            │  HTTP API and Server-Sent Events
            ▼
          FastAPI
            ├── Guardrails and query feature scoring
            ├── Decimal financial tools
            ├── Ollama: Small / Large Qwen
            ├── Retrieval: ChromaDB + MiniLM embeddings
            ├── Evidence and output validation
            └── Telemetry: MySQL, with SQLite fallback
```

Retrieval uses three ChromaDB collections: `user_docs`, `rbi_kb`, and `external_cache`.
Documents can be ingested from PDF, CSV, XLSX, and TXT files. RBI knowledge-base content is
indexed locally; approved external sources are allow-listed and may use a local cache.

MySQL stores telemetry and evaluation records; it does not generate answers. Uploaded documents
are processed locally by the application. Model inference is through the configured Ollama
endpoint, which can be local or remote.

## Repository layout

| Path | Contents |
| --- | --- |
| [`project/`](project/) | Application source, setup, scripts, datasets, and detailed documentation. |
| [`project/backend/app/router/`](project/backend/app/router/) | Guardrails, routing decisions, complexity scoring, and execution loop. |
| [`project/backend/app/rag/`](project/backend/app/rag/) | Ingestion, embeddings, retrieval, and evidence validation. |
| [`project/backend/app/financial/`](project/backend/app/financial/) | Financial input parsing and deterministic calculators. |
| [`project/backend/app/evaluation/`](project/backend/app/evaluation/) | Evaluation datasets, baselines, metrics, and runner. |
| [`project/src/`](project/src/) | React frontend and user workflows. |
| [`project/docs/`](project/docs/) | Architecture and operational runbook. |
| [`project/local_documents/`](project/local_documents/) | RBI knowledge-base files and project evaluation data. |
| `project/local_documents/public_benchmarks/` | Optional local benchmark assets; excluded from Git. |

For detailed configuration, API routes, measurements, and implementation caveats, see the
[project README](project/README.md), [architecture](project/docs/ARCHITECTURE.md), and
[runbook](project/docs/RUNBOOK.md).

## Requirements

- Python 3.10 or newer
- Node.js 18 or newer
- Ollama for model-backed queries and full evaluation runs
- MySQL 8 is optional; the backend can use SQLite when MySQL is unavailable

The default model tags are `qwen2.5:1.5b` and `qwen2.5:7b`. The first backend startup may
download the configured sentence-transformers embedding model and index the RBI knowledge base.

## Setup and run (Windows)

Open PowerShell in the repository root:

```powershell
Set-Location .\project
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r .\backend\requirements.txt
npm install
```

Install the model tags if they are not already available:

```powershell
ollama pull qwen2.5:1.5b
ollama pull qwen2.5:7b
```

Review `.env.example`, then create and configure a local `.env` if needed. Set your own Ollama
endpoint and database credentials; do not commit `.env` or credentials.

Start the backend and frontend in separate terminals from the `project` directory:

```powershell
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

```powershell
npm run dev
```

Open <http://localhost:3000>. The API documentation is at
<http://127.0.0.1:8000/docs>, and the health endpoint is
<http://127.0.0.1:8000/api/health>. `start_all.bat` is also provided for Windows.

## Tests

From the `project` directory, activate the Python environment and run:

```powershell
pytest
```

Tests use temporary SQLite and ChromaDB storage. Model calls are replaced by a scripted fake
inside tests only; the application and evaluation runner use the configured Ollama models.

## Evaluation

The evaluation runner compares five baselines: fixed Small Qwen, fixed Large Qwen,
threshold-based routing, tools plus RAG with fixed rules, and the full router.

```powershell
# Routing decisions only; does not call language models
python .\scripts\run_eval.py --dataset dev --routing-only

# Full measured run; requires Ollama and both configured model tags
python .\scripts\run_eval.py --dataset dev --repeats 3
```

Results are written under `project/results/` and stored in the telemetry database. The project
datasets have different evaluation status:

- The 100-query development set was used to develop and calibrate routing rules.
- Other development/held-out datasets were inspected during development and are not blind test
  sets.
- The frozen 50-query test set requires two independent labels and adjudication before it is
  suitable for final reported results.
- Optional external benchmarks under `project/local_documents/public_benchmarks/` are local
  reference assets and are not automatically used by the router evaluation runner.

Routing-only results do not measure answer quality, latency, or model resource use. CPU time is
a resource proxy, not a direct energy measurement. Consult
[`project/local_documents/README_DOCUMENTS.md`](project/local_documents/README_DOCUMENTS.md)
and the [runbook](project/docs/RUNBOOK.md) before interpreting results.

## Demo mode and limitations

The frontend includes an explicitly labelled demo mode that uses an in-browser simulator and
illustrative data. Demo output is not generated by Qwen, is not measured, and is not sent to or
stored by the backend.

The production routing policy is feature-based and rule-based, not a learned router. Guardrails
can miss unlisted phrasing, and evidence checks reduce but do not eliminate unsupported answers.
Only the documented financial calculations are deterministic tools. Treat outputs as research
prototype results, not financial advice.

## Data and attribution

RBI publications and optional benchmark files have their own source and use terms. Public
availability does not automatically grant redistribution rights. The repository excludes
optional benchmark data and source PDFs; obtain them from their upstream publishers and review
the applicable terms before using or sharing them.

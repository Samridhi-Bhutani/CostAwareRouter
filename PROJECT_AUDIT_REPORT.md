# Cost-Aware Local Model Router audit

## Executive summary

The repository snapshot contains a working React/Vite frontend, a FastAPI router, SQLAlchemy telemetry, Chroma retrieval, Decimal financial tools and a benchmark harness. The three immediate priorities are database setup for the restricted MySQL account, citation and unit validation, and numerical evaluation validity before a final benchmark. Database parity can be addressed in the repository. Live compatibility requires actual Workbench definitions and the owner's approval.

## Architecture and query path

1. `project/src/App.tsx` chooses the local simulator when demo mode is enabled. The live path uses `src/api/client.ts` to post to `/api/route/stream`.
2. `backend/app/api/routing.py` validates the request and builds a route request. `api/sse.py` serializes the execution events.
3. `router/execution.py` drives Plan, Act, Observe, Reassess and Stop. Features, financial input parsing, complexity and guardrails feed the pre-decision. The retrieval path can revise that decision using Chroma results, RBI metadata and approved external sources.
4. The execution outcomes are deterministic tool, small Qwen, large Qwen, retrieval-grounded generation and abstention. The tool path uses Decimal EMI, simple interest and compound interest. The generation path calls Ollama, validates the output and can escalate or abstain within its retry budget.
5. The backend emits trace, token and final events. The telemetry logger persists the query and trace, and health exposes the active storage backend. The dashboard, logs, documentation browser and evaluation pages call separate API endpoints. The benchmark runner exercises the same route execution with baseline overrides and writes run/item data and JSON summaries.

The snapshot includes the project histories, calibration parameters, dataset preparation and merging scripts, baseline and ablation code, local RBI files and cached external pages. There is no available Git history in the supplied workspace. The paper, survey and 13-slide presentation were inspected at the text level. Their claim-by-claim reconciliation remains pending.

## Database compatibility

After the audit, the five-table Workbench script was generated from ORM metadata. MySQL startup
now connects to the provisioned schema and reports missing tables or columns. The offline DDL
drift check and 119 local tests passed, including simulated restricted connection and schema drift
cases. The authenticated MySQL schema, its constraints and any legacy data remain unverified.

| ORM table | Columns | Primary key | Foreign keys | Explicit secondary indexes |
| --- | ---: | --- | --- | --- |
| query_logs | 37 | id | | run_id, timestamp, decision, status, baseline |
| trace_steps | 9 | id, auto-increment | query_id → query_logs.id, cascade on delete | query_id, run_id |
| documents | 13 | id | | |
| eval_runs | 13 | run_id | | |
| eval_items | 21 | id, auto-increment | run_id → eval_runs.run_id, cascade on delete | run_id, baseline |

The bundled SQLite file contains these column names for all five tables. ORM defaults are applied by SQLAlchemy on insert. The models declare foreign keys and have no ORM relationship properties. `eval_items.query_log_id` and `query_logs.run_id` are informational identifiers. The snapshot originally contained `project_schema.txt`, a column listing, with no MySQL Workbench bootstrap script. A reported 35-column `query_telemetry` table belongs to the shared server and is unverified.

For live comparison, obtain `SHOW FULL TABLES` and `SHOW CREATE TABLE` for each existing table in Workbench. Compare names, lengths and types, nullability, server defaults, auto-increment, indexes, foreign keys and delete rules against the ORM-generated DDL. Inventory the legacy table and determine whether any consumer or historical analysis requires its rows. If required, document a column-by-column mapping, conversions and unmappable fields, verify a backup and reconcile row counts and representative rows in staging before requesting migration approval.

## Findings and validation

Paths below are relative to `project/` unless specified.

| ID / severity | Location and evidence | Impact and recommended fix | Regression check and status |
| --- | --- | --- | --- |
| DB-01 / High | `backend/app/database.py`, `_ensure_mysql_database`, issues CREATE DATABASE before connecting to the configured schema | Restricted accounts can fail startup. Connect directly to the provisioned database. | Existing-schema connection using a schema-scoped account, plus fallback on/off. Confirmed in initial snapshot. |
| DB-02 / High | `backend/app/database.py`, `init_db` and `_add_missing_columns`, create missing tables and patch nullable columns without validating existing constraints | Drift can survive startup and automatic changes bypass migration review. Generate the Workbench DDL from ORM metadata and surface missing application columns. | Compare generated SQL and inspect a disposable MySQL schema. Live drift unverified. |
| CFG-01 / High | `backend/app/config.py`, `Settings`, contains a plaintext default database password | Remove the embedded password and rotate it if it was used. Review release bundles for copies. | Verify environment-provided configuration and a credential-free default. Confirmed in initial snapshot. |
| RAG-01 / High | `backend/app/rag/evidence_validation.py`, `validate_grounded_answer` pools all cited text. `_supported` compares numeric magnitude alone for currency and scaled counts. | Wrong-source and wrong-unit claims can pass. Associate citations with individual claims and normalize typed amounts and rates. | Cross-sentence citation, plain/currency/scale collisions, equivalent units and dates. Confirmed. |
| RAG-02 / Medium | `backend/app/rag/retrieval.py`, `retrieve`, merges stages before sorting by similarity with optional recency adjustment | RBI evidence can outrank an attachment. Decide on an explicit attachment-only contract before changing ranking. | Conflicting sources, partial evidence and attached-only requests. Ranking confirmed, end-to-end attached-only behavior needs cases. |
| RAG-03 / Medium | `backend/app/rag/source_registry.py`, `fetch_page`, checks the initial URL and enables redirects | Redirect handling deserves destination validation. Cached publication and fetch dates also need independent treatment in evidence evaluation. | Stub same-host and cross-host redirect targets and expired cache. Confirmed redirect configuration, impact unverified. |
| SEC-01 / High | `backend/app/main.py` and `api/configuration.py`, `api/documents.py`, `api/logs.py`, register mutation and telemetry endpoints without application authentication | Sensitive operations and query logs depend on deployment isolation. Verify exposure and define access controls before shared use. | Exercise access policy with separate clients and verify query text and response handling. Confirmed in app, deployment unverified. |
| EVAL-01 / High | `backend/app/evaluation/metrics.py`, `numeric_correct`, accepts any parsed number within one unit | Incidental numbers can count as correct. Evaluate the requested result, role and unit, and publish eligible and excluded counts. | EMI versus principal/total, wrong rate units, Indian digit grouping and near misses. Confirmed. |
| DATA-01 / Medium | `local_documents/benchmark_150_dataset.json` records ₹10,035.08 for ₹300,000 at 12.5% for 36 months. Independent Decimal amortization gives ₹10,036.087673… | Correct the reference after reviewing input assumptions and auditing the other numeric labels. Record version and rationale. | Independent amortization and full numeric-label reconciliation. Discrepancy confirmed, correction pending approval. |
| DATA-02 / High | `local_documents/test_queries.json` and `evaluation/datasets.py`, `load_dataset`, report zero usable test labels and 50 skipped | Independent holdout scoring is blocked. Use the existing annotation guidelines and merge script with two independent reviewers and adjudication. | Verify query hashes, coverage and annotation provenance before sealing results. Confirmed. |
| DOC-01 / Medium | `README.md` reports 115 tests and says no measured results are shipped. `results/` contains measured development output. `docs/RUNBOOK.md` describes MySQL provisioning assumptions. | Align setup and claims with actual test output, dotenv precedence, retrieval behavior and recorded environment. | Reproduce setup from clean configuration and cross-check tables with result JSON. Confirmed. |
| ROUTE-01 / Low | `backend/app/router/execution.py`, `_execute`, has an unconditional wrapper. `features.py`, `complexity.py` and retrieval use hand-built heuristics | Prioritize observed failures. Remove redundant structure after branch coverage and evaluate feature changes with development data. | Missing input, model error, escalation limit, stale evidence and conflicting evidence. Wrapper confirmed. |

## Research reproducibility and missing validation

The development set contains 100 items, the rule-labelled heldout set contains 65, and benchmark-150 splits into 100 development and 50 test-labelled items. The separately frozen 50-query set awaits adjudication. Preserve the shipped runs independently by mode, datasets, baselines, repeat counts and environment. The main development run uses SQLite and reports 93% routing accuracy for the full router. Its numerical correctness is 92% over 75 eligible executions. Thirty-nine of 60 RAG executions generated answers, giving 65% coverage, with 100% support conditional on those 39 under the existing validator. Device-wide VRAM includes other resident workloads. Token F1 measures lexical overlap. Record dataset hashes, model tags, embedder, cached source snapshot, routing configuration, database backend and repeat-level timings when reproducing.

## Prioritized roadmap

| Phase | Work and dependency | Acceptance and tests |
| --- | --- | --- |
| 1. Correctness and safety | Fix citation scope and typed quantities. Verify urgent guardrail edge cases against frozen fixtures. | Reject cross-citation matches and unsupported claims. Confirm valid formatted equivalents and bounded escalation. |
| 2. Database and infrastructure | Align Workbench DDL and ORM. Obtain live DDL with approval, then stage any migration. Check model availability and persistence separately. | Five app tables agree in disposable MySQL, restricted initialization works, fallback is explicit, and Chroma persists through restart. |
| 3. Dataset and evaluation | Establish numeric result extraction and denominators, audit references, then independently annotate and freeze the test set. | Publish confusion matrices, numeric coverage and errors, evidence coverage and support, and all baseline/ablation settings. |
| 4. Routing | Review source precedence and tune only on development data after metrics are stable. | Compare routing, abstention, missed escalation and cost/latency under an identical run protocol. |
| 5. Frontend and demo | Verify live SSE, document lifecycle, dashboard/log provenance and simulator separation. | End-to-end tests cover healthy, offline, cancellation and abstention states. |
| 6. Research delivery | Reconcile README, history, runbook, paper, survey and slides after verified evaluation. | Trace every headline figure to a run, cohort, denominator and environment. |

The first repository edits target database provisioning, the Workbench output, and connection configuration. Citation/metric changes require separate fixtures and review. Live database access, legacy migration, source-policy changes, benchmark corrections and research-claim changes remain decision points.

## Follow-up verification

- The five live application tables were provisioned beside `query_telemetry`. The authenticated checks verified names, nullability, keys and expected indexes. Fixed small and fixed large both completed through the actual router API, saving responses, timing and five trace steps each. The streamed full-router EMI smoke test also saved its result.
- Evidence validation now checks citation placement and quantity compatibility by sentence. Explicit attachment requests only retrieve from the selected attachments and abstain when those attachments yield no usable evidence. Citation checks do not establish semantic entailment of a nonnumeric claim.
- The scorer binds currency results to labelled roles, checks stated rate units and reports unscorable numeric references. Rate checks still use the quantities explicitly stated in the answer. Historical scores use the original metric.
- Independently recomputed deterministic numeric labels using Decimal formulas and parsed query inputs. All 20 development, 13 rule-labelled heldout, and 30 benchmark-150 values agreed. Corrected the written benchmark-150 amounts for `NEW-DET-002, 003, 006, 008, 009, 011, 012, 013, 015, 017, 020, 021, 023, 024, 026, 028` to match those labels. Official-source figures still need source review.
- The frozen pool of 50 is available in two independent reviewer worksheets. Adjudication and the final model benchmark are pending. The local API launch script binds to loopback. The MySQL user has schema-wide privileges and the HTTP endpoints have no application authentication. A shared deployment needs an agreed access policy.

## Official-source numeric review

| Development item | Check |
| --- | --- |
| QRY-RAG-003 | 9.40% matches the WALR on fresh rupee loans at end-November 2024. |
| QRY-RAG-006 | 77.0% matches the September 2024 PCR of scheduled commercial banks in FSR chapter II, paragraph 2.5. |
| QRY-RAG-009 | 9.00% is the December 2024 1-year median MCLR for scheduled commercial banks in aggregate. The question asks for public versus private bank groups. The group-level workbook was unavailable during verification, so the existing single-number reference does not establish the comparison. |
| QRY-RAG-013 | 6.46% matches the WADTDR on fresh rupee term deposits at end-November 2024. The wording “latest” is date-sensitive. |
| QRY-RAG-017 | 14.0% matches the September 2024 CET1 ratio of scheduled commercial banks in FSR chapter II, paragraph 2.8. |

Sources are the [RBI lending and deposit rates release](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59426) and the [RBI Financial Stability Report, Chapter II](https://www.rbi.org.in/Scripts/PublicationReportDetails.aspx?ID=1285). New runs keep the MCLR item for routing accuracy and count its numeric reference as unscorable until the bank-group evidence is verified. The archived development run continues to use its original scores.

Aggregate CET1, CRAR and PCR requests now check that a cited percentage belongs to the requested scheduled-commercial-bank population. A test using the local FSR text confirmed the 14.0% aggregate CET1 figure and rejected 13.9% from the selected-bank passage. The check covers these explicit ratio and population patterns. Other semantic claims still need independent review.

## Offline development evaluation

Run [eval-20261118-155709-8e4e](project/results/eval-20261118-155709-8e4e.json) processed all 100 development questions in each of the five baselines and six ablations. The temporary SQLite database recorded all 1,100 executions. The run used the local RBI knowledge base, disabled external sources, and omitted model generation. The full router matched all 100 development route labels in this routing-only configuration. The historical measured development run remains the relevant source for generation metrics and its own calibrated dataset.

Both reviewer worksheets were checked against the 50 frozen query texts and attachment lists. Each contains 50 blank labels. Export preserves existing sheets, merge verifies the frozen inputs, and changing either reviewer's label invalidates any stale adjudication.

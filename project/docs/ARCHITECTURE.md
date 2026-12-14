# Architecture and design decisions

## Request lifecycle (`backend/app/router/execution.py`)

| Phase | Step | Notes |
|---|---|---|
| PLAN | Guardrails | `router/guardrails.py`: VAL-001 validity → SAFE-501 illegal activity → SEC-701 guaranteed returns / insider tips / personalised advice → MATH-301 negative or zero inputs → DOC-404 referenced document not attached or not indexed → DOM-102 finance-domain allow-list (`finance_anchors.json`: ≥1 strong anchor or ≥2 weak anchors) → AMB-201 too vague. |
| PLAN | Features, s(q), pre-decision | `features.py`, `complexity.py`, `decide.pre_decision`. A calculation with an amount or rate goes to the tool (missing inputs → ask); definitions and analytical questions that name no publication/period skip retrieval; everything else is a retrieval candidate. |
| ACT | Retrieve | `rag/retrieval.py`: attached user documents, then `rbi_kb`. Chunks below the floor (0.28) are dropped; at most 2 chunks per document; top 3. |
| REASSESS | Evidence sufficiency | `decide.post_retrieval`: user-document query → any passing chunk of that document; analytical query → named publication/period and best ≥ low; other queries → best ≥ high, or best ≥ low with a source/body/date cue. Period named in the query must appear in the evidence. Disjoint values for the same measure in two same-date documents = conflict → abstain. If evidence is needed but insufficient → external sources. |
| ACT | External sources (when needed) | `rag/source_registry.py`: pages relevant to the query (topic match) from the allow-list; cached copy when offline; then retrieval again including `external_cache`. Still insufficient → abstain. |
| ACT | Generate | Small Qwen if s(q) < θ, else Large Qwen. Retrieval prompt labels chunks `[S1]…` and requires citations; `INSUFFICIENT_EVIDENCE` is the sanctioned "cannot answer". |
| OBSERVE | Validate | Retrieval answers: citations present, every label maps to a retrieved chunk ID, every material number appears (with a compatible unit) in the cited chunks. Direct answers: not empty, not truncated, no "I don't know", mostly English; RBI figures stated without retrieval get a visible note. Tools: independent recomputation. |
| REASSESS | Escalate / retry | Failed small-model output → one escalation to Large Qwen. Failed large retrieval answer → one retry with the validation issues in the prompt. Bounded by `MAX_RETRIES` (default 1). |
| STOP | Answer or abstain | Every step is recorded with phase, duration, status and reason. |

The outer generator logs the run in all cases (success, refusal, abstention, model error, cancellation),
after the total latency has been taken.

## Why two similarity thresholds

A single cosine threshold mixes two different situations: a query that *names* a document or period (low
threshold suffices, because the lexical anchor makes a moderate similarity meaningful) and a generic query
(only a high similarity indicates the knowledge base really covers it). Both thresholds and θ are fitted on
the dev set by `scripts/calibrate.py`.

## Why institution cues alone do not trigger retrieval

"What is the SDF introduced by RBI?" is a concept question; sending it to retrieval returns policy text that
is relevant but not needed. Retrieval is required when the query names a publication or data release, a
period, an attached document, or asks what a body *said/decided/requires*.

## Baseline fairness

All baselines share guardrails, query set, hardware, model tags and decoding settings. Model-only baselines
cannot use tools or retrieval, so their routing accuracy on those outcomes is low by construction; compare
them mainly on answer quality, numerical correctness and resources. Runs that used the small model because the
large one was missing are marked `DEGRADED_FALLBACK` and make that baseline's result `valid_for_comparison = false`.

## Data model (SQLAlchemy, `backend/app/database.py`)

* `query_logs` — one row per query: decision, models (selected / used / escalated), reason, alternative,
  complexity and θ, routing/retrieval/generation/load/total ms, tokens, tokens/s, peak RAM, CPU s, status,
  stop and failure reasons, guardrail, baseline, expected route, validation status, cited chunk IDs, response,
  source (`live` or `eval`).
* `trace_steps` — every step with phase, status, duration and details (JSON).
* `documents` — ingestion metadata and indexing status (user, RBI and external).
* `eval_runs` — configuration, environment, status and aggregated results per run.
* `eval_items` — per-query outcomes per baseline and repeat.

## Configuration precedence

defaults → `backend/calibration.json` (thresholds) → environment / `.env` → runtime `PUT /api/config`
(persisted in `backend/storage/runtime_config.json`; credentials and paths cannot be changed at runtime).
`GET /api/config` reports the source of each value.

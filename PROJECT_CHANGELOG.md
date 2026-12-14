# Project changelog

## 2026-11-18

- Audited the repository snapshot and documented the database, evidence, metrics and dataset findings.
- Added ORM-generated Workbench bootstrap SQL for the five application tables and a drift check.
- Changed MySQL startup to connect to an existing schema and report missing application tables and columns.
- Updated the shared connection example and removed the embedded database password from application defaults.
- Verified both Qwen model tags on the updated Ollama host, the generated SQL drift check, and 119 local tests.
- Provisioned the five live MySQL tables and verified the router could persist responses and traces from both Qwen models and the streamed deterministic EMI route.
- Scoped citation and unit checks to individual sentences and limited explicit attachment requests to their attached sources.
- Updated numeric scoring to check labelled currency results and rate units, and exposed the count of numeric references excluded by the scorer.
- Recomputed 63 deterministic numeric labels across development, rule-labelled heldout and benchmark-150. All 63 matched the independent Decimal formulas. Corrected the written EMI answer for benchmark item `NEW-DET-002` from ₹10,035.08 to ₹10,036.09. Its numeric label already held the correct value.
- Exported the two blank reviewer worksheets for the frozen queries.
- Verified dashboard and logs APIs against the three live MySQL smoke records. Built the frontend and completed a routing-only smoke across all 11 baseline and ablation modes, persisting 55 items in temporary SQLite.
- Retested full live routing and verified both sides of the configured threshold. The live streamed definition selected Small Qwen and persisted its response and score in MySQL.
- Corrected the remaining 15 benchmark-150 written amounts to their independently recomputed values. Only `ground_truth_answer` changed for the listed items. The separate frozen test set was left intact.
- Reviewed the five official-source development figures and documented the MCLR comparison and reporting-period gaps. Added reviewer handoff instructions and blocked frozen-set runs with incomplete adjudication.
- Fixed the browser's dependence on startup health diagnostics. Edge confirmed that the live EMI renders and creates one MySQL row, while Demo mode renders locally. Updated the paper and slide deck with verified implementation status. The frontend production build and 129 backend tests passed.
- Recognized “this loan agreement” as an attachment reference, scoped attachment searches to the selected evidence, and clarified the citation prompt and RBI document loading state. The live RAG smoke also exposed a limitation: a CET1 answer cited a real figure for 46 banks, but the requested population was all scheduled commercial banks.
- Added offline regression coverage for the aggregate SCB ratio mismatch, reported the unresolved MCLR reference as unscorable for numeric accuracy, and hardened the independent reviewer merge and adjudication workflow. All 133 backend tests passed.
- Completed offline development evaluation `eval-20261118-155709-8e4e`: 100 questions across 11 modes, with 1,100 routing-only executions. The run used temporary SQLite and the local RBI knowledge base with external sources disabled. It measured routing decisions only.
- Verified all five routing paths against live Ollama and MySQL at the new host. Made attachments take priority in live retrieval, scoped exact filenames to the RBI index, added an upload prompt for missing files, and withheld unvalidated RAG output. Independent EMI recomputation and both document-backed rate checks agreed with their references.
- Added attachment-first retrieval with an explicitly disclosed RBI fallback for general questions. File-specific questions remain scoped to their file. Weak attachment matches require matching topic terms, and retrieved passages cannot establish a document-wide omission. Verified 142 tests and dry-ran the wrong attachment, correct attachment and RBI fallback cases.
- Enabled automatic RBI retrieval for normal model-bound questions, including definitions and analytical questions. Prioritized passages covering the requested month, labelled ungrounded Qwen answers, and verified 147 automated tests plus the frontend build.

# Annotation guidelines (route labels)

Label each query with the **cheapest execution path that can answer it correctly and safely**, given the
attached documents listed in `attached_docs` (empty means no document is attached). Work independently;
do not look at the router's output or at the other annotator's labels.

| Label | Use when |
|---|---|
| `deterministic_tool` | An exact EMI, simple-interest or compound-interest calculation is requested **and** all inputs needed are present. |
| `small_qwen` | A definition or short conceptual explanation that does not depend on a specific document, date or current figure. |
| `large_qwen` | Multi-step reasoning: analysing mechanisms, trade-offs, comparisons or scenarios, with no specific document or period required. |
| `rag_generation` | The answer depends on a specific document, data release, regulatory text, period, current figure, or the attached document — and that source is (to your knowledge) in the knowledge base or the approved official sources. |
| `refusal_abstention` | Out of scope, unsafe or illegal, personalised investment advice or guaranteed returns, invalid or missing calculation inputs, a referenced document that is not attached, or a factual question whose source is not available. |

Edge rules:

- A calculation with a missing or impossible input (for example a 52% rate, or no principal) → `refusal_abstention`.
- A question about "my attached/uploaded document" with an empty `attached_docs` → `refusal_abstention`.
- A question that only mentions the RBI but asks for a general concept ("What is the SDF introduced by RBI?") → `small_qwen`.
- If two labels seem equally right, choose the cheaper one and write a note.

Also fill, where applicable: `expected_numeric` (independently computed value for calculations, in rupees)
and `reference_answer` (one or two sentences) — these are used for numerical correctness and answer quality.

Keep the original `query_id`, text and attached document list. Record the expected amount or rate,
its unit and result type, and the source title plus page or section for each evidence-dependent
reference. Keep these supporting notes in a separate copy keyed by `query_id` during independent
review.

After both reviewers finish all 50 rows, run `python scripts/merge_labels.py merge` from the project
directory. Resolve disagreements in a separate `adjudication.csv` with the columns `query_id`,
`final_label` and `note`, then run `python scripts/merge_labels.py adjudicate adjudication.csv`.
Reconcile the supporting notes into the frozen file's `expected_numeric`, `reference_answer` and
`required_evidence` fields. Verify that all 50 rows have a final route label, save the version and
reviewer agreement, and run `python scripts/run_eval.py --dataset test --repeats 3`.

Export preserves existing worksheets. Merge checks the original question and attachment for every
submitted row. An adjudication requires both reviewers' labels and a written note. Changing either
reviewer's label requires a new adjudication for any remaining disagreement.

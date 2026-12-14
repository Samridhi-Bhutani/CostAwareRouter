# Threshold calibration

Generated 2026-11-17T17:40:47 by `scripts/calibrate.py`, fitted on **dev** (100 queries), embedder `sentence-transformers/all-MiniLM-L6-v2`.

| Threshold | Value |
|---|---|
| complexity θ | 46 |
| high similarity | 0.68 |
| low similarity | 0.46 |
| similarity floor | 0.28 |

Dev routing accuracy at these values: **98.0%**.

| Dataset | n | Routing accuracy |
|---|---|---|
| heldout | 65 | 0.9846 |
| bench150_dev | 100 | 0.95 |
| bench150_test | 50 | 0.96 |

Caveats:

- These are routing decisions only; no model was called, so they say nothing about answer quality.
- Queries the full router would send to external sources are counted as abstentions here.
- The routing rules were developed while looking at all of these datasets, so none of them is a blind test. Report final results on the frozen, independently labelled `local_documents/test_queries.json`.

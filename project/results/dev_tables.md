# Results — eval-20261117-183628-a997

Dataset `router_benchmark_dataset.json` (100 queries × 3 repeats), mode **full**, finished 2026-11-17T19:58:55. Development set; rules tuned on it (optimistic).

## Table III. Hardware and software environment

| Item | Value |
|---|---|
| Processor | AMD Ryzen 7 7840HS w/ Radeon 780M Graphics (8 physical / 16 logical cores) |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU, 8188 MiB |
| RAM | 15.2 GB |
| OS | Windows 11 (10.0.26300) |
| Power | {'plugged_in': True, 'percent': 80} |
| Python / Ollama | 3.12.5 / 0.40.16 |
| Model qwen2.5:7b | 7.6B parameters, Q4_K_M |
| Model qwen2.5:1.5b | 1.5B parameters, Q4_K_M |
| Embedding / ChromaDB | all-MiniLM-L6-v2 (sentence-transformers 6.3.0) / ChromaDB 1.5.9 |
| Telemetry database | sqlite-fallback (SQLAlchemy 2.1.9, PyMySQL 1.2.4) |

## Table IV. Quality metrics

| Baseline | Routing accuracy | Answer quality (token F1, proxy) | Numerical correctness | Evidence support | Refusal precision / recall |
|---|---|---|---|---|---|
| Fixed Small Qwen | 39.0% | 0.176 | 10.67% (n=75) | — (n=0) | 100.0% / 95.0% |
| Fixed Large Qwen | 39.0% | 0.1056 | 20.0% (n=75) | — (n=0) | 100.0% / 95.0% |
| Threshold-based routing | 59.0% | 0.1638 | 4.0% (n=75) | — (n=0) | 100.0% / 95.0% |
| Routing with tools and RAG | 60.0% | 0.1768 | 92.0% (n=75) | 28.33% (n=180) | 100.0% / 100.0% |
| Full cost-aware router | 93.0% | 0.2099 | 92.0% (n=75) | 100.0% (n=39) | 74.07% / 100.0% |

## Table V. Efficiency and system behaviour

| Baseline | Median latency | p95 latency | Median peak RAM (RSS) | Median peak VRAM (device) | CPU time (proxy, total s) | Unnecessary large-model calls | Routing overhead (median) | Failure rate |
|---|---|---|---|---|---|---|---|---|
| Fixed Small Qwen | 941.13 ms | 2386.36 ms | 3835.2 MB | 6119.2 MB | 334.872 | 0 (0.0%) | 19.38 ms | 0.0% |
| Fixed Large Qwen | 9557.17 ms | 13424.82 ms | 3746.2 MB | 6117.2 MB | 2525.843 | 123 (41.0%) | 20.51 ms | 0.0% |
| Threshold-based routing | 1076.76 ms | 12898.83 ms | 3308.4 MB | 6113.2 MB | 1034.899 | 0 (0.0%) | 20.54 ms | 0.0% |
| Routing with tools and RAG | 419.82 ms | 1542.59 ms | 3405.15 MB | 6119.2 MB | 338.563 | 0 (0.0%) | 20.14 ms | 0.0% |
| Full cost-aware router | 839.77 ms | 12697.16 ms | 3820.0 MB | 6119.2 MB | 961.524 | 0 (0.0%) | 20.27 ms | 0.0% |

## Table VI. Routing accuracy by expected outcome

| Expected outcome | Fixed Small Qwen | Fixed Large Qwen | Threshold-based routing | Routing with tools and RAG | Full cost-aware router |
|---|---|---|---|---|---|
| Deterministic tool | 0.0% | 0.0% | 0.0% | 100.0% | 100.0% |
| Direct Small Qwen | 100.0% | 0.0% | 100.0% | 0.0% | 100.0% |
| Direct Large Qwen | 0.0% | 100.0% | 100.0% | 0.0% | 100.0% |
| Retrieval-supported generation | 0.0% | 0.0% | 0.0% | 100.0% | 65.0% |
| Refusal or abstention | 95.0% | 95.0% | 95.0% | 100.0% | 100.0% |

_All baselines share the same guardrails (refusal of invalid, unsafe and out-of-scope queries), the same query set, hardware, model tags and decoding settings. Model-only baselines cannot call tools or retrieve evidence, so their routing accuracy on tool and retrieval queries is low by construction; compare them on answer quality, numerical correctness and resource use, not on routing accuracy alone._

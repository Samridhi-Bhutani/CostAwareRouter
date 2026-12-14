# Public Finance Benchmark Assets

This directory is a **local-only reference collection** of public finance question-answer
benchmarks and their research papers. It is separate from CostAwareRouter's project-specific
development and evaluation datasets.

The directory is excluded from Git by `project/.gitignore`. Benchmark data, source documents,
and paper PDFs are not included in the public CostAwareRouter repository. This README documents
the expected local contents; a fresh clone may contain this file without any of the assets below.

## Contents

| Local file or directory | Description |
| --- | --- |
| `finqa_test.json` | FinQA test split: 1,147 questions with financial tables, text, and annotated calculations. |
| `tatqa_test_gold.json` | TAT-QA test split: 1,663 questions and gold answers grounded in 277 report contexts. |
| `financebench_open_source.jsonl` | FinanceBench question-and-answer records with evidence references (150 questions). |
| `financebench_document_information.jsonl` | FinanceBench document index (361 document entries). |
| `FinanceBench_original_filings/` | 84 source PDFs referenced by the FinanceBench questions. |
| `official_papers/` | Local copies of the benchmark papers, when available. |

The document index describes a broader collection than the 84 filings listed above. The FinQA
and TAT-QA test files include report excerpts and tables released with their datasets.

## Upstream sources

These links point to the source repositories at the revisions recorded for the local snapshots.
Use the upstream instructions to obtain the data and confirm the exact files and terms before use.

| Benchmark | Source repository | Research paper |
| --- | --- | --- |
| FinQA | [czyssrs/FinQA, pinned revision](https://github.com/czyssrs/FinQA/tree/0f16e2867befa6840783e58be38c9efb9229d742) | [EMNLP 2021 paper](https://aclanthology.org/2021.emnlp-main.300.pdf) |
| TAT-QA | [NExTplusplus/TAT-QA, pinned revision](https://github.com/NExTplusplus/TAT-QA/tree/870accc41953dcde885aabeb963d94aabdc0fbc3) | [ACL 2021 paper](https://aclanthology.org/2021.acl-long.254.pdf) |
| FinanceBench | [patronus-ai/financebench, pinned revision](https://github.com/patronus-ai/financebench/tree/cc39aeb4afdf33909ee1412188bf89035950c2eb) | [arXiv paper](https://arxiv.org/pdf/2311.11944) |

## Obtaining and using the data

1. Review the upstream repository's documentation and the applicable dataset, document, and
   paper terms.
2. Obtain the files from their respective upstream sources. Keep each source's attribution and
   revision information with any local copy.
3. Store any permitted local copies in this directory. The filenames in the contents table
   describe the snapshots used in this workspace; upstream layouts may differ.
4. Do not redistribute source data, filings, or paper PDFs unless their terms explicitly permit
   it. Public availability alone does not establish redistribution permission.

The benchmark assets are intentionally not fetched, indexed, or evaluated automatically by
CostAwareRouter. They are **not** the router's frozen test set, and results from them should not
be presented as blind or independently labelled CostAwareRouter test results. See
[`../README_DOCUMENTS.md`](../README_DOCUMENTS.md) for the project's own datasets, their status,
and the annotation workflow.

## Repository handling

`project/.gitignore` excludes this whole directory to avoid accidentally committing benchmark
datasets, original filings, or research-paper files. Keep that exclusion in place when working
with local copies. Only this README is intended to be tracked in the public project repository.

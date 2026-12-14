# Documents and datasets

## RBI knowledge base (`rbi_kb/`)

18 official Reserve Bank of India publications, listed in `rbi_kb/manifest.json` (title, date, official URL).
At startup the backend indexes each one into the `rbi_kb` ChromaDB collection. It reads the official **PDF**
(so every chunk keeps its page number) and falls back to the extracted `.txt` only when the PDF has no
extractable text. Documents that are already indexed and unchanged (same SHA-256) are skipped; documents
removed from the manifest are removed from the index.

| Date | Title | File | Official source |
|---|---|---|---|
| 2019-08-02 | Levy of Foreclosure Charges / Pre-payment Penalty on Floating Rate Term Loans (2019) | `LevyOfForeclosureCharges_2019.pdf` | [link](https://www.rbi.org.in/scripts/NotificationUser.aspx?Id=11646&Mode=0) |
| 2024-03-28 | Lending and Deposit Rates of Scheduled Commercial Banks – March 2024 | `LendingDepositingRates_Mar2024.pdf` | [link](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=57590) |
| 2024-04-30 | Lending and Deposit Rates of Scheduled Commercial Banks – April 2024 | `LendingDepositingRates_Apr2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=57788) |
| 2024-05-31 | Lending and Deposit Rates of Scheduled Commercial Banks – May 2024 | `LendingDepositingRates_May2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=57956) |
| 2024-06-28 | Lending and Deposit Rates of Scheduled Commercial Banks – June 2024 | `LendingDepositingRates_Jun2024.pdf` | [link](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=58185) |
| 2024-07-31 | Lending and Deposit Rates of Scheduled Commercial Banks – July 2024 | `LendingDepositingRates_Jul2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=58404) |
| 2024-08-30 | Lending and Deposit Rates of Scheduled Commercial Banks – August 2024 | `LendingDepositingRates_Aug2024.pdf` | [link](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=58609) |
| 2024-09-30 | Lending and Deposit Rates of Scheduled Commercial Banks – September 2024 | `LendingDepositingRates_Sept2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=58790) |
| 2024-10-31 | Lending and Deposit Rates of Scheduled Commercial Banks – October 2024 | `LendingDepositingRates_Oct2024.pdf` | [link](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=59009) |
| 2024-12-06 | Monetary Policy Statement, 2024-25 Resolution of the Monetary Policy Committee December 4 to 6, 2024 | `MonetaryPolicyStatement_2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59244) |
| 2024-12-06 | Governor’s Statement: December 6, 2024 | `RBI_Governors_Statement_Dec2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59246) |
| 2024-12-06 | Statement on Developmental and Regulatory Policies - December 6, 2024 | `RBI_Statement_Developmental_Regulatory_Policies_Dec2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59245) |
| 2024-12-30 | RBI Releases the Financial Stability Report, December 2024 | `Finance_Stability_report_2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59409) |
| 2024-12-30 | RBI Financial Stability Report (Dec 2024) - Overview & Financial Institutions Soundness and Resilience | `RBI_Financial_Stability_Report_Dec2024.pdf` | [link](https://www.rbi.org.in/Scripts/PublicationReportDetails.aspx?UrlPage=&ID=1283) |
| 2024-12-31 | Lending and Deposit Rates of Scheduled Commercial Banks – December 2024 | `LendingDepositingRates_Dec2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59426) |
| 2024-12-31 | Sectoral Deployment of Bank Credit – November 2024 | `SectoralDeploymentOfBankCredit_Nov2024.pdf` | [link](https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=59430) |
| 2025-07-02 | Reserve Bank of India (Pre-payment Charges on Loans) Directions, 2025 | `PrepaymentChargesOnLoans_2025.pdf` | [link](https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12878&Mode=0) |
| 2025-11-28 | Reserve Bank of India (Commercial Banks - Interest Rates on Advances) Directions, 2025 | `MasterDirections_2025.pdf` | [link](https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=12952&Mode=0) |

To add a publication: put the PDF (and optionally an extracted `.txt`) in `rbi_kb/`, add an entry to
`manifest.json`, and restart the backend (or call it from Python: `ingestion.sync_rbi_knowledge_base()`).

## Sample user document

`Sample_Retail_Home_Loan_Agreement.pdf` is a **synthetic** loan agreement used to demonstrate and test
retrieval over a user document. It is preloaded into the `user_docs` collection at startup. It is not a real
bank's contract.

## Uploads (`uploads/`)

Files uploaded through the UI or `POST /api/documents` are stored here as `<doc_id>_<name>` so the index can be
rebuilt. They never leave the machine. This folder is excluded from the source ZIP.

## Evaluation datasets

| File | Items | Labels | Status |
|---|---|---|---|
| `router_benchmark_dataset.json` | 100 | author-assigned | development set; routing rules and thresholds were tuned on it |
| `heldout_queries.json` | 65 | rule-generated (not independent annotators) | inspected during development; not blind |
| `benchmark_150_dataset.json` | 150 (100 train_dev, 50 test) | author-assigned | inspected during development; not blind |
| `test_queries.json` | 50 | **to be labelled** by two independent annotators | frozen test set for the final results |

Only `test_queries.json` should be used for the reported results. See `annotation/GUIDELINES.md` and
`scripts/merge_labels.py`.

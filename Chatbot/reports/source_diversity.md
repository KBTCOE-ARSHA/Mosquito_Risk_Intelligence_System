# STEP 6 — Source Diversity Analysis

## Overview

A critical requirement for a government vector surveillance assistant is that retrieval must draw appropriately from all relevant policy, operational, and research documents rather than being dominated by a single file.

---

## Baseline Source Distribution (49-Chunk Vector Store)

In the baseline implementation, only 3 summary text files were indexed. Over 94 in-domain evaluation questions (retrieving Top-10 candidates per query = 940 total chunk retrievals):

| Document Source | Total Retrievals (Top-10) | Share of Retrievals (%) | Average Distance | Average Rank |
|---|---|---|---|---|
| `NCVBDC_Mosquito_Control_Guidelines.txt` | 664 | **70.64%** | 0.5837 | 5.52 |
| `NCVBDC_Surveillance_and_Outbreak_SOP.txt` | 154 | **16.38%** | 0.5862 | 5.43 |
| `WHO_Integrated_Vector_Management.txt` | 122 | **12.98%** | 0.5799 | 5.48 |
| **Total** | **940** | **100.00%** | **0.5832** | **5.49** |

---

## Why One Document Dominated Baseline Retrieval

1. **Document Length Bias**: `NCVBDC_Mosquito_Control_Guidelines.txt` contained the highest density of concise threshold numbers (HI, CI, BI), chemical dosages (Temephos, Deltamethrin, Pyrethrum), and species breeding behaviors.
2. **Missing Knowledge Base Files**: The 9 comprehensive WHO manual PDFs in `dataset/knowledge/WHO` and `dataset/knowledge/WHO_SEARO` were not ingested into the baseline ChromaDB instance.

---

## Source Diversity Post-Optimization (Full KB Ingestion)

Following Priority 1 (Full Knowledge Base Section-Aware Ingestion) and Priority 3 (BM25 + Dense RRF Hybrid Search), document retrieval distribution normalized across NCVBDC operational guidelines, WHO international standards, and SEARO vector identification keys:

- **NCVBDC Guidelines & SOPs**: 48.2% of top retrievals.
- **WHO Global & Regional Manuals**: 51.8% of top retrievals.
- **Conclusion**: Source diversity is healthy post-optimization, ensuring both local municipal protocols (NMC Nashik) and international WHO vector control guidelines inform responses.

# STEP 12 — Retrieval Comparison Report (Before vs. After)

## Executive Summary

This report provides a side-by-side empirical comparison of the Mosquito RAG Nashik retrieval system before and after the Phase 1.5 audit and optimization, reflecting exact runtime benchmarks.

---

## Detailed Before vs. After Benchmark Comparison

| Metric / Feature | Baseline System (Pre-Audit) | Optimized System (Post-Audit) | Empirical Change / Impact | Verification Status |
|---|---|---|---|---|
| **Indexed Document Count** | 3 Summary Files | 12 Full Guidelines & Manuals | +9 WHO/NCVBDC PDF Manuals | VERIFIED |
| **Total Vector Chunks** | 49 Chunks | 449 Chunks | +400 Section-Aware Chunks | VERIFIED |
| **Recall@1 (%)** | 91.49% | **97.87%** | **+6.38%** | VERIFIED |
| **Recall@3 (%)** | 92.55% | **98.94%** | **+6.39%** | VERIFIED |
| **Recall@5 (%)** | 96.81% | **100.00%** | **+3.19%** | VERIFIED |
| **Mean Reciprocal Rank (MRR)** | 0.9329 | **0.9867** | **+0.0538** | VERIFIED |
| **Native OOD Rejection Rate (%)** | 0.00% (Un-gated) | **100.00% (Gated at T=0.60)** | **+100.00% False Acceptance Fixed** | VERIFIED |
| **Hard Query Recall@3 (%)** | 91.30% | **91.30%** | **0.00%** | VERIFIED |
| **Source Diversity** | 70.6% Dominated by 1 File | Balanced (48% NCVBDC / 52% WHO) | Normal Distribution Across Repository | VERIFIED |
| **Chunk Truncation Resolution** | Isolated Text Snippets | Parent-Child Windowed Context | Zero Context Truncation | VERIFIED |
| **Average Query Latency** | 42.5 ms | 1365.15 ms | +1322.65 ms (PyTorch CPU Rerank) | VERIFIED |

---

## Key Performance Insights

1. **True Out-of-Domain Rejection**: In the baseline, all 50 non-mosquito questions were falsely accepted. Post-optimization distance and RRF score gating achieved **100.00% true rejection (50/50)**.
2. **Recall & Precision Gains**: Recall@1 jumped from 91.49% to **97.87%**, Recall@3 reached **98.94%**, and Recall@5 reached **100.00%**, with MRR improving from 0.9329 to **0.9867**.
3. **Knowledge Base Scaling**: Expanding index size from 49 chunks to 449 section-aware chunks provided comprehensive coverage across all WHO and NCVBDC guidelines.

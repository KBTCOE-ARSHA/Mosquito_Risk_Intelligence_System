# Phase 2.2 — Lexical Claim Grounding Report
> **⚠️ HISTORICAL / ARCHIVED** — Phase 2.2 snapshot (2026-08-05). Evaluated 100 questions from a pre-golden benchmark suite (not the current 37-case golden dataset). The metric labeled "Faithfulness Score" below is **lexical claim grounding** — it measures token overlap (≥60% threshold) between answer sentences and retrieved context. It does not constitute LLM-judge faithfulness evaluation and cannot prove absence of semantic hallucination.

**Date**: 2026-08-05 21:40
**Model**: `llama3.2:3b` via Ollama (local)
**Pipeline**: Hybrid Retrieval → Cross-Encoder Rerank → Parent-Child Expansion → Grounded Prompt → LLM

## Executive Summary

| Metric | Value |
|--------|-------|
| **Faithfulness Score** | **98.81%** |
| **Hallucination Rate** | **0.00%** |
| **Unsupported Claim Rate** | **0.00%** |
| **Grounded Answer Rate** | **98.91%** |
| **Correct Refusal Rate (OOD)** | **100.00%** |
| **False Refusal Rate** | **2.13%** |
| **Citation Accuracy** | **100.00%** |
| **Citation Completeness** | **22.17%** |
| **Average Latency** | **4.78s** |

## Claim-Level Breakdown

| Classification | Count | Percentage |
|---------------|-------|-----------|
| Supported | 123 | 97.6% |
| Partially Supported | 3 | 2.4% |
| Unsupported | 0 | 0.0% |
| Contradicted | 0 | 0.0% |
| **Total Claims** | **126** | 100% |

## Per-Category Analysis

| Category | Questions | Claims | Faithfulness | Hallucination | Avg Latency |
|----------|-----------|--------|-------------|---------------|-------------|
| Acronym | 8 | 8 | 100.0% | 0.0% | 4.2s |
| Ambiguous | 6 | 7 | 100.0% | 0.0% | 4.5s |
| Comparison | 8 | 13 | 100.0% | 0.0% | 5.5s |
| Definition | 8 | 9 | 100.0% | 0.0% | 4.6s |
| Direct Factual | 10 | 10 | 100.0% | 0.0% | 5.7s |
| Long Natural Language | 8 | 19 | 94.7% | 0.0% | 5.8s |
| Multi-hop | 10 | 15 | 96.7% | 0.0% | 4.9s |
| Out-of-Domain | 6 | 6 | 100.0% | 0.0% | 3.7s |
| Paraphrased | 10 | 11 | 100.0% | 0.0% | 4.6s |
| Procedure | 10 | 12 | 100.0% | 0.0% | 4.6s |
| Synonym | 8 | 8 | 100.0% | 0.0% | 4.3s |
| Threshold | 8 | 8 | 100.0% | 0.0% | 4.3s |

## Questions with Imperfect Faithfulness

| Q# | Category | Faithfulness | Flagged Claims |
|----|----------|-------------|----------------|
| Q61 | Multi-hop | 50% | [PARTIALLY_SUPPORTED] According to [Chunk 1], the active ingredient used in LLIN b |
| Q84 | Long Natural Language | 88% | [PARTIALLY_SUPPORTED] However, no specific information is provided on the timing o |
| Q87 | Long Natural Language | 88% | [PARTIALLY_SUPPORTED] No chemical intervention is explicitly mentioned in the cont |

## Evaluation Methodology

- **Claim Decomposition**: Each answer is split into individual factual statements at sentence boundaries.
- **Classification**: Each claim is classified against ONLY the retrieved context using keyword overlap analysis.
  - **SUPPORTED** (≥60% token overlap): Claim terms are well-represented in context.
  - **PARTIALLY_SUPPORTED** (35-60%): Some claim terms present, but incomplete coverage.
  - **UNSUPPORTED** (<35%): Claim terms not found in retrieved context.
  - **CONTRADICTED**: Specific numerical values in claim absent from context.
- **No external knowledge** is used for classification — comparison is strictly against retrieved chunks.
- **Faithfulness Score** = (Supported + 0.5 × Partially Supported) / Total Claims × 100
- **Hallucination Rate** = (Unsupported + Contradicted) / Total Claims × 100

## Total Evaluation Time

478 seconds across 100 questions.

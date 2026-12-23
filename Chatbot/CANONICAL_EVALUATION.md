# Canonical Evaluation Snapshot — Mosquito RAG Nashik

> **Historical quality benchmark, 29 August 2026.** Use these figures for the specified 37-case dataset. See [current regression results](TEST_RESULTS.md) for December deployment work.

**Snapshot Date**: 2026-08-29
**Golden Dataset**: `eval/golden_dataset.json` v2.1 — **37 canonical cases**
**Runtime**: Local Ollama `llama3.2:3b` | Embeddings `all-MiniLM-L6-v2` | Reranker `cross-encoder/ms-marco-MiniLM-L-6-v2`
**Vector Store**: ChromaDB (1,652 vectors) with Pinecone serverless compatibility
**Project Status**: Governed prototype/demo — not deployed production software

---

## 1. Canonical Metrics (37-Case Golden Suite)

These metrics are established from `eval/run_eval.py` runs against the 37-case golden benchmark.

| Metric | Value | Source | How Established |
|---|---|---|---|
| **Routing Accuracy** | **100.00%** (37/37) | `TEST_RESULTS.md`, `EVALUATION_REPORT.md` | Deterministic — both sources agree |
| **Ground Truth Answer Match** | **91.89%** (34/37) | `TEST_RESULTS.md` | Deterministic entity/numeric/refusal match |
| **Structured Value & Entity Match** | **96.30%** | `TEST_RESULTS.md`, `EVALUATION_REPORT.md` | Deterministic SQL filter/value verification |
| **Retrieval Document Hit Rate** | **100.00%** (12/12) | `TEST_RESULTS.md`, `EVALUATION_REPORT.md` | Deterministic — both sources agree |
| **Retrieval Recall@1** | **75.00%** | `TEST_RESULTS.md`, `EVALUATION_REPORT.md` | Deterministic — both sources agree |
| **Retrieval Recall@3** | **91.67%** | `TEST_RESULTS.md`, `EVALUATION_REPORT.md` | Deterministic — both sources agree |
| **Retrieval Recall@5** | **100.00%** | `TEST_RESULTS.md`, `EVALUATION_REPORT.md` | Deterministic — both sources agree |
| **Retrieval MRR** | **0.8542** | `TEST_RESULTS.md`, `EVALUATION_REPORT.md` | Deterministic — both sources agree |
| **Claim Lexical Grounding** | **NOT ESTABLISHED** (canonical) | See §2 below | Conflicting observed values; not re-run |
| **Answer Correctness** | **NOT ESTABLISHED** | — | No LLM-as-judge evaluation exists |
| **P50 Latency** | **5.08 s** | `TEST_RESULTS.md` | Observed on local RTX 2050 hardware |
| **P95 Latency** | **10.51 s** | `TEST_RESULTS.md` | Observed on local RTX 2050 hardware |
| **Average Cost per Query** | **$0.00** | `TEST_RESULTS.md` | Local Ollama — no API billing |

### Metric Definitions

- **Routing Accuracy**: Exact match between pipeline-selected route (`structured`, `rag`, `hybrid`) and golden-dataset expected route. Deterministic rule engine — no LLM involved.
- **Ground Truth Answer Match**: Validates exact numeric values, entity scopes, native-language tokens, or refusal responses against golden-dataset expectations.
- **Structured Value & Entity Match**: Verifies parameterized SQL shape, calculated aggregates, and ward/zone/temporal filters against synthetic `hotspots.db`.
- **Retrieval Recall@k**: Whether the expected source document appears in the top-k retrieved candidates.
- **Retrieval MRR**: Mean Reciprocal Rank — average of 1/rank for the first relevant document.
- **Claim Lexical Grounding**: Sentence-level token overlap (≥60% threshold) between generated answer and retrieved prompt context. This is a deterministic lexical heuristic — **not** an LLM-judge faithfulness evaluation and **not** proof of zero semantic hallucination.
- **Latency**: End-to-end wall-clock time per query, dominated by local Ollama inference.

---

## 2. Claim Lexical Grounding — Conflicting Values

Two different values were recorded from different `eval/run_eval.py` executions against the same 37-case golden dataset:

| Source | Value | Date |
|---|---|---|
| `TEST_RESULTS.md` | 96.72% | 2026-08-22 |
| `EVALUATION_REPORT.md` | 98.36% | 2026-08-22 |

Both claim to be from the 37-case golden suite. The discrepancy likely results from LLM non-determinism between evaluation runs (the claim grounding scorer depends on LLM-generated answer text, which varies between runs even with the same prompt).

**Resolution**: Neither value is designated as the canonical current metric. Both are preserved as observed historical values. A definitive canonical value would require a fresh `eval/run_eval.py` run with live Ollama and vectorstore, which was not performed during this reconciliation.

---

## 3. Historical Benchmark Snapshots

These reports contain metrics from earlier development phases. They are **not** current canonical results and should not be cited as such.

| Report | Phase | Date | Key Metrics | Status |
|---|---|---|---|---|
| `reports/retrieval_report.md` | Phase 2 baseline | pre-2026-08-05 | Recall@1 91.49%, MRR 0.9303 (100 questions, 49-chunk index) | Archived |
| `reports/optimization_results.md` | Phase 2 post-optimization | pre-2026-08-05 | Recall@1 95.74%, MRR 0.9710 (100 questions, 850+ chunks) | Archived |
| `reports/faithfulness_report.md` | Phase 2.2 | 2026-08-05 | Lexical grounding 98.81% (labeled "Faithfulness Score"), 100 questions | Archived |
| `reports/hallucination_report.md` | Phase 2.2 | 2026-08-05 | Hallucination rate 0.00% (token-overlap heuristic, 100 questions) | Archived |
| `reports/production_readiness.md` | Phase 2.5 | 2026-08-06 | Backend score 78/100, routing 92.1% | Archived |
| `reports/production_readiness_v2.md` | Phase 2.5 v2 | 2026-08-07 | Backend score 100/100, routing 100% (100-question test set) | Archived |
| `reports/structured_metrics_v2.md` | Phase 2.5 v2 | 2026-08-07 | Structured accuracy 100% (100-question test set) | Archived |
| `PROGRESS.md` Phase 3.4.2 | Phase 3.4.2 baseline | 2026-08-11 | Routing 96.0%, GT Match 72.0%, Recall@5 100% (25-case golden) | Archived |

---

## 4. What Is NOT Established

The following claims would require additional evidence or tooling that does not currently exist in this project:

| Claim | Status | Why |
|---|---|---|
| Zero hallucination | **NOT ESTABLISHED** | Token-overlap heuristic cannot prove absence of semantic hallucination |
| 100% overall accuracy | **NOT ESTABLISHED** | No single metric covers "overall accuracy" — routing, retrieval, and answer quality are distinct |
| Faithfulness (LLM-judge) | **NOT ESTABLISHED** | No LLM-as-judge evaluation exists; existing "faithfulness" metrics are lexical grounding |
| Production readiness | **NOT CLAIMED** | The project is a governed prototype/demo |
| Official NMC surveillance data | **NOT PRESENT** | `hotspots.db` is synthetic/demo data from `seed_db.py` |
| Official NMC GIS data | **NOT PRESENT** | No ward boundary geometry or coordinates acquired |
| NMC deployment/integration | **NOT DONE** | No municipal deployment or data integration exists |

---

## 5. Data Provenance Reminder

All structured and hybrid query metrics evaluate retrieval and answer generation against `data/structured/hotspots.db`, which is **synthetic/demonstration data** generated by `src/seed_db.py` with `random.seed(42)`. Ward names, zones, larval indices, and case counts are invented. Nothing in it originates from the Nashik Municipal Corporation. Structured answers are correct *relative to this demo database*; they are not statements about real mosquito surveillance in Nashik.

---

## 6. Evaluation Reproducibility

To reproduce the golden benchmark evaluation:

```bash
# Requires: Ollama running with llama3.2:3b, vectorstore populated
python eval/run_eval.py
```

This generates:
- `eval/reports/eval_results_<timestamp>.json` — raw per-case results
- `eval/reports/EVALUATION_REPORT.md` — formatted summary report

Note: Claim lexical grounding values may vary between runs due to LLM non-determinism in answer generation.

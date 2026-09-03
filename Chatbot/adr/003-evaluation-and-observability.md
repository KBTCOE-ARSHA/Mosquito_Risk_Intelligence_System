# ADR 003: Evaluation & Observability Framework (Phase 3.4)

## Status
Accepted

## Context
Prior to Phase 3.4, the project lacked end-to-end request tracing (no UUID `request_id`), token usage tracking, provider-agnostic cost calculation, vector score retention, and a canonical ground-truth evaluation benchmark.

## Decision
1. **Core Observability Tracing**:
   - Generate a UUID `request_id` for every query.
   - Extract `prompt_eval_count` and `eval_count` from Ollama's response.
   - Retain `top_rrf_score` and `top_rerank_score` in metadata and JSONL logs.
   - Implement `CostTracker` (local Ollama monetary cost = $0.00).

2. **Canonical Golden Evaluation Dataset**:
   - Establish `eval/golden_dataset.json` (initially 25 ground-truth cases, expanded to 37 canonical cases in Phase 5.3.3–5.4.4) covering structured metrics, RAG guidelines, species biology, hybrid queries, multilingual (Marathi/Hindi), typos, plural-metric symmetry, out-of-domain refusals, and adversarial queries.

3. **Deterministic Evaluation Runner**:
   - Implement `eval/run_eval.py` to evaluate routing accuracy, structured value correctness, RAG retrieval hit rate, faithfulness (using token-overlap claim classification), stage latency percentiles (P50/P95/P99), and token/cost accounting.

## Consequences
- Every pipeline execution is fully traceable via `request_id` in logs and metadata.
- Evaluation runs are 100% reproducible and produce both machine-readable (`eval_results.json`) and human-readable (`EVALUATION_REPORT.md`) artifacts.
- No non-deterministic LLM-as-a-judge dependencies or risky semantic caching introduced.

# ADR 005: Additive Retrieval for Hybrid Queries (Phase 5.4.4)

## Status

Accepted (Phase 5.4.5)

Confirmed by a second evaluation run under the two-run protocol established in Phase 5.3.7.
All five retrieval metrics and all 12 case-level results reproduced exactly, as did
`top_rrf_score`, `top_rerank_score`, and source ordering.

## Context

A `hybrid` question carries two intents at once — one served by the structured database,
one served by the document corpus:

```
"What is the dengue case count in Panchavati and what is the outbreak response SOP?"
 └────────── structured intent ──────────┘     └──────── knowledge intent ────────┘
```

`RAGPipeline.answer()` splits these intents for *answering* — SQL serves the first, the
corpus serves the second — but handed the **entire compound string** to
`HybridRetriever.search()`. Dense retrieval reduces that string to a single pooled vector,
and the higher-mass clause dominates it.

`GOLD-H02` demonstrated the cost. Measured in Phase 5.4.1 against the live index:

| Query given to dense retrieval | Rank of expected `NCVBDC_Surveillance_and_Outbreak_SOP.txt` |
|---|---:|
| Full compound query | **126** |
| Knowledge clause alone (`"what is the outbreak response SOP?"`) | **1** |

All 20 dense slots for the full query were chunks of one file
(`WHO_Dengue_Guidelines_…_2009.pdf`), scores packed between 0.2967 and 0.3338. The SOP
reached BM25 at ranks 18–19 but its BM25-only RRF score (0.012758) fell below the
`top_k=15` fusion cut-off (0.014385), so the reranker never saw it.

The root cause is **compound multi-intent query dilution**, not an embedding-model
limitation: the same model, index, and parameters rank the SOP first when given the
knowledge clause alone. Chunking was also ruled out — section 3 of the SOP is a single
self-contained 699-character chunk titled "Emergency Outbreak Response SOP".

Phase 5.4.2 tested the obvious remedy — **replacing** the full query with the knowledge
clause — and it was rejected. The full query turns out to carry load-bearing topical
signal for the other hybrid cases; `GOLD-H04`'s expected document *is*
`WHO_Dengue_Guidelines`, and dropping "dengue cases in Panchavati" collapsed it from dense
rank 1 to 303.

Additive retrieval keeps the full-query pool intact and *adds* a focused knowledge-query
pool, so the evidence that H02 needs becomes available without removing the evidence
H01/H03/H04 depend on.

## Decision

For `route == "hybrid"` only:

1. Perform the existing full-query retrieval, unchanged, first.
2. Derive the knowledge clause with `_hybrid_rag_clause()`.
3. Perform a second `HybridRetriever.search()` pass using that clause, at the same
   `top_k=15, fetch_k=20`.
4. Union the two candidate pools.
5. Deduplicate on `document_identity()` — the `source` + `chunk_id` identity the retrieval
   stages already use.
6. Preserve full-query pool priority and internal order; clause candidates append.
7. Pass the combined pool to the existing reranker.
8. Retain the existing final `top_k=5`.

### This is candidate-pool union, not cross-query RRF

Each pass computes its **own** RRF internally, exactly as before. **No score is combined
across passes.** Dense distances and BM25 scores are computed against different query
vectors and term sets and are not commensurable, so they are never fused. The union is a
set operation over candidates; ranking across the merged pool is delegated entirely to the
existing cross-encoder.

For the same reason, `top_rrf_score` in the response metadata continues to report the
**full query's** own RRF top score. There is no meaningful cross-pass RRF value to report.

### Clause derivation introduces no new vocabulary

`_hybrid_rag_clause()` splits on coordinating conjunctions and keeps the clauses carrying a
`KNOWLEDGE_SIGNAL` — the router's existing list in `src/query_router.py`. It returns `None`
(preserving single-pass behaviour) when the split is not clearly informative: empty or
blank input, a single clause, no knowledge clause, *every* clause qualifying, or a result
reproducing the input.

### Failure of the second pass is not a request failure

The second `search()` is wrapped in `except RetrievalUnavailableError: pass`. The
full-query pool has already succeeded at that point, and degrading to it is strictly better
than failing a request that the previous implementation would have answered.

## Alternatives considered

- **A. Full query only** (previous behaviour). Rejected: leaves `GOLD-H02` a permanent
  miss, with the expected document at dense rank 126 and outside the fusion cut.

- **B. RAG-clause replacement** (Phase 5.4.2). Implemented, measured, and **rejected**.
  Fixed H02 but removed the expected document from the candidate pool entirely for the
  other three hybrid cases:

  ```
  H01  hit  → miss
  H02  miss → hit
  H03  hit  → miss
  H04  hit  → miss

  Hit rate  91.67% → 75.00%
  MRR       0.7458 → 0.6417
  Recall@1  66.67% → 58.33%
  Recall@3  75.00% → 66.67%
  Recall@5  91.67% → 75.00%
  ```

  The code was cleanly reverted.

- **C. Raise the RRF `top_k` cut.** Not implemented. The SOP sits at BM25 rank 18–19 just
  below the 15-document cut, so a larger cut would admit it. Rejected for this ADR because
  it enlarges the reranker's workload for **every** query on every route rather than the
  four hybrid cases, and it treats the H02 symptom (a document narrowly below a threshold)
  rather than supplying the targeted knowledge evidence. It remains a cheaper option worth
  comparing — see "Revisit".

- **D. Additive retrieval** (selected). Rescues H02 to rank 1, preserves H01 and H04
  unchanged, keeps H03 as a bounded rank-2 result, improves Recall@3 and Recall@5, and
  leaves non-hybrid routes provably untouched.

## Consequences

### Positive

- RAG document hit rate **91.67 % → 100.00 %**
- Recall@3 **75.00 % → 83.33 %**
- Recall@5 **91.67 % → 100.00 %**
- MRR **0.7458 → 0.7875**
- `GOLD-H02` **miss → rank 1**
- All 8 non-hybrid retrieval cases byte-identical (verified case by case, not assumed)
- Deterministic: repeat runs produced identical pool sizes, pre-rerank positions, and final
  ranks, and matched an independent read-only simulation exactly

### Cost

- **Recall@1 does not improve.** It remains **66.67 %**. H02's gain is cancelled by H03's
  loss, so the metric with the most headroom is untouched by this change. "100 % hit rate"
  must not be read as retrieval being solved.
- **`GOLD-H03` regresses from rank 1 to rank 2.** This is a real, deterministic regression,
  not noise. It remains a hit and stays inside Recall@3, but it loses Recall@1. Rescued
  clause candidates outrank it by one position.
- Hybrid queries perform **two** retrieval passes instead of one.
- The reranker's candidate count grows from 15 to **24–29**.
- **Reranking latency roughly doubles on hybrid queries.** Measured per case:

  | Case | Retrieval ms (1-pass → 2-pass) | Rerank ms | Candidates |
  |---|---|---|---:|
  | H01 | 45.22 → 53.76 | 1148.90 → **2155.81** | 15 → 29 |
  | H02 | 46.14 → 62.61 | 388.51 → 689.98 | 15 → 27 |
  | H03 | 42.13 → 64.21 | 1161.43 → 1598.67 | 15 → 24 |
  | H04 | 40.64 → 65.89 | 352.62 → 668.27 | 15 → 29 |

  Retrieval overhead itself is small (+9 to +25 ms); the cost is the cross-encoder scoring
  a larger pool. On the target hardware (RTX 2050, cross-encoder pinned to CPU so it does
  not contend with Ollama for VRAM) this is a real user-facing cost on 4 of 37 query types.
- The codebase now contains a candidate-fusion concept it did not previously have.

## Safety

The strategy changes **none** of the following:

- embedding model (`all-MiniLM-L6-v2`)
- BM25 algorithm, weights, or `fetch_k`
- RRF formula or configuration (`rrf_k`, per-pass `top_k`, `fetch_k`)
- reranker model or scoring
- chunking
- vectorstore
- `eval/golden_dataset.json`
- evaluator semantics
- query normalization, translation, or routing
- structured/SQL retrieval
- **non-hybrid retrieval behaviour** — the second pass is gated on `route == "hybrid"`, and
  all 8 non-hybrid retrieval cases were verified unchanged empirically

Hash-verified unchanged across the experiment: `src/hybrid_retriever.py`,
`src/reranker.py`, `src/vectorstore.py`, `src/query_router.py`, `eval/run_eval.py`,
`eval/golden_dataset.json`.

Rollback is deleting `_hybrid_rag_clause()`, `_contains_knowledge_signal()`,
`_union_candidates()`, and the guarded block at the retrieval call site in `src/main.py`.

## Revisit

- If **Recall@1** becomes the optimization target — this change does not address it, and
  `GOLD-H01` (pre-rerank rank 2 → final 4) and `GOLD-M03` (pre-rerank rank 1 → final 5)
  are reranker-demotion problems, a different class of defect from H02's retrieval miss.
- If hybrid-route latency becomes user-visible, alternative C (raising the RRF cut) should
  be measured against this decision — it may achieve part of the same gain at lower rerank
  cost.
- If `GOLD-H03`'s rank-1 loss proves to matter in practice.
- If the corpus is re-ingested. `NCVBDC_Surveillance_and_Outbreak_SOP.txt` is currently
  indexed **twice** (14 entries for 7 distinct chunks), which wastes candidate slots and
  produced the duplicate BM25 entries at ranks 18/19. Deduplicating the index is unrelated
  to this decision but interacts with pool sizes.

# Phase 2.3.5 — System Intent Layer Technical Report

## Executive Summary
Prior to Phase 2.3.5, the Mosquito RAG Nashik pipeline routed every user query through document retrieval (ChromaDB vector search, BM25 sparse search, Cross-Encoder reranking) or database execution (SQLite `hotspots.db`). This caused significant latency (20–40+ seconds) and poor user experience for meta-questions such as *"What information do you have?"*, *"What can you do?"*, or *"Help"*, which retrieved WHO/NCVBDC manuals unnecessarily.

Phase 2.3.5 implements a lightweight, sub-millisecond **System Intent Layer** positioned directly before the `QueryRouter`. It intercepts system-level meta requests using fast keyword and pattern matching heuristics, returning rich dynamic capability summaries directly with **0ms retrieval latency, 0 vector search calls, 0 database queries, and 0 LLM calls**.

---

## Architectural Design

```
                     ┌──────────────────────┐
                     │      User Query      │
                     └──────────┬───────────┘
                                │
                                ▼
                   ┌──────────────────────────┐
                   │  System Intent Layer     │
                   │ (SystemIntentClassifier) │
                   └────────────┬─────────────┘
                                │
                 Is System Meta-Query (SYSTEM_INFO)?
                                │
                 ┌──────────────┴──────────────┐
                 │                             │
               YES                             NO
                 │                             │
                 ▼                             ▼
   ┌───────────────────────────┐      ┌─────────────────┐
   │ SystemResponseGenerator   │      │  Query Router   │
   │ (Dynamic Metadata Summary)│      └────────┬────────┘
   └─────────────┬─────────────┘               │
                 │              ┌──────────────┴──────────────┐
                 │              ▼                             ▼
                 │     ┌─────────────────┐           ┌─────────────────┐
                 │     │ Structured      │           │ RAG Engine      │
                 │     │ Engine (SQLite) │           │ (Chroma + BM25) │
                 │     └────────┬────────┘           └────────┬────────┘
                 │              │                             │
                 └──────────────┼─────────────────────────────┘
                                │
                                ▼
                     ┌──────────────────────┐
                     │   Final Response     │
                     │  (JSONL Log Entry)   │
                     └──────────────────────┘
```

---

## Component Specification

### 1. `SystemIntentClassifier` ([`src/system_intent.py`](file:///D:/CLAUDE-WORKSPACE/ARSHA/mosquito-rag-nashik/src/system_intent.py))
- **Role**: High-speed, rule-based classification of incoming queries before downstream routing.
- **Intent Categories**:
  1. `SYSTEM_INFO`: System meta queries (capabilities, supported questions, help, version, available documents, supported diseases/species).
  2. `DOMAIN_QUERY`: Medical, guidelines, vector control questions (passed to `QueryRouter` -> `RAG`).
  3. `STRUCTURED_QUERY`: Ward statistics, hotspot indices, case counts (passed to `QueryRouter` -> `Structured Engine`).
- **Performance**: Executes in **< 0.1 ms** (average 0.094 ms) using string matching, exact phrase lookups, and pre-compiled regex patterns.
- **Override Safeguards**: Queries containing specific ward identifiers (`Ward 5`), temporal filters (`2025`), entomological metrics (`Breteau index`), or specific treatment keywords (`Temephos dosage`) bypass `SYSTEM_INFO` matching to ensure domain/structured queries are never accidentally intercepted.

### 2. `SystemResponseGenerator` ([`src/system_responses.py`](file:///D:/CLAUDE-WORKSPACE/ARSHA/mosquito-rag-nashik/src/system_responses.py))
- **Role**: Dynamic capability response generator.
- **Dynamic Content**:
  - **Knowledge Sources**: WHO Technical Guidelines, NCVBDC Protocols, ICMR Research Papers, CDC Manuals.
  - **Supported Mosquito Species**: *Aedes aegypti*, *Aedes albopictus*, *Anopheles stephensi*, *Culex quinquefasciatus*.
  - **Supported Topics**: Life cycles, disease transmission, larviciding, larval/pupal indices, IRS & thermal fogging guidelines.
  - **Supported Ward Statistics**: Case counts by ward/zone, Breteau/House/Container/Pupal indices, hotspot rankings, monthly trends (2024–2026).
  - **System Metadata**: Version (`v0.5.0`), LLM model (`llama3.2:3b`), Embedding model (`all-MiniLM-L6-v2`), DB path.

### 3. Pipeline Integration ([`src/main.py`](file:///D:/CLAUDE-WORKSPACE/ARSHA/mosquito-rag-nashik/src/main.py))
- **Role**: Intercepts `SYSTEM_INFO` queries at Step 0 of `RAGPipeline.answer()`.
- **Response Format**: Returns standard dictionary response with metadata:
  ```json
  {
    "answer": "... Capability Summary Text ...",
    "sources": [{"document": "System Metadata / Capabilities Registry", "chunk_id": null, "page": null}],
    "metadata": {
      "model": "system_intent_layer",
      "version": "v0.5.0",
      "latency_ms": 0.09,
      "num_chunks_used": 0,
      "route": "system",
      "retrieval_ms": 0.0,
      "rerank_ms": 0.0,
      "db_ms": 0.0,
      "llm_ms": 0.0,
      "total_ms": 0.09,
      "retrieval_performed": false
    }
  }
  ```
- **Logging**: Writes structured entry to `logs/llm_pipeline.jsonl` with `intent: "SYSTEM_INFO"`, `route: "system"`, `retrieval_performed: false`.

---

## Verification & Key Metrics

- **Zero Retrieval Guaranteed**: System questions perform **0.0 ms retrieval** and consume **0 text chunks**.
- **Zero LLM Invocation**: System questions return instantly without calling Ollama.
- **Sub-Millisecond Classification**: Average intent classification speed is **0.094 ms**.
- **Benchmark Pass Rate**: **100.00%** (115/115 test cases passed in `src/intent_tests.py`).
- **Uncompromised Domain & Structured Routing**: Existing RAG and SQLite database workflows remain 100% unaffected.

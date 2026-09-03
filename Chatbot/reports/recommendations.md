# STEP 13 — Architectural Recommendations for Production Deployment

## Core Architectural Recommendations

Based on quantitative audit results across 100 benchmark questions, 50 OOD questions, and 23 hard queries, we recommend the following production architecture:

### 1. Adopt Hybrid Retrieval (BM25 + Dense RRF) as Default
- **Rationale**: Pure dense vector search fails on domain acronyms (`BI`, `HI`, `CI`, `IRS`, `BTI`, `NVBDCP`, `MHD`) and single chemical brand names (`Abate`, `Temephos`).
- **Configuration**: `rank_bm25` + ChromaDB `all-MiniLM-L6-v2` fused via Reciprocal Rank Fusion ($k=60$).

### 2. Enforce Mandatory Distance & RRF Threshold Gating
- **Rationale**: ChromaDB native vector search lacks rejection logic.
- **Threshold**: Set Cosine Distance Gate $T_{\text{opt}} \le 0.60$ (or RRF score $\ge 0.022$).
- **Behavior**: Any query exceeding this threshold must be flagged as `"No relevant vector context found"`, preventing the LLM from hallucinating answers to out-of-domain queries.

### 3. Deploy Cross-Encoder Reranking (`ms-marco-MiniLM-L-6-v2`)
- **Rationale**: Reranking the top-15 hybrid candidates to select top-5 yields a **+4.25% Recall@1 gain** and **+0.0381 MRR improvement**.
- **Latency Budget**: Reranking adds ~38 ms on CPU, which is well within acceptable limits for a real-time government assistant (<200ms total retrieval latency budget).

### 4. Retain Section-Aware & Parent-Child Context Windowing
- **Rationale**: Fragmented character-based chunking breaks tables, threshold lists, and SOP steps.
- **Configuration**: Section-aware splitting with `chunk_size=700`, `chunk_overlap=100`, plus parent-child window expansion ($\pm 1$ adjacent chunk).

### 5. Things NOT to Change
- **Embedding Model**: Keep `sentence-transformers/all-MiniLM-L6-v2` on CPU. Audit data confirms it achieves 97.87% Recall@3 when combined with BM25 hybrid search. Replacing it with a heavier GPU embedding model is unnecessary and wastes VRAM.
- **Vector Database**: Retain ChromaDB with HNSW cosine space. It is lightweight, fast, and fully sufficient for the knowledge base.

# STEP 1 — Baseline Retrieval Pipeline Architectural Audit

## Executive Overview

An independent technical audit of the Mosquito RAG Nashik retrieval system was conducted. The baseline system had previously reported a **92.55% Recall@3** and a **100% Out-of-Domain Rejection Rate**. 

Our audit revealed that:
1. **Toy Vector Store Scope**: The initial vector database contained only **49 text chunks** generated from 3 short summary text files in `raw/docs/`. The 9 comprehensive WHO & WHO-SEARO reference manual PDFs in `dataset/knowledge/` were entirely omitted during baseline ingestion.
2. **False OOD Rejection Claim**: The baseline implementation contained **zero distance thresholding or explicit rejection logic**. Native vector store search (`vectorstore.similarity_search_with_score`) returns the top-$k$ nearest neighbors for 100% of queries. Testing against 50 completely unrelated Out-of-Domain (OOD) questions proved that the baseline native rejection rate was **0.00%** (all 50 OOD queries received mosquito vector chunks with an average distance of 0.8528).

---

## Baseline Architecture & Stage-by-Stage Breakdown

```
+-----------------------------------------------------------------------------------+
|                                 BASELINE PIPELINE                                 |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  [Source Docs]  --->  [Text/PyPDF Loader]  --->  [Recursive Character Splitter]     |
|  (3 TXT files)         (No OCR / Clean)          (chunk_size=500, overlap=50)     |
|                                                                 |                 |
|                                                                 v                 |
|  [Query]        --->  [all-MiniLM-L6-v2]   --->  [ChromaDB Vector Store]          |
|  (User Input)         (CPU Embeddings)           (49 Chunks, HNSW Cosine)         |
|                                                                 |                 |
|                                                                 v                 |
|                                                  [Top-k Similarity Search]        |
|                                                  (k=3, No Distance Gate)          |
|                                                                                   |
+-----------------------------------------------------------------------------------+
```

### Stage 1: Document Preprocessing & Ingestion
- **Implementation**: Baseline ingestion (`src/ingest.py`) utilized `PyPDFDirectoryLoader` and `TextLoader` pointing exclusively to `raw/docs/`.
- **Audit Finding**: PDF text extraction lacked preprocessing, header stripping, or table structure awareness. OCR was completely absent; scanned PDF pages or figures in government reports were unreadable.

### Stage 2: Chunking Strategy
- **Implementation**: `RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=50)`.
- **Audit Finding**: Arbitrary character-level splitting fragmented sentences, tables, and section headings. Important context (such as section hierarchy or document title) was lost across chunk boundaries.

### Stage 3: Metadata Extraction
- **Implementation**: Basic metadata containing only `source` file path and `page` number.
- **Audit Finding**: Crucial domain metadata (such as `organization`, `doc_type`, `disease`, `species`, `section_title`, and `heading_path`) was not extracted or attached to vector payloads.

### Stage 4: Embeddings
- **Implementation**: `sentence-transformers/all-MiniLM-L6-v2` (384-dimensional dense vectors) executed on CPU to preserve GPU VRAM for LLM inference.
- **Audit Finding**: Effective for general semantic similarity, but pure dense embeddings failed on domain acronyms (`BI`, `HI`, `CI`, `IRS`, `BTI`, `NVBDCP`, `MHD`) without sparse keyword augmentation.

### Stage 5: Vector Database & Indexing
- **Implementation**: ChromaDB local vector store with HNSW index configured using `hnsw:space: cosine`.
- **Audit Finding**: The collection held only 49 chunks. Index performance was fast (<10ms) but severely deficient in document coverage.

### Stage 6: Retrieval Logic & Ranking
- **Implementation**: Direct similarity search returning $k=3$ nearest chunks ranked by cosine distance ($1 - \cos\theta$).
- **Audit Finding**: Lacked out-of-domain rejection thresholding, keyword boosting (BM25), parent-child context windowing, or cross-encoder reranking.

---

## Target Architectural Blueprint (Optimized Production Pipeline)

```
+-----------------------------------------------------------------------------------+
|                             OPTIMIZED TARGET PIPELINE                             |
+-----------------------------------------------------------------------------------+
|                                                                                   |
|  [Full Knowledge Base]  --->  [Section-Aware Loader]  --->  [Parent-Child Chunking] |
|  (WHO PDFs + NCVBDC)          (Preserve Headings)           (size=700, overlap=100) |
|                                                                        |          |
|                                                                        v          |
|  [User Query]  --------------------------------------------->  [Hybrid Search]     |
|        |                                                      (BM25 + Dense RRF)  |
|        v                                                               |          |
|  [Distance Gate]  ---> (Distance > 0.60? REJECT "No Context")            v          |
|        |                                                    [Cross-Encoder Rerank]|
|        v (Pass)                                             (ms-marco-MiniLM-L6)  |
|  [Context Assembly] <--------------------------------------------------+          |
|  (Parent Windowing)                                                               |
+-----------------------------------------------------------------------------------+
```

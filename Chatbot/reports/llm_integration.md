# Phase 2.1 — LLM Integration Report

**Date**: 2026-08-05
**Model**: `llama3.2:3b` via Ollama (local)
**Pipeline**: Grounded Single-Turn RAG

---

## Architecture

```
User Question
     │
     ▼
┌─────────────────────────────┐
│   HybridRetriever           │  BM25 + Dense (ChromaDB) + RRF Fusion
│   top_k=15, fetch_k=20     │  ← EXISTING (untouched)
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│   CrossEncoderReranker      │  cross-encoder/ms-marco-MiniLM-L-6-v2
│   top_k=5                   │  ← EXISTING (untouched)
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│   ParentChildRetriever      │  ±1 sibling chunk expansion
│   window_size=1             │  ← EXISTING (untouched)
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│   PromptBuilder             │  System instructions + indexed context
│   (src/prompt_builder.py)   │  ← NEW
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│   OllamaLLM                 │  HTTP POST → localhost:11434/api/generate
│   (src/llm.py)              │  temperature=0.1, top_p=0.9
│                             │  ← NEW
└─────────────┬───────────────┘
              │
              ▼
┌─────────────────────────────┐
│   AnswerFormatter           │  Structured output + source attribution
│   (src/answer_formatter.py) │  ← NEW
└─────────────┬───────────────┘
              │
              ▼
    Grounded Answer + Sources
              +
    JSONL Log (logs/llm_pipeline.jsonl)
```

---

## New Files Created

| File | Purpose |
|------|---------|
| `src/prompt_builder.py` | Assembles structured prompt: system rules → indexed context → question |
| `src/llm.py` | Ollama HTTP client with connection checks, timeout handling, low-temperature generation |
| `src/answer_formatter.py` | Structures raw LLM output into response dict with deduplicated sources |
| `src/main.py` | Pipeline orchestrator with CLI interface and JSONL logging |
| `reports/llm_integration.md` | This report |

## Existing Files — NOT Modified

| File | Role |
|------|------|
| `src/vectorstore.py` | ChromaDB + `all-MiniLM-L6-v2` embeddings |
| `src/hybrid_retriever.py` | BM25 + Dense + RRF fusion |
| `src/reranker.py` | Cross-encoder reranking |
| `src/parent_child_retriever.py` | Context window expansion |
| `src/rag_chain.py` | Original LangChain RAG chain (preserved, not used by new pipeline) |

---

## System Prompt — Grounding Rules

The system prompt enforces strict grounding constraints:

1. **Answer ONLY from retrieved context** — no outside knowledge
2. **Never invent**: facts, procedures, thresholds, dosages, species, geographic data
3. **Exact refusal**: When context is insufficient, respond exactly:
   > "I don't have enough information in the provided documents."
4. **Chunk citation**: Reference `[Chunk N]` numbers in answers
5. **Low temperature**: `0.1` to minimize creative generation

---

## Prompt Structure

```
{System Instructions — grounding rules}

================================================================================
RETRIEVED CONTEXT (N chunks)
================================================================================

[Chunk 1] Source: filename.pdf | Chunk ID: 42 | Page: 3
{chunk text}

---

[Chunk 2] Source: filename.pdf | Chunk ID: 43 | Page: 3
{chunk text}

...

================================================================================
USER QUESTION
================================================================================

{user's question}

================================================================================
ANSWER (use ONLY the context above)
================================================================================
```

---

## Logging Specification

**File**: `logs/llm_pipeline.jsonl` (one JSON object per line)

**Schema**:

| Field | Type | Description |
|-------|------|-------------|
| `timestamp` | ISO-8601 | UTC timestamp |
| `question` | string | User's input question |
| `retrieved_chunks` | array | Content, source, chunk_id per chunk |
| `prompt` | string | Full assembled prompt sent to LLM |
| `raw_llm_response` | string | Exact text returned by Ollama |
| `final_response` | object | Structured answer + sources + metadata |
| `latency.retrieval_ms` | float | Hybrid retrieval time |
| `latency.rerank_ms` | float | Cross-encoder reranking time |
| `latency.llm_ms` | float | Ollama generation time |
| `latency.total_ms` | float | End-to-end pipeline time |

---

## Usage

```bash
# Single query
python src/main.py "What are the breeding sites for Aedes mosquitoes?"

# Interactive mode
python src/main.py
```

---

## Design Decisions

1. **Raw `requests` over LangChain Ollama wrapper**: Direct HTTP calls give full control over prompt format, response parsing, and error handling without abstraction layers silently modifying prompts.

2. **Temperature 0.1**: Extremely low to stay factual. Not 0.0 to avoid degenerate repetition in some model versions.

3. **No conversation memory**: Deliberate single-turn design. Each question is independent, preventing context pollution between turns.

4. **15→5 candidate flow**: Retrieve 15 candidates via hybrid search, rerank down to 5 with cross-encoder, then expand with parent-child windowing. This balances recall with precision.

5. **JSONL over SQLite for logs**: Append-only, human-readable, no schema migrations, easy to grep/process with standard tools.

---

## Known Limitations

- **No streaming**: Responses are returned after full generation (stream=false). Acceptable for this use case.
- **Single model**: Hardcoded to Ollama. No fallback LLM.
- **No query routing**: The `query_router.py` is not wired into this pipeline (future Phase 3 integration).
- **No structured data path**: Only unstructured RAG. The `db.py` SQL path is not integrated.
- **Context window limit**: Very large expanded chunks may exceed model context window (~4096 tokens for llama3.2:3b).

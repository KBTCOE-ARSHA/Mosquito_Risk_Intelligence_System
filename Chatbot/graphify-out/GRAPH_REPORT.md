# Graph Report - D:\CLAUDE-WORKSPACE\ARSHA\mosquito-rag-nashik  (2026-08-04)

## Corpus Check
- Corpus is ~1,260 words - fits in a single context window. You may not need a graph.

## Summary
- 37 nodes · 33 edges · 10 communities
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4

## God Nodes (most connected - your core abstractions)
1. `init_db()` - 4 edges
2. `main()` - 4 edges
3. `import_hotspot_csv()` - 3 edges
4. `query_db()` - 3 edges
5. `load_documents()` - 3 edges
6. `chunk_documents()` - 3 edges
7. `embed_and_store()` - 3 edges
8. `get_vectorstore()` - 3 edges
9. `get_retriever()` - 3 edges
10. `route_query()` - 2 edges

## Surprising Connections (you probably didn't know these)
- None detected - all connections are within the same source files.

## Import Cycles
- None detected.

## Communities (10 total, 0 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.31
Nodes (8): chunk_documents(), embed_and_store(), load_documents(), main(), Document Ingestion Pipeline for Mosquito RAG Nashik This script handles the…, Step 1: Document Loading Scans the input directory for PDF and TXT files and…, Step 2: Document Chunking Splits long documents into smaller chunks (~500…, Step 3 & 4: Embedding & Vector Storage Converts text chunks into numerical…

### Community 1 - "Community 1"
Cohesion: 0.32
Nodes (7): import_hotspot_csv(), init_db(), query_db(), Database module for managing structured hotspot data in SQLite., Ensure directory exists and initialize SQLite DB connection., Ingest structured CSV into SQLite table., Execute raw SQL query and return DataFrame.

### Community 2 - "Community 2"
Cohesion: 0.40
Nodes (5): get_retriever(), get_vectorstore(), Vector store management module for loading and retrieving documents from…, Load existing ChromaDB vector store., Return retriever interface for RAG chain.

### Community 3 - "Community 3"
Cohesion: 0.40
Nodes (3): build_rag_chain(), RAG Chain combining retrieval from vector store and LLM response generation via…, Builds and returns a LangChain RAG pipeline.

### Community 4 - "Community 4"
Cohesion: 0.50
Nodes (3): Query Router for deciding whether a prompt requires: 1. Structured Path (SQL DB…, Analyzes user intent to determine retrieval route. Returns: 'structured',…, route_query()

## Suggested Questions
_Not enough signal to generate questions. This usually means the corpus has no AMBIGUOUS edges, no bridge nodes, no INFERRED relationships, and all communities are tightly cohesive. Add more files or run with --mode deep to extract richer edges._
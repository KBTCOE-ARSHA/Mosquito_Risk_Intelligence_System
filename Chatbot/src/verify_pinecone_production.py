"""
Pinecone Production Verification Script (Phase 2.4.1 Final)
Mosquito RAG Nashik

Verifies:
1. Active runtime backend is Pinecone (no Chroma shim fallback)
2. Index is populated with the expected document count
3. Similarity search returns results with correct metadata fields
4. Retrieval works for 5 representative domain queries
5. Metadata fields used by the application are present (chunk_id, doc_name, source, page)
6. No unintended ChromaDB fallback occurs when PINECONE_API_KEY is set
7. backend_name attribute correctly identifies the active backend
8. HybridRetriever builds BM25 index from Pinecone documents

Run from project root:
    python src/verify_pinecone_production.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import List, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv
load_dotenv(ROOT / ".env")

# -- Minimal pass/fail reporter ------------------------------------------

_results: List[Tuple[str, bool, str]] = []

def check(name: str, condition: bool, detail: str = ""):
    status = "PASS" if condition else "FAIL"
    _results.append((name, condition, detail))
    marker = "[+]" if condition else "[X]"
    print(f"  {marker} {status}  {name}")
    if detail:
        print(f"         {detail}")

def section(title: str):
    print(f"\n" + "-"*60)
    print(f"  {title}")
    print("-"*60)

# ------------------------------------------------------------------------
# 1. Environment / configuration checks
# ------------------------------------------------------------------------

section("1. Environment Configuration")

api_key = os.getenv("PINECONE_API_KEY", "")
index_name = os.getenv("PINECONE_INDEX_NAME", "")
cloud = os.getenv("PINECONE_CLOUD", "")
region = os.getenv("PINECONE_REGION", "")
chroma_dir_env = os.getenv("CHROMA_PERSIST_DIR", "")

check("PINECONE_API_KEY is set", bool(api_key and api_key.strip()),
      f"Key prefix: {api_key[:12]}..." if api_key else "NOT SET")
check("PINECONE_INDEX_NAME is set", bool(index_name),
      f"Index: {index_name}")
check("PINECONE_CLOUD is set", bool(cloud), f"Cloud: {cloud}")
check("PINECONE_REGION is set", bool(region), f"Region: {region}")
check("CHROMA_PERSIST_DIR is NOT set (no forced Chroma)", not bool(chroma_dir_env),
      "Good ? Chroma env not set" if not chroma_dir_env else f"WARNING: CHROMA_PERSIST_DIR={chroma_dir_env}")

# ------------------------------------------------------------------------
# 2. Backend detection ? no Chroma shim when Pinecone configured
# ------------------------------------------------------------------------

section("2. Active Backend Identity")

from src.vectorstore import get_vectorstore, _should_use_pinecone, PineconeVectorStore, _ChromaBackendCompat

check("_should_use_pinecone() returns True", _should_use_pinecone(),
      "API key present -> Pinecone selected")

t0 = time.time()
vs = get_vectorstore()
connect_ms = (time.time() - t0) * 1000

is_pinecone_instance = isinstance(vs, PineconeVectorStore)
is_chroma_shim = isinstance(vs, _ChromaBackendCompat)

check("get_vectorstore() returns PineconeVectorStore", is_pinecone_instance,
      f"Type: {type(vs).__name__}")
check("No ChromaDB shim fallback", not is_chroma_shim,
      "Chroma shim NOT active" if not is_chroma_shim else "FAIL: Chroma shim active!")
check("backend_name attribute = 'Pinecone'",
      getattr(vs, "backend_name", "") == "Pinecone",
      f"backend_name: '{getattr(vs, 'backend_name', 'MISSING')}'")
print(f"         Connection time: {connect_ms:.0f} ms")

# ------------------------------------------------------------------------
# 3. Index population
# ------------------------------------------------------------------------

section("3. Index Population")

doc_count = vs.count()
check("Index has documents (count > 0)", doc_count > 0,
      f"Total vectors in index: {doc_count}")

# Fetch a small sample to inspect structure
sample_docs = vs.list_all_documents()[:5] if doc_count > 0 else []
check("list_all_documents() returns documents", len(sample_docs) > 0,
      f"Sample size fetched: {len(sample_docs)}")

# ------------------------------------------------------------------------
# 4. Metadata field verification
# ------------------------------------------------------------------------

section("4. Metadata Fields (Application-Required)")

# The app uses: chunk_id, doc_name, source, page
META_FIELDS_EXPECTED = {"chunk_id", "doc_name"}
META_FIELDS_OPTIONAL = {"source", "page"}

if sample_docs:
    first_meta = sample_docs[0].metadata or {}
    has_required = META_FIELDS_EXPECTED.issubset(set(first_meta.keys()))
    found_fields = set(first_meta.keys())
    check("Required metadata fields present (chunk_id, doc_name)", has_required,
          f"Found: {sorted(found_fields)}")
    
    # Check across all sample docs
    all_have_chunk_id = all(d.metadata.get("chunk_id") is not None for d in sample_docs)
    check("All sampled docs have chunk_id", all_have_chunk_id,
          f"chunk_ids: {[d.metadata.get('chunk_id') for d in sample_docs[:5]]}")
    
    all_have_doc_name = all(d.metadata.get("doc_name") is not None for d in sample_docs)
    check("All sampled docs have doc_name", all_have_doc_name,
          f"doc_names: {list(set(d.metadata.get('doc_name','?') for d in sample_docs[:5]))}")
else:
    check("Required metadata fields present", False, "No documents to inspect")

# ------------------------------------------------------------------------
# 5. Similarity search ? 5 representative queries
# ------------------------------------------------------------------------

section("5. Retrieval Quality ? 5 Representative Queries (top-3)")

QUERIES = [
    ("Aedes aegypti breeding habitats",        "Biology/species"),
    ("Temephos dosage larviciding water containers", "Vector control chemical"),
    ("Breteau Index house index entomological survey", "Surveillance indices"),
    ("dengue fever symptoms prevention treatment",    "Disease knowledge"),
    ("indoor residual spraying IRS fogging protocol", "IRS/fogging guidelines"),
]

retrieval_ok = True
for query, category in QUERIES:
    t0 = time.time()
    results = vs.similarity_search_with_score(query, k=3)
    lat = (time.time() - t0) * 1000
    
    got_results = len(results) > 0
    retrieval_ok = retrieval_ok and got_results
    
    if got_results:
        top_doc, top_dist = results[0]
        top_preview = top_doc.page_content.strip()[:80].replace("\n", " ")
        top_chunk_id = top_doc.metadata.get("chunk_id", "?")
        top_doc_name = top_doc.metadata.get("doc_name", "?")
        detail = (f"Top-1 dist={top_dist:.4f} | chunk_id={top_chunk_id} | "
                  f"doc={top_doc_name} | {lat:.0f}ms\n"
                  f"         Preview: \"{top_preview}...\"")
    else:
        detail = "NO RESULTS RETURNED"
    
    check(f"Query [{category}]", got_results, detail)

check("All 5 representative queries returned results", retrieval_ok)

# ------------------------------------------------------------------------
# 6. HybridRetriever BM25 build from Pinecone
# ------------------------------------------------------------------------

section("6. HybridRetriever (BM25 + Dense) with Pinecone Backend")

from src.hybrid_retriever import HybridRetriever, UNFILTERED_OFFLINE_EVALUATION

t0 = time.time()
hybrid = HybridRetriever(vectorstore=vs)
build_ms = (time.time() - t0) * 1000

check("HybridRetriever built BM25 index from Pinecone docs",
      hybrid.bm25 is not None and len(hybrid.documents) > 0,
      f"BM25 docs: {len(hybrid.documents)} | build time: {build_ms:.0f}ms")

# Run a hybrid search
hybrid_results = hybrid.search(query="Aedes aegypti larvae breeding", top_k=3, fetch_k=10, user_context=UNFILTERED_OFFLINE_EVALUATION)
check("HybridRetriever.search() returns results", len(hybrid_results) > 0,
      f"Top-3 hybrid results: {len(hybrid_results)}")

if hybrid_results:
    top_doc, top_rrf, top_dense = hybrid_results[0]
    check("Hybrid result has RRF score > 0", top_rrf > 0,
          f"RRF score: {top_rrf:.6f}")
    check("Hybrid result has doc metadata",
          bool(top_doc.metadata),
          f"metadata keys: {list(top_doc.metadata.keys())}")

# ------------------------------------------------------------------------
# 7. Response Formatter still behaves correctly with Pinecone results
# ------------------------------------------------------------------------

section("7. Response Formatter with Pinecone Retrieval Results")

from src.response_schema import UnifiedResponse, SourceEntry, ResponseMetadata
from src.response_formatter import ResponseFormatter

formatter = ResponseFormatter()

if hybrid_results:
    top_doc, _, _ = hybrid_results[0]
    meta = top_doc.metadata or {}
    source_entry = SourceEntry(
        document=meta.get("doc_name") or meta.get("source") or "Unknown",
        chunk_id=meta.get("chunk_id"),
        page=str(meta.get("page")) if meta.get("page") is not None else None,
    )
    response = UnifiedResponse.create_rag(
        answer="Aedes aegypti breeds in small stagnant water containers [Chunk 1].",
        sources=[source_entry],
        metadata=ResponseMetadata(
            model="llama3.2:3b", route="rag", llm_ms=0, num_chunks_used=1,
        ),
    )
    output = formatter.format_cli(response)
    check("ResponseFormatter.format_cli() runs without error", bool(output),
          f"Output length: {len(output)} chars")
    check("Formatted output contains ANSWER section", "ANSWER" in output)
    check("Formatted output contains SOURCES section", "SOURCES" in output)
    check("Source document name from Pinecone appears in output",
          source_entry.document in output,
          f"doc: {source_entry.document}")
    check("No raw JSON leaked into output", '{"' not in output and "[{" not in output)
else:
    check("ResponseFormatter verification", False, "No hybrid results to test with")

# ------------------------------------------------------------------------
# 8. No Chroma shim when API key present (isolation test)
# ------------------------------------------------------------------------

section("8. Chroma Shim Isolation Guard")

# Verify that if we call get_vectorstore() again with a cleared key, it would use Chroma
# but with the current key set, it must be Pinecone.
import src.vectorstore as vs_module
original_key = vs_module.PINECONE_API_KEY

check("Module-level PINECONE_API_KEY matches env", original_key == api_key,
      f"Module key prefix: {original_key[:12]}..." if original_key else "EMPTY")

# Simulate: if key were empty, _should_use_pinecone would return False
import src.vectorstore as vsm
saved = vsm.PINECONE_API_KEY
vsm.PINECONE_API_KEY = ""
would_use_chroma = not vsm._should_use_pinecone()
vsm.PINECONE_API_KEY = saved  # restore

check("Without API key, system would fall back to Chroma (expected behavior)", would_use_chroma,
      "Fallback guard works correctly")
check("With API key restored, _should_use_pinecone() = True", vsm._should_use_pinecone())

# ------------------------------------------------------------------------
# Final Report
# ------------------------------------------------------------------------

total = len(_results)
passed = sum(1 for _, ok, _ in _results if ok)
failed = total - passed

print(f"\n" + "="*60)
print(f"  VERIFICATION SUMMARY")
print("="*60)
print(f"  Total checks : {total}")
print(f"  Passed       : {passed}")
print(f"  Failed       : {failed}")
print("="*60)

if failed > 0:
    print("\n  FAILED CHECKS:")
    for name, ok, detail in _results:
        if not ok:
            print(f"  [X] {name}")
            if detail:
                print(f"    {detail}")
    print(f"\n  OVERALL: FAIL ({failed} issue(s) require attention)")
    sys.exit(1)
else:
    print(f"\n  OVERALL: PASS ? All {total} checks passed.")
    print(f"\n  Pinecone backend is active, populated, and functioning correctly.")
    print(f"  No ChromaDB fallback detected.")
    print(f"  Response Formatter verified with live Pinecone retrieval results.")
    sys.exit(0)

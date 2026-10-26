"""
Enhanced Document Ingestion & Section-Aware Chunking Pipeline (Priority 1)
For Mosquito RAG Nashik (Phase 1.5 Audit)

Features:
1. Ingests all text guidelines (raw/docs/*.txt) AND primary WHO/NCVBDC PDF manuals (dataset/knowledge/**/*.pdf).
2. Performs section-aware chunking preserving headings, document title, and hierarchy.
3. Attaches rich metadata (source, doc_name, organization, doc_type, section, heading_path, page).
4. Persists to an expanded vector store at data/processed/chroma_enhanced.
"""

import json
import os
import sys
import re
from pathlib import Path
from dotenv import load_dotenv

from pypdf import PdfReader
from langchain_core.documents import Document
import uuid
from functools import lru_cache

# Support direct script execution as used by the local ingestion workflow.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.corpus_metadata import govern_documents_for_index
from src.application_help import PUBLIC_HEALTH_DOMAIN

load_dotenv()

_raw_env = os.getenv("RAW_DOCS_DIR")
if _raw_env:
    _p = Path(_raw_env)
    RAW_DOCS_DIR = str((_p if _p.is_absolute() else (PROJECT_ROOT / _p)).resolve())
else:
    RAW_DOCS_DIR = str((PROJECT_ROOT / "raw" / "docs").resolve())
KNOWLEDGE_DIR = os.path.abspath(str(PROJECT_ROOT / "dataset" / "knowledge"))
CHROMA_ENHANCED_DIR = os.path.abspath(str(PROJECT_ROOT / "data" / "processed" / "chroma_enhanced"))
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")


# Manifest keys copied onto every chunk of a listed file (all flat strings for Chroma).
_MANIFEST_FIELDS = ("title", "organization", "doc_type", "url", "published", "licence", "jurisdiction",
                    "corpus_domain", "classification", "allowed_roles", "source_type", "version_id")


@lru_cache(maxsize=None)
def load_sources_manifest(directory: str) -> dict:
    """Per-file provenance (title, authority, URL, licence) from ``SOURCES.json`` in ``directory``."""
    manifest = Path(directory) / "SOURCES.json"
    if not manifest.is_file():
        return {}
    with open(manifest, encoding="utf-8") as fh:
        return {entry["file"]: entry for entry in json.load(fh)}


def infer_metadata(filepath: str, manifest: dict | None = None):
    """Infers organization, document type, and clean title from file path."""
    filename = os.path.basename(filepath)
    rel_path = os.path.relpath(filepath, str(PROJECT_ROOT))

    org = "NCVBDC"
    if "WHO_SEARO" in rel_path:
        org = "WHO_SEARO"
    elif "WHO" in rel_path or "WHO_" in filename:
        org = "WHO"
    elif "CDC" in rel_path:
        org = "CDC"
    elif "ICMR" in rel_path:
        org = "ICMR"
        
    doc_type = "Guideline"
    if "SOP" in filename or "Outbreak" in filename:
        doc_type = "SOP"
    elif "Handbook" in filename or "Manual" in filename or "Key" in filename:
        doc_type = "Manual"
    elif "Report" in filename:
        doc_type = "Report"
        
    # Project-relative source keeps document_id stable across machines and keeps
    # host paths out of evidence and prompts.
    source = Path(rel_path).as_posix() if not rel_path.startswith("..") else filepath
    meta = {
        "source": source,
        "doc_name": filename,
        "organization": org,
        "doc_type": doc_type,
        "corpus_domain": PUBLIC_HEALTH_DOMAIN,
    }
    if manifest is None:
        manifest = load_sources_manifest(os.path.dirname(os.path.abspath(filepath)))
    entry = manifest.get(filename, {})
    meta.update({key: str(entry[key]) for key in _MANIFEST_FIELDS if entry.get(key)})
    return meta


def process_txt_file(filepath: str):
    """Parses TXT files with Markdown section heading awareness."""
    base_meta = infer_metadata(filepath)
    documents = []
    
    with open(filepath, 'r', encoding='utf-8') as f:
        text = f.read()
        
    sections = re.split(r'\n(?=#{1,3}\s+)', text)
    
    current_heading = "Overview"
    for sec in sections:
        sec = sec.strip()
        if not sec:
            continue
            
        match = re.match(r'^(#{1,3})\s+(.+)', sec)
        if match:
            heading_title = match.group(2).strip()
            heading_level = len(match.group(1))
            if heading_level <= 2:
                current_heading = heading_title
            section_title = heading_title
        else:
            section_title = current_heading
            
        sec_meta = base_meta.copy()
        sec_meta["section"] = section_title
        sec_meta["heading_path"] = f"{base_meta['doc_name']} > {current_heading} > {section_title}"
        sec_meta["page"] = 1
        
        documents.append(Document(page_content=sec, metadata=sec_meta))
        
    return documents


def process_pdf_file(filepath: str, max_pages: int = 35):
    """Parses PDF files, page by page, extracting text and headings."""
    base_meta = infer_metadata(filepath)
    documents = []
    
    try:
        reader = PdfReader(filepath)
        num_pages = min(len(reader.pages), max_pages)
        
        current_section = "General"
        for page_num in range(num_pages):
            page = reader.pages[page_num]
            text = page.extract_text() or ""
            text = text.strip()
            if not text or len(text) < 50:
                continue
                
            first_lines = [line.strip() for line in text.split('\n') if line.strip()][:3]
            for line in first_lines:
                if len(line) < 80 and not line.lower().startswith("page") and not line.isdigit():
                    current_section = line
                    break
                    
            page_meta = base_meta.copy()
            page_meta["section"] = current_section[:100]
            page_meta["heading_path"] = f"{base_meta['doc_name']} > Page {page_num + 1} > {current_section[:50]}"
            page_meta["page"] = page_num + 1
            
            documents.append(Document(page_content=text, metadata=page_meta))
            
    except Exception as e:
        print(f"Warning: Failed to process PDF '{filepath}': {e}", flush=True)
        
    return documents


def load_all_knowledge_documents():
    """Scans raw/docs and dataset/knowledge for TXT and PDF documents."""
    all_docs = []
    
    if os.path.exists(RAW_DOCS_DIR):
        for root, _, files in os.walk(RAW_DOCS_DIR):
            for file in files:
                filepath = os.path.join(root, file)
                if file.endswith('.txt'):
                    all_docs.extend(process_txt_file(filepath))
                elif file.endswith('.pdf'):
                    all_docs.extend(process_pdf_file(filepath))
                    
    if os.path.exists(KNOWLEDGE_DIR):
        for root, _, files in os.walk(KNOWLEDGE_DIR):
            for file in files:
                filepath = os.path.join(root, file)
                if file.endswith('.txt'):
                    all_docs.extend(process_txt_file(filepath))
                elif file.endswith('.pdf'):
                    all_docs.extend(process_pdf_file(filepath))
                    
    print(f"Total raw section/page documents extracted: {len(all_docs)}", flush=True)
    return all_docs


def section_aware_chunking(documents):
    """Splits section documents into optimal overlapping chunks."""
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=700,
        chunk_overlap=100,
        length_function=len,
        is_separator_regex=False,
    )
    chunks = text_splitter.split_documents(documents)
    
    for idx, chunk in enumerate(chunks):
        chunk.metadata["chunk_id"] = idx
        chunk.metadata["parent_id"] = f"{chunk.metadata.get('doc_name')}_{chunk.metadata.get('page')}_{chunk.metadata.get('section')}"

    govern_documents_for_index(chunks)
    print(f"Total section-aware chunks generated: {len(chunks)}", flush=True)
    return chunks


def build_enhanced_vectorstore(chunks, persist_dir: str):
    """Embeds and persists chunks. Uses Pinecone if PINECONE_API_KEY is set, else ChromaDB."""
    from langchain_community.embeddings import HuggingFaceEmbeddings
    from langchain_community.vectorstores import Chroma
    govern_documents_for_index(chunks)
    print(f"Initializing embedding model '{EMBEDDING_MODEL_NAME}' on CPU...", flush=True)
    embeddings = HuggingFaceEmbeddings(
        model_name=EMBEDDING_MODEL_NAME,
        model_kwargs={'device': 'cpu'}
    )

    pinecone_api_key = os.getenv("PINECONE_API_KEY", "").strip()

    if pinecone_api_key:
        print(f"Storing {len(chunks)} enhanced chunks in Pinecone...", flush=True)
        ids = [str(uuid.uuid4()) for _ in chunks]
        texts = [doc.page_content for doc in chunks]
        metadatas = [doc.metadata for doc in chunks]
        embeds = embeddings.embed_documents(texts)
        import pinecone
        index_name = os.getenv("PINECONE_INDEX_NAME", "mosquito-rag-nashik")
        cloud = os.getenv("PINECONE_CLOUD", "aws")
        region = os.getenv("PINECONE_REGION", "us-east-1")
        pc = pinecone.Pinecone(api_key=pinecone_api_key)
        existing = [idx["name"] for idx in pc.list_indexes()]
        if index_name not in existing:
            pc.create_index(name=index_name, dimension=384, metric="cosine",
                            spec=pinecone.ServerlessSpec(cloud=cloud, region=region))
        idx = pc.Index(index_name)
        for start in range(0, len(chunks), 100):
            end = min(start + 100, len(chunks))
            vectors = []
            for i in range(start, end):
                meta = (metadatas[i] or {}).copy()
                meta["text"] = texts[i]
                vectors.append({"id": ids[i], "values": embeds[i], "metadata": meta})
            idx.upsert(vectors=vectors)
        print("Successfully built Pinecone vector store!", flush=True)
        return idx
    else:
        print(f"Storing {len(chunks)} enhanced chunks in ChromaDB at '{persist_dir}'...", flush=True)
        os.makedirs(persist_dir, exist_ok=True)
        # Rebuild rather than append so re-ingestion never duplicates chunks.
        import chromadb
        client = chromadb.PersistentClient(path=persist_dir)
        for collection in client.list_collections():
            client.delete_collection(collection.name)
        vectorstore = Chroma.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=persist_dir,
            collection_metadata={"hnsw:space": "cosine"}
        )
        print("Successfully built enhanced ChromaDB vector store!", flush=True)
        return vectorstore


def main():
    print("=== STARTING ENHANCED INGESTION & SECTION-AWARE CHUNKING ===", flush=True)
    raw_docs = load_all_knowledge_documents()
    if not raw_docs:
        print("Error: No documents found to ingest.", flush=True)
        return
        
    chunks = section_aware_chunking(raw_docs)
    build_enhanced_vectorstore(chunks, CHROMA_ENHANCED_DIR)
    print("=== ENHANCED INGESTION COMPLETE ===", flush=True)


if __name__ == "__main__":
    main()

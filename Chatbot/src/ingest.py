"""
Document Ingestion Pipeline for Mosquito RAG Nashik

This script handles the ingestion of unstructured reference material (PDFs and text files)
into a local ChromaDB vector store.

Steps explained for beginners:
1. LOAD: Read source documents (PDF/TXT) from `raw/docs/`.
2. CHUNK: Break long texts into smaller, overlapping chunks (~500 chars/tokens) 
   so the LLM gets precise context without exceeding token limits.
3. EMBED: Convert text chunks into numerical vectors using `all-MiniLM-L6-v2`.
   Running on CPU leaves full GPU VRAM available for Ollama inference.
4. STORE: Save the embeddings and metadata locally in ChromaDB at `data/processed/chroma`.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from langchain_core.documents import Document
from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_chroma import Chroma
import uuid

# Support the documented ``python src/ingest.py`` entry point.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.corpus_metadata import govern_documents_for_index

# Load environment configuration
load_dotenv()

# Configuration paths
_raw_env = os.getenv("RAW_DOCS_DIR")
if _raw_env:
    _p = Path(_raw_env)
    RAW_DOCS_DIR = str((_p if _p.is_absolute() else (PROJECT_ROOT / _p)).resolve())
else:
    RAW_DOCS_DIR = str((PROJECT_ROOT / "raw" / "docs").resolve())

_chroma_env = os.getenv("CHROMA_PERSIST_DIR")
if _chroma_env:
    _p = Path(_chroma_env)
    CHROMA_PERSIST_DIR = str((_p if _p.is_absolute() else (PROJECT_ROOT / _p)).resolve())
else:
    CHROMA_PERSIST_DIR = str((PROJECT_ROOT / "data" / "processed" / "chroma").resolve())

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")


def load_documents(docs_dir: str):
    """
    Step 1: Document Loading
    Scans the input directory for PDF and TXT files and loads them into memory.
    """
    print(f"Step 1: Loading documents from '{docs_dir}'...")
    documents = []

    # Check if directory exists
    if not os.path.exists(docs_dir):
        os.makedirs(docs_dir, exist_ok=True)
        print(f"Created missing directory '{docs_dir}'. Place PDFs and TXT files here.")
        return documents

    root = Path(docs_dir)
    for path in sorted(root.rglob("*.pdf")):
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        with path.open("rb") as stream:
            reader = PdfReader(stream)
            for number, page in enumerate(reader.pages):
                documents.append(Document(
                    page_content=page.extract_text() or "",
                    metadata={"source": str(path), "page": number, "total_pages": len(reader.pages)},
                ))
    pages = len(documents)
    print(f"  - Loaded {pages} PDF document pages.")

    for path in sorted(root.glob("*.txt")):
        if path.is_file() and not path.name.startswith("."):
            documents.append(Document(page_content=path.read_text(encoding="utf-8"),
                                      metadata={"source": str(path)}))
    print(f"  - Loaded {len(documents) - pages} TXT files.")
    return documents


def chunk_documents(documents):
    """
    Step 2: Document Chunking
    Splits long documents into smaller chunks (~500 characters/tokens with 50 overlap).
    Overlap ensures context isn't lost across chunk boundaries.
    """
    print("Step 2: Chunking documents into smaller sections...")
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        length_function=len,
        is_separator_regex=False,
    )
    chunks = text_splitter.split_documents(documents)
    govern_documents_for_index(chunks)
    print(f"  - Split into {len(chunks)} text chunks.")
    return chunks


def embed_and_store(chunks, persist_dir: str, model_name: str):
    """
    Step 3 & 4: Embedding & Vector Storage
    Converts text chunks into numerical vectors using HuggingFace sentence-transformers
    and persists them. Uses Pinecone if PINECONE_API_KEY is set, otherwise ChromaDB.
    """
    # Validate at the storage boundary too, so alternate callers cannot write
    # partially governed chunks through either backend.
    govern_documents_for_index(chunks)
    print(f"Step 3: Initializing embedding model '{model_name}' (CPU execution)...")
    embeddings = HuggingFaceEmbeddings(
        model_name=model_name,
        model_kwargs={'device': 'cpu'}  # Keeps GPU VRAM free for Ollama LLM
    )

    pinecone_api_key = os.getenv("PINECONE_API_KEY", "").strip()

    if pinecone_api_key:
        print(f"Step 4: Embedding and upserting {len(chunks)} chunks to Pinecone...")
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
        batch_size = 100
        for start in range(0, len(chunks), batch_size):
            end = min(start + batch_size, len(chunks))
            vectors = []
            for i in range(start, end):
                meta = (metadatas[i] or {}).copy()
                meta["text"] = texts[i]
                vectors.append({"id": ids[i], "values": embeds[i], "metadata": meta})
            idx.upsert(vectors=vectors)
        print(f"  - Successfully stored {len(chunks)} chunks in Pinecone!")
        return idx
    else:
        print(f"Step 4: Embedding text chunks and storing in ChromaDB at '{persist_dir}'...")
        os.makedirs(persist_dir, exist_ok=True)
        vectorstore = Chroma.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=persist_dir,
            collection_metadata={"hnsw:space": "cosine"}
        )
        print(f"  - Successfully stored {len(chunks)} chunks in ChromaDB!")
        return vectorstore


def main():
    docs = load_documents(RAW_DOCS_DIR)
    if not docs:
        print("\nNo documents found in raw/docs/. Please add PDFs or TXT files and run again.")
        return

    chunks = chunk_documents(docs)
    embed_and_store(chunks, CHROMA_PERSIST_DIR, EMBEDDING_MODEL_NAME)
    print("\nIngestion pipeline completed successfully.")


if __name__ == "__main__":
    main()

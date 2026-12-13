"""
Vector store management module for loading and retrieving documents.
Supports Pinecone (serverless) as the primary backend with a temporary
ChromaDB compatibility shim for migration.

Public API (all backends):
    get_vectorstore()        → PineconeVectorStore (or Chroma-compat wrapper)
    get_enhanced_vectorstore()   → same, prefers enhanced collection config
    get_retriever(k)         → returns vector store for RAG chain
    EMBEDDING_MODEL_NAME     → str, the active embedding model

PineconeVectorStore public methods:
    similarity_search_with_score(query, k, corpus_domain=None)
        → List[Tuple[Document, float]]
    list_all_documents()                    → List[Document]
    count()                                 → int
"""

import logging
import os
from pathlib import Path
from typing import List, Tuple, Optional
from dotenv import load_dotenv

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.documents import Document

from src.corpus_metadata import GovernedDocument

load_dotenv()

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

# ── Pinecone configuration ──
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY", "")
PINECONE_INDEX_NAME = os.getenv("PINECONE_INDEX_NAME", "mosquito-rag-nashik")
PINECONE_CLOUD = os.getenv("PINECONE_CLOUD", "aws")
PINECONE_REGION = os.getenv("PINECONE_REGION", "us-east-1")

# ── ChromaDB fallback paths (temporary, for migration) ──
ENHANCED_CHROMA_DIR = PROJECT_ROOT / "data" / "processed" / "chroma_enhanced"
BASE_CHROMA_DIR = PROJECT_ROOT / "data" / "processed" / "chroma"


def _validated_vector_metadata(metadata: dict) -> dict:
    """Return a flat, backend-safe copy of a complete governance contract."""
    governed = GovernedDocument.from_index_metadata(dict(metadata or {}))
    result = dict(metadata or {})
    result.update(governed.to_index_metadata())
    return result


def _get_embedding_model():
    """Return the shared HuggingFace embedding model (CPU), preferring local cache."""
    try:
        return HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL_NAME,
            model_kwargs={'device': 'cpu', 'local_files_only': True},
        )
    except Exception as exc:
        logger.info(
            "Local embedding model cache unavailable (%s); falling back to HuggingFace Hub.",
            type(exc).__name__,
        )
        return HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL_NAME,
            model_kwargs={'device': 'cpu'},
        )


# ═══════════════════════════════════════════════════════════════════════
# PineconeVectorStore — primary backend
# ═══════════════════════════════════════════════════════════════════════

class PineconeVectorStore:
    """
    Pinecone serverless vector store with a clean public API.
    No LangChain wrapper — uses raw pinecone SDK v5+.
    """

    backend_name = "Pinecone"

    def __init__(self, index_name: str, api_key: str, cloud: str, region: str):
        import pinecone
        self._index_name = index_name
        self._embeddings = _get_embedding_model()
        self._pc = pinecone.Pinecone(api_key=api_key)
        self._ensure_index(cloud, region)
        self._index = self._pc.Index(index_name)

    def _ensure_index(self, cloud: str, region: str):
        """Create index if it does not already exist."""
        existing = [idx["name"] for idx in self._pc.list_indexes()]
        if self._index_name not in existing:
            print(f"Creating Pinecone serverless index '{self._index_name}'...")
            self._pc.create_index(
                name=self._index_name,
                dimension=384,  # all-MiniLM-L6-v2 output
                metric="cosine",
                spec=pinecone.ServerlessSpec(cloud=cloud, region=region),
            )
            print(f"Index '{self._index_name}' created.")
        else:
            print(f"Pinecone index '{self._index_name}' found.")

    # ── Public API ──────────────────────────────────────────────────

    def similarity_search_with_score(
        self, query: str, k: int = 4, corpus_domain: str | None = None
    ) -> List[Tuple[Document, float]]:
        """Return top-k documents with cosine distance scores (0=identical, 2=opposite)."""
        query_vector = self._embeddings.embed_query(query)
        query_args = {"vector": query_vector, "top_k": k, "include_metadata": True}
        if corpus_domain is not None:
            query_args["filter"] = {"corpus_domain": {"$eq": corpus_domain}}
        result = self._index.query(**query_args)
        docs = []
        for match in result.get("matches", []):
            meta = dict(match.get("metadata", {}) or {})
            text = meta.pop("text", "")
            score = match.get("score", 0.0)  # cosine similarity (higher = better)
            distance = 1.0 - score  # convert to distance (lower = better)
            doc = Document(page_content=text, metadata=meta)
            docs.append((doc, distance))
        return docs

    def list_all_documents(self) -> List[Document]:
        """Return every document in the index (paginated fetch)."""
        all_docs = []
        pagination_token = None
        while True:
            result = self._index.list_paginated(
                prefix="",
                pagination_token=pagination_token,
                limit=100,
            )
            vector_ids = [v.id for v in result.vectors]
            if vector_ids:
                fetched = self._index.fetch(ids=vector_ids)
                vectors = fetched.get("vectors", {})
                for vid, vec_data in vectors.items():
                    meta = dict(vec_data.get("metadata", {}) or {})
                    text = meta.pop("text", "")
                    all_docs.append(Document(page_content=text, metadata=meta))
            # Pinecone SDK v5: pagination token is at result.pagination.next
            pagination = result.pagination
            pagination_token = pagination.next if pagination else None
            if not pagination_token:
                break
        return all_docs


    def count(self) -> int:
        """Count only the default namespace used by query, list and fetch."""
        stats = self._index.describe_index_stats()
        namespaces = stats.namespaces if hasattr(stats, "namespaces") else stats.get("namespaces", {})
        summary = namespaces.get("__default__") or namespaces.get("")
        if summary is None:
            return 0
        if hasattr(summary, "vector_count"):
            return summary.vector_count
        return summary.get("vector_count", 0)

    def has_health_evidence(self) -> bool:
        """Probe the serving query path without returning document content."""
        from src.application_help import PUBLIC_HEALTH_DOMAIN
        results = self.similarity_search_with_score(
            "mosquito breeding prevention", k=1, corpus_domain=PUBLIC_HEALTH_DOMAIN
        )
        return any(doc.metadata.get("corpus_domain") == PUBLIC_HEALTH_DOMAIN
                   and doc.page_content.strip() for doc, _ in results)

    def upsert_batch(self, ids: List[str], texts: List[str],
                     metadatas: List[dict], embeddings: List[List[float]]):
        """Batch-upsert vectors with metadata."""
        vectors = []
        for i in range(len(ids)):
            meta = _validated_vector_metadata(metadatas[i])
            meta["text"] = texts[i]
            vectors.append({"id": ids[i], "values": embeddings[i], "metadata": meta})
        self._index.upsert(vectors=vectors)

    def upsert_from_documents(self, documents: List[Document],
                              ids: Optional[List[str]] = None):
        """Embed and upsert a list of Document objects."""
        texts = [doc.page_content for doc in documents]
        metadatas = [doc.metadata for doc in documents]
        if ids is None:
            ids = [f"doc_{i}" for i in range(len(documents))]
        embeds = self._embeddings.embed_documents(texts)
        batch_size = 100
        for start in range(0, len(documents), batch_size):
            end = min(start + batch_size, len(documents))
            self.upsert_batch(
                ids=ids[start:end],
                texts=texts[start:end],
                metadatas=metadatas[start:end],
                embeddings=embeds[start:end],
            )
        print(f"Upserted {len(documents)} documents to Pinecone index '{self._index_name}'.")


# ═══════════════════════════════════════════════════════════════════════
# ChromaDB compat shim (TEMPORARY — remove after migration)
# ═══════════════════════════════════════════════════════════════════════

class _ChromaBackendCompat:
    """
    Temporary shim that wraps an existing ChromaDB store with the same
    public API as PineconeVectorStore (list_all_documents, count).

    Removed once Pinecone migration is verified.
    """

    backend_name = "ChromaDB compatibility shim"

    def __init__(self, chroma_store, persist_dir: Optional[str] = None):
        # The Chroma store embeds queries itself; a second model here was never used.
        self._store = chroma_store
        self._persist_dir = persist_dir

    def similarity_search_with_score(self, query, k=4, corpus_domain: str | None = None):
        kwargs = {"filter": {"corpus_domain": corpus_domain}} if corpus_domain is not None else {}
        return self._store.similarity_search_with_score(query, k=k, **kwargs)

    def list_all_documents(self):
        collection = getattr(self._store, "_collection", None)
        if collection is None and hasattr(self._store, "_get_collection"):
            collection = self._store._get_collection()
        if collection is None:
            return []
        raw = collection.get()
        docs = []
        for text, meta, vid in zip(
            raw.get("documents", []),
            raw.get("metadatas", []),
            raw.get("ids", []),
        ):
            docs.append(Document(page_content=text, metadata=meta or {}))
        return docs

    def upsert_from_documents(self, documents: List[Document], ids: Optional[List[str]] = None):
        """Validate governed metadata before adding documents to Chroma."""
        validated = [
            Document(
                page_content=doc.page_content,
                metadata=_validated_vector_metadata(doc.metadata),
            )
            for doc in documents
        ]
        if ids is None:
            ids = [f"doc_{i}" for i in range(len(validated))]
        return self._store.add_documents(documents=validated, ids=ids)

    def count(self):
        collection = getattr(self._store, "_collection", None)
        if collection is None and hasattr(self._store, "_get_collection"):
            collection = self._store._get_collection()
        if collection is None:
            return 0
        return collection.count()


# ═══════════════════════════════════════════════════════════════════════
# Factory functions — public entry points
# ═══════════════════════════════════════════════════════════════════════

def _should_use_pinecone() -> bool:
    """Use Pinecone if API key is configured."""
    return bool(PINECONE_API_KEY and PINECONE_API_KEY.strip())


CHROMA_COLLECTION = "langchain"


def serving_chroma_dir() -> Path:
    """Resolve the historical base-directory alias exactly as the API does."""
    configured = os.getenv("CHROMA_PERSIST_DIR")
    if configured:
        target = (PROJECT_ROOT / configured).resolve()
        if not (str(target).endswith("chroma") and ENHANCED_CHROMA_DIR.exists()):
            return target
    return ENHANCED_CHROMA_DIR if ENHANCED_CHROMA_DIR.exists() else BASE_CHROMA_DIR


def get_vectorstore():
    """Return the active vector store backend."""
    if _should_use_pinecone():
        return PineconeVectorStore(
            index_name=PINECONE_INDEX_NAME,
            api_key=PINECONE_API_KEY,
            cloud=PINECONE_CLOUD,
            region=PINECONE_REGION,
        )

    # Fallback to ChromaDB (temporary compat shim)
    from langchain_community.vectorstores import Chroma
    persist_dir = str(serving_chroma_dir().resolve())
    chroma = Chroma(
        collection_name=CHROMA_COLLECTION,
        persist_directory=persist_dir,
        embedding_function=_get_embedding_model(),
        collection_metadata={"hnsw:space": "cosine"},
    )
    return _ChromaBackendCompat(chroma, persist_dir=persist_dir)


def get_enhanced_vectorstore():
    """Return the enhanced / best-available vector store."""
    if _should_use_pinecone():
        return get_vectorstore()

    # ChromaDB: prefer enhanced, fall back to base
    from langchain_community.vectorstores import Chroma
    target = str(ENHANCED_CHROMA_DIR) if ENHANCED_CHROMA_DIR.exists() else str(BASE_CHROMA_DIR)
    chroma = Chroma(
        persist_directory=target,
        embedding_function=_get_embedding_model(),
        collection_metadata={"hnsw:space": "cosine"},
    )
    return _ChromaBackendCompat(chroma, persist_dir=target)


def get_retriever(k: int = 3):
    """Return a vector store instance for RAG chain use."""
    return get_vectorstore()

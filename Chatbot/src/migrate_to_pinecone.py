"""
One-shot migration script: ChromaDB → Pinecone serverless.

Reads all vectors from the ChromaDB enhanced store and upserts them into
a Pinecone serverless index. Idempotent — uses the same vector IDs as
ChromaDB so re-running is safe.

Usage:
    Set PINECONE_API_KEY and PINECONE_INDEX_NAME in .env, then:
    python src/migrate_to_pinecone.py
"""

import os
import sys
import time
import math
from pathlib import Path
from dotenv import load_dotenv
from chromadb import PersistentClient
import pinecone
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / ".env")

ENHANCED_DIR = PROJECT_ROOT / "data" / "processed" / "chroma_enhanced"
BASE_DIR = PROJECT_ROOT / "data" / "processed" / "chroma"

API_KEY = os.getenv("PINECONE_API_KEY", "").strip()
INDEX_NAME = os.getenv("PINECONE_INDEX_NAME", "mosquito-rag-nashik")
CLOUD = os.getenv("PINECONE_CLOUD", "aws")
REGION = os.getenv("PINECONE_REGION", "us-east-1")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")


def normalize_for_pinecone(value):
    """Convert ChromaDB/NumPy values into JSON-safe Pinecone payload values."""
    if isinstance(value, np.ndarray):
        return [normalize_for_pinecone(item) for item in value.tolist()]

    if isinstance(value, np.generic):
        return normalize_for_pinecone(value.item())

    if isinstance(value, dict):
        return {str(key): normalize_for_pinecone(item) for key, item in value.items()}

    if isinstance(value, (list, tuple, set)):
        return [normalize_for_pinecone(item) for item in value]

    if isinstance(value, float):
        return value if math.isfinite(value) else None

    if value is None or isinstance(value, (str, int, bool)):
        return value

    return str(value)


def main():
    if not API_KEY:
        print("ERROR: PINECONE_API_KEY is not configured")
        sys.exit(1)

    # ── Read ChromaDB source ──
    source_dir = ENHANCED_DIR if ENHANCED_DIR.exists() else BASE_DIR
    print(f"Reading ChromaDB from: {source_dir}")

    client = PersistentClient(path=str(source_dir))
    collection = client.get_or_create_collection("langchain")
    total = collection.count()
    print(f"ChromaDB collection has {total} vectors.")

    if total == 0:
        print("No vectors to migrate. Exiting.")
        return

    # Fetch all vectors in batches
    all_ids = []
    all_embeddings = []
    all_documents = []
    all_metadatas = []
    batch_size = 200
    for offset in range(0, total, batch_size):
        limit = min(batch_size, total - offset)
        batch = collection.get(limit=limit, offset=offset, include=["embeddings", "documents", "metadatas"])
        ids = batch.get("ids", [])
        if not ids:
            break
        all_ids.extend(ids)
        all_embeddings.extend(batch.get("embeddings", []))
        all_documents.extend(batch.get("documents", []))
        all_metadatas.extend(batch.get("metadatas", []))
        print(f"  Read {len(all_ids)}/{total}...")

    print(f"Fetched {len(all_ids)} vectors from ChromaDB.")

    # ── Ensure Pinecone index ──
    pc = pinecone.Pinecone(api_key=API_KEY)
    existing = [idx["name"] for idx in pc.list_indexes()]
    if INDEX_NAME not in existing:
        print(f"Creating Pinecone index '{INDEX_NAME}' (384-d, cosine)...")
        pc.create_index(
            name=INDEX_NAME,
            dimension=384,
            metric="cosine",
            spec=pinecone.ServerlessSpec(cloud=CLOUD, region=REGION),
        )
        # Wait for index to be ready
        print("Waiting for index to become ready...")
        while True:
            desc = pc.describe_index(INDEX_NAME)
            if desc["status"]["ready"]:
                break
            time.sleep(5)
        print("Index ready.")

    pinecone_index = pc.Index(INDEX_NAME)

    # ── Upsert to Pinecone (batches of 100) ──
    upsert_batch_size = 100
    start_time = time.time()
    upserted = 0
    for start in range(0, len(all_ids), upsert_batch_size):
        end = min(start + upsert_batch_size, len(all_ids))
        vectors = []
        for i in range(start, end):
            meta = normalize_for_pinecone(all_metadatas[i] or {})
            meta["text"] = all_documents[i] or ""
            vectors.append({
                "id": str(all_ids[i]),
                "values": normalize_for_pinecone(all_embeddings[i]),
                "metadata": meta,
            })
        pinecone_index.upsert(vectors=vectors)
        upserted += len(vectors)
        if upserted % 500 == 0 or upserted == len(all_ids):
            print(f"  Upserted {upserted}/{len(all_ids)} vectors...")

    elapsed = time.time() - start_time
    print(f"\nMigration complete!")
    print(f"  Vectors migrated: {upserted}")
    print(f"  Index: {INDEX_NAME}")
    print(f"  Duration: {elapsed:.1f}s")

    # ── Verify ──
    stats = pinecone_index.describe_index_stats()
    print(f"  Pinecone total_vector_count: {stats.get('total_vector_count', '?')}")


if __name__ == "__main__":
    main()

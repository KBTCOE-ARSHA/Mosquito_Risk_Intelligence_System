"""
Retrieval Check Tool for Mosquito RAG Nashik

This script manually queries the vector store to inspect retrieved context
chunks, their source metadata, and similarity distance scores before passing them to the LLM.

Score Interpretation Guide:
-------------------------------------------------------------------------
- 0.0 to 0.4 (Excellent): High semantic relevance. Direct answer match expected.
- 0.4 to 0.7 (Good/Moderate): Relevant background context, related terminology.
- 0.7 to 1.0+ (Concerning/Poor): Weak semantic overlap. Context may be noise or irrelevant.

Usage:
  python src/query_test.py "What are breeding sites for Aedes mosquitoes?"
  OR run without arguments for interactive mode.
"""

import sys
import os
from dotenv import load_dotenv

from pathlib import Path

# Load environment configuration
load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.vectorstore import get_vectorstore, EMBEDDING_MODEL_NAME


def test_retrieval(query: str, top_k: int = 3):
    """Embeds the query, searches the vector store, and prints top retrieved chunks with scores."""
    print(f"\n--- QUERY: '{query}' ---")
    index_name = os.getenv("PINECONE_INDEX_NAME", "mosquito-rag-nashik")
    print(f"Connecting to vector store '{index_name}' using '{EMBEDDING_MODEL_NAME}'...")
    vectorstore = get_vectorstore()

    # Perform similarity search with distance score
    results = vectorstore.similarity_search_with_score(query, k=top_k)

    if not results:
        print("No matching documents found in vector store.")
        return

    print(f"\nTop {len(results)} Retrieved Chunks:\n" + "=" * 60)

    for idx, (doc, score) in enumerate(results, 1):
        source = doc.metadata.get("source", "Unknown Source")
        page = doc.metadata.get("page", "N/A")
        
        # Categorize quality based on Cosine Distance score (1 - cos_sim)
        if score < 0.45:
            quality = "EXCELLENT (High relevance match)"
        elif score < 0.65:
            quality = "GOOD (Moderate context match)"
        else:
            quality = "CONCERNING (Low relevance / potential noise)"

        print(f"\n[Rank {idx}] Distance Score: {score:.4f} -> {quality}")
        print(f"Source: {source} (Page: {page})")
        print("-" * 60)
        print(doc.page_content.strip())
        print("=" * 60)


def main():
    if len(sys.argv) > 1:
        user_query = " ".join(sys.argv[1:])
        test_retrieval(user_query)
    else:
        print("--- Mosquito RAG Nashik: Interactive Retrieval Test ---")
        while True:
            try:
                user_query = input("\nEnter search question (or 'q' to quit): ").strip()
                if not user_query or user_query.lower() == 'q':
                    break
                test_retrieval(user_query)
            except (KeyboardInterrupt, EOFError):
                break


if __name__ == "__main__":
    main()

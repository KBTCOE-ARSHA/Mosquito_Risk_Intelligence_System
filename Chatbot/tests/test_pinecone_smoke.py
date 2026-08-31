"""Minimal live Pinecone smoke test, enabled only when credentials exist."""

import os
import sys
import unittest
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

load_dotenv(PROJECT_ROOT / ".env")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY", "").strip()


@unittest.skipUnless(PINECONE_API_KEY, "PINECONE_API_KEY is not configured")
class PineconeSmokeTest(unittest.TestCase):
    def test_active_store_is_populated_pinecone(self):
        """Connect to Pinecone and verify the active production store is populated."""
        from src.vectorstore import PineconeVectorStore, get_vectorstore

        vectorstore = get_vectorstore()

        self.assertIsInstance(vectorstore, PineconeVectorStore)
        self.assertGreater(vectorstore.count(), 0)


if __name__ == "__main__":
    unittest.main()

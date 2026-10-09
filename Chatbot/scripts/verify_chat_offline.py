"""Run the full pytest suite with external service/model access disabled.

Usage: python scripts/verify_chat_offline.py [additional pytest arguments]
"""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
os.environ["PINECONE_API_KEY"] = ""
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import pytest

sys.exit(pytest.main([
    "tests", "-q", "-p", "no:cacheprovider",
    "--basetemp=.pytest_tmp/chat-final-complete", *sys.argv[1:],
]))

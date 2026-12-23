"""Test processes install their own pipelines; never preload the real one at startup."""

import atexit
import os
import shutil
import tempfile
import sys

import pytest

os.environ["ARSHA_PRELOAD_PIPELINE"] = "0"
_TEST_LOG_DIR = tempfile.mkdtemp(prefix="arsha-test-logs-")
os.environ["ARSHA_LOG_DIR"] = _TEST_LOG_DIR
atexit.register(shutil.rmtree, _TEST_LOG_DIR, ignore_errors=True)


@pytest.fixture(autouse=True)
def preserve_public_limiter():
    """Restore the process limiter after lifespan and monkeypatch teardown.

    Starlette State exposes dynamic attributes. pytest 9 can delete them on
    undo, so preserve the actual object via its public attribute interface.
    """
    api = sys.modules.get("src.api")
    if api is None:
        yield
        return
    state = api.app.state
    original = state.public_rate_limiter
    try:
        yield
    finally:
        state.public_rate_limiter = original


@pytest.fixture
def offline_pipeline_models(monkeypatch):
    """Keep real routing, fusion, filtering and prompts without loading weights."""
    from unittest.mock import MagicMock
    from src import api, main

    store = MagicMock()
    store.list_all_documents.return_value = []
    monkeypatch.setattr(api, "_pipeline", None)
    monkeypatch.setattr(api, "_health_store", store)
    monkeypatch.setattr(main, "get_vectorstore", lambda: store)
    monkeypatch.setattr(main.OllamaLLM, "is_available", lambda self: False)

    def init_model(self):
        self.model = MagicMock()
        self.model.predict.side_effect = lambda pairs: [0.9] * len(pairs)

    monkeypatch.setattr(main.CrossEncoderReranker, "__init__", init_model)

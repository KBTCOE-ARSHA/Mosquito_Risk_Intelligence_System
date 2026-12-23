"""D03 release check against the actual API with offline inference and retrieval fixtures."""
from fastapi.testclient import TestClient

from scripts.check_chat_ready import check, valid_reply
from src import api, db
from src.seed_db import seed_database
from src.system_intent import SystemIntentClassifier
from tests.test_multilingual_help_recovery import help_doc
from tests.test_pipeline_routes import build_fake_pipeline


def test_admission_checks_serving_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "SQLITE_DB_PATH", tmp_path / "hotspots.db")
    seed_database()
    pipeline = build_fake_pipeline()
    pipeline.structured_engine = db.StructuredDataEngine()
    pipeline.system_intent_classifier = SystemIntentClassifier()
    pipeline.vectorstore.backend_name = "fixture"
    pipeline.vectorstore.count.return_value = 1
    doc = help_doc("ARSHA_Citizen_Reporting.txt")
    pipeline.hybrid_retriever.search.return_value = [(doc, .9, .1)]
    pipeline.reranker.rerank.return_value = ([(doc, .9)], 1.)
    pipeline.parent_child.expand_context.return_value = [doc]
    pipeline.llm.generate.return_value = dict(success=True, response="Paris.", model="fixture")
    monkeypatch.setattr(api, "_pipeline", pipeline)
    monkeypatch.setattr(api, "_check_ollama", lambda: dict(ok=True, model="fixture"))

    with TestClient(api.app) as client:
        class LocalSession:
            def get(self, url, **kwargs):
                return client.get(url)

            def post(self, url, json, **kwargs):
                return client.post(url, json=json)

        session = LocalSession()
        assert check(session, "") is None
        pipeline.llm.generate.return_value = dict(success=False, response=None, model="fixture")
        assert check(session, "") == "GENERAL"
        pipeline.vectorstore.count.return_value = 0
        assert check(session, "") == "readiness"


def test_admission_rejects_missing_evidence_or_demo_provenance():
    for capability in ("STRUCTURED_SQL", "RAG"):
        assert not valid_reply(capability, dict(
            capability=capability, answer="Demo", metadata={"data_outcome": "success_with_data"}
        ))


def test_external_admission_requires_explicit_generation_permission():
    from unittest.mock import Mock

    client = Mock()
    response = client.get.return_value
    response.status_code = 200
    response.json.return_value = dict(status="ready", external_text=True,
                                      pipeline_loaded=True, structured_data_ready=True)
    assert check(client, "") == "external generation disabled"
    client.post.assert_not_called()

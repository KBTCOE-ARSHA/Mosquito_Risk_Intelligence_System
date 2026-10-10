"""Provider boundary regressions: no network or inference required."""
from unittest.mock import Mock
import pytest
from src.auth import ANONYMOUS_USER, DataClassification, Role, ROLE_PERMISSIONS, UserContext
from src.hotspot_provider import (
    HotspotQuery, HotspotResult, HotspotState, SQLiteHotspotProvider,
    HTTPHotspotProvider, query_hotspots,
)
from src.db import StructuredDataEngine
from src.query_normalizer import normalize_query
from tests.test_pipeline_routes import build_fake_pipeline


def query(question="dengue cases in ward 5"):
    return HotspotQuery(normalize_query(question), question)


def test_sqlite_provider_preserves_records_and_synthetic_provenance():
    engine = Mock()
    engine.execute_structured_query.return_value = {
        "data": [{"ward_name": "Ward 5", "dengue_cases": 42}],
    }
    result = SQLiteHotspotProvider(engine).query(query(), user=ANONYMOUS_USER)
    assert result.state is HotspotState.SUCCESS
    assert result.records[0]["dengue_cases"] == 42
    assert result.provenance["source_type"] == "synthetic_demo"
    assert "?" in engine.execute_structured_query.call_args.args[0]
    assert result.source_id == "hotspots.db"
    assert result.classification is DataClassification.PUBLIC
    assert result.normalized_records[0].synthetic_demo
    assert result.normalized_records[0].updated_at is None
    assert result.normalized_records[0].latitude is None


def test_sqlite_provider_matches_current_database_rows_and_order():
    question = "dengue cases in ward 5"
    provider = SQLiteHotspotProvider(StructuredDataEngine())
    result = query_hotspots(provider, query(question), user=ANONYMOUS_USER)
    assert result.state is HotspotState.SUCCESS
    assert result.records[0]["ward_name"] == "Ward 5 (Makhmalabad)"
    assert result.records[0]["dengue_cases"] == 0
    assert result.records[0]["survey_date"] == "2024-01-15"
    assert result.normalized_records[0].observed_at == "2024-01-15"
    assert result.normalized_records[0].zone == "Panchavati"
    assert result.normalized_records[0].publication_status is None
    assert result.normalized_records[0].metric_values == {"dengue_cases": 0}
    assert result.normalized_records[0].values == result.records[0]
    assert [record.observed_at for record in result.normalized_records] == sorted(
        record.observed_at for record in result.normalized_records
    )


@pytest.mark.parametrize("failure,state", [(False, HotspotState.EMPTY), (True, HotspotState.ERROR)])
def test_sqlite_empty_and_failure_are_distinct(failure, state):
    engine = Mock()
    engine.execute_structured_query.return_value = {"data": []}
    if failure:
        engine.execute_structured_query.side_effect = RuntimeError("secret-server-credential")
    result = SQLiteHotspotProvider(engine).query(query(), user=ANONYMOUS_USER)
    assert result.state is state
    assert not result.records
    assert "secret-server" not in repr(result)


def test_missing_identity_never_reaches_storage():
    engine = Mock()
    result = query_hotspots(SQLiteHotspotProvider(engine), query(), user=None)
    assert result.state is HotspotState.AUTH_DENIED
    engine.execute_structured_query.assert_not_called()


def test_http_boundary_is_unconfigured_and_makes_no_request():
    result = HTTPHotspotProvider().query(query(), user=ANONYMOUS_USER)
    assert result.state is HotspotState.UNAVAILABLE
    assert not result.records
    assert result.source_id == "unconfigured_hotspot_service"


@pytest.mark.parametrize("state", [HotspotState.EMPTY, HotspotState.STALE, HotspotState.UNAVAILABLE, HotspotState.ERROR])
@pytest.mark.parametrize("question", ["dengue cases in ward 5", "dengue cases in ward 5 and how to prevent dengue"])
def test_both_chat_paths_respect_provider_limitations_without_inference(state, question):
    p = build_fake_pipeline()
    p.hotspot_provider = Mock()
    p.hotspot_provider.query.return_value = HotspotResult(state=state, source_id="test-provider")
    result = p.answer(question)
    assert result["metadata"]["provider_state"] == state.value
    p.hotspot_provider.query.assert_called_once()
    p.structured_engine.execute_structured_query.assert_not_called()
    p.llm.generate.assert_not_called()
    assert "safe" not in result["answer"].lower()


def test_injected_provider_receives_verified_context_without_sql():
    p = build_fake_pipeline()
    p.hotspot_provider = Mock()
    p.hotspot_provider.query.return_value = HotspotResult(
        state=HotspotState.SUCCESS, source_id="demo-contract",
        records=({"ward_name": "Ward 5", "dengue_cases": 42},),
        classification=DataClassification.PUBLIC,
    )
    result = p.answer("dengue cases in ward 5")
    args, kwargs = p.hotspot_provider.query.call_args
    assert isinstance(args[0], HotspotQuery)
    assert not hasattr(args[0], "sql")
    assert kwargs["user"] is ANONYMOUS_USER
    assert "42" in result["answer"]
    assert "synthetic" in result["answer"].lower()
    assert any(e["source_id"] == "demo-contract" for e in result["evidence"])


def test_provider_exception_is_normalized_without_error_content():
    provider = Mock()
    provider.query.side_effect = RuntimeError("private URL and credentials")
    result = query_hotspots(provider, query(), user=ANONYMOUS_USER)
    assert result.state is HotspotState.ERROR
    assert "private URL" not in repr(result)


def _field_worker(zones):
    return UserContext(
        role=Role.FIELD_WORKER, user_id="scoped-worker",
        permissions=frozenset(ROLE_PERMISSIONS[Role.FIELD_WORKER]),
        authenticated=True, scope_zones=frozenset(zones),
    )


def test_future_result_requires_explicit_classification_before_chat_use():
    provider = Mock()
    provider.query.return_value = HotspotResult(
        HotspotState.SUCCESS, "future-service", records=({"zone": "East", "dengue_cases": 7},),
    )
    result = query_hotspots(provider, query(), user=ANONYMOUS_USER)
    assert result.state is HotspotState.AUTH_DENIED
    assert not result.records


def test_citizen_cannot_receive_protected_provider_records():
    provider = Mock()
    provider.query.return_value = HotspotResult(
        HotspotState.SUCCESS, "future-service", records=({"zone": "East", "dengue_cases": 7},),
        classification=DataClassification.OPERATIONAL,
        covered_zones=frozenset({"East"}),
    )
    result = query_hotspots(provider, query(), user=ANONYMOUS_USER)
    assert result.state is HotspotState.AUTH_DENIED
    assert not result.records


def test_chat_handler_does_not_render_protected_provider_data_or_call_model():
    pipeline = build_fake_pipeline()
    pipeline.hotspot_provider = Mock()
    pipeline.hotspot_provider.query.return_value = HotspotResult(
        HotspotState.SUCCESS, "future-service", records=({"total_dengue": 777},),
        classification=DataClassification.OPERATIONAL,
        covered_zones=frozenset({"East"}),
    )
    result = pipeline.answer("total dengue cases in Nashik", user_context=ANONYMOUS_USER)
    assert result["metadata"]["provider_state"] == HotspotState.AUTH_DENIED.value
    assert "777" not in result["answer"]
    pipeline.llm.generate.assert_not_called()


def test_scoped_staff_cannot_receive_out_of_scope_or_unscoped_aggregates():
    provider = Mock()
    base = dict(state=HotspotState.SUCCESS, source_id="future-service",
                records=({"total_dengue": 7},),
                classification=DataClassification.OPERATIONAL)
    provider.query.return_value = HotspotResult(**base, covered_zones=frozenset({"East"}))
    assert query_hotspots(provider, query(), user=_field_worker({"West"})).state is HotspotState.AUTH_DENIED
    provider.query.return_value = HotspotResult(**base)
    assert query_hotspots(provider, query(), user=_field_worker({"West"})).state is HotspotState.AUTH_DENIED
    provider.query.return_value = HotspotResult(**base, covered_zones=frozenset({"West"}))
    assert query_hotspots(provider, query(), user=_field_worker({"West"})).state is HotspotState.SUCCESS

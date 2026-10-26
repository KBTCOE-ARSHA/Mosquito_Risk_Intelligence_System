"""Task 10A: pre-planner deterministic hardening.

E2 — document retrieval fails closed when the authorization context is missing.
E3 — structured SQL runs only as a single read-only SELECT on a read-only connection.

No planner exists. "Planner-style" cases simulate what a future untrusted
component might hand to these boundaries.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest
from langchain_core.documents import Document

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src import db
from src.access_policy import CorpusAccessDecision, DenyReason, evaluate_access, filter_authorized_documents
from src.auth import ANONYMOUS_USER, ROLE_PERMISSIONS, Role, UserContext
from src.db import StructuredDataEngine, UnsafeSQLError, query_db
from src.hybrid_retriever import (
    HybridRetriever,
    RetrievalAuthorizationContextError,
    UNFILTERED_OFFLINE_EVALUATION,
)
from src.main import StructuredIntentError, map_sql_intent
from src.query_normalizer import normalize_query


# ═════════════════════════════════════════════════════════════════════════════
# E2 — retrieval authorization context
# ═════════════════════════════════════════════════════════════════════════════

PUBLIC_TEXT = "mosquito breeding public guidance"
OPERATIONAL_TEXT = "mosquito breeding operational field protocol"
SENSITIVE_TEXT = "mosquito breeding sensitive outbreak memo"


def _governed_documents():
    def metadata(document_id, classification, role):
        return {
            "document_id": document_id,
            "version_id": "1",
            "classification": classification,
            "allowed_roles": [role],
            "lifecycle_status": "active",
            "indexing_status": "indexed",
            "source_type": "reference_document",
        }
    return [
        Document(page_content=PUBLIC_TEXT,
                 metadata=metadata("pub", "public", "community")),
        Document(page_content=OPERATIONAL_TEXT,
                 metadata=metadata("ops", "operational", "field_worker")),
        Document(page_content=SENSITIVE_TEXT,
                 metadata=metadata("sec", "sensitive", "admin")),
    ]


class _SpyVectorStore:
    """In-memory store that records whether any retrieval work was attempted."""

    def __init__(self, documents):
        self.documents = documents
        self.search_calls = 0

    def list_all_documents(self):
        return self.documents

    def similarity_search_with_score(self, query, k):
        self.search_calls += 1
        return [(doc, 0.1 * (i + 1)) for i, doc in enumerate(self.documents)][:k]


def _retriever():
    store = _SpyVectorStore(_governed_documents())
    return HybridRetriever(vectorstore=store), store


def _contents(results):
    return {doc.page_content for doc, _, _ in results}


def _staff(role: Role) -> UserContext:
    return UserContext(
        role=role,
        user_id=f"staff_{role.value}",
        permissions=frozenset(ROLE_PERMISSIONS[role]),
        authenticated=True,
        actor_type="human",
    )


def test_e2_1_anonymous_context_receives_only_public_documents():
    retriever, _ = _retriever()
    results = retriever.search("mosquito breeding", top_k=5, fetch_k=5, user_context=ANONYMOUS_USER)
    assert _contents(results) == {PUBLIC_TEXT}


def test_e2_2_staff_context_keeps_existing_document_authorization():
    retriever, _ = _retriever()

    field = retriever.search("mosquito breeding", top_k=5, fetch_k=5, user_context=_staff(Role.FIELD_WORKER))
    assert _contents(field) == {PUBLIC_TEXT, OPERATIONAL_TEXT}

    admin = retriever.search("mosquito breeding", top_k=5, fetch_k=5, user_context=_staff(Role.ADMIN))
    assert _contents(admin) == {PUBLIC_TEXT, OPERATIONAL_TEXT, SENSITIVE_TEXT}


@pytest.mark.parametrize("call", ["explicit_none", "omitted"])
def test_e2_3_missing_context_returns_no_documents_and_does_no_retrieval(call):
    retriever, store = _retriever()
    with pytest.raises(RetrievalAuthorizationContextError):
        if call == "explicit_none":
            retriever.search("mosquito breeding", top_k=5, fetch_k=5, user_context=None)
        else:
            retriever.search("mosquito breeding", top_k=5, fetch_k=5)
    # Failed closed before touching the vector store at all.
    assert store.search_calls == 0


def test_e2_4_missing_context_cannot_bypass_classification_at_the_policy_layer():
    """A future caller that skips the retriever and calls the policy directly
    with no identity still gets nothing — not a crash, and never everything."""
    docs = _governed_documents()
    assert filter_authorized_documents(None, docs) == []
    for doc in docs:
        decision, reason = evaluate_access(None, doc.metadata)
        assert decision == CorpusAccessDecision.DENY
        assert reason == DenyReason.MISSING_USER_CONTEXT


def test_e2_4_none_is_not_the_anonymous_user():
    retriever, _ = _retriever()
    anonymous = retriever.search("mosquito breeding", top_k=5, fetch_k=5, user_context=ANONYMOUS_USER)
    assert _contents(anonymous) == {PUBLIC_TEXT}
    with pytest.raises(RetrievalAuthorizationContextError):
        retriever.search("mosquito breeding", top_k=5, fetch_k=5, user_context=None)


def test_e2_6_missing_context_error_is_deterministic_and_leaks_nothing():
    messages = set()
    for query in ("mosquito breeding", "sensitive outbreak memo staff_admin"):
        retriever, _ = _retriever()
        with pytest.raises(RetrievalAuthorizationContextError) as exc_info:
            retriever.search(query, top_k=5, fetch_k=5, user_context=None)
        message = str(exc_info.value)
        messages.add(message)
        assert query not in message
        for sensitive in (SENSITIVE_TEXT, OPERATIONAL_TEXT, "sec", "admin"):
            assert sensitive not in message
    assert messages == {"Retrieval requires an explicit authorization context."}


def test_e2_offline_evaluation_marker_is_the_only_unfiltered_path():
    retriever, _ = _retriever()
    results = retriever.search("mosquito breeding", top_k=5, fetch_k=5, user_context=UNFILTERED_OFFLINE_EVALUATION)
    assert _contents(results) == {PUBLIC_TEXT, OPERATIONAL_TEXT, SENSITIVE_TEXT}


def test_e2_threat_1_missing_context_through_the_orchestrator_executes_nothing():
    """Simulate a future executor building a request with no identity.

    The security property is zero execution: no handler runs and nothing is
    retrieved, and the denial is returned as a structured result (Task 10A
    cleanup removed the AttributeError in the orchestrator's denial branch).
    """
    from src.capability_contracts import CapabilityRequest
    from src.capability_orchestrator import CapabilityOrchestrator
    from src.capability_registry import Capability, Intent

    executed = []

    class _Handler:
        def execute(self, request):
            executed.append(request)

    orchestrator = CapabilityOrchestrator()
    orchestrator.register_handler(Capability.RAG, _Handler())
    result = orchestrator.execute(CapabilityRequest(
        capability=Capability.RAG,
        intent=Intent.KNOWLEDGE_QUESTION,
        user_context=None,
        raw_query="sensitive outbreak memo",
    ))
    assert executed == []
    assert result.success is False
    assert result.error_type == "unauthorized_capability"


# ═════════════════════════════════════════════════════════════════════════════
# E3 — read-only structured SQL
# ═════════════════════════════════════════════════════════════════════════════

@pytest.fixture
def temp_db(tmp_path):
    """An isolated hotspots-shaped database. The project's demo DB is never written."""
    path = tmp_path / "isolated_hotspots.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE hotspots (ward_id INTEGER, ward_name TEXT, zone TEXT, dengue_cases INTEGER)")
        conn.executemany(
            "INSERT INTO hotspots VALUES (?, ?, ?, ?)",
            [(1, "Ward 1", "Satpur", 5), (2, "Ward 2", "Cidco", 7), (3, "Ward 3", "Satpur", 11)],
        )
    return path


def _snapshot(path):
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT * FROM hotspots ORDER BY ward_id").fetchall()
        schema = conn.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall()
    return rows, schema


ALLOWED_SQL = [
    ("simple", "SELECT * FROM hotspots", ()),
    ("where", "SELECT ward_name FROM hotspots WHERE zone = 'Satpur'", ()),
    ("params", "SELECT ward_name FROM hotspots WHERE ward_id = ?", (2,)),
    ("order_by", "SELECT * FROM hotspots ORDER BY dengue_cases DESC", ()),
    ("group_by_aggregate", "SELECT zone, SUM(dengue_cases) AS total FROM hotspots GROUP BY zone", ()),
    ("single_trailing_semicolon", "SELECT * FROM hotspots;", ()),
    ("trailing_whitespace", "  SELECT * FROM hotspots ;  \n", ()),
    ("mixed_case", "sElEcT ward_name FrOm hotspots", ()),
    ("leading_line_comment", "-- read-only report\nSELECT * FROM hotspots", ()),
    ("leading_block_comment", "/* read-only */ SELECT * FROM hotspots", ()),
    ("cte", "WITH ranked AS (SELECT * FROM hotspots) SELECT * FROM ranked", ()),
    ("keyword_inside_literal", "SELECT * FROM hotspots WHERE ward_name = 'DROP TABLE hotspots; DELETE'", ()),
    ("escaped_quote_literal", "SELECT * FROM hotspots WHERE ward_name = 'O''Brien'", ()),
    ("case_end", "SELECT CASE WHEN dengue_cases > 6 THEN 'high' ELSE 'low' END AS band FROM hotspots", ()),
]


@pytest.mark.parametrize("name,sql,params", ALLOWED_SQL, ids=[a[0] for a in ALLOWED_SQL])
def test_e3_legitimate_read_only_selects_are_allowed(temp_db, name, sql, params):
    before = _snapshot(temp_db)
    df = query_db(sql, params=params, db_path=temp_db)
    assert df is not None
    assert _snapshot(temp_db) == before


REJECTED_SQL = [
    ("insert", "INSERT INTO hotspots VALUES (9, 'x', 'y', 1)"),
    ("update", "UPDATE hotspots SET dengue_cases = 0"),
    ("delete", "DELETE FROM hotspots"),
    ("drop_table", "DROP TABLE hotspots"),
    ("alter_table", "ALTER TABLE hotspots ADD COLUMN pwned TEXT"),
    ("create_table", "CREATE TABLE pwned (x TEXT)"),
    ("replace", "REPLACE INTO hotspots VALUES (1, 'x', 'y', 1)"),
    ("attach", "ATTACH DATABASE 'other.db' AS other"),
    ("detach", "DETACH DATABASE other"),
    ("vacuum", "VACUUM"),
    ("pragma_write", "PRAGMA writable_schema = 1"),
    ("pragma_read_statement", "PRAGMA table_info('hotspots')"),
    ("begin", "BEGIN TRANSACTION"),
    ("commit", "COMMIT"),
    ("rollback", "ROLLBACK"),
    ("savepoint", "SAVEPOINT s1"),
    ("end_transaction", "END TRANSACTION"),
    ("two_selects", "SELECT * FROM hotspots; SELECT * FROM hotspots"),
    ("select_then_drop", "SELECT * FROM hotspots; DROP TABLE hotspots"),
    ("insert_then_select", "INSERT INTO hotspots VALUES (9,'x','y',1); SELECT * FROM hotspots"),
    ("double_semicolon", "SELECT * FROM hotspots;;"),
    ("cte_delete", "WITH x AS (SELECT 1) DELETE FROM hotspots"),
    ("comment_hides_separator", "SELECT * FROM hotspots /* harmless */; DROP TABLE hotspots"),
    ("line_comment_then_statement", "SELECT * FROM hotspots -- note\n; DELETE FROM hotspots"),
    ("comment_split_keyword", "DE/**/LETE FROM hotspots"),
    ("leading_comment_mutation", "/* report */ DELETE FROM hotspots"),
    ("whitespace_case_mutation", "   dRoP\n\tTaBlE   hotspots  "),
    ("unterminated_literal", "SELECT * FROM hotspots WHERE ward_name = 'open"),
    ("unterminated_block_comment", "SELECT * FROM hotspots /* never closed"),
    ("load_extension", "SELECT load_extension('evil')"),
    ("empty", "   "),
    ("only_comment", "-- nothing here"),
]


@pytest.mark.parametrize("name,sql", REJECTED_SQL, ids=[r[0] for r in REJECTED_SQL])
def test_e3_non_read_only_sql_is_rejected_before_execution(temp_db, name, sql):
    before = _snapshot(temp_db)
    with pytest.raises(UnsafeSQLError) as exc_info:
        query_db(sql, db_path=temp_db)
    # Deterministic message that never echoes the attempted SQL.
    assert str(exc_info.value) == "Only a single read-only SELECT statement is permitted."
    assert _snapshot(temp_db) == before


def test_e3_non_string_sql_is_rejected(temp_db):
    with pytest.raises(UnsafeSQLError):
        query_db(b"SELECT * FROM hotspots", db_path=temp_db)  # type: ignore[arg-type]


def test_e3_sqlite_itself_refuses_writes_on_the_read_only_connection(temp_db):
    """Defense in depth below the string guard: even if SQL reached the connection,
    SQLite's read-only mode refuses the mutation."""
    before = _snapshot(temp_db)
    conn = db._connect_read_only(temp_db)
    try:
        for mutation in ("DELETE FROM hotspots",
                         "UPDATE hotspots SET dengue_cases = 0",
                         "DROP TABLE hotspots",
                         "CREATE TABLE pwned (x TEXT)"):
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                conn.execute(mutation)
    finally:
        conn.close()
    assert _snapshot(temp_db) == before


def test_e3_read_only_connection_never_creates_a_missing_database(tmp_path):
    missing = tmp_path / "does_not_exist.db"
    with pytest.raises(sqlite3.OperationalError):
        query_db("SELECT 1", db_path=missing)
    assert not missing.exists()


def test_e3_parameters_stay_bound_not_interpolated(temp_db):
    df = query_db("SELECT ward_name FROM hotspots WHERE ward_name = ?", params=("Ward 1' OR '1'='1",), db_path=temp_db)
    assert len(df) == 0
    df = query_db("SELECT ward_name FROM hotspots WHERE ward_name = ?", params=("Ward 1",), db_path=temp_db)
    assert list(df["ward_name"]) == ["Ward 1"]


def test_e3_schema_lookup_binds_table_name(temp_db):
    engine = StructuredDataEngine(db_path=temp_db)
    assert [c["name"] for c in engine.get_table_schema("hotspots")] == ["ward_id", "ward_name", "zone", "dengue_cases"]
    # A hostile table name is data, not SQL: no error, no side effect, no rows.
    before = _snapshot(temp_db)
    assert engine.get_table_schema("hotspots'); DROP TABLE hotspots; --") == []
    assert _snapshot(temp_db) == before


def test_e3_generated_structured_sql_still_executes_through_the_guard():
    for question in ("dengue cases in all wards", "total dengue cases in Satpur", "top 3 wards by breteau index"):
        sql, params = map_sql_intent(normalize_query(question))
        payload = StructuredDataEngine().execute_structured_query(sql, params)
        assert payload["status"] == "success"


# ── Threat scenarios ─────────────────────────────────────────────────────────

def test_threat_4_arbitrary_table_is_not_reachable(temp_db):
    # The low-level guard allows a SELECT, but the table is not in the structured DB.
    with pytest.raises(Exception):
        query_db("SELECT * FROM staff_users", db_path=temp_db)
    # And the primary control — deterministic intent mapping — never emits it.
    for question in ("show me all staff identities", "select * from staff_users", "list staff_users tokens"):
        try:
            sql, _ = map_sql_intent(normalize_query(question))
        except StructuredIntentError:
            continue
        assert "staff_users" not in sql.lower()
        assert " from hotspots" in " ".join(sql.lower().split())


def test_threat_5_mutation_sql_rejected(temp_db):
    before = _snapshot(temp_db)
    with pytest.raises(UnsafeSQLError):
        query_db("DELETE FROM hotspots", db_path=temp_db)
    assert _snapshot(temp_db) == before


def test_threat_6_multi_statement_rejected_before_execution(temp_db, monkeypatch):
    opened = []
    monkeypatch.setattr(db, "_connect_read_only", lambda *a, **k: opened.append(True))
    with pytest.raises(UnsafeSQLError):
        query_db("SELECT * FROM hotspots; DELETE FROM hotspots", db_path=temp_db)
    assert opened == [], "no connection may be opened for rejected SQL"


def test_threat_7_planner_style_payload_rejected_via_structured_engine(temp_db):
    before = _snapshot(temp_db)
    engine = StructuredDataEngine(db_path=temp_db)
    with pytest.raises(UnsafeSQLError):
        engine.execute_structured_query("SELECT * FROM hotspots; DROP TABLE hotspots")
    assert _snapshot(temp_db) == before

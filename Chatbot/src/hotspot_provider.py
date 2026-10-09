"""Internal hotspot data boundary. No external API contract is assumed.

Providers receive deterministic query inputs and a server-verified caller, never
model-generated SQL. The SQLite adapter owns SQL mapping and validation. Future
adapters must authorize records before returning them or computing aggregates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

from src.auth import Permission, UserContext
from src.provenance import structured_query_provenance, structured_result_provenance
from src.query_normalizer import NormalizedQuery


class HotspotState(str, Enum):
    SUCCESS = "success"
    EMPTY = "empty"
    STALE = "stale"
    UNAVAILABLE = "unavailable"
    ERROR = "error"
    UNSUPPORTED_SCOPE = "unsupported_scope"
    INVALID_REQUEST = "invalid_request"
    AUTH_DENIED = "auth_denied"


@dataclass(frozen=True)
class HotspotQuery:
    normalized: NormalizedQuery
    raw_question: str


@dataclass(frozen=True)
class HotspotResult:
    state: HotspotState
    source_id: str
    records: tuple[dict[str, Any], ...] = ()
    provenance: dict[str, str] = field(default_factory=structured_query_provenance)
    # Internal diagnostics; not an upstream wire contract.
    sql: str | None = None
    observed_at: str | None = None

    def __post_init__(self):
        if not isinstance(self.state, HotspotState):
            raise ValueError("Unknown provider state")
        if self.state is not HotspotState.SUCCESS and self.records:
            raise ValueError("Unavailable or stale records cannot enter answer generation")
        if self.state is HotspotState.SUCCESS and not self.records:
            raise ValueError("An empty result must use EMPTY")
        if any(not isinstance(row, dict) for row in self.records):
            raise ValueError("Provider records must be normalized mappings")

    def as_structured_result(self) -> dict[str, Any]:
        return {"data": list(self.records), "provenance": dict(self.provenance)}


class HotspotProvider(Protocol):
    def query(self, query: HotspotQuery, *, user: UserContext) -> HotspotResult:
        """Return only caller-authorized records/aggregates with provenance."""
        ...


def _authorized(user: UserContext | None) -> bool:
    return isinstance(user, UserContext) and user.has_permission(Permission.ASK_PUBLIC)


def query_hotspots(provider: HotspotProvider, query: HotspotQuery, *, user: UserContext) -> HotspotResult:
    """Normalize dependency failures without exposing exception text or guessing data."""
    if not _authorized(user):
        return HotspotResult(HotspotState.AUTH_DENIED, "hotspot_provider")
    try:
        result = provider.query(query, user=user)
        if not isinstance(result, HotspotResult):
            raise TypeError("Invalid provider result")
        return result
    except Exception:
        return HotspotResult(HotspotState.ERROR, "hotspot_provider")


class SQLiteHotspotProvider:
    """Active demo adapter. Reads public synthetic surveillance, never reports/GIS.

    The injected engine preserves the existing deterministic SQL test seam.
    This adapter is not permission to replace the public demo DB with private data.
    """
    def __init__(self, engine=None):
        if engine is None:
            from src.db import StructuredDataEngine
            engine = StructuredDataEngine()
        self.engine = engine

    def query(self, query: HotspotQuery, *, user: UserContext) -> HotspotResult:
        if not _authorized(user):
            return HotspotResult(HotspotState.AUTH_DENIED, "hotspots.db")
        from src.main import map_sql_intent, validate_sql_intent, StructuredIntentError, StructuredScopeError
        from src.capability_routing import is_out_of_coverage_region

        if is_out_of_coverage_region(query.raw_question, query.normalized.normalized):
            return HotspotResult(HotspotState.UNSUPPORTED_SCOPE, "hotspots.db")
        try:
            sql, params = map_sql_intent(query.normalized)
        except StructuredScopeError:
            return HotspotResult(HotspotState.UNSUPPORTED_SCOPE, "hotspots.db")
        except StructuredIntentError:
            return HotspotResult(HotspotState.INVALID_REQUEST, "hotspots.db")
        valid, _ = validate_sql_intent(query.normalized, sql, params)
        if not valid:
            return HotspotResult(HotspotState.INVALID_REQUEST, "hotspots.db", sql=sql)
        try:
            result = self.engine.execute_structured_query(sql, params)
            rows = tuple(result.get("data", []))
            return HotspotResult(
                HotspotState.SUCCESS if rows else HotspotState.EMPTY,
                "hotspots.db", records=rows,
                provenance=structured_result_provenance(result), sql=sql,
            )
        except Exception:
            return HotspotResult(HotspotState.ERROR, "hotspots.db", sql=sql)


class HTTPHotspotProvider:
    """Reserved integration boundary: no URL, credentials, schema or network calls.

    A real adapter requires the external team's transport/auth/data contract,
    publication rules, caller scoping and freshness policy. It must implement
    HotspotProvider; the current placeholder always fails closed.
    """
    def query(self, query: HotspotQuery, *, user: UserContext) -> HotspotResult:
        state = HotspotState.UNAVAILABLE if _authorized(user) else HotspotState.AUTH_DENIED
        return HotspotResult(state, "unconfigured_hotspot_service")

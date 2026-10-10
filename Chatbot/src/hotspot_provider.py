"""Internal hotspot data boundary. No external API contract is assumed.

Providers receive deterministic query inputs and a server-verified caller, never
model-generated SQL. The SQLite adapter owns SQL mapping and validation. Future
adapters must authorize records before returning them or computing aggregates.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import math
from typing import Any, Protocol

from src.auth import DataClassification, Permission, UserContext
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
    LOCATION_UNAVAILABLE = "location_unavailable"


@dataclass(frozen=True)
class ProximityCriteria:
    latitude: float
    longitude: float
    radius_km: float

    def __post_init__(self):
        for value in (self.latitude, self.longitude, self.radius_km):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("Proximity values must be finite numbers")
        if not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180:
            raise ValueError("Invalid global coordinates")
        if not 0 < self.radius_km <= 50:
            raise ValueError("Radius must be greater than zero and at most 50 km")


@dataclass(frozen=True)
class HotspotQuery:
    normalized: NormalizedQuery
    raw_question: str
    location: ProximityCriteria | None = None


@dataclass(frozen=True)
class HotspotRecord:
    """Provider-neutral view of an individual row or aggregate.

    ``values`` retains the exact current SQL result keys for deterministic answer
    formatting. Missing concepts stay None rather than being inferred from a ward
    name, a synthetic map, or the provider's identity.
    """
    values: dict[str, Any]
    source_id: str
    provenance: dict[str, str]
    record_id: str | None = None
    ward_id: str | None = None
    ward_name: str | None = None
    zone: str | None = None
    risk_level: str | None = None
    metric_values: dict[str, int | float] = field(default_factory=dict)
    latitude: float | None = None
    longitude: float | None = None
    observed_at: str | None = None
    updated_at: str | None = None
    publication_status: str | None = None
    synthetic_demo: bool = False


@dataclass(frozen=True)
class HotspotResult:
    state: HotspotState
    source_id: str
    source_label: str | None = None
    records: tuple[dict[str, Any], ...] = ()
    provenance: dict[str, str] = field(default_factory=structured_query_provenance)
    # Internal diagnostics; not an upstream wire contract.
    sql: str | None = None
    observed_at: str | None = None
    classification: DataClassification = DataClassification.UNKNOWN
    # All zones represented by the result, including aggregates. Protected
    # results without this coverage cannot be shown to scoped staff.
    covered_zones: frozenset[str] | None = None

    def __post_init__(self):
        if not isinstance(self.state, HotspotState):
            raise ValueError("Unknown provider state")
        if self.state is not HotspotState.SUCCESS and self.records:
            raise ValueError("Unavailable or stale records cannot enter answer generation")
        if self.state is HotspotState.SUCCESS and not self.records:
            raise ValueError("An empty result must use EMPTY")
        if any(not isinstance(row, dict) for row in self.records):
            raise ValueError("Provider records must be normalized mappings")
        if not isinstance(self.classification, DataClassification):
            raise ValueError("Unknown provider classification")
        if self.covered_zones is not None and not isinstance(self.covered_zones, frozenset):
            raise ValueError("Provider zone coverage must be a frozenset")

    @property
    def normalized_records(self) -> tuple[HotspotRecord, ...]:
        """Expose known domain fields without changing existing SQL values."""
        provenance = structured_result_provenance(self.as_structured_result())

        def optional_text(value: Any) -> str | None:
            return str(value) if value is not None else None

        return tuple(
            HotspotRecord(
                values=dict(row), source_id=self.source_id,
                provenance=provenance,
                record_id=optional_text(row.get("id")),
                ward_id=optional_text(row.get("ward_id")),
                ward_name=optional_text(row.get("ward_name")),
                zone=optional_text(row.get("zone")),
                risk_level=optional_text(row.get("risk_level")),
                metric_values={key: value for key, value in row.items()
                               if isinstance(value, (int, float)) and not isinstance(value, bool)
                               and key not in {"id", "ward_id", "year", "latitude", "longitude"}},
                latitude=row.get("latitude"), longitude=row.get("longitude"),
                observed_at=optional_text(row.get("survey_date")) or self.observed_at,
                updated_at=optional_text(row.get("updated_at")),
                publication_status=optional_text(row.get("publication_status")),
                synthetic_demo=provenance["source_type"] == "synthetic_demo",
            ) for row in self.records
        )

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
        if result.state is HotspotState.SUCCESS:
            if not user.can_access_classification(result.classification):
                return HotspotResult(HotspotState.AUTH_DENIED, result.source_id)
            if result.classification is not DataClassification.PUBLIC and user.scope_zones is not None:
                if not result.covered_zones or not all(user.is_in_scope(zone) for zone in result.covered_zones):
                    return HotspotResult(HotspotState.AUTH_DENIED, result.source_id)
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
        if query.location is not None:
            # The active 992-row demo table has no coordinate columns. Ward
            # names or report GPS must never be substituted for hotspot points.
            return HotspotResult(HotspotState.LOCATION_UNAVAILABLE, "hotspots.db",
                                 classification=DataClassification.PUBLIC)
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
                "hotspots.db", source_label="hotspots.db (SQLite)", records=rows,
                provenance=structured_result_provenance(result), sql=sql,
                classification=DataClassification.PUBLIC,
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
